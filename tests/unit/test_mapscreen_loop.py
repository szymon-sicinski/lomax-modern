"""MAP-08: the map's state machine and loop, on fabricated map data (no SDL, no game files)."""

from __future__ import annotations

import ctypes
import struct
from types import SimpleNamespace

import pytest

from lomax_modern import sdl_window
from lomax_modern.engine import mapscreen_loop as loop
from lomax_modern.engine import progress as rules
from lomax_modern.input import (
    SDLK_LEFT,
    SDLK_RIGHT,
    SDLK_SPACE,
    SDLK_a,
    SDLK_d,
    keymap_for,
)

# Distances 0-1: 40 px, 1-2: 50 px (a 30/40 triangle), 2-3: 7 px.  Glide speed 2.
NODES = ((0, 100), (40, 100), (70, 140), (77, 140))
CAP = (3, 0)
START = rules.MapEvent(rules.Outcome.START)
NONE = loop.MapInputs()
LEFT = loop.MapInputs(left=True)
RIGHT = loop.MapInputs(right=True)
ENTER = loop.MapInputs(start=True)
ESC = loop.MapInputs(esc=True)
CLOSE = loop.MapInputs(close=True)


def _progress(furthest: int) -> rules.Progress:
    carried = rules.CarriedState(lives=7, coins=45, freed_lemmings=12)
    return rules.Progress(furthest=furthest, carried=carried)


def _state(furthest: int = 3, selected: int | None = None) -> loop.MapState:
    state = loop.MapState.open(NODES, _progress(furthest), START, CAP)
    if selected is not None:
        state = loop.MapState(NODES, state.progress, selected, CAP)
    return state


def _run(state, script: dict, ticks: int):
    """Step ``ticks`` ticks with ``script[tick]`` inputs; the signals by tick."""
    signals = {}
    for tick in range(ticks):
        state, signal = state.step(script.get(tick, NONE), tick)
        if signal is not None:
            signals[tick] = signal
    return state, signals


@pytest.mark.parametrize(
    ("furthest", "selected", "inputs", "expected"),
    [
        (3, 0, LEFT, 0),  # the first section: nothing (Q1)
        (3, 3, RIGHT, 3),  # the last unlocked one: nothing (Q12)
        (1, 1, RIGHT, 1),  # the next one is still locked
        (0, 0, RIGHT, 0),
        (3, 1, RIGHT, 2),
        (3, 1, LEFT, 0),
        (3, 1, loop.MapInputs(left=True, right=True), 1),
    ],
)
def test_stepping(furthest, selected, inputs, expected) -> None:
    state, signal = _state(furthest, selected).step(inputs, 100)

    assert signal is None
    assert state.selected == expected
    assert state.gliding(100) is (expected != selected)
    if expected == selected:
        assert state == _state(furthest, selected)


@pytest.mark.parametrize(
    ("start", "inputs", "length"),
    [(0, RIGHT, 20), (1, RIGHT, 25), (2, RIGHT, 4), (1, LEFT, 20)],
)
def test_glide_length_is_the_distance_at_fixed_speed(start, inputs, length) -> None:
    state, _ = _state(3, start).step(inputs, 100)

    assert [state.gliding(100 + t) for t in (0, length - 1, length)] == [True, True, False]
    assert state.miniature(100) == NODES[start]
    assert state.miniature(100 + length) == NODES[state.selected]
    assert state.miniature(100 + length - 1) != NODES[state.selected]


@pytest.mark.parametrize("inputs", [LEFT, RIGHT, ENTER])
def test_input_during_a_glide_is_ignored_and_not_buffered(inputs) -> None:
    moved, _ = _state(3, 1).step(RIGHT, 100)

    for tick in (101, 124):
        assert moved.step(inputs, tick) == (moved, None)

    after, signal = moved.step(NONE, 125)
    assert (after, signal) == (moved, None)


def test_input_is_taken_again_when_the_glide_ends() -> None:
    moved, _ = _state(3, 1).step(RIGHT, 100)

    assert moved.step(RIGHT, 125)[0].selected == 3
    assert moved.step(ENTER, 125)[0].start_tick == 125


@pytest.mark.parametrize(("tick", "accepted"), [(0, False), (1, False), (63, False), (64, True)])
def test_enter_only_after_the_fade_in(tick, accepted) -> None:
    state, signal = _state().step(ENTER, tick)

    assert signal is None
    assert (state.start_tick is not None) is accepted


def test_stepping_works_during_the_fade_in() -> None:
    assert _state(3, 0).step(RIGHT, 0)[0].selected == 1


def test_enter_during_the_fade_is_not_remembered() -> None:
    _, signals = _run(_state(), {10: ENTER}, 300)

    assert signals == {}


def test_fades_and_start() -> None:
    state = _state(3, 2)
    assert [state.fade(t) for t in (0, 1, 63, 64, 500)] == [0, 1, 63, 64, 64]

    state, signals = _run(state, {70: ENTER, 80: LEFT, 90: ESC}, 135)

    assert signals == {134: "start"}  # 64 ticks of fade-out; LEFT and Esc came too late
    assert state.selected == 2
    assert [state.fade(t) for t in (70, 71, 133, 134)] == [64, 63, 1, 0]


@pytest.mark.parametrize("tick", [0, 30, 200])
def test_esc_and_close(tick) -> None:
    state = _state()

    assert state.step(ESC, tick) == (state, "esc")
    assert state.step(CLOSE, tick) == (state, "quit")


def test_close_quits_during_a_glide_and_during_the_fade_out() -> None:
    gliding, _ = _state(3, 0).step(RIGHT, 100)
    leaving, _ = _state().step(ENTER, 100)

    assert gliding.step(CLOSE, 101)[1] == "quit"
    assert gliding.step(ESC, 101)[1] == "esc"
    assert leaving.step(CLOSE, 101)[1] == "quit"


@pytest.mark.parametrize(
    ("furthest", "outcome", "section", "selected"),
    [
        (2, rules.Outcome.START, None, 2),
        (2, rules.Outcome.FINISHED, 0, 1),
        (3, rules.Outcome.FINISHED, 3, 3),  # nothing after the last one
        (2, rules.Outcome.LOST, 1, 1),
        (2, rules.Outcome.LEFT, 0, 0),
        (9, rules.Outcome.START, None, 3),  # clamped to the build's cap
    ],
)
def test_selection_on_open(furthest, outcome, section, selected) -> None:
    event = rules.MapEvent(outcome, section)

    assert loop.MapState.open(NODES, _progress(furthest), event, CAP).selected == selected


def test_view() -> None:
    view = _state(2, 0).view(64)

    assert (view.section, view.miniature, view.fade, view.tick) == (0, NODES[0], 64, 64)
    assert (view.left_active, view.right_active) == (False, True)
    assert (view.lives, view.lemmings, view.coins) == (7, 12, 45)
    last = _state(2, 2).view(64)
    assert (last.left_active, last.right_active) == (True, False)


@pytest.mark.parametrize(
    ("keys", "key", "expected"),
    [
        ("default", SDLK_LEFT, LEFT),
        ("default", SDLK_RIGHT, RIGHT),
        ("default", SDLK_a, LEFT),
        ("default", SDLK_d, RIGHT),
        ("original", SDLK_LEFT, LEFT),
        ("original", SDLK_RIGHT, RIGHT),
        ("original", SDLK_a, NONE),
        ("original", SDLK_d, NONE),
        ("default", SDLK_SPACE, ENTER),
        ("original", SDLK_SPACE, ENTER),
        ("default", loop.SDLK_RETURN, ENTER),
        ("original", loop.SDLK_KP_ENTER, ENTER),
    ],
)
def test_key_layouts(keys, key, expected) -> None:
    assert loop.map_inputs(keymap_for(keys), {key}) == expected


# -- the loop -------------------------------------------------------------------


class _Window:
    """``script[n]``: what the ``n``-th poll (0-based) sees."""

    def __init__(self, script: dict, limit: int = 400) -> None:
        self.script, self.limit = script, limit
        self.polls = 0
        self.frames: list[bytes] = []
        self.size = None
        self.focus_events: list[bool] = []
        self.close_requested = self.esc_pressed = False

    def poll_input(self):
        assert self.polls < self.limit, "the map loop did not end"
        seen = self.script.get(self.polls, {})
        self.polls += 1
        self.esc_pressed = seen.get("esc", False)
        self.close_requested = seen.get("close", False)
        self.focus_events = seen.get("focus", [])
        pressed = frozenset(seen.get("keys", ()))
        return pressed, pressed, self.esc_pressed or self.close_requested

    def set_source_size(self, size) -> None:
        self.size = size

    def present(self, frame) -> None:
        self.frames.append(frame.to_bytes())


class _Music:
    def __init__(self) -> None:
        self.calls: list = []

    def load_section(self, level) -> None:
        self.calls.append(("load_section", level))

    def stop(self) -> None:
        self.calls.append("stop")

    def set_focus(self, focused) -> None:
        self.calls.append(("focus", focused))

    def toggle_pause(self) -> None:
        self.calls.append("pause")


@pytest.fixture
def drawn(monkeypatch):
    """Replace the drawing: the views the loop asked for."""
    views = []
    monkeypatch.setattr(loop, "draw_map", lambda fb, data, art, view: views.append(view))
    return views


GLYPH = SimpleNamespace(dx=0, dy=4, width=1, height=1, indices=(1,), palette_slot=6)
ART = SimpleNamespace(font=((GLYPH,),) * 46, palettes=(SimpleNamespace(words=(0, 1)),) * 7)
ASSETS = loop.MapAssets(SimpleNamespace(nodes=NODES, view_w=320), ART, "MAP level")
YES = {"keys": [loop.SDLK_RETURN]}
NO = {"keys": [ord("n")]}
PACER = SimpleNamespace(wait=lambda: None)


def _run_map(window, *, resume=None, furthest=3, **kwargs):
    return loop.run_map(
        window, ASSETS, _progress(furthest), rules.MapEvent(rules.Outcome.LEFT, 0),
        modelled_through=CAP, pacer=PACER, resume=resume, **kwargs,
    )  # fmt: skip


def test_loop_steps_and_starts(drawn) -> None:
    window, music = _Window({5: {"keys": [SDLK_RIGHT]}, 80: {"keys": [loop.SDLK_RETURN]}}), _Music()

    result = _run_map(window, music=music)

    assert (result.kind, result.section) == ("start", 1)
    assert window.size == (320, 240)
    assert len(window.frames) == len(drawn) == 80 + 64 + 1
    assert (drawn[0].fade, drawn[64].fade, drawn[-1].fade) == (0, 64, 0)
    assert music.calls == [("load_section", "MAP level"), "stop"]


@pytest.mark.parametrize(("scale", "size"), [(1, (320, 240)), (2, (640, 480))])
def test_loop_frame_size_follows_the_sprite_scale(drawn, scale, size) -> None:
    window = _Window({1: {"close": True}})

    _run_map(window, sprite_scale=scale)

    assert window.size == size
    assert len(window.frames[0]) == size[0] * size[1] * 2


def test_loop_close_quits_at_once(drawn) -> None:
    window, music = _Window({3: {"close": True}}), _Music()

    result = _run_map(window, music=music)

    assert (result.kind, result.section, result.tick, len(window.frames)) == ("quit", None, 3, 3)
    assert "stop" not in music.calls  # the caller closes the director


def test_loop_confirmed_esc_is_passed_up_and_resumes(drawn) -> None:
    music = _Music()
    window = _Window({2: {"keys": [SDLK_d]}, 40: {"esc": True}, 43: YES})
    first = _run_map(window, music=music)

    assert (first.kind, first.state.selected, first.tick) == ("esc", 1, 40)
    assert len(window.frames) == 40 + 3  # the dialog's frames are not ticks
    assert music.calls == [("load_section", "MAP level")]

    window = _Window({30: {"keys": [SDLK_SPACE]}})
    again = _run_map(window, music=music, resume=first)

    assert (again.kind, again.section) == ("start", 1)
    assert drawn[-95].fade == 40  # the fade-in goes on, it does not start again
    assert len(window.frames) == 30 + 64 + 1
    assert music.calls == [("load_section", "MAP level"), "stop"]


@pytest.mark.parametrize("cancel", [NO, {"esc": True}])
def test_loop_cancelled_esc_keeps_selection_and_glide(drawn, cancel) -> None:
    keys = {2: {"keys": [SDLK_RIGHT]}, 120: {"keys": [SDLK_SPACE]}}
    plain = _run_map(_Window(keys))
    views = list(drawn)
    drawn.clear()

    # Esc on the 5th tick, in the glide; six dialog polls (P, focus and Enter-less keys) later
    # the same choices follow, seven polls late
    asked = {
        2: keys[2], 5: {"esc": True}, 7: {"keys": [loop.SDLK_p]}, 8: {"focus": [False]},
        9: {"keys": [SDLK_SPACE]}, 11: cancel, 127: keys[120],
    }  # fmt: skip
    music = _Music()
    window = _Window(asked)
    result = _run_map(window, music=music)

    assert (result.kind, result.section, result.tick) == (plain.kind, plain.section, plain.tick)
    assert plain.section == 1
    assert drawn == views[:5] + [views[5]] + views[5:]  # plus the dialog's background
    assert "pause" in music.calls and ("focus", False) in music.calls


def test_loop_close_in_the_dialog_quits(drawn) -> None:
    window = _Window({3: {"esc": True}, 5: {"close": True}})

    result = _run_map(window)

    assert (result.kind, result.section, result.tick, window.polls) == ("quit", None, 3, 6)


def test_loop_original_layout_ignores_a_and_d(drawn) -> None:
    window = _Window({2: {"keys": [SDLK_d]}, 70: {"keys": [SDLK_SPACE]}})

    result = _run_map(window, keys="original")

    assert result.section == 0


def test_loop_music_pause_and_focus(drawn) -> None:
    music = _Music()
    _run_map(
        _Window({1: {"keys": [loop.SDLK_p]}, 2: {"focus": [False]}, 3: {"close": True}}),
        music=music,
    )

    assert music.calls[1:] == ["pause", ("focus", False)]


# -- the window tells Esc and the close button apart ----------------------------


def _event(event_type: int, sym: int = 0, repeat: int = 0) -> bytes:
    raw = bytearray(sdl_window._SDL_EVENT_SIZE)
    struct.pack_into("<I", raw, 0, event_type)
    struct.pack_into("<i", raw, sdl_window._KEY_SYM_OFFSET, sym)
    raw[sdl_window._KEY_REPEAT_OFFSET] = repeat
    return bytes(raw)


@pytest.mark.parametrize(
    ("event", "close", "esc", "quit_"),
    [
        (_event(sdl_window.SDL_QUIT), True, False, True),
        (_event(sdl_window.SDL_KEYDOWN, sdl_window.SDLK_ESCAPE), False, True, True),
        (_event(sdl_window.SDL_KEYDOWN, sdl_window.SDLK_ESCAPE, repeat=1), False, False, True),
        (None, False, False, False),
    ],
)
def test_window_quit_source(event, close, esc, quit_) -> None:
    queue = [event] if event else []

    def poll_event(buffer) -> int:
        if not queue:
            return 0
        ctypes.memmove(buffer, queue.pop(0), sdl_window._SDL_EVENT_SIZE)
        return 1

    window = object.__new__(sdl_window.Window)
    window._sdl = SimpleNamespace(poll_event=poll_event)
    window._event_buf = ctypes.create_string_buffer(sdl_window._SDL_EVENT_SIZE)
    window._held = set()
    window.close_requested = window.esc_pressed = True  # a poll must reset them
    window.resizable = False

    assert window.poll_input()[2] is quit_
    assert (window.close_requested, window.esc_pressed) == (close, esc)
