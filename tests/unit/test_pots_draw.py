"""FIX-A: a live ``Pots`` is drawn from ``Krug`` ``CLAY`` (§2.14.h).  Synthetic only.

FL40 (§2.25.g): an opened pot is ``poses[0]`` (the open pot); a closed one draws
``poses[hop_pose]``, pose 2 at tick 0, so these expectations pick the pose by the pot's state.
"""

from __future__ import annotations

import dataclasses
from pathlib import Path

from lomax_modern.engine import Input, render_tiles
from lomax_modern.engine.hud import HudSprite
from lomax_modern.engine.level import SpriteClip, load_pot_clip
from lomax_modern.engine.render import VIEWPORT_HEIGHT, VIEWPORT_WIDTH, camera
from tests.unit.test_attack_hits import (
    FLOOR_Y,
    IDLE,
    POTS,
    _e,
    _feet,
    _settled,
    _spin,
)
from tests.unit.test_contact import _hero

POT_X = 230
# Two layers, 3x2 and 1x1, solid non-zero indices (0 would be transparent).
CLIP = SpriteClip(
    0,
    (
        (
            HudSprite(-1, -2, 3, 2, (5, 5, 5, 5, 5, 5)),
            HudSprite(4, -4, 1, 1, (6,)),
        ),
        (HudSprite(0, 0, 1, 1, (8,)),),  # pose 1
        (HudSprite(0, 0, 1, 1, (7,)),),  # pose 2: the closed pot's hop pose at tick 0
    ),
)


def _state(tmp_path: Path, p1: int = 0):
    state = _settled(tmp_path, [_e(POTS, POT_X, FLOOR_Y, p1=p1)])
    for pot in state.entities.pots:  # undo the settling ticks' hop: tick-0 pose 2 (keyframe 2)
        pot.hop_started, pot.hop_age, pot.hop_dy, pot.hop_pose = False, 0, 0, 2
        pot.hop_vy, pot.hop_timer = -4 << 16, 0
    return state


def _cam(state):
    return camera(
        state.level, state.player, VIEWPORT_WIDTH, VIEWPORT_HEIGHT, state.camera
    )


def _diff(state, clip):
    """Pixels the clip adds: {(x, y)} that differ from the same frame without it."""
    level = state.level
    base = render_tiles(dataclasses.replace(level, pot_clip=None), state)
    frame = render_tiles(dataclasses.replace(level, pot_clip=clip), state)
    return {
        (x, y)
        for y in range(frame.height)
        for x in range(frame.width)
        if frame.pixel(x, y) != base.pixel(x, y)
    }


def _expected(state, pot):
    cam_x, cam_y = _cam(state)
    return {
        (
            pot.x + lay.dx - cam_x + i % lay.width,
            pot.y + (pot.hop_dy >> 16) + lay.dy - cam_y + i // lay.width,
        )
        for lay in (CLIP.poses[0] if pot.state else CLIP.poses[pot.hop_pose])
        for i in range(len(lay.indices))
    }


def _pot(state):
    return state.entities.pots[0]


def test_live_pot_is_drawn_at_the_placement_origin(tmp_path: Path) -> None:
    state = _state(tmp_path)
    pot = _pot(state)
    assert (pot.x, pot.y) == (POT_X, FLOOR_Y) and pot.exists
    drawn = _diff(state, CLIP)
    assert drawn and drawn == _expected(state, pot)


def test_nothing_drawn_when_absent_shattered_or_no_clip(tmp_path: Path) -> None:
    state = _state(tmp_path)
    assert _diff(state, None) == set()
    _pot(state).exists = False
    assert _diff(state, CLIP) == set()
    _pot(state).exists, _pot(state).state = True, 3
    assert _diff(state, CLIP) == set()


def test_off_screen_pot_is_not_drawn(tmp_path: Path) -> None:
    state = _state(tmp_path)
    cam_x, _ = _cam(state)
    _pot(state).x = cam_x + VIEWPORT_WIDTH + 50
    assert _diff(state, CLIP) == set()


def test_opened_pot_stays_drawn(tmp_path: Path) -> None:
    for st in (1, 2):
        sub = tmp_path / str(st)
        sub.mkdir()
        state = _state(sub)
        _pot(state).state = st
        assert _diff(state, CLIP) == _expected(state, _pot(state))


def test_spin_opens_a_helmet_pot_which_stays_drawn_and_a_throw_works(
    tmp_path: Path,
) -> None:
    state = _state(tmp_path, p1=0)
    pot = _pot(state)
    assert _diff(state, CLIP) == _expected(state, pot)
    _hero(state, POT_X, _feet(state)[1], ground=True)
    _spin(state)
    state.tick(IDLE)
    assert state.hit_log == ["opened: pots 0 at tick 0, +helmet"]
    assert pot.state == 1 and _diff(state, CLIP) == _expected(state, pot)
    for _ in range(45):
        state.tick(IDLE)
    # FL40: the helmet is a flying item (picked up by touch after its 40-tick delay)
    assert pot.state == 2 and not state.helmet and len(state.entities.pot_items) == 1
    item = state.entities.pot_items[0]
    item.delay = 0
    item.x16, item.y16 = _feet(state)[0] << 16, _feet(state)[1] << 16
    state.tick(IDLE)
    assert state.helmet
    assert _diff(state, CLIP) == _expected(state, pot)
    for _ in range(40):
        state.tick(Input(throw=True))
        if state.projectile is not None:
            break
        state.tick(IDLE)
    assert state.projectile is not None


def test_load_pot_clip_missing_file_is_none(tmp_path: Path) -> None:
    assert load_pot_clip(tmp_path / "MAIN.WLD") is None


def test_art_frames_drops_unresolvable_leading_keyframe(monkeypatch) -> None:
    from lomax_modern.engine import level

    good = (0, 0, HudSprite(0, 0, 1, 1, (3,)))
    monkeypatch.setattr(level, "_keyframe_layer", lambda sprites, kf: good if kf[0] == 93 else None)
    anim = dataclasses.make_dataclass("A", ["rate", "frames"], frozen=True)(
        0, ((169, 0, 0, 0, 0x2), (93, 3, 0, 0, 0x80), (93, 4, 0, 0, 0x80))
    )
    kept = level._art_frames(anim, None)
    assert kept.frames == anim.frames[1:]
    assert level._art_frames(None, None) is None

    none = dataclasses.replace(anim, frames=((169, 0, 0, 0, 0x2),))
    assert level._sprite_clip(level._art_frames(none, None), None, per_keyframe=False) is None
