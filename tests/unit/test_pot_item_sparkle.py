"""FL83: the pot's ``HELM`` / ``UP`` carry the coin's ``TAIL`` emitter (§2.37).

Synthetic data only.  Known answers are the spec's table (§2.37.d): a pot at (521, 560), hero
facing right, no wall, no floor.
"""

from __future__ import annotations

import dataclasses
from pathlib import Path
from types import SimpleNamespace

import pytest

from lomax_modern.engine import Input, render_tiles
from lomax_modern.engine.hud import HudSprite
from lomax_modern.engine.lemming import pool_used
from lomax_modern.engine.level import SpriteClip
from lomax_modern.engine.pot_items import HELM, UP, PotItem, spawn_item, step_pot_items
from lomax_modern.engine.sparkle import SparkleTrail
from lomax_modern.engine.state import Snapshot, capture, restore
from tests.unit.test_contact import _state
from tests.unit.test_moneybag import _run

POT = SimpleNamespace(x=521, y=560)
SPAWNS = {  # u -> (item xy after update u, particle index, spawn xy)
    1: ((522, 538), 0, (513, 534)),
    7: ((529, 512), 1, (520, 506)),
    13: ((537, 495), 2, (528, 487)),
    19: ((544, 487), 3, (535, 477)),
    25: ((552, 487), 0, (543, 477)),
}


def _released(tmp_path: Path, kind: int = HELM):
    state = _state(tmp_path)
    state.death_timer = 1  # nothing can pick the item up
    state.camera.cam_x, state.camera.cam_y_fp = 400, 400 << 16  # the pot is on screen (no despawn)
    state.player.vx, state.player.facing = 1.0, 1
    item = spawn_item(state, POT, kind)
    assert item is not None
    return state, item


def _step(state) -> None:
    step_pot_items(state)
    state.tick_count += 1


def _parts(trail: SparkleTrail) -> list[tuple[int, int, int]]:
    return [(p[0] >> 16, p[1] >> 16, p[2]) for p in trail.parts]


def test_helmet_trail_positions_match_the_spec_table(tmp_path: Path) -> None:
    state, item = _released(tmp_path)
    assert item.trail is not None and (item.x, item.y) == (521, 544)
    for u in range(1, 26):
        before = _parts(item.trail)
        _step(state)
        if u in SPAWNS:
            xy, idx, spawn = SPAWNS[u]
            assert (item.x, item.y) == xy
            assert _parts(item.trail)[idx] == (*spawn, 0)
        visible = sum(p[2] >= 0 for p in item.trail.parts)
        assert visible == min(4, 1 + (u - 1) // 6)
        if u not in SPAWNS:  # no respawn: the other particles only age
            assert [p[:2] for p in _parts(item.trail)] == [p[:2] for p in before] or u == 1


def test_trail_exists_from_the_release_tick_and_is_not_clipped(tmp_path: Path) -> None:
    state, item = _released(tmp_path)
    assert [p[2] for p in item.trail.parts] == [-1, -7, -13, -19]
    assert item.clip_y != -(1 << 30)  # the helmet is clipped to the pot mouth ...
    _step(state)  # ... the first particle spawns anyway, at the item's position before the tick
    assert item.trail.parts[0][2] == 0 and item.clip_y != -(1 << 30)


def test_up_carries_a_trail(tmp_path: Path) -> None:
    state, item = _released(tmp_path, UP)
    assert isinstance(item.trail, SparkleTrail)
    _step(state)
    assert item.trail.parts[0][2] == 0


def test_spare_drop_has_no_trail(tmp_path: Path) -> None:
    state = _state(tmp_path)
    state.spare_helmet = True
    state.tick(Input(spare=True))
    (item,) = state.entities.pot_items
    assert item.star and item.trail is None


def test_pickup_hands_the_trail_over_and_it_finishes_alone(tmp_path: Path) -> None:
    state, item = _released(tmp_path)
    for _ in range(19):
        _step(state)
    trail = item.trail
    # the hero takes it on update 20 (§2.32.a: a pickup after update 19 ends at update 44)
    item.delay = 0
    state.death_timer = 0
    state.player.x, state.player.y = item.x - state.player.width // 2, item.y - state.player.height
    _run(state, 1)
    step_pot_items(state)
    assert state.entities.pot_items == []
    assert state.entities.fading_trails == [trail]
    u = 20
    while state.entities.fading_trails:
        _run(state, 1)
        u += 1
        assert u < 100
    assert u == 44


def test_trail_is_visual_only_for_the_item(tmp_path: Path) -> None:
    def run(strip: bool):
        state, item = _released(tmp_path)
        if strip:
            item.trail = None
        path = []
        for _ in range(30):
            _step(state)
            path.append((item.x16, item.y16, item.vx16, item.vy16, pool_used(state)))
        return path, state.rock_rand.state, state.boom_rand.state

    assert run(False) == run(True)


def test_snapshot_round_trip_and_old_save(tmp_path: Path) -> None:
    state, item = _released(tmp_path)
    for _ in range(8):
        _step(state)
    snap = capture(state)
    again = Snapshot.from_dict(snap.to_dict())
    assert again.pot_items == snap.pot_items
    expected = item.trail.capture()
    state.entities.pot_items = []
    restore(state, again)
    (back,) = state.entities.pot_items
    assert back.trail.capture() == expected

    old = snap.to_dict()
    old["pot_items"] = [row[:10] for row in old["pot_items"]]  # a save from before FL83
    restore(state, Snapshot.from_dict(old))
    (fresh,) = state.entities.pot_items
    assert [p[2] for p in fresh.trail.parts] == [-1, -7, -13, -19]


def test_report_counts_pot_item_sparkles(tmp_path: Path) -> None:
    from lomax_modern.engine.moneybag import coin_trail_report

    state, _ = _released(tmp_path)
    assert "pot item" not in coin_trail_report(state)
    for _ in range(7):
        _step(state)
    assert state.item_trail_spawns == 2
    assert "coin trail: pot items 2 sparkles spawned" in coin_trail_report(state)
    assert state.trail_spawns == 0  # the coin counters are untouched


TAIL_CLIP = SpriteClip(0, tuple((HudSprite(-2, -3, 1, 1, (10 + k,)),) for k in range(6)))
HELM_CLIP = SpriteClip(0, ((HudSprite(0, -3, 2, 2, (5, 5, 5, 5)),),))


def test_particles_are_drawn_unclipped_beside_the_item(tmp_path: Path) -> None:
    state, item = _released(tmp_path)
    for _ in range(3):
        _step(state)
    level = dataclasses.replace(state.level, helm_item_clip=HELM_CLIP)
    base = render_tiles(level, state)
    with_tail = render_tiles(dataclasses.replace(level, tail_clip=TAIL_CLIP), state)
    cam_x, cam_y = state.camera.cam_x, state.camera.cam_y
    changed = {
        (x, y)
        for y in range(with_tail.height)
        for x in range(with_tail.width)
        if with_tail.pixel(x, y) != base.pixel(x, y)
    }
    x16, y16, _ = item.trail.parts[0]
    # exactly the one live particle's single pixel, while the helmet is still clipped to the
    # pot's mouth (the item itself is hidden, the sparkle is not)
    assert item.clip_y != -(1 << 30)
    assert changed == {((x16 >> 16) - 2 - cam_x, (y16 >> 16) - 3 - cam_y)}


@pytest.mark.parametrize("kind", [HELM, UP])
def test_pot_item_defaults_keep_old_constructors_working(kind: int) -> None:
    assert PotItem(kind, 0, 0, 0, 0).trail is None
