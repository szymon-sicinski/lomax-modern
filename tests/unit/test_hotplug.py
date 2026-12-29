"""CTL-C5: controller hot-plug through the map, the dialogs, the level and the bonus level.

The real ``Window`` (so the real ``_PadSet``, ``PadState`` and ``poll_input``) runs over the fake
SDL library of ``test_controller``, under the real screen loops and, for the levels, the real
``play`` command on a synthetic install.  A generator is the player: each ``yield`` is one poll,
and the code after it sees what that poll and its tick did.  No SDL, no device, no game data.

A pad that is pulled, a receiver that is pulled and a pad that falls asleep are all ``REMOVED``
here, and coming back is ``ADDED`` (with the same or a new instance id).  A pad that goes silent
with no ``REMOVED`` keeps what it held until the window loses focus; whether a real pad or
receiver can do that is not proven here (roadmap 60 §0, CTL-C7).

The title screen is covered in ``test_title_pad``.
"""

from __future__ import annotations

import importlib
import struct
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
from test_controller import (
    _axis,
    _button,
    _Device,
    _ev,
    _FakeLib,
    _focus,
    _key,
    _window,
    _wrapper,
)

from lomax_modern import cli, confirm, sdl_window
from lomax_modern.cli import main
from lomax_modern.end_dialog import END_HOLD_TICKS
from lomax_modern.engine import bonus_play
from lomax_modern.engine import mapscreen_loop as loop
from lomax_modern.engine import progress as rules
from lomax_modern.engine.bonus_end import BonusEnd
from lomax_modern.engine.entities import Input
from lomax_modern.engine.entry import FADE_TICKS
from lomax_modern.input import SDLK_RIGHT
from lomax_modern.pad import PAD_A, PAD_FLAG, PAD_LEFT, PAD_RIGHT
from tests.unit.test_air_states import _flat
from tests.unit.test_bonus_flow import bonus_game  # noqa: F401
from tests.unit.test_cli_play_map import game, save_path  # noqa: F401

engine_run = importlib.import_module("lomax_modern.engine.run")

# SDL_GameControllerButton
A, B, BACK, START, LEFT, RIGHT = 0, 1, 4, 6, 13, 14
LEFT_X = 0

QUIT = _ev(sdl_window.SDL_QUIT)
NODES = ((0, 100), (40, 100), (70, 140), (77, 140))
GLYPH = SimpleNamespace(dx=0, dy=4, width=1, height=1, indices=(1,), palette_slot=6)
ART = SimpleNamespace(font=((GLYPH,),) * 46, palettes=(SimpleNamespace(words=(0, 1)),) * 7)
PACER = SimpleNamespace(wait=lambda: None)


def _keyup(sym):
    raw = bytearray(_ev(sdl_window.SDL_KEYUP))
    struct.pack_into("<i", raw, 20, sym)
    return bytes(raw)


class Pads:
    """The player's hands: what goes into the SDL queue, and what the last poll held."""

    def __init__(self, lib: _FakeLib) -> None:
        self.lib = lib
        self.window = None
        self.held: frozenset[int] = frozenset()
        self.pressed: frozenset[int] = frozenset()

    def plug(self, instance: int) -> None:
        # A device index is only how the fake finds what ADDED announces.
        self.lib.plug(_Device(instance), instance)

    def unplug(self, instance: int) -> None:
        self.lib.unplug(instance)

    def down(self, instance: int, code: int) -> None:
        self.lib.queue.append(_button(instance, code))

    def up(self, instance: int, code: int) -> None:
        self.lib.queue.append(_button(instance, code, False))

    @property
    def ids(self) -> set[int]:
        """Every pad id the last poll reported, held or pressed."""
        return {ident for ident in self.held | self.pressed if ident & PAD_FLAG}

    @property
    def open(self) -> list[int]:
        return [info.instance for info in self.window.pads()]

    def drive(self, window, player) -> None:
        """Run the generator ``player`` against ``window``'s polls."""
        self.window = window
        poll = window.poll_input

        def scripted():
            try:
                next(player)
            except StopIteration:
                raise AssertionError("the screen is still polling after the whole script") from None
            result = poll()
            self.held, self.pressed = result[0], result[1]
            return result

        window.poll_input = scripted


def wait(polls: int):
    for _ in range(polls):
        yield


def finished(player) -> None:
    assert next(player, "done") == "done", "the script did not run to its end"


def _direct(monkeypatch):
    """A real window for a screen loop that is called directly."""
    window, lib = _window(monkeypatch)
    window.present = lambda frame: None
    window.set_source_size = lambda size: None
    return window, Pads(lib)


# -- the map --------------------------------------------------------------------------------------


@pytest.fixture
def selections(monkeypatch):
    seen: list[int] = []
    monkeypatch.setattr(loop, "draw_map", lambda fb, data, art, view: seen.append(view.section))
    return seen


def _run_map(window):
    assets = SimpleNamespace(data=SimpleNamespace(nodes=NODES, view_w=320), art=ART, level=None)
    return loop.run_map(
        window,
        assets,
        rules.Progress(furthest=3, carried=rules.CarriedState(lives=3, coins=0, freed_lemmings=0)),
        rules.MapEvent(rules.Outcome.START),
        modelled_through=(3, 0),
        pacer=PACER,
    )


GLIDE = 60  # polls: longer than any glide between NODES


@pytest.mark.parametrize("new_id", [7, 8], ids=["same id", "new id"])
def test_map_hot_plug(monkeypatch, selections, new_id) -> None:
    window, pads = _direct(monkeypatch)
    second = 9

    def step(expected: int):
        yield from wait(GLIDE)
        assert selections[-1] == expected

    def player():
        yield from wait(GLIDE)  # no pad at all
        assert selections[-1] == 3 and pads.open == []
        pads.plug(7)  # appears mid-screen
        yield
        pads.down(7, LEFT)
        yield
        assert pads.held == {PAD_LEFT}
        yield from step(2)

        pads.unplug(7)  # pulled while left is held
        yield
        assert pads.ids == set() and pads.open == []
        yield from step(2)

        pads.plug(new_id)  # no restart, and no phantom step
        yield
        yield from step(2)
        assert pads.ids == set()
        pads.down(new_id, RIGHT)
        yield
        assert pads.held == {PAD_RIGHT}
        yield from step(3)
        pads.up(new_id, RIGHT)

        pads.plug(second)  # two pads; one leaves
        yield
        pads.down(new_id, LEFT)
        yield
        yield from step(2)
        pads.unplug(new_id)
        yield
        assert pads.ids == set() and pads.open == [second]
        pads.down(second, LEFT)
        yield
        yield from step(1)

        pads.unplug(second)  # REMOVED and ADDED in one poll, with a press behind them
        pads.plug(10)
        pads.down(10, LEFT)
        yield
        assert pads.held == {PAD_LEFT} and pads.open == [10]
        yield from step(0)
        pads.up(10, LEFT)

        pads.down(10, RIGHT)  # silent from here: no events, no REMOVED
        yield
        yield from step(1)  # one step, however long it stays held
        yield from wait(120)
        assert pads.held == {PAD_RIGHT}  # the documented limit
        pads.lib.queue.append(_focus(False))
        yield
        assert pads.ids == set()
        yield from step(1)

        pads.lib.queue.append(QUIT)
        yield

    script = player()
    pads.drive(window, script)

    assert _run_map(window).kind == "quit"
    finished(script)


def test_map_pad_present_at_start_and_starts_a_section_after_a_replug(monkeypatch, selections) -> None:
    window, pads = _direct(monkeypatch)

    def player():
        pads.plug(7)
        pads.down(7, LEFT)
        yield
        assert selections == [2] and pads.held == {PAD_LEFT}  # stepped on the first tick
        yield from wait(GLIDE)
        assert selections[-1] == 2  # once per press, not while held
        pads.unplug(7)
        yield
        pads.plug(8)
        yield
        yield from wait(FADE_TICKS)
        pads.down(8, A)
        yield
        yield from wait(FADE_TICKS)

    script = player()
    pads.drive(window, script)
    result = _run_map(window)

    assert (result.kind, result.section) == ("start", 2)


# -- the Esc question (the same ``ask`` serves "quit the game?" and "return to the map?") ---------


def _ask(window) -> str:
    return confirm.ask(window, _frame(), confirm.QUIT_GAME, ART, PACER)


def _frame():
    return SimpleNamespace(width=320, height=240, scale=1, pixels=[0] * (320 * 240))


@pytest.mark.parametrize("new_id", [7, 8], ids=["same id", "new id"])
@pytest.mark.parametrize(("button", "reply"), [(A, confirm.CONFIRM), (B, confirm.CANCEL)])
def test_dialog_hot_plug(monkeypatch, new_id, button, reply) -> None:
    window, pads = _direct(monkeypatch)

    def player():
        pads.plug(7)  # present before the dialog, with right and jump held
        pads.down(7, RIGHT)
        pads.down(7, A)
        yield
        assert pads.held == {PAD_RIGHT, PAD_A}
        # -- the dialog opens here --
        yield
        assert pads.ids == set()  # opening released them: the held A answers nothing
        pads.unplug(7)
        yield from wait(3)
        assert pads.ids == set() and pads.open == []
        pads.plug(new_id)
        yield from wait(3)
        assert pads.ids == set() and pads.open == [new_id]
        pads.plug(9)  # two pads; one leaves
        yield
        pads.down(new_id, LEFT)
        yield
        assert pads.held == {PAD_LEFT}
        pads.unplug(new_id)
        yield
        assert pads.ids == set() and pads.open == [9]
        pads.down(9, button)
        yield

    script = player()
    pads.drive(window, script)
    window.poll_input()  # the screen under the dialog

    assert _ask(window) == reply
    finished(script)


@pytest.mark.parametrize("first", [None, 7], ids=["appears mid-dialog", "swapped in one poll"])
def test_dialog_is_answered_by_a_pad_that_has_just_arrived(monkeypatch, first) -> None:
    window, pads = _direct(monkeypatch)

    def player():
        if first:
            pads.plug(first)
        yield
        yield from wait(3)
        if first:
            pads.unplug(first)
        pads.plug(8)
        pads.down(8, A)
        yield

    script = player()
    pads.drive(window, script)
    window.poll_input()

    assert _ask(window) == confirm.CONFIRM
    finished(script)


# -- play: one real window from the first screen to the last --------------------------------------


class Play:
    """``play`` on a synthetic install with the real ``Window`` over the fake SDL.

    ``screen`` is where the game is; ``inp`` the :class:`Input` of the last level tick and
    ``state`` the live level state.
    """

    def __init__(self, monkeypatch, tmp_path: Path, player) -> None:
        # Every level is one long flat floor: 400 cells, so a test never walks off it.
        _flat(tmp_path, width=400, height=8)  # writes tmp_path / "air.WLD"
        real_load = engine_run.load_level
        flat = tmp_path / "air.WLD"
        monkeypatch.setattr(engine_run, "load_level", lambda path, **kw: real_load(flat))
        lib = _FakeLib()
        self.pads = Pads(lib)
        self.screen = "start"
        self.screens: list[str] = []
        self.inp = Input()
        self.state = None
        self.windows = 0
        self.asked = 0
        self.script = player(self)
        play = self

        class Window(sdl_window.Window):
            def __init__(window, *args, **kwargs):
                super().__init__(*args, **kwargs)
                play.windows += 1
                play.pads.drive(window, play.script)

        def entering(name, function):
            def run(*args, **kwargs):
                before, play.screen = play.screen, name
                play.screens.append(name)
                try:
                    return function(*args, **kwargs)
                finally:
                    play.screen = before

            return run

        def recording(name, run_slice):
            def run(*args, **kwargs):
                inner = kwargs["script"]

                def script(tick, state):
                    play.state = state
                    play.inp = inner(tick, state)
                    return play.inp

                kwargs["script"] = script
                return entering(name, run_slice)(*args, **kwargs)

            return run

        end_dialog = cli.draw_end_dialog

        def draw_end_dialog(frame):
            play.screen = "end"
            play.screens.append("end")
            return end_dialog(frame)

        assets = SimpleNamespace(data=SimpleNamespace(nodes=NODES, view_w=320), art=ART, level=None)
        monkeypatch.setattr(sdl_window, "load_sdl2", lambda finder=None: _wrapper(lib))
        monkeypatch.setattr(cli, "Window", Window)
        monkeypatch.setattr(cli, "run_slice", recording("level", cli.run_slice))
        monkeypatch.setattr(bonus_play, "run_slice", recording("bonus", bonus_play.run_slice))
        monkeypatch.setattr(cli, "load_map_assets", lambda root, view_w: assets)
        monkeypatch.setattr(cli, "run_map", entering("map", cli.run_map))
        monkeypatch.setattr(cli, "ask", entering("dialog", cli.ask))
        monkeypatch.setattr(cli, "draw_end_dialog", draw_end_dialog)
        monkeypatch.setattr(loop, "draw_map", lambda fb, data, art, view: None)
        monkeypatch.setattr(time, "sleep", lambda *_: None)

    def __call__(self, game_dir: Path, *extra: str) -> None:
        assert main(["play", str(game_dir), "--no-sound", "--no-music", *extra]) == 0
        finished(self.script)
        assert self.windows == 1  # nothing was restarted to get a pad back

    def close(self):
        self.pads.lib.queue.append(QUIT)
        yield


def walks(play: Play, instance: int):
    """Holding right on ``instance`` moves Lomax; releases it again."""
    play.pads.down(instance, RIGHT)
    yield
    assert play.inp == Input(right=True)
    x = play.state.player.x
    yield from wait(20)
    assert play.state.player.x > x
    play.pads.up(instance, RIGHT)
    yield
    assert play.inp == Input()


def stands(play: Play):
    """Lomax comes to rest and stays there with no input."""
    yield from wait(90)
    x = play.state.player.x
    for _ in range(20):
        yield
        assert play.inp == Input() and play.pads.ids == set()
    assert play.state.player.x == x


def level_hot_plug(play: Play, new_id: int):
    """Every hot-plug case, in one run of whichever level is being played.  Needs no pad yet."""
    pads = play.pads
    yield from wait(30)
    assert pads.open == [] and play.inp == Input()

    pads.plug(7)  # appears mid-level
    yield
    pads.down(7, RIGHT)
    yield
    x = play.state.player.x
    yield from wait(20)
    assert play.state.player.x > x
    pads.down(7, A)
    yield
    assert play.inp == Input(right=True, jump=True)

    pads.unplug(7)  # pulled with right and jump held: the next tick has no input
    yield
    assert play.inp == Input()
    assert pads.ids == set() and pads.open == []
    yield from stands(play)

    pads.lib.queue.append(_key(SDLK_RIGHT))  # the keyboard still works (Q9)
    yield
    assert play.inp == Input(right=True)
    pads.lib.queue.append(_keyup(SDLK_RIGHT))
    yield

    pads.plug(new_id)  # back again: no restart, nothing stuck, no phantom press
    for _ in range(10):
        yield
        assert play.inp == Input() and pads.ids == set()
    yield from walks(play, new_id)

    pads.plug(9)  # two pads, one removed
    yield
    pads.down(new_id, RIGHT)
    pads.down(9, A)
    yield
    assert play.inp == Input(right=True, jump=True)
    pads.unplug(new_id)
    yield
    assert play.inp == Input(jump=True) and pads.ids == {PAD_A} and pads.open == [9]
    pads.up(9, A)
    yield
    yield from stands(play)

    pads.lib.queue.append(_axis(9, LEFT_X, 32767))  # the stick, then a swap in one poll
    yield
    assert play.inp == Input(right=True)
    pads.unplug(9)
    pads.plug(9)
    yield
    assert play.inp == Input() and pads.ids == set() and pads.open == [9]
    pads.down(9, RIGHT)
    yield
    pads.unplug(9)
    pads.plug(10)
    pads.down(10, LEFT)
    yield
    assert play.inp == Input(left=True) and pads.ids == {PAD_LEFT} and pads.open == [10]
    pads.up(10, LEFT)
    yield

    pads.down(10, RIGHT)  # silent from here: no events, no REMOVED
    yield
    for _ in range(120):
        yield
        assert play.inp == Input(right=True)  # the documented limit: it stays held
    pads.lib.queue.append(_focus(False))  # focus loss is what releases it
    yield
    assert play.inp == Input() and pads.ids == set()
    pads.lib.queue.append(_focus(True))
    yield
    assert play.inp == Input()
    yield from walks(play, 10)

    pads.down(10, RIGHT)  # a REMOVED that comes late releases it too
    yield
    yield from wait(30)
    assert play.inp == Input(right=True)
    pads.unplug(10)
    yield
    assert play.inp == Input() and pads.ids == set() and pads.open == []


@pytest.mark.parametrize("new_id", [7, 8], ids=["same id", "new id"])
@pytest.mark.parametrize(
    ("screen", "options"),
    [("level", ("--section", "0")), ("bonus", ("--bonus", "3"))],
    ids=["level", "bonus"],
)
def test_level_and_bonus_hot_plug(
    bonus_game, save_path, monkeypatch, tmp_path, screen, options, new_id  # noqa: F811
) -> None:
    def player(play):
        yield
        assert play.screen == screen
        yield from level_hot_plug(play, new_id)
        yield from play.close()

    Play(monkeypatch, tmp_path, player)(bonus_game, *options, "--skip-entry")


@pytest.mark.parametrize(
    ("screen", "options"),
    [("level", ("--section", "0")), ("bonus", ("--bonus", "3"))],
    ids=["level", "bonus"],
)
def test_level_and_bonus_with_a_pad_present_at_start(
    bonus_game, save_path, monkeypatch, tmp_path, screen, options  # noqa: F811
) -> None:
    def player(play):
        play.pads.plug(7)
        play.pads.down(7, RIGHT)
        yield
        assert play.screen == screen and play.inp == Input(right=True)
        play.pads.unplug(7)
        yield
        assert play.inp == Input() and play.pads.ids == set()
        yield from play.close()

    Play(monkeypatch, tmp_path, player)(bonus_game, *options, "--skip-entry")


@pytest.mark.parametrize(
    ("screen", "options"),
    [("level", ("--section", "0")), ("bonus", ("--bonus", "3"))],
    ids=["level", "bonus"],
)
def test_level_and_bonus_question_is_on_start_not_back(
    bonus_game, save_path, monkeypatch, tmp_path, screen, options  # noqa: F811
) -> None:
    """A direct start has no map, so the Esc role quits at once: Back no longer has it."""
    pressed = []

    def player(play):
        pads = play.pads
        yield
        pads.plug(7)
        yield
        pads.down(7, BACK)
        yield from wait(10)
        pads.up(7, BACK)
        assert play.screen == screen
        pressed.append("start")
        pads.down(7, START)
        yield
        pressed.append("still running")

    Play(monkeypatch, tmp_path, player)
    args = ["play", str(bonus_game), "--no-sound", "--no-music", *options, "--skip-entry"]
    assert main(args) == 0
    assert pressed == ["start"]  # Start ended the game: no poll after it


def test_start_opens_the_level_question_and_closes_it_again(
    bonus_game, save_path, monkeypatch, tmp_path  # noqa: F811
) -> None:
    """The map flow: A starts the level, Start asks, Start again is no, A is yes."""
    replies = []  # the map's question; the level's one shows as the "dialog" screen
    real_ask = loop.ask

    def map_ask(*args, **kwargs):
        replies.append("open")
        replies.append(real_ask(*args, **kwargs))
        return replies[-1]

    def player(play):
        pads = play.pads
        yield from wait(FADE_TICKS + 1)
        pads.plug(7)
        yield
        pads.down(7, START)  # does not start the level: it asks to quit
        yield
        yield
        assert replies == ["open"]
        pads.up(7, START)
        yield
        pads.down(7, B)
        yield
        yield
        assert replies == ["open", confirm.CANCEL]
        pads.up(7, B)
        pads.down(7, A)
        while play.screen == "map":
            yield
        assert play.screen == "level"
        pads.up(7, A)
        yield from wait(30)

        pads.down(7, BACK)
        yield from wait(5)
        assert play.screen == "level"
        pads.up(7, BACK)

        pads.down(7, START)  # ask, and keep it held
        yield
        yield
        assert play.screen == "dialog"
        yield from wait(30)
        assert play.screen == "dialog"
        pads.up(7, START)
        yield
        assert play.screen == "dialog"
        pads.down(7, START)  # the second press: no
        yield
        yield
        assert play.screen == "level"
        pads.up(7, START)
        yield from wait(5)

        pads.down(7, START)
        yield
        yield
        assert play.screen == "dialog"
        pads.down(7, A)  # yes
        while play.screen != "map":
            yield
        yield from play.close()

    play = Play(monkeypatch, tmp_path, player)
    monkeypatch.setattr(loop, "ask", map_ask)
    play(bonus_game)
    assert play.screens == ["map", "level", "dialog", "dialog", "map"]


def _finish(play: Play) -> None:
    """The level's last Finish, with a bonus waiting and no section after it."""
    state = play.state
    state.complete = state.section_end = state.bonus_flag = True
    state.has_next = state.has_next_section = False


def test_hot_plug_across_the_screens_of_one_game(
    bonus_game, save_path, monkeypatch, tmp_path  # noqa: F811
) -> None:
    """Map, level, Esc question, bonus level, end dialog and the map again, with one window."""

    def player(play):
        pads = play.pads
        yield from wait(FADE_TICKS + 1)
        assert play.screen == "map"
        pads.plug(7)  # appears on the map
        yield
        pads.down(7, A)
        while play.screen == "map":
            yield
        assert play.screen == "level"

        pads.up(7, A)
        yield from wait(30)
        pads.down(7, RIGHT)
        pads.down(7, A)
        yield
        assert play.inp == Input(right=True, jump=True)
        pads.unplug(7)
        yield
        assert play.inp == Input() and pads.ids == set()
        yield from stands(play)
        pads.plug(8)
        yield
        yield from walks(play, 8)

        pads.down(8, START)  # "return to the map?"
        yield
        yield
        assert play.screen == "dialog"
        pads.unplug(8)
        yield from wait(3)
        assert play.screen == "dialog" and pads.ids == set()
        pads.plug(9)
        yield from wait(3)
        assert play.screen == "dialog" and pads.ids == set()
        pads.down(9, B)  # no
        yield
        yield
        assert play.screen == "level" and play.inp == Input()
        yield from walks(play, 9)

        _finish(play)
        while play.screen != "bonus":
            yield
        yield from wait(30)
        pads.down(9, RIGHT)
        pads.down(9, A)
        yield
        assert play.inp == Input(right=True, jump=True)
        pads.unplug(9)
        yield
        assert play.inp == Input() and pads.ids == set()
        yield from stands(play)
        pads.plug(10)
        yield
        yield from walks(play, 10)

        play.state.bonus_end = BonusEnd.LIFT
        while play.screen != "end":
            yield
        pads.down(10, RIGHT)  # in the dialog's hold: ignored
        yield from wait(10)
        pads.unplug(10)
        yield from wait(END_HOLD_TICKS + 30)
        assert play.screen == "end" and pads.ids == set()
        pads.plug(11)  # coming back closes nothing by itself
        yield from wait(30)
        assert play.screen == "end" and pads.ids == set() and pads.open == [11]
        pads.down(11, A)
        while play.screen != "map":
            yield
        assert play.screens[-1] == "map"
        yield from play.close()

    play = Play(monkeypatch, tmp_path, player)
    play(bonus_game)
    assert play.screens == ["map", "level", "dialog", "bonus", "end", "map"]


@pytest.mark.parametrize("new_id", [7, 8], ids=["same id", "new id"])
def test_level_complete_dialog_hot_plug(
    bonus_game, save_path, monkeypatch, tmp_path, new_id  # noqa: F811
) -> None:
    """The end dialog drawn over a level (a direct start), not the one after a bonus."""
    dismissed = []

    def player(play):
        pads = play.pads
        yield
        pads.plug(7)
        pads.down(7, RIGHT)
        yield
        state = play.state
        state.complete = state.section_end = True
        state.has_next = state.has_next_section = False
        while play.screen != "end":
            pads.unplug(7)  # pulled during the hold
            yield
        yield from wait(10)
        assert pads.ids == set() and pads.open == []
        pads.plug(new_id)
        yield from wait(30)
        pads.plug(9)
        yield
        pads.unplug(new_id)
        yield from wait(30)
        assert play.screen == "end" and pads.ids == set() and pads.open == [9]
        dismissed.append("pressing")
        pads.down(9, A)
        yield
        dismissed.append("still running")

    play = Play(monkeypatch, tmp_path, player)
    assert main(["play", str(bonus_game), "--no-sound", "--no-music", "--section", "0",
                 "--skip-entry"]) == 0
    assert dismissed == ["pressing"]  # the press ended the game: no poll after it
    assert play.windows == 1
