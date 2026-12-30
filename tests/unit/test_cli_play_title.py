"""TTL-T4: the title is the first step of ``play``.

Real SDL key events go through the real ``Window.poll_input`` into the real title, map and
confirmation loops of ``cli.main(["play", ...])``.  Synthetic install; only SDL itself, the
picture (presentation, title art, map drawing) and the clock are fakes.  The levels run through
the real ``run_slice`` and save session.
"""

from __future__ import annotations

import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from lomax_modern import cli, sdl_window
from lomax_modern.end_dialog import END_HOLD_TICKS
from lomax_modern.engine import mapscreen_loop as loop
from lomax_modern.engine.bonus_end import BonusEnd
from lomax_modern.engine.titlescreen import TitleOutcome
from lomax_modern.save import SaveData, load_save, write_save
from tests.unit.test_cli_play_map import game, save_path  # noqa: F401  (fixtures)
from tests.unit.test_titlescene import NAMES, _title_world
from tests.unit.test_titlescreen import (
    ART,
    CLOSE,
    DOWN,
    ENTER,
    ESC,
    UP,
    A,
    SPACE,
    _Window,
    down,
    tap,
)

#: The title's fade to black is 64 ticks; the next screen's keys start well after it.
TITLE, MAP = "title", "map"


def keys(*presses, start: int = 40, gap: int = 2) -> dict:
    """``{poll: events}``: each press ``gap`` polls after the one before."""
    return {start + i * gap: tap(k) if isinstance(k, int) else k for i, k in enumerate(presses)}


#: Any key opens the menu; the cursor is on Continue (with a save) or New game (without).
CONTINUE = (TITLE, keys(A, ENTER))
NEW_GAME = (TITLE, keys(A, DOWN, ENTER))
QUIT_ENTRY = (TITLE, keys(A, DOWN, DOWN, ENTER))
ENTER_MAP = (MAP, keys(ENTER, start=80))  # after the map's 64-tick fade-in
CLOSE_MAP = (MAP, {10: CLOSE})


@pytest.fixture
def titled(game: Path) -> Path:  # noqa: F811
    """The install of the map tests, with a synthetic title world."""
    world = _title_world(names=(*NAMES, "Copyright"))
    (game / "WORLDS" / "TITLE.WLD").write_bytes(world)
    return game


class Flow:
    """``play`` under a scripted keyboard.

    ``phases`` are the screens in the order they must open, each with its events by poll, counted
    from the screen's first one.  A screen that was not expected fails the test.  ``ending``:
    what happens to a level at its tick 5.
    """

    def __init__(self, monkeypatch, *phases, ending: str | None = None) -> None:
        self.pending = list(phases)
        self.opened: list[str] = []
        self.titles: list[tuple[bool, TitleOutcome]] = []  # (save exists, outcome)
        self.maps: list[tuple[int, str]] = []  # (furthest, how the map was reached)
        self.started: list[int] = []  # sections chosen on the map
        self.levels: list[tuple[int, int]] = []  # (lives, coins) at the first tick
        self.music: list = []  # the director each title got
        self.windows: list = []
        self.polls = 0
        flow = self
        script: dict[int, list] = {}

        def enter(name: str) -> None:
            flow.opened.append(name)
            assert flow.pending, f"unexpected screen {name} after {flow.opened}"
            expected, events = flow.pending.pop(0)
            assert expected == name, f"screens {flow.opened}, expected {expected}"
            script.clear()
            script.update({flow.polls + n: list(e) for n, e in events.items()})

        class Window(_Window):
            key_name = staticmethod(str)

            def __init__(self, source_size, surface_size, **_kwargs) -> None:
                super().__init__(limit=6000)
                self.script = script  # shared: each screen fills it as it opens
                self.source_size = source_size
                self.layout = sdl_window.plan_layout(source_size, surface_size)
                self.last_key_events: list = []
                self.closed = False
                self.sizes: list = []
                flow.windows.append(self)

            def poll_input(self):
                result = super().poll_input()
                flow.polls = self.polls
                return result

            def set_source_size(self, size) -> None:
                self.source_size = tuple(size)
                self.sizes.append(tuple(size))

            def set_title(self, title) -> None:
                pass

            def close(self) -> None:
                self.closed = True

        real_title, real_map, real_slice = cli.run_title, loop.run_map, cli.run_slice

        def run_title(window, scene, save_exists, **kwargs):
            enter(TITLE)
            flow.music.append(kwargs.get("music"))
            outcome = real_title(window, scene, save_exists, **kwargs)
            flow.titles.append((save_exists, outcome))
            return outcome

        def run_map(window, assets, progress, event, **kwargs):
            enter(MAP)
            flow.maps.append((progress.furthest, event.outcome.value))
            result = real_map(window, assets, progress, event, **kwargs)
            if result.kind == "start":
                flow.started.append(result.section)
            return result

        def run_slice(*args, **kwargs):
            enter("level")
            inner = kwargs["script"]

            def scripted(tick, state):
                if tick == 0:
                    flow.levels.append((state.lives, state.coins))
                if tick == 5 and ending == "game over":
                    state.lives, state.game_over = 0, True
                elif tick == 5 and ending:
                    state.coins = 42
                    state.complete = state.section_end = True
                    state.bonus_flag = ending == "bonus"
                    if ending in ("last", "bonus"):
                        state.has_next = state.has_next_section = False
                return inner(tick, state)

            kwargs["script"] = scripted
            return real_slice(*args, **kwargs)

        glyph = SimpleNamespace(dx=0, dy=4, width=1, height=1, indices=(1,), palette_slot=6)
        art = SimpleNamespace(font=((glyph,),) * 46, palettes=(SimpleNamespace(words=(0, 1)),) * 7)
        nodes = SimpleNamespace(nodes=((0, 0),) * 6, view_w=320)
        monkeypatch.setattr(cli, "Window", Window)
        monkeypatch.setattr(cli, "run_title", run_title)
        monkeypatch.setattr(cli, "load_title_art", lambda scene: ART)
        monkeypatch.setattr(cli, "run_map", run_map)
        monkeypatch.setattr(cli, "run_slice", run_slice)
        monkeypatch.setattr(loop, "draw_map", lambda *args: None)
        monkeypatch.setattr(
            cli, "load_map_assets", lambda root, view_w: loop.MapAssets(nodes, art, None)
        )
        monkeypatch.setattr(
            cli, "_pacer_for", lambda _k: SimpleNamespace(wait=lambda: None, take_dropped=lambda: 0)
        )
        monkeypatch.setattr(loop, "FramePacer", lambda: SimpleNamespace(wait=lambda: None))
        monkeypatch.setattr(time, "sleep", lambda *_: None)

    def __call__(self, root: Path, *extra: str) -> int:
        code = cli.main(["play", str(root), "--no-sound", "--no-music", *extra])
        assert not self.pending, f"screens never opened: {[n for n, _ in self.pending]}"
        return code


def saved(path: Path, game_dir: Path, **fields) -> bytes:
    write_save(path, SaveData(**fields), game_dir)
    return path.read_bytes()


LEVEL_CLOSED = ("level", {10: CLOSE})


def test_continue_reaches_the_map_on_the_saved_progress(
    titled, save_path, monkeypatch, capsys  # noqa: F811
) -> None:
    before = saved(save_path, titled, lives=7, coins=9, furthest_section=2)
    flow = Flow(monkeypatch, CONTINUE, ENTER_MAP, LEVEL_CLOSED)
    assert flow(titled) == 0
    assert flow.titles == [(True, TitleOutcome.CONTINUE)]
    assert flow.maps == [(2, "start")] and flow.started == [2]
    assert flow.levels == [(7, 9)]
    assert save_path.read_bytes() == before
    out = capsys.readouterr().out
    assert out.index("title: open") < out.index("map: open, sections 0..2 unlocked")


@pytest.mark.parametrize("no", [ESC, ENTER], ids=["esc", "enter on NO"])
def test_new_game_refused_keeps_the_save_byte_for_byte(
    titled, save_path, monkeypatch, no  # noqa: F811
) -> None:
    before = saved(save_path, titled, coins=9, furthest_section=2)
    seen: list[bytes] = []
    # ask, refuse (the menu stays on New game), then up to Continue
    script = (TITLE, keys(A, DOWN, ENTER, no, UP, ENTER))
    flow = Flow(monkeypatch, script, CLOSE_MAP)
    real = cli.load_map_assets
    monkeypatch.setattr(
        cli, "load_map_assets", lambda *a: seen.append(save_path.read_bytes()) or real(*a)
    )
    assert flow(titled) == 0
    assert flow.titles == [(True, TitleOutcome.CONTINUE)] and flow.maps == [(2, "start")]
    assert save_path.read_bytes() == before == seen[0]


@pytest.mark.parametrize("yes", [ENTER, SPACE], ids=["enter", "space"])
def test_new_game_confirmed_resets_and_opens_section_0(
    titled, save_path, monkeypatch, capsys, yes  # noqa: F811
) -> None:
    saved(save_path, titled, lives=9, coins=5, furthest_section=4)
    flow = Flow(monkeypatch, (TITLE, keys(A, DOWN, ENTER, UP, yes)), ENTER_MAP, LEVEL_CLOSED)
    assert flow(titled) == 0
    assert flow.titles == [(True, TitleOutcome.NEW_GAME)]
    assert flow.maps == [(0, "start")] and flow.started == [0]
    assert flow.levels == [(SaveData().lives, 0)]
    assert load_save(save_path, titled) == (SaveData(), None)
    assert "new game: the save was reset" in capsys.readouterr().out


def test_new_game_without_a_save_asks_nothing_and_writes_nothing(
    titled, save_path, monkeypatch  # noqa: F811
) -> None:
    flow = Flow(monkeypatch, (TITLE, keys(A, ENTER)), CLOSE_MAP)
    assert flow(titled) == 0
    assert flow.titles == [(False, TitleOutcome.NEW_GAME)] and flow.maps == [(0, "start")]
    assert not save_path.exists()


def test_a_reset_that_fails_ends_the_run_and_keeps_the_save(
    titled, save_path, monkeypatch, capsys  # noqa: F811
) -> None:
    before = saved(save_path, titled, coins=5)

    def refuse(*_args):
        raise cli.SaveError("cannot write the save (test)")

    monkeypatch.setattr("lomax_modern.engine.savesession.reset_save", refuse)
    flow = Flow(monkeypatch, (TITLE, keys(A, DOWN, ENTER, UP, ENTER)))
    assert flow(titled) == 1
    assert "error: cannot write the save (test)" in capsys.readouterr().err
    assert save_path.read_bytes() == before and flow.windows[0].closed


@pytest.mark.parametrize(
    "script",
    [QUIT_ENTRY[1], keys(ESC, UP, ENTER), keys(A, ESC, UP, SPACE), {40: CLOSE}],
    ids=["quit entry", "esc on the scene", "esc in the menu", "close button"],
)
def test_quitting_from_the_title_leaves_the_save_alone(
    titled, save_path, monkeypatch, script  # noqa: F811
) -> None:
    before = saved(save_path, titled, coins=9, furthest_section=2)
    flow = Flow(monkeypatch, (TITLE, script))
    assert flow(titled) == 0
    assert flow.titles == [(True, TitleOutcome.QUIT)] and flow.opened == [TITLE]
    assert save_path.read_bytes() == before and flow.windows[0].closed


def test_quitting_without_a_save_creates_none(titled, save_path, monkeypatch) -> None:  # noqa: F811
    flow = Flow(monkeypatch, (TITLE, keys(ESC, UP, ENTER)))
    assert flow(titled) == 0
    assert not save_path.exists()


def test_esc_on_the_map_still_asks_and_leaves_the_game(
    titled, save_path, monkeypatch  # noqa: F811
) -> None:
    before = saved(save_path, titled, coins=9, furthest_section=2)
    # refuse once (the map stays), then confirm: no return to the title (Q15)
    flow = Flow(monkeypatch, CONTINUE, (MAP, keys(ESC, ESC, ESC, ENTER, start=10, gap=5)))
    asked: list[str] = []
    real = loop.ask
    monkeypatch.setattr(loop, "ask", lambda w, f, q, *a, **k: asked.append(q) or real(w, f, q, *a, **k))
    assert flow(titled) == 0
    assert asked == ["QUIT THE GAME?"] * 2 and flow.opened == [TITLE, MAP]
    assert save_path.read_bytes() == before


def test_a_held_enter_from_the_title_starts_nothing_on_the_map(
    titled, save_path, monkeypatch  # noqa: F811
) -> None:
    saved(save_path, titled, furthest_section=2)
    hold = (TITLE, {40: tap(A), 42: [down(ENTER)]})
    held = {n: [down(ENTER, repeat=1)] for n in range(1, 40)}
    flow = Flow(monkeypatch, hold, (MAP, {**held, 100: CLOSE}))
    assert flow(titled) == 0
    assert flow.started == [] and flow.opened == [TITLE, MAP]


def test_game_over_goes_back_to_the_map_not_the_title(
    titled, save_path, monkeypatch  # noqa: F811
) -> None:
    before = saved(save_path, titled, lives=1)
    flow = Flow(monkeypatch, CONTINUE, ENTER_MAP, ("level", {}), CLOSE_MAP, ending="game over")
    assert flow(titled) == 0
    assert flow.opened == [TITLE, MAP, "level", MAP] and flow.maps[1] == (0, "lost")
    assert save_path.read_bytes() == before


def test_a_finished_section_goes_back_to_the_map_not_the_title(
    titled, save_path, monkeypatch  # noqa: F811
) -> None:
    saved(save_path, titled)
    flow = Flow(monkeypatch, CONTINUE, ENTER_MAP, ("level", {}), CLOSE_MAP, ending="finish")
    assert flow(titled) == 0
    assert flow.opened == [TITLE, MAP, "level", MAP] and flow.maps[1] == (1, "finished")


@pytest.mark.parametrize(
    ("extra", "dismiss", "key"),
    [((), END_HOLD_TICKS + 15, A), ((), END_HOLD_TICKS + 15, ESC), (("--no-end-dialog",), 40, ESC)],
    ids=["dialog, a key", "dialog, esc", "no dialog, esc"],
)
def test_after_the_last_section_comes_the_title_then_continue_reopens_it(
    titled, save_path, monkeypatch, extra, dismiss, key  # noqa: F811
) -> None:
    saved(save_path, titled, furthest_section=5)
    flow = Flow(
        monkeypatch,
        CONTINUE,
        ENTER_MAP,
        ("level", {dismiss: tap(key)}),
        CONTINUE,
        ENTER_MAP,
        LEVEL_CLOSED,
        ending="last",
    )
    assert flow(titled, *extra) == 0
    assert flow.titles == [(True, TitleOutcome.CONTINUE)] * 2
    assert flow.maps == [(5, "start")] * 2 and flow.started == [5, 5]
    data = load_save(save_path, titled)[0]
    assert (data.furthest_section, data.coins) == (5, 42)


def test_a_close_in_the_end_dialog_quits_without_a_title(
    titled, save_path, monkeypatch  # noqa: F811
) -> None:
    saved(save_path, titled, furthest_section=5)
    level = ("level", {END_HOLD_TICKS + 15: CLOSE})
    flow = Flow(monkeypatch, CONTINUE, ENTER_MAP, level, ending="last")
    assert flow(titled) == 0
    assert flow.opened == [TITLE, MAP, "level"]


def test_after_a_bonus_at_the_last_section_the_dialog_leads_to_the_title(
    titled, save_path, monkeypatch  # noqa: F811
) -> None:
    saved(save_path, titled, furthest_section=5)

    def bonus(root, sections, sublevel, carried, world_of, **kwargs):
        frame = SimpleNamespace(width=320, height=240, scale=1, pixels=[0] * (320 * 240))
        return SimpleNamespace(end=BonusEnd.LIFT, carried=carried, frame=frame)

    monkeypatch.setattr(cli, "play_bonus", bonus)
    monkeypatch.setattr(cli, "draw_end_dialog", lambda frame: frame)
    # the bonus is a fake, so the dialog after it takes its key in the level's phase
    level = ("level", {END_HOLD_TICKS + 15: tap(A)})
    flow = Flow(monkeypatch, CONTINUE, ENTER_MAP, level, CONTINUE, CLOSE_MAP, ending="bonus")
    assert flow(titled) == 0
    assert flow.opened == [TITLE, MAP, "level", TITLE, MAP]


@pytest.mark.parametrize(
    "extra",
    [("--no-title",), ("--unlock-map",), ("--unlock-map", "--debug-lives")],
    ids=" ".join,
)
def test_no_title_and_unlock_map_open_the_map_at_once(
    titled, save_path, monkeypatch, capsys, extra  # noqa: F811
) -> None:
    before = saved(save_path, titled, coins=9, furthest_section=2)
    flow = Flow(monkeypatch, CLOSE_MAP)
    assert flow(titled, *extra) == 0
    assert flow.opened == [MAP] and save_path.read_bytes() == before
    out = capsys.readouterr().out
    assert "title: open" not in out and "no title" not in out


@pytest.mark.parametrize(
    "extra",
    [
        ("--section", "1"),
        ("--section", "1", "--sublevel", "0"),
        ("--world", "MEDIEVAL"),
        ("--playfield", "0"),
        ("--modelled-through", "5.1"),
        ("--skip-entry",),
        ("--debug-input",),
        ("--debug-lives",),
        ("--debug-helmet",),
        ("--debug-spare",),
        ("--debug-weapons",),
    ],
    ids=" ".join,
)
def test_a_debug_start_shows_no_title_and_never_opens_the_save(
    titled, save_path, monkeypatch, extra  # noqa: F811
) -> None:
    before = saved(save_path, titled, lives=7, furthest_section=2)
    flow = Flow(monkeypatch, LEVEL_CLOSED)
    monkeypatch.setattr(cli.SaveSession, "load", lambda *a, **k: pytest.fail("the save was read"))
    monkeypatch.setattr(cli, "load_title_scene", lambda root: pytest.fail("the title was read"))
    assert flow(titled, *extra) == 0
    assert flow.opened == ["level"] and save_path.read_bytes() == before


def test_new_game_option_opens_the_title_without_continue(
    titled, save_path, monkeypatch  # noqa: F811
) -> None:
    saved(save_path, titled, coins=5, furthest_section=4)
    flow = Flow(monkeypatch, (TITLE, keys(A, ENTER)), CLOSE_MAP)
    assert flow(titled, "--new-game") == 0
    assert flow.titles == [(False, TitleOutcome.NEW_GAME)] and flow.maps == [(0, "start")]
    assert load_save(save_path, titled) == (SaveData(), None)


@pytest.mark.parametrize("content", [None, b"not a world"], ids=["missing", "damaged"])
def test_without_a_usable_title_world_the_map_opens_with_one_note(
    titled, save_path, monkeypatch, capsys, content  # noqa: F811
) -> None:
    path = titled / "WORLDS" / "TITLE.WLD"
    path.unlink() if content is None else path.write_bytes(content)
    saved(save_path, titled, furthest_section=5)
    level = ("level", {END_HOLD_TICKS + 15: tap(A)})
    flow = Flow(monkeypatch, ENTER_MAP, level, CLOSE_MAP, ending="last")
    assert flow(titled) == 0
    assert flow.opened == [MAP, "level", MAP]
    out = capsys.readouterr().out
    assert out.count("note: no title screen (") == 1 and "title: open" not in out


def test_the_title_gets_the_music_director_and_the_view_width(
    titled, save_path, monkeypatch  # noqa: F811
) -> None:
    calls: list = []
    director = SimpleNamespace(
        stop=lambda: calls.append("stop"),
        request=lambda cue: calls.append(cue),
        set_focus=lambda focused: None,
    )
    monkeypatch.setattr(cli, "_open_play_audio", lambda args, root: (None, director, lambda: None))
    # past the 240 ticks of silence, then quit
    flow = Flow(monkeypatch, (TITLE, keys(ESC, UP, ENTER, start=300)))
    assert flow(titled, "--widescreen", "16:9") == 0
    assert flow.music == [director]
    assert calls == ["stop", 20, "stop"]
    assert flow.windows[0].sizes == [(426, 240)]
    assert len(flow.windows[0].frames[0].pixels) == 426 * 240


def test_the_title_gets_the_sound_mixer(titled, save_path, monkeypatch) -> None:  # noqa: F811
    updates: list = []
    mixer = SimpleNamespace(
        update=lambda state: (updates.append(len(state.sounds)), state.sounds.clear()),
        stop_loops=lambda: None,
    )
    monkeypatch.setattr(cli, "_open_play_audio", lambda args, root: (mixer, None, lambda: None))
    flow = Flow(monkeypatch, (TITLE, keys(ESC, UP, ENTER, start=100)))
    assert flow(titled) == 0
    assert len(updates) > 100


def test_seconds_caps_the_title(titled, save_path, monkeypatch, capsys) -> None:  # noqa: F811
    flow = Flow(monkeypatch, (TITLE, {}))
    assert flow(titled, "--seconds", "1") == 0
    assert flow.titles == [(False, TitleOutcome.QUIT)]
    assert len(flow.windows[0].frames) == 60 and "play: 60 frames" in capsys.readouterr().out


def test_help_documents_the_title(capsys) -> None:
    with pytest.raises(SystemExit):
        cli.build_parser().parse_args(["play", "--help"])
    text = " ".join(capsys.readouterr().out.split())
    assert "A title screen comes first" in text and "--no-title" in text
