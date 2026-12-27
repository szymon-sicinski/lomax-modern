"""BON-B5b: the waiting cue, the HUD BONUS layer and the Finish lift's bonus look (§2.67.h/i).

Synthetic worlds, clips and pixels only.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from lomax_modern.engine import Input, new_game_state
from lomax_modern.engine.bonus import earn
from lomax_modern.engine.finish import (
    bob_y,
    draw_finish_lifts,
    draw_finish_puffs,
    finish_report,
)
from lomax_modern.engine.hud import HudSprite
from lomax_modern.engine.level import SpriteClip
from lomax_modern.engine.sound import SND_TDOREXPL
from lomax_modern.engine.state import capture, restore
from lomax_modern.renderer import Framebuffer
from tests.fixtures.finish import LIFT_X, LIFT_Y, finish_state, with_clips
from tests.unit.test_hud import _box_hud, _level, _Pal, _row

IDLE = Input()


def _text(hud, state, palette) -> list[int]:
    """The two pixels of the synthetic BONUS strip; one palette keeps the HUD's cache."""
    fb = Framebuffer(320, 240, fill=0)
    hud.draw(fb, state, palette)
    return _row(fb, 51 - 22, 160 - 10, 2)


HIDDEN, SHOWN = [0, 0], [0x1001, 0x1002]


@pytest.mark.parametrize("scale", [1, 2])
def test_hud_sign_follows_the_waiting_bonus(tmp_path: Path, scale: int) -> None:
    state = new_game_state(_level(tmp_path))
    hud = _box_hud()
    palette = _palette()

    def text() -> list[int]:
        if scale == 1:
            return _text(hud, state, palette)
        seen: list = []
        fb = Framebuffer(320, 240)
        fb.scale = 2  # the stamp path: record what it blits
        fb.blit_sprite = lambda indices, w, h, *_a: seen.append((w, h))
        hud.draw(fb, state, palette)
        return SHOWN if (2, 1) in seen else HIDDEN

    state.freed_lemmings = 49
    assert text() == HIDDEN
    state.freed_lemmings, state.bonus_flag = earn(state.freed_lemmings, state.bonus_flag)
    assert (state.freed_lemmings, text()) == (0, SHOWN)  # the count restarts, the sign is lit
    state.in_bonus = True
    assert text() == HIDDEN
    state.in_bonus, state.bonus_flag = False, False  # the bonus has loaded
    assert text() == HIDDEN


def _palette() -> _Pal:
    return _Pal()


PLAIN, BONUS_A, BONUS_B, PUFF = 2, 3, 4, 5


def _clip(rate: int, *values: int, dy: int = 0) -> SpriteClip:
    return SpriteClip(rate, tuple((HudSprite(0, dy, 1, 1, (v,), None),) for v in values))


def _state(tmp_path: Path, *, dx: float, pending: bool = True, below: int = 102):
    state = finish_state(tmp_path, dx=dx, below=below)
    with_clips(state, ZWEI=_clip(72, PLAIN), TRAP=_clip(64, BONUS_A, BONUS_B))
    state.level = replace(state.level, puff_clip=_clip(128, PUFF, PUFF, dy=-20))
    state.bonus_flag = pending
    return state


def _lift(state):
    return state.entities.finishes[0]


@pytest.mark.parametrize("dx", [99, -99, 0])
def test_the_lift_changes_nearer_than_100_px(tmp_path: Path, dx: int) -> None:
    state = _state(tmp_path, dx=dx)
    state.tick(IDLE)
    assert _lift(state).bonus_look
    assert [e for e in state.sounds if e.id == SND_TDOREXPL]


@pytest.mark.parametrize("dx", [100, 101, -101])
def test_no_change_from_100_px(tmp_path: Path, dx: int) -> None:
    state = _state(tmp_path, dx=dx)
    state.tick(IDLE)
    assert not _lift(state).bonus_look
    assert not [e for e in state.sounds if e.id == SND_TDOREXPL]


@pytest.mark.parametrize(("below", "changes"), [(0, False), (1, True), (119, True), (120, False)])
def test_the_change_needs_the_hero_in_the_120_px_under_the_lift(
    tmp_path: Path, below: int, changes: bool
) -> None:
    state = _state(tmp_path, dx=50, below=below)
    state.player.on_ground = True
    state.tick(IDLE)
    assert _lift(state).bonus_look is changes


def test_nothing_waiting_changes_nothing(tmp_path: Path) -> None:
    state = _state(tmp_path, dx=0, pending=False)
    for _ in range(3):
        state.tick(IDLE)
    assert not _lift(state).bonus_look and _lift(state).puff_age == -1
    assert not [e for e in state.sounds if e.id == SND_TDOREXPL]
    assert len(capture(state).finishes[0]) == 9  # the snapshot is as before


def test_the_change_happens_once_and_the_puff_ends(tmp_path: Path) -> None:
    state = _state(tmp_path, dx=50)
    for _ in range(20):
        state.tick(IDLE)
    assert [e.id for e in state.sounds].count(SND_TDOREXPL) == 1
    assert _lift(state).puff_age == -1  # 2 poses at rate 128 = 4 ticks
    assert _lift(state).bonus_pos == 19 * 64


def test_the_bonus_trapdoor_and_puff_are_drawn(tmp_path: Path) -> None:
    state = _state(tmp_path, dx=50)
    cam_x, cam_y = LIFT_X - 160, LIFT_Y - 100

    def pixels() -> tuple[int, int]:
        fb = Framebuffer(320, 240)
        draw_finish_lifts(fb, state, _palette(), cam_x, cam_y)
        draw_finish_puffs(fb, state, _palette(), cam_x, cam_y)
        px = fb.pixels
        return px[(bob_y(_lift(state)) - cam_y) * 320 + 160], px[80 * 320 + 160]

    pal = _palette()
    state.bonus_flag = False
    state.tick(IDLE)
    assert pixels() == (pal.word(PLAIN), 0)
    state.bonus_flag = True
    state.tick(IDLE)
    assert pixels() == (pal.word(BONUS_A), pal.word(PUFF))
    for _ in range(4):
        state.tick(IDLE)
    assert pixels() == (pal.word(BONUS_B), 0)  # 4 x 64 = one pose further, the puff over


def test_a_lift_that_left_the_window_comes_back_plain_and_changes_again(
    tmp_path: Path,
) -> None:
    state = _state(tmp_path, dx=50)
    state.tick(IDLE)
    assert _lift(state).bonus_look
    home_x, home_cam = state.player.x, state.camera
    state.player.x = LIFT_X - 600
    state.camera = type(home_cam).snap(state.level, state.player, state.view_w)
    state.tick(IDLE)
    assert not _lift(state).bonus_look
    state.player.x, state.camera = home_x, home_cam
    state.sounds.clear()
    state.tick(IDLE)
    assert _lift(state).bonus_look
    assert [e for e in state.sounds if e.id == SND_TDOREXPL]


def test_the_look_survives_a_snapshot(tmp_path: Path) -> None:
    state = _state(tmp_path, dx=50)
    state.tick(IDLE)
    state.tick(IDLE)
    snap = capture(state)
    lift = _lift(state)
    kept = (lift.bonus_look, lift.bonus_pos, lift.puff_age)
    for _ in range(9):
        state.tick(IDLE)
    restore(state, snap)
    lift = _lift(state)
    assert (lift.bonus_look, lift.bonus_pos, lift.puff_age) == kept


def test_the_report_no_longer_says_the_bonus_is_not_built(tmp_path: Path) -> None:
    state = _state(tmp_path, dx=50)
    state.tick(IDLE)
    assert "BONUS not built" not in finish_report(state)
