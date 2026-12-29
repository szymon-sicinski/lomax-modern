"""CTL-C4: vibration wired into ``play``: ``--rumble``, ``--authentic``, hot-plug, stops.

The real ``play`` command and the real ``Window`` run over the fake SDL library of
``test_controller`` (the harness of ``test_hotplug``), so what is checked is what reaches
``SDL_GameControllerRumble``.  Effects are started by putting a sound request into the live
state, as the engine does.  No SDL, no device, no game data.  Nothing here says how a real
motor feels.
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest
from test_controller import _Device, _focus
from test_hotplug import START, B, Play, wait

from lomax_modern import rumble
from lomax_modern.cli import build_parser, main
from lomax_modern.engine import sound as snd
from lomax_modern.rumble import NO_RUMBLE_LINE, PlayRumble, SdlRumbleSink
from tests.fixtures.state_snapshot import snapshot
from tests.unit.test_bonus_flow import bonus_game  # noqa: F401
from tests.unit.test_cli_play_map import game, save_path  # noqa: F401

RIGHT = 14
LEVEL = ("--section", "0", "--skip-entry")
SETTLE = 240  # ticks: entry, fall and the landing's effect are over


def boom(play: Play) -> None:
    """A barrel explosion this tick: (0.80, 0.40) for 350 ms before the intensity."""
    play.state.sounds.append(snd.SoundEvent(0, snd.SND_EXPLOS1, None, None, None))


def _full(low: float, high: float, scale: float) -> tuple[int, int, int]:
    return round(low * scale * 0xFFFF), round(high * scale * 0xFFFF), 350


def sent(play: Play) -> list[tuple[int, int, int, int]]:
    """``(instance, low, high, ms)`` of every SDL rumble call."""
    lib = play.pads.lib
    return [(lib.handles[h].instance, low, high, ms) for h, low, high, ms in lib.rumbles]


def landed():
    """The hero spawns above the floor: that fall is a hard landing with its own vibration."""
    yield from wait(SETTLE)


def plug(play: Play, instance: int, *, motors: bool = True) -> None:
    play.pads.lib.plug(_Device(instance, rumble=int(motors)), instance)


# -- the option -----------------------------------------------------------------------------------


@pytest.mark.parametrize("value", ["off", "low", "medium", "high"])
def test_the_option_takes_the_four_values(value) -> None:
    assert build_parser().parse_args(["play", "/g", "--rumble", value]).rumble == value


def test_an_invalid_value_is_an_argument_error(capsys) -> None:
    with pytest.raises(SystemExit) as exc:
        build_parser().parse_args(["play", "/g", "--rumble", "loud"])
    assert exc.value.code == 2
    assert "--rumble" in capsys.readouterr().err


@pytest.mark.parametrize("value", ["low", "medium", "high"])
def test_authentic_refuses_rumble(value, capsys) -> None:
    assert main(["play", "/nowhere", "--authentic", "--rumble", value]) == 2
    assert capsys.readouterr().err == "error: --authentic cannot be combined with --rumble\n"


# -- what reaches SDL -------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("options", "scale"),
    [((), 0.7), (("--rumble", "low"), 0.4), (("--rumble", "high"), 1.0)],
    ids=["default is medium", "low", "high"],
)
def test_the_strength_follows_the_option(
    bonus_game, save_path, monkeypatch, tmp_path, options, scale  # noqa: F811
) -> None:
    def player(play):
        yield from landed()
        plug(play, 7)
        yield from wait(5)
        boom(play)
        yield
        assert sent(play) == [(7, *_full(0.8, 0.4, scale))]
        yield from play.close()

    Play(monkeypatch, tmp_path, player)(bonus_game, *LEVEL, *options)


@pytest.mark.parametrize(
    "options",
    [("--rumble", "off"), ("--authentic",), ("--authentic", "--rumble", "off")],
    ids=["off", "authentic", "authentic off"],
)
def test_off_and_authentic_make_no_rumble_call_and_keep_the_pad(
    bonus_game, save_path, monkeypatch, tmp_path, options  # noqa: F811
) -> None:
    def player(play):
        yield from landed()
        plug(play, 7)
        yield from wait(5)
        boom(play)
        play.pads.down(7, RIGHT)
        yield
        assert play.inp.right  # pad input is on
        yield from wait(30)
        play.pads.unplug(7)
        yield
        assert play.pads.lib.rumbles == []  # not even a stop
        yield from play.close()

    Play(monkeypatch, tmp_path, player)(bonus_game, *LEVEL, *options)


@pytest.mark.parametrize("new_id", [7, 8], ids=["same id", "new id"])
def test_unplug_mid_effect_stops_and_a_replug_is_reached(
    bonus_game, save_path, monkeypatch, tmp_path, new_id  # noqa: F811
) -> None:
    def player(play):
        lib = play.pads.lib
        yield from landed()
        plug(play, 9)
        yield
        plug(play, 7)  # the later one is used
        yield
        boom(play)
        yield
        assert [call[0] for call in sent(play)] == [7]
        before = len(lib.rumbles)
        play.pads.unplug(7)  # mid-effect
        yield
        assert play.pads.open == [9]
        assert sent(play)[before:] == [(9, 0, 0, 0)]  # at once; nothing goes to the pulled pad
        removed = lib.rumbles[0][0]
        assert removed in lib.closed
        yield from wait(60)
        assert len(lib.rumbles) == before + 1  # nothing starts again by itself

        plug(play, new_id)
        yield
        boom(play)
        yield
        handle, *values = lib.rumbles[-1]
        assert handle != removed and lib.handles[handle].instance == new_id
        assert tuple(values) == _full(0.8, 0.4, 0.7)
        yield from play.close()

    Play(monkeypatch, tmp_path, player)(bonus_game, *LEVEL)


def test_a_pad_without_motors_changes_nothing_and_says_so_once(
    bonus_game, save_path, monkeypatch, tmp_path, capsys  # noqa: F811
) -> None:
    def player(play):
        yield from landed()
        plug(play, 7, motors=False)
        yield
        for _ in range(3):
            boom(play)
            yield from wait(70)
        play.pads.down(7, RIGHT)
        yield
        assert play.inp.right and play.pads.lib.rumbles == []
        play.pads.up(7, RIGHT)
        play.pads.unplug(7)
        yield
        plug(play, 8)  # capability is asked again, with no restart
        yield
        boom(play)
        yield
        assert [call[0] for call in sent(play)] == [8]
        yield from play.close()

    Play(monkeypatch, tmp_path, player)(bonus_game, *LEVEL)
    captured = capsys.readouterr()
    assert captured.out.count(NO_RUMBLE_LINE) == 1
    assert "error" not in captured.err


def test_the_pad_used_last_is_asked_again_after_one_without_motors(
    bonus_game, save_path, monkeypatch, tmp_path  # noqa: F811
) -> None:
    def player(play):
        yield from landed()
        plug(play, 7)
        yield
        plug(play, 8, motors=False)
        yield
        boom(play)
        yield
        assert play.pads.lib.rumbles == []
        play.pads.down(7, RIGHT)  # no hot-plug event, only another pad in use
        yield
        play.pads.up(7, RIGHT)
        yield from wait(70)
        boom(play)
        yield
        assert [call[0] for call in sent(play)] == [7]
        yield from play.close()

    Play(monkeypatch, tmp_path, player)(bonus_game, *LEVEL)


def test_focus_loss_stops_and_the_question_is_silent(
    bonus_game, save_path, monkeypatch, tmp_path  # noqa: F811
) -> None:
    """Map, level and the Esc question, with no music: focus is still honoured."""

    def player(play):
        lib = play.pads.lib
        while play.screen != "map":
            yield
        plug(play, 7)
        yield from wait(70)
        assert lib.rumbles == []  # the map never vibrates
        play.pads.down(7, 0)
        while play.screen == "map":
            yield
        play.pads.up(7, 0)
        yield from wait(2 * SETTLE)

        boom(play)
        yield
        lib.queue.append(_focus(False))
        yield
        assert sent(play)[-1] == (7, 0, 0, 0)
        calls = len(lib.rumbles)
        boom(play)
        yield from wait(70)
        assert len(lib.rumbles) == calls  # silent while unfocused, nothing queued
        lib.queue.append(_focus(True))
        yield from wait(5)
        assert len(lib.rumbles) == calls

        boom(play)
        yield
        assert sent(play)[-1] == (7, *_full(0.8, 0.4, 0.7))
        play.pads.down(7, START)  # "return to the map?"
        yield
        yield
        assert play.screen == "dialog" and sent(play)[-1] == (7, 0, 0, 0)
        calls = len(lib.rumbles)
        yield from wait(10)
        assert len(lib.rumbles) == calls
        play.pads.down(7, B)  # no
        yield
        yield
        assert play.screen == "level"
        yield from wait(70)
        boom(play)
        yield
        assert sent(play)[-1] == (7, *_full(0.8, 0.4, 0.7))
        yield from play.close()

    Play(monkeypatch, tmp_path, player)(bonus_game, "--no-title")


@pytest.mark.parametrize(
    "options", [LEVEL, ("--bonus", "3", "--skip-entry")], ids=["level", "bonus"]
)
def test_quitting_mid_effect_leaves_nothing_vibrating(
    bonus_game, save_path, monkeypatch, tmp_path, options  # noqa: F811
) -> None:
    seen = []

    def player(play):
        seen.append(play)
        plug(play, 7)
        yield
        boom(play)
        yield
        assert sent(play)[-1] == (7, *_full(0.8, 0.4, 0.7))
        yield from play.close()

    Play(monkeypatch, tmp_path, player)(bonus_game, *options)
    assert sent(seen[0])[-1] == (7, 0, 0, 0)


def test_the_run_is_the_same_with_and_without_rumble(
    bonus_game, save_path, monkeypatch, tmp_path  # noqa: F811
) -> None:
    def run(name: str, value: str) -> tuple[str, int]:
        states: list[str] = []
        rumbles: list = []

        def player(play):
            plug(play, 7)
            yield
            play.pads.down(7, RIGHT)
            yield from wait(20)
            boom(play)
            yield from wait(60)
            states.append(snapshot(play.state))
            rumbles.extend(play.pads.lib.rumbles)
            yield from play.close()

        folder = tmp_path / name
        folder.mkdir()
        with monkeypatch.context() as patch:
            Play(patch, folder, player)(bonus_game, *LEVEL, "--rumble", value)
        return states[0], len(rumbles)

    (off_state, off_calls), (on_state, on_calls) = run("off", "off"), run("on", "high")
    assert off_calls == 0 and on_calls > 0
    assert off_state == on_state


# -- the wiring alone ---------------------------------------------------------------------------------


class _Window:
    pads_removed: tuple = ()
    pads_changed = False
    pad_events: tuple = ()
    focused = True

    def __init__(self) -> None:
        self.calls: list[tuple[int, int, int]] = []

    def pads(self):
        return []

    def rumble(self, low, high, ms):
        self.calls.append((low, high, ms))
        return True

    def stop_rumble(self):
        self.calls.append((0, 0, 0))
        return True


def _state(*ids: int):
    player = SimpleNamespace(
        x=0, y=0, width=1, height=1, on_ground=True, on_rope=False, in_water=False,
        hook_active=False,
    )
    entities = SimpleNamespace(jumppads=(), magic_boxes=(), timers=())
    return SimpleNamespace(
        sounds=[snd.SoundEvent(0, i, None, None, None) for i in ids],
        player=player, entities=entities, bonus_flag=False, bonus_end="", paused=False,
    )


def test_the_director_hears_the_tick_before_the_mixer_clears_it() -> None:
    window = _Window()
    mixer = SimpleNamespace(update=lambda state: state.sounds.clear())
    state = _state(snd.SND_EXPLOS1)
    PlayRumble(window, "high", sound=mixer).update(state)
    assert window.calls == [_full(0.8, 0.4, 1.0)]
    assert state.sounds == []  # and the mixer still got it


@pytest.mark.parametrize("why", ["music pause", "dialog"])
def test_a_pause_or_a_dialog_stops_and_holds(why) -> None:
    window = _Window()
    music = SimpleNamespace(paused=False)
    wiring = PlayRumble(window, "high", music=music)
    wiring.update(_state(snd.SND_EXPLOS1))

    def block(on: bool) -> None:
        if why == "dialog":
            wiring.set_dialog(on)
        else:
            music.paused = on
            wiring.polled()

    block(True)
    assert window.calls[-1] == (0, 0, 0)
    calls = len(window.calls)
    for _ in range(70):
        wiring.update(_state(snd.SND_EXPLOS1))
    assert len(window.calls) == calls
    block(False)
    wiring.update(_state(snd.SND_EXPLOS1))
    assert window.calls[-1] == _full(0.8, 0.4, 1.0)


@pytest.mark.parametrize("failing", [object(), SimpleNamespace()], ids=["plain", "empty"])
def test_the_sink_never_raises(failing) -> None:
    sink = SdlRumbleSink(failing)
    assert sink.rumble(1.0, 1.0, 10) is False
    sink.stop()


def test_the_level_end_dialog_is_reported(
    bonus_game, save_path, monkeypatch, tmp_path  # noqa: F811
) -> None:
    reported: list[bool] = []
    real = rumble.PlayRumble.set_dialog

    def set_dialog(self, open_):
        reported.append(open_)
        real(self, open_)

    monkeypatch.setattr(rumble.PlayRumble, "set_dialog", set_dialog)

    def player(play):
        yield from landed()
        state = play.state
        state.complete = state.section_end = True
        state.has_next = state.has_next_section = False
        for _ in range(600):
            if True in reported:
                break
            yield
        assert True in reported and play.screen == "end"
        yield from play.close()

    Play(monkeypatch, tmp_path, player)(bonus_game, *LEVEL)


def test_the_engine_loop_knows_nothing_of_rumble() -> None:
    """``engine/run.py`` knows nothing of rumble: ``play`` hands it in as the sound sink."""
    import importlib

    source = Path(importlib.import_module("lomax_modern.engine.run").__file__).read_text("utf-8")
    assert "rumble" not in source.lower()
