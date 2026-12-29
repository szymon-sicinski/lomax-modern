"""CTL-C2: the pad on the map, in the dialogs and on the prompts.

The real ``Window`` (and so the real ``PadState`` and hot-plug code) runs over the fake
SDL library of ``test_controller``: synthetic events, no SDL, no device, no game data.
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest
from test_controller import PS5, _axis, _button, _Device, _ev, _key, _window

from lomax_modern import cli, confirm, sdl_window
from lomax_modern.confirm import CANCEL, CONFIRM, KEY_LINES, key_lines
from lomax_modern.end_dialog import (
    DIALOG_LINES,
    END_HOLD_TICKS,
    PAD_PROMPT,
    PROMPT,
    EndDialogGate,
    draw_end_dialog,
)
from lomax_modern.engine import mapscreen_loop as loop
from lomax_modern.engine import progress as rules
from lomax_modern.engine.render import Frame
from lomax_modern.input import SDLK_LEFT, SDLK_RIGHT, controls_hint, keymap_for
from lomax_modern.pad import (
    PAD_A,
    PAD_B,
    PAD_BACK,
    PAD_LEFT,
    PAD_R2,
    PAD_START,
    PAD_X,
    PAD_Y,
    last_device,
)

# SDL_GameControllerButton
A, B, X, BACK, START, DPAD_LEFT = 0, 1, 2, 4, 6, 13
RIGHT_TRIGGER = 5
_ART = SimpleNamespace(font=(), palettes=())
XBOX_LINES = ("A - YES", "START/B - NO")
PS_LINES = ("CROSS - YES", "START/CIRCLE - NO")


class _Script:
    """A real window whose fake SDL queue is filled poll by poll."""

    def __init__(self, window, lib, steps) -> None:
        self.window, self.lib, self.steps = window, lib, list(steps)
        self.polls = 0
        poll = window.poll_input

        def scripted():
            if not self.steps:
                raise AssertionError("the screen is still waiting after the whole script")
            step = self.steps.pop(0)
            self.polls += 1
            step(lib) if callable(step) else lib.queue.extend(step)
            self.result = poll()
            return self.result

        window.poll_input = scripted
        window.present = lambda frame: None
        window.set_source_size = lambda size: None


def _setup(monkeypatch, steps=(), *, kind=None):
    window, lib = _window(monkeypatch)
    lib.plug(_Device(7) if kind is None else _Device(7, kind=kind))
    window.poll_input()
    return _Script(window, lib, steps)


@pytest.fixture
def boxes(monkeypatch):
    """The key lines of every dialog box drawn."""
    drawn: list[tuple[str, str]] = []
    monkeypatch.setattr(
        confirm,
        "draw_confirm",
        lambda frame, question, font, palettes, keys=KEY_LINES: drawn.append(keys),
    )
    return drawn


def _ask(window) -> str:
    pacer = SimpleNamespace(wait=lambda: None)
    return confirm.ask(window, None, confirm.QUIT_GAME, _ART, pacer)


# -- yes and no ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("ident", "expected"),
    [(PAD_A, CONFIRM), (PAD_START, CANCEL), (PAD_B, CANCEL), (PAD_BACK, CANCEL),
     (PAD_X, None), (PAD_Y, None), (PAD_LEFT, None)],
)
def test_answer_from_pad_ids(ident, expected) -> None:
    assert confirm.answer({ident}) == expected


def test_no_wins_over_yes_in_one_tick() -> None:
    assert confirm.answer({PAD_A, PAD_B}) == CANCEL


@pytest.mark.parametrize(("code", "expected"), [(A, CONFIRM), (START, CANCEL), (B, CANCEL), (BACK, CANCEL)])
def test_dialog_is_answered_by_real_pad_events(monkeypatch, boxes, code, expected) -> None:
    script = _setup(monkeypatch, [[], [_button(7, code)]])

    assert _ask(script.window) == expected


# -- the words ----------------------------------------------------------------


def test_key_line_names() -> None:
    assert key_lines(None) == KEY_LINES == ("ENTER/Y - YES", "ESC/N - NO")
    assert key_lines("xbox") == key_lines("unknown") == key_lines("switch") == XBOX_LINES
    assert key_lines("ps") == PS_LINES
    assert not set("=:") & set("".join(XBOX_LINES + PS_LINES))
    assert all(line == line.upper() for line in XBOX_LINES + PS_LINES)


@pytest.mark.parametrize(("kind", "lines"), [(None, XBOX_LINES), (PS5, PS_LINES), (99, XBOX_LINES)])
def test_dialog_words_follow_the_pad_type_and_switch(monkeypatch, boxes, kind, lines) -> None:
    script = _setup(
        monkeypatch,
        [[_button(7, X)], [_key(SDLK_RIGHT)], [_button(7, X, False), _button(7, X)], [_key(ord("n"))]],
        kind=kind,
    )

    assert _ask(script.window) == CANCEL
    assert boxes == [KEY_LINES, lines, KEY_LINES, lines]


def test_dialog_opened_by_the_pads_start_shows_pad_words(monkeypatch, boxes) -> None:
    script = _setup(monkeypatch, [[_button(7, START)], [_key(ord("y"))]])
    _held, pressed, _quit = script.window.poll_input()  # the level's poll
    keymap_for("default").update(_held, pressed)

    assert script.window.esc_pressed
    assert _ask(script.window) == CONFIRM
    assert boxes == [XBOX_LINES]


@pytest.mark.parametrize(
    ("event", "pad"), [(_key(ord("n")), False), (_key(sdl_window.SDLK_ESCAPE), False), (_button(7, B), True)]
)
def test_the_answering_press_is_remembered(monkeypatch, boxes, event, pad) -> None:
    last_device.note({PAD_A})
    script = _setup(monkeypatch, [[event]])

    assert _ask(script.window) == CANCEL
    assert last_device.pad is pad


@pytest.mark.parametrize("wrapped", [False, True])
def test_keyboard_esc_after_the_pad_shows_keyboard_words(monkeypatch, boxes, wrapped) -> None:
    script = _setup(monkeypatch, [[_button(7, X)], [_key(sdl_window.SDLK_ESCAPE)], [_key(ord("y"))]])
    keymap = keymap_for("default")
    for _ in range(2):
        held, pressed, _quit = script.window.poll_input()
        keymap.update(held, pressed)
    assert last_device.pad  # Esc is in no key set
    # ``play`` wraps its window afresh for the in-level question: the wrapper has seen no Esc.
    window = cli._MapWindow(script.window, lambda: None, lambda: None) if wrapped else script.window

    assert _ask(window) == CONFIRM
    assert boxes == [KEY_LINES]


# -- hot-plug ------------------------------------------------------------------


def test_unplug_leaves_the_dialog_open_and_replug_answers_nothing(monkeypatch, boxes) -> None:
    script = _setup(
        monkeypatch,
        [
            [_button(7, X)],
            lambda lib: lib.unplug(7),
            [],
            lambda lib: lib.plug(_Device(8)),
            [],
            [_key(ord("y"))],
        ],
    )

    assert _ask(script.window) == CONFIRM
    assert script.polls == 6  # open until the keyboard answered
    assert boxes == [KEY_LINES, XBOX_LINES]  # the unplug did not change it
    held, pressed, _quit = script.result
    assert not {i for i in held | pressed if i & (1 << 33)}


@pytest.mark.parametrize("wrapped", [False, True])
def test_opening_and_closing_the_dialog_release_what_the_pad_holds(monkeypatch, boxes, wrapped) -> None:
    script = _setup(
        monkeypatch,
        [[_button(7, DPAD_LEFT), _axis(7, RIGHT_TRIGGER, 30000)], [], [_button(7, B)], []],
    )
    held, _pressed, _quit = script.window.poll_input()
    assert {PAD_LEFT, PAD_R2} <= held
    window = cli._MapWindow(script.window, lambda: None, lambda: None) if wrapped else script.window
    seen: list[frozenset[int]] = []
    poll = script.window.poll_input

    def recording():
        result = poll()
        seen.append(result[0])
        return result

    script.window.poll_input = recording

    assert _ask(window) == CANCEL
    assert not {PAD_LEFT, PAD_R2} & seen[0]  # released on opening
    after, _pressed, _quit = script.window.poll_input()
    assert PAD_B not in after  # B is "weapon": it must not reach the level


# -- the map -------------------------------------------------------------------

NODES = ((0, 100), (40, 100), (70, 140), (77, 140))


def test_map_starts_with_a() -> None:
    assert loop.map_inputs(keymap_for("default"), {PAD_A}).start


@pytest.mark.parametrize("ident", [PAD_B, PAD_X, PAD_Y, PAD_BACK, PAD_START])
def test_map_ignores_the_other_buttons(ident) -> None:
    assert loop.map_inputs(keymap_for("original"), {ident}) == loop.MapInputs()


@pytest.fixture
def selections(monkeypatch):
    seen: list[int] = []
    monkeypatch.setattr(loop, "draw_map", lambda fb, data, art, view: seen.append(view.section))
    return seen


def _run_map(window):
    assets = SimpleNamespace(data=SimpleNamespace(nodes=NODES, view_w=320), art=_ART, level=None)
    carried = rules.CarriedState(lives=3, coins=0, freed_lemmings=0)
    return loop.run_map(
        window,
        assets,
        rules.Progress(furthest=3, carried=carried),
        rules.MapEvent(rules.Outcome.START),
        modelled_through=(3, 0),
        pacer=SimpleNamespace(wait=lambda: None),
    )


QUIT_EVENT = _ev(sdl_window.SDL_QUIT)


@pytest.mark.parametrize(
    ("push", "release"),
    [
        (_button(7, DPAD_LEFT), _button(7, DPAD_LEFT, False)),
        (_axis(7, 0, -30000), _axis(7, 0, 0)),
    ],
    ids=["dpad", "stick"],
)
def test_map_steps_once_per_edge_not_per_tick(monkeypatch, selections, push, release) -> None:
    # Held far longer than a glide, released, pushed again, then the window is closed.
    script = _setup(
        monkeypatch, [[push]] + [[]] * 60 + [[release], [push]] + [[]] * 60 + [[QUIT_EVENT]]
    )

    result = _run_map(script.window)

    assert result.kind == "quit"
    assert [selections[0], selections[61], selections[-1]] == [2, 2, 1]


@pytest.mark.parametrize("no", [B, BACK])
def test_map_start_asks_and_no_stays_on_the_map(monkeypatch, selections, boxes, no) -> None:
    script = _setup(monkeypatch, [[_button(7, START)], [_button(7, no)], [QUIT_EVENT]])

    result = _run_map(script.window)

    assert result.kind == "quit"  # the close button, not the cancelled question
    assert boxes == [XBOX_LINES]
    assert script.polls == 3


def test_map_start_twice_closes_the_question(monkeypatch, selections, boxes) -> None:
    script = _setup(
        monkeypatch,
        [[_button(7, START)], [], [_button(7, START, False)], [_button(7, START)], [QUIT_EVENT]],
    )

    assert _run_map(script.window).kind == "quit"
    assert script.polls == 5 and len(boxes) == 1


def test_map_start_then_a_leaves_the_game(monkeypatch, selections, boxes) -> None:
    script = _setup(monkeypatch, [[_button(7, START)], [_button(7, A)]])

    assert _run_map(script.window).kind == "esc"


def test_map_back_asks_nothing(monkeypatch, selections, boxes) -> None:
    script = _setup(monkeypatch, [[_button(7, BACK)], [], [QUIT_EVENT]])

    assert _run_map(script.window).kind == "quit"
    assert boxes == []


@pytest.mark.parametrize("new_id", [7, 8], ids=["same id", "new id"])
def test_a_start_held_through_a_replug_does_not_answer(monkeypatch, boxes, new_id) -> None:
    script = _setup(
        monkeypatch,
        [
            [],
            lambda lib: lib.unplug(7),
            lambda lib: lib.plug(_Device(new_id)),
            [_button(new_id, START)],  # SDL reports the held button as a press
        ]
        + [[]] * confirm.PAD_ARRIVAL_TICKS
        + [[_button(new_id, START, False)], [_button(new_id, START)]],
    )

    assert _ask(script.window) == CANCEL
    assert not script.steps  # only the second, fresh press answered


def test_the_opening_start_held_does_not_answer_the_question(monkeypatch, boxes) -> None:
    script = _setup(monkeypatch, [[_button(7, START)], [], [], [_button(7, A)]])
    script.window.poll_input()  # the screen under the question: Start goes down

    assert _ask(script.window) == CONFIRM
    assert not script.steps


def test_map_survives_unplug_and_the_keyboard_works(monkeypatch, selections) -> None:
    script = _setup(
        monkeypatch,
        [[_button(7, DPAD_LEFT)], lambda lib: lib.unplug(7)]
        + [[]] * 60
        + [[_key(SDLK_LEFT)], lambda lib: lib.plug(_Device(8))]
        + [[]] * 60
        + [[QUIT_EVENT]],
    )

    result = _run_map(script.window)

    assert result.state.selected == 1  # one pad step, one key step, none from the replug


# -- the end of the demo -------------------------------------------------------


@pytest.mark.parametrize("ident", [PAD_A, PAD_START, PAD_B])
def test_any_pad_press_closes_the_end_dialog_after_the_hold(ident) -> None:
    gate = EndDialogGate()
    for tick in range(END_HOLD_TICKS + 1):
        assert gate.step(True, {ident}, False, tick) in ("hold", "show")

    assert gate.step(True, {ident}, False, END_HOLD_TICKS + 1) == "dismiss"


def test_end_dialog_prompt_follows_the_last_device() -> None:
    frame = Frame(320, 240)
    keyboard = draw_end_dialog(frame).pixels
    pad_lines = tuple(PAD_PROMPT if line == PROMPT else line for line in DIALOG_LINES)

    assert keyboard == draw_end_dialog(frame, DIALOG_LINES).pixels
    last_device.note({PAD_A})
    assert draw_end_dialog(frame).pixels == draw_end_dialog(frame, pad_lines).pixels != keyboard
    last_device.note({SDLK_RIGHT})
    assert draw_end_dialog(frame).pixels == keyboard


# -- the tracker and the console line ------------------------------------------


def test_last_device() -> None:
    keymap = keymap_for("default")
    keymap.update((), {PAD_A})
    assert last_device.pad
    keymap.update((PAD_A,), ())  # nothing pressed: unchanged
    assert last_device.pad
    loop.map_inputs(keymap, (), esc=True)
    assert not last_device.pad
    loop.map_inputs(keymap, {PAD_BACK}, esc=True)
    assert last_device.pad
    keymap.update((), {SDLK_RIGHT})
    assert not last_device.pad


@pytest.mark.parametrize("keys", ["default", "original"])
def test_controls_hint(keys) -> None:
    assert controls_hint(keys) == controls_hint(keys, None)
    assert "Space" in controls_hint("default") and "A jump" in controls_hint(keys, "xbox")
    assert controls_hint(keys, "unknown") == controls_hint(keys, "xbox")
    ps = controls_hint(keys, "ps")
    assert "CROSS jump" in ps and "CIRCLE use weapon" in ps and "Right Ctrl" not in ps


def test_controls_hint_still_refuses_an_unknown_layout() -> None:
    with pytest.raises(ValueError):
        controls_hint("nope", "xbox")
