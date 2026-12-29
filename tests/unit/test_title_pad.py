"""CTL-C2b: the pad on the title screen and its menu, with hot-plug.  Synthetic data only.

The real :func:`run_title` runs over the real ``Window`` (``poll_input``, ``_PadSet``,
``PadState``) on the fake SDL library of ``test_controller``.  No SDL, no device, no game data.
A pulled pad, a pulled receiver and a sleeping pad are all ``REMOVED`` here; what a real one
reports is not proven (roadmap 60 §0, CTL-C7).
"""

from __future__ import annotations

import pytest
from test_controller import _axis, _focus, _key
from test_hotplug import Pads, _direct, finished, wait

from lomax_modern import confirm, sdl_window
from lomax_modern.engine import titlescene as ts
from lomax_modern.engine import titlescreen as title
from lomax_modern.pad import last_device
from tests.unit.test_titlescreen import ART, PACER, scene  # noqa: F401

# SDL_GameControllerButton
A, B, X, BACK, START, R3, UP, DOWN, RIGHT = 0, 1, 2, 4, 6, 8, 11, 12, 14
LEFT_Y, TRIGGER_RIGHT = 1, 5
ENTER, KEY_DOWN, ESC = 0x0D, 0x40000051, sdl_window.SDLK_ESCAPE

QUIT, CONTINUE = title.TitleOutcome.QUIT, title.TitleOutcome.CONTINUE
NEW_GAME = title.TitleOutcome.NEW_GAME
SETTLE = title.PAD_ARRIVAL_TICKS


@pytest.fixture(autouse=True)
def _keyboard_first():
    last_device.pad = False
    yield
    last_device.pad = False


@pytest.fixture
def seen(monkeypatch) -> list[tuple[str, int, str]]:
    """``(mode, cursor, prompt)`` of every frame."""
    out: list[tuple[str, int, str]] = []
    real = title.draw_title

    def spy(renderer, state):
        out.append((state.mode, state.cursor, renderer.prompt))
        return real(renderer, state)

    monkeypatch.setattr(title, "draw_title", spy)
    return out


@pytest.fixture
def questions(monkeypatch) -> list[tuple[str, tuple[str, str]]]:
    """``(question, key lines)`` of every frame behind a question."""
    out: list[tuple[str, tuple[str, str]]] = []
    real = title.draw_confirm

    def spy(frame, question, font, palettes, keys=confirm.KEY_LINES, **current):
        out.append((question, keys))
        return real(frame, question, font, palettes, keys, **current)

    monkeypatch.setattr(title, "draw_confirm", spy)
    return out


def _run(scene, window, save_exists: bool = True):  # noqa: F811
    return title.run_title(window, scene, save_exists, art=ART, pacer=PACER)


def _play(monkeypatch, scene, script, save_exists: bool = True):  # noqa: F811
    """Run the title with ``script(pads)`` as the player; return ``(outcome, lib)``."""
    window, pads = _direct(monkeypatch)
    player = script(pads)
    pads.drive(window, player)
    outcome = _run(scene, window, save_exists)
    finished(player)
    return outcome, pads.lib


def _plugged(pads: Pads, instance: int = 7):
    """A pad that has been there for longer than the arrival time."""
    pads.plug(instance)
    yield from wait(SETTLE + 1)


def _tap(pads: Pads, button: int, instance: int = 7):
    pads.down(instance, button)
    yield
    pads.up(instance, button)
    yield


def _leave(pads: Pads):
    """The close button."""
    pads.lib.queue.append(_ev_quit())
    yield


def _ev_quit() -> bytes:
    raw = bytearray(56)
    raw[0:4] = sdl_window.SDL_QUIT.to_bytes(4, "little")
    return bytes(raw)


@pytest.mark.parametrize("button", [A, B, X, START, R3, UP, DOWN, RIGHT])
def test_any_pad_button_leaves_the_scene_and_does_nothing_else(monkeypatch, scene, seen, button):  # noqa: F811
    def script(pads):
        yield from _plugged(pads)
        assert seen[-1][:2] == ("scene", 0)
        yield from _tap(pads, button)
        assert seen[-1][:2] == ("menu", 0)
        yield from _leave(pads)

    assert _play(monkeypatch, scene, script)[0] is QUIT


@pytest.mark.parametrize("axis", [(LEFT_Y, 32767), (TRIGGER_RIGHT, 32767)], ids=["stick", "R2"])
def test_stick_and_trigger_leave_the_scene(monkeypatch, scene, seen, axis):  # noqa: F811
    def script(pads):
        yield from _plugged(pads)
        pads.lib.queue.append(_axis(7, *axis))
        yield
        yield
        assert seen[-1][:2] == ("menu", 0)
        yield from _leave(pads)

    _play(monkeypatch, scene, script)


@pytest.mark.parametrize("accept", [A, START])
def test_menu_moves_once_per_press_and_accepts(monkeypatch, scene, seen, accept):  # noqa: F811
    def script(pads):
        yield from _plugged(pads)
        yield from _tap(pads, A)  # opens the menu only
        pads.down(7, DOWN)
        yield from wait(60)
        assert seen[-1][:2] == ("menu", 1)  # held: one step
        pads.up(7, DOWN)
        yield
        for value in (32767, 30000, 32767, 0):  # one push of the stick
            pads.lib.queue.append(_axis(7, LEFT_Y, value))
            yield
        assert seen[-1][:2] == ("menu", 2)
        yield from _tap(pads, UP)
        yield from _tap(pads, UP)
        assert seen[-1][:2] == ("menu", 0)  # Continue
        pads.down(7, accept)
        yield from wait(title.FADE_TICKS)

    assert _play(monkeypatch, scene, script)[0] is CONTINUE


@pytest.mark.parametrize("button", [B, BACK])
@pytest.mark.parametrize("yes", [A, START])
def test_back_in_the_menu_asks_to_quit_and_the_pad_says_yes(
    monkeypatch, scene, seen, questions, button, yes  # noqa: F811
):
    def script(pads):
        yield from _plugged(pads)
        yield from _tap(pads, A)
        yield from _tap(pads, button)
        assert seen[-1][0] == "ask-quit"
        assert questions[-1] == (confirm.QUIT_GAME, title.ANSWERS)
        yield from _tap(pads, UP)
        pads.down(7, yes)
        yield

    assert _play(monkeypatch, scene, script)[0] is QUIT


@pytest.mark.parametrize("no", [B, BACK])
def test_back_on_the_scene_asks_like_esc_and_no_returns(monkeypatch, scene, seen, questions, no):  # noqa: F811
    def script(pads):
        yield from _plugged(pads)
        yield from _tap(pads, BACK)
        assert seen[-1][0] == "ask-quit" and questions[-1][0] == confirm.QUIT_GAME
        yield from _tap(pads, no)
        assert seen[-1][0] == "scene"
        yield from _leave(pads)

    _play(monkeypatch, scene, script)


def test_new_game_question_by_pad(monkeypatch, scene, seen, questions):  # noqa: F811
    def script(pads):
        yield from _plugged(pads)
        yield from _tap(pads, A)
        yield from _tap(pads, DOWN)
        yield from _tap(pads, A)
        assert seen[-1][0] == "ask-new" and questions[-1][0] == title.ERASE_PROGRESS
        yield from _tap(pads, B)
        assert seen[-1][:2] == ("menu", 1)
        yield from _tap(pads, A)
        pads.lib.queue.append(_axis(7, LEFT_Y, -32768))  # the stick: up to YES
        yield
        pads.lib.queue.append(_axis(7, LEFT_Y, 0))
        yield
        pads.down(7, A)
        yield from wait(title.FADE_TICKS)

    assert _play(monkeypatch, scene, script)[0] is NEW_GAME


def test_prompt_follows_the_last_used_device_and_the_answers_do_not(monkeypatch, scene, seen, questions):  # noqa: F811
    def script(pads):
        yield from _plugged(pads)
        yield from wait(ts.PAN_START_TICK)
        assert seen[-1][2] == title.PROMPT
        pads.lib.queue.append(_key(ESC))
        yield
        assert questions[-1][1] == title.ANSWERS
        yield from _tap(pads, B)  # no, by pad: the words change
        assert seen[-1][2] == title.PAD_PROMPT
        yield from _tap(pads, BACK)
        assert questions[-1][1] == title.ANSWERS
        pads.lib.queue.append(_key(ESC))
        yield
        assert seen[-1][2] == title.PROMPT
        yield from _leave(pads)

    _play(monkeypatch, scene, script)


@pytest.mark.parametrize("button", [A, START])
def test_the_button_that_opened_a_question_does_not_answer_it(monkeypatch, scene, seen, button):  # noqa: F811
    def script(pads):
        yield from _plugged(pads)
        yield from _tap(pads, A)
        yield from _tap(pads, DOWN)
        pads.down(7, button)  # New game, and held
        yield from wait(60)
        assert seen[-1][0] == "ask-new"
        pads.up(7, button)
        yield
        assert seen[-1][0] == "ask-new"
        yield from _tap(pads, button)  # pressed again: NO, where the cursor starts
        assert seen[-1][:2] == ("menu", 1)
        yield from _leave(pads)

    assert _play(monkeypatch, scene, script)[0] is QUIT


@pytest.mark.parametrize("new_id", [7, 8], ids=["same id", "new id"])
def test_a_replug_with_buttons_held_neither_moves_nor_answers_a_question(
    monkeypatch, scene, seen, new_id  # noqa: F811
):
    drawn = []
    real = title.draw_confirm

    def spy(*args, **how):
        drawn.append(how["current"])
        return real(*args, **how)

    monkeypatch.setattr(title, "draw_confirm", spy)

    def script(pads):
        yield from _plugged(pads)
        yield from _tap(pads, A)
        yield from _tap(pads, DOWN)
        pads.down(7, A)  # opens the question, and stays held
        yield
        pads.unplug(7)
        yield
        pads.plug(new_id)
        yield from wait(3)
        for button in (A, UP):  # SDL reports what is still held as pressed
            pads.down(new_id, button)
        yield
        yield from wait(SETTLE + 30)
        assert seen[-1][0] == "ask-new" and drawn[-1] == 1
        for button in (A, UP):
            pads.up(new_id, button)
        yield
        yield from _tap(pads, UP, new_id)
        assert drawn[-1] == 0
        pads.down(new_id, A)
        yield from wait(title.FADE_TICKS)

    assert _play(monkeypatch, scene, script)[0] is NEW_GAME


@pytest.mark.parametrize("new_id", [7, 8], ids=["same id", "new id"])
def test_unplug_selects_nothing_and_a_held_button_does_not_skip_after_replug(
    monkeypatch, scene, seen, new_id  # noqa: F811
):
    def script(pads):
        yield from _plugged(pads)
        pads.down(7, X)  # held on the scene since before the replug
        pads.unplug(7)  # its press goes with it
        yield
        assert pads.ids == set() and seen[-1][:2] == ("scene", 0)
        pads.plug(new_id)
        yield from wait(3)
        for button in (A, DOWN, BACK):  # still held as the pad comes back
            pads.down(new_id, button)
        yield
        yield from wait(SETTLE + 30)
        assert seen[-1][:2] == ("scene", 0)
        for button in (A, DOWN, BACK):
            pads.up(new_id, button)
        yield
        yield from _tap(pads, A, new_id)  # released, pressed again: it counts
        assert seen[-1][:2] == ("menu", 0)
        yield from _tap(pads, DOWN, new_id)
        assert seen[-1][:2] == ("menu", 1)
        yield from _leave(pads)

    _play(monkeypatch, scene, script)


def test_pad_appears_mid_title_and_is_pulled_in_the_menu(monkeypatch, scene, seen):  # noqa: F811
    def script(pads):
        yield from wait(20)  # no pad at all
        yield from _plugged(pads)
        yield from _tap(pads, A)
        pads.down(7, DOWN)
        yield
        pads.down(7, A)  # queued with the removal
        pads.unplug(7)
        yield
        yield from wait(10)
        assert pads.ids == set() and seen[-1][:2] == ("menu", 1)  # nothing chosen
        pads.lib.queue.append(_key(KEY_DOWN))  # the keyboard still works
        yield
        assert seen[-1][:2] == ("menu", 2)
        yield from _plugged(pads, 8)
        yield from _tap(pads, UP, 8)
        yield from _tap(pads, UP, 8)
        assert seen[-1][:2] == ("menu", 0)
        pads.lib.queue.append(_key(ENTER))
        yield from wait(title.FADE_TICKS)

    outcome, lib = _play(monkeypatch, scene, script)

    assert outcome is CONTINUE
    assert lib.rumbles == []  # no rumble on the title


def test_pad_held_from_before_the_title_counts_only_after_release(monkeypatch, scene, seen):  # noqa: F811
    def script(pads):
        pads.plug(7)
        pads.down(7, A)
        yield
        yield from wait(SETTLE + 5)
        assert seen[-1][0] == "scene"
        pads.up(7, A)
        yield
        yield from _tap(pads, A)
        assert seen[-1][0] == "menu"
        yield from _leave(pads)

    _play(monkeypatch, scene, script)


def test_focus_loss_releases_the_pad_without_choosing(monkeypatch, scene, seen):  # noqa: F811
    def script(pads):
        yield from _plugged(pads)
        yield from _tap(pads, A)
        pads.down(7, A)
        pads.lib.queue.append(_focus(False))
        yield
        yield from wait(5)
        assert seen[-1][:2] == ("menu", 0)
        yield from _leave(pads)

    assert _play(monkeypatch, scene, script)[0] is QUIT


def test_state_menu_back_is_ignored_on_the_scene():
    state = title.TitleState(True)
    assert state.step({title.TitleAction.MENU_BACK}, 0) == state
    menu = state.step({title.TitleAction.ANY}, 0)
    asked = menu.step({title.TitleAction.MENU_BACK}, 0)
    assert (asked.mode, asked.back) == (title.ASK_QUIT, title.MENU)
