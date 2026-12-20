"""S0-11: the draw of the ``Vissekop`` and its children, and the fish inside a real ``GameState``.

Synthetic art only (``tests/fixtures/vissekop.py``): asymmetric layers with two palette slots.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from lomax_modern.engine import Input
from lomax_modern.engine.level import PLACEMENT_HIDDEN
from lomax_modern.engine.state import CameraRig
from lomax_modern.engine.vissekop import Child, Vissekop, draw_vissekops, init_vissekop
from tests.fixtures.vissekop import BOX, SURFACE, make, vissekop_art
from tests.fixtures.water import RecordingFB, slot_palette, water_state

CAM_Y = 464


def _state(tmp_path: Path, v: Vissekop | None = None, view_w: int = 320):
    state = water_state(tmp_path, feet=300.0)
    state.level = replace(state.level, vissekop_art=vissekop_art())
    state.entities.vissekops = [v if v is not None else make()]
    state.view_w = view_w
    return state


def _expected(clip, pose, x, y, mirrored=False):
    out = []
    for lay in clip.poses[pose]:
        px, dx = lay.indices, lay.dx
        if mirrored:
            w = lay.width
            rows = (px[i : i + w][::-1] for i in range(0, len(px), w))
            px, dx = tuple(v for r in rows for v in r), 1 - w - dx
        out.append(
            (x + dx, y + lay.dy, lay.width, lay.height, ("slot", lay.palette_slot), px)
        )
    return out


@pytest.mark.parametrize("cam_x", [2700, 2791, 2900])
@pytest.mark.parametrize("pose", [0, 1, 2, 4])
def test_every_layer_of_every_pose_each_through_its_own_slot(
    tmp_path: Path, cam_x: int, pose: int
) -> None:
    v = make()
    v.pos = pose * 256 + 17
    state = _state(tmp_path, v)
    fb = RecordingFB()
    draw_vissekops(fb, state, slot_palette, cam_x, CAM_Y, front=False)
    art = vissekop_art()
    assert fb.calls == _expected(art.vis, pose, v.x - cam_x, v.y - CAM_Y)
    assert len(fb.calls) == 2 and {c[4] for c in fb.calls} == {("slot", 7), ("slot", 3)}


def test_poses_differ(tmp_path: Path) -> None:
    drawn = []
    for pose in (0, 2):
        v = make()
        v.pos = pose * 256
        fb = RecordingFB()
        draw_vissekops(fb, _state(tmp_path, v), slot_palette, 2800, CAM_Y, front=False)
        drawn.append(fb.calls)
    assert drawn[0] != drawn[1]


@pytest.mark.parametrize("cam_x", [2700, 2850])
def test_mirrored_draw(tmp_path: Path, cam_x: int) -> None:
    v = make(flags=1)
    v.pos = 3 * 256
    state = _state(tmp_path, v)
    fb = RecordingFB()
    draw_vissekops(fb, state, slot_palette, cam_x, CAM_Y, front=False)
    assert fb.calls == _expected(
        vissekop_art().vis, 3, v.x - cam_x, v.y - CAM_Y, mirrored=True
    )
    plain = RecordingFB()
    state.entities.vissekops[0].mirrored = False
    draw_vissekops(plain, state, slot_palette, cam_x, CAM_Y, front=False)
    assert plain.calls != fb.calls


def test_an_unspawned_fish_is_not_drawn_but_its_children_are(tmp_path: Path) -> None:
    v = make()
    v.spawned = False
    v.children = [Child(0, 2900 << 16, 690 << 16, 0, 0, 2 * 256)]
    fb = RecordingFB()
    draw_vissekops(fb, _state(tmp_path, v), slot_palette, 2800, CAM_Y, front=False)
    art = vissekop_art()
    assert fb.calls == _expected(art.bub, 2, 2900 - 2800, 690 - CAM_Y)


def test_children_behind_and_in_front(tmp_path: Path) -> None:
    v = make()
    v.children = [
        Child(0, 2900 << 16, 690 << 16, 0, 0, 1 * 256),  # BUB
        Child(1, 2910 << 16, 669 << 16, 0, 0, 3 * 256),  # SPL4
    ]
    state = _state(tmp_path, v)
    art = vissekop_art()
    back, front = RecordingFB(), RecordingFB()
    draw_vissekops(back, state, slot_palette, 2800, CAM_Y, front=False)
    draw_vissekops(front, state, slot_palette, 2800, CAM_Y, front=True)
    assert back.calls == _expected(art.vis, 0, v.x - 2800, v.y - CAM_Y) + _expected(
        art.bub, 1, 100, 690 - CAM_Y
    )
    assert front.calls == _expected(art.spl4, 3, 110, 669 - CAM_Y)


def test_view_width_does_not_move_anything(tmp_path: Path) -> None:
    calls = []
    for view_w in (320, 480):
        fb = RecordingFB()
        draw_vissekops(
            fb, _state(tmp_path, make(), view_w), slot_palette, 2800, CAM_Y, front=False
        )
        calls.append(fb.calls)
    assert calls[0] == calls[1]


def test_no_art_draws_nothing(tmp_path: Path) -> None:
    state = _state(tmp_path)
    state.level = replace(state.level, vissekop_art=None)
    fb = RecordingFB()
    draw_vissekops(fb, state, slot_palette, 2800, CAM_Y, front=False)
    draw_vissekops(fb, state, slot_palette, 2800, CAM_Y, front=True)
    assert fb.calls == []


def test_placement_is_hidden_by_design() -> None:
    assert "Viss" in PLACEMENT_HIDDEN


# --- the fish in a real GameState --------------------------------------------------------------


def test_hero_lands_on_the_fish_and_takes_no_damage(tmp_path: Path) -> None:
    """Hero falls on the fish: platform claim, no hurt, no life lost, no hit on the fish."""
    state = _state(tmp_path)
    v = state.entities.vissekops[0]
    v.place_x = 1000  # under the hero (water_state puts him at x = 1000)
    init_vissekop(v, SURFACE)
    p = state.player
    p.y = (v.y + BOX[1]) - 40.0 - p.height  # 40 px above the fish's top
    state.camera = CameraRig.snap(state.level, p, state.view_w)
    lives = state.lives
    for _ in range(120):
        state.tick(Input())
    assert v.spawned and v.triggered  # the hero landed on it and it reacted
    assert state.hurt_timer == 0 and state.death_timer == 0 and state.lives == lives
    assert v.rides > 0 and state.projectile is None
    assert v.vx16 == 0 or v.x > 1000  # the swim started
    assert state.entities.water.bubbles  # the BUBL stream is running
