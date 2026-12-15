"""FL81: the ``Revive`` checkpoint (§2.10.b, §2.31) with synthetic worlds only.

Known answers come from the document: the touch box is the hero box with 20 px
of slack below (``0x4277F0``-``0x427831``), the touch happens once per node and
per level load, plays sound ``0x21`` and survives a death rebuild.
"""

from __future__ import annotations

import dataclasses
from pathlib import Path

from lomax_modern.engine import Input, load_level, new_game_state
from lomax_modern.engine.entities import REVIVE_SLACK_BELOW_PX, Player
from lomax_modern.engine.level import PlacedSprite
from lomax_modern.engine.render import revive_draw_sprites
from lomax_modern.engine.run import checkpoint_report
from lomax_modern.engine.sound import SND_OK
from lomax_modern.engine.state import Snapshot, capture, restore
from tests.fixtures.synth import (
    build_container,
    cell_payload,
    gnmy_entries_payload,
    head_payload,
    map_payload,
    nmy_payload,
    ttab_payload,
)
from tests.unit.test_pit_death import finish_death

NAMES = ("Start", "Revive")
START, REVIVE = 0, 1
W, H = Player.width, Player.height


def _level(tmp_path: Path, entries):
    cells = [(0, 1 if y == 5 else 0) for y in range(6) for _ in range(40)]
    chunks = [
        ("WRLD", b"PS-X" + b"\0" * 4),
        ("NMY", nmy_payload([(name, 0) for name in NAMES], trailer=2)),
        ("PARA", b"\0" * 8),
        ("HEAD", head_payload(80, 12)),
        ("TTAB", ttab_payload([[0, 0, 0, 0, 0, 0, 0, 0]])),
        ("MAP", map_payload(80, 12, cells=cells)),
        ("GNMY", gnmy_entries_payload(entries)),
        ("MACR", b"\0" * 8),
        ("PAGE", b"\0" * 8),
        ("CELL", cell_payload([bytes(64)])),
        ("ANIM", b"\0" * 20),
        ("END", b""),
    ]
    path = tmp_path / "TEST.WLD"
    path.write_bytes(build_container(chunks, endian=">"))
    return load_level(path)


def _entry(kind: int, x: int, y: int):
    return (kind, x, y, 0x0000, (1,), None)


def _state(tmp_path: Path, *revives: tuple[int, int]):
    entries = [_entry(START, 64, 60)] + [_entry(REVIVE, x, y) for x, y in revives]
    return new_game_state(_level(tmp_path, entries))


def _hero_at(state, x: float, y: float) -> None:
    state.player.x, state.player.y = x, y


def _ok_sounds(state) -> list:
    return [s for s in state.sounds if s.id == SND_OK]


def test_touch_box_is_the_hero_box_with_20_px_slack_below(tmp_path: Path) -> None:
    assert REVIVE_SLACK_BELOW_PX == 20
    cases = [
        # (hero x, hero y, touched)  Revive at (200, 100)
        (200 - W // 2, 100 - H // 2, True),  # centred on the point
        (200.0, 100 - H // 2, True),  # left edge on the point: inside
        (200.0 - W + 1, 100 - H // 2, True),  # right edge one pixel past it
        (200.0 - W, 100 - H // 2, False),  # right edge exactly on the point: out
        (201.0, 100 - H // 2, False),  # one pixel right of the left edge
        (200 - W // 2, 100.0, True),  # box top on the point
        (200 - W // 2, 101.0, False),  # box top below the point
        (200 - W // 2, 100 - H - 20 + 1, True),  # 20 px slack: last pixel in
        (200 - W // 2, 100 - H - 20, False),  # 20 px slack: first pixel out
    ]
    for x, y, expected in cases:
        state = _state(tmp_path, (200, 100))
        _hero_at(state, x, y)
        state._touch_revives()
        assert (state.entities.touched_revive == 0) is expected, (x, y)
        assert len(_ok_sounds(state)) == (1 if expected else 0), (x, y)


def test_touch_plays_the_ok_sound_once_per_level_load(tmp_path: Path) -> None:
    state = _state(tmp_path, (200, 100))
    _hero_at(state, 195, 95)
    state._touch_revives()
    (event,) = _ok_sounds(state)
    assert (event.id, event.x, event.y) == (0x21, 200, 100)
    _hero_at(state, 0, 0)
    state._touch_revives()
    _hero_at(state, 195, 95)
    state._touch_revives()
    assert len(_ok_sounds(state)) == 1


def test_an_earlier_checkpoint_is_not_touched_again(tmp_path: Path) -> None:
    """The node bit is per Revive: walking back over the first one does nothing."""
    state = _state(tmp_path, (100, 100), (300, 100))
    _hero_at(state, 95, 95)
    state._touch_revives()
    _hero_at(state, 295, 95)
    state._touch_revives()
    assert state.entities.touched_revive == 1 and len(_ok_sounds(state)) == 2
    _hero_at(state, 95, 95)
    state._touch_revives()
    assert state.entities.touched_revive == 1  # respawn point is still the second
    assert len(_ok_sounds(state)) == 2
    assert state.entities.touched_revives == {0, 1}


def test_no_touch_while_a_death_is_in_progress(tmp_path: Path) -> None:
    state = _state(tmp_path, (200, 100))
    state.death_timer = 5  # 0x59C708 != 0
    _hero_at(state, 195, 95)
    state._touch_revives()
    assert state.entities.touched_revive is None and _ok_sounds(state) == []


def _pit_death(state) -> None:
    state.player.y = float(state.level.height_px)
    state._check_fail()
    finish_death(state)  # FIX-T: the pit starts the death sequence; play it to the respawn


def test_node_bit_survives_the_rebuild_and_respawn_is_at_the_point(tmp_path: Path) -> None:
    state = _state(tmp_path, (200, 100))
    _hero_at(state, 195, 95)
    state._touch_revives()
    _pit_death(state)
    assert state.lives == 2
    assert state.entities.touched_revives == {0} and state.entities.touched_revive == 0
    p = state.player
    assert (p.centre_x, p.y + p.height) == (200, 100)
    assert p.jump_straight is False  # state 0, no entry sequence again
    # standing at the point after the rebuild: no second sound
    state.tick(Input())
    assert len(_ok_sounds(state)) == 1


def test_a_death_before_touching_respawns_at_the_start_floor(tmp_path: Path) -> None:
    state = _state(tmp_path, (200, 100))
    _pit_death(state)
    assert state.entities.touched_revives == set()
    assert state.entities.touched_revive is None
    p = state.player
    assert p.centre_x == 64 and p.jump_straight is True  # the Start respawn
    assert _ok_sounds(state) == []


# --- drawing: EINS before, ZWEI after (all layers of both clips) -----------


def _layers(entry, n: int, slot0: int):
    return tuple(
        PlacedSprite(entry, 10 * i, 5, 4, 4, (1,) * 16, slot0 + i) for i in range(n)
    )


def _with_poses(level):
    entry = next(e for e in level.gnmy if e.name == "Revive")
    eins, zwei = _layers(entry, 3, 5), _layers(entry, 4, 6)
    other = PlacedSprite(level.gnmy[0], 0, 0, 1, 1, (1,), None)
    level = dataclasses.replace(
        level,
        placed_sprites=(other, *eins),
        revive_poses={0: {"EINS": eins, "ZWEI": zwei}},
    )
    return level, eins, zwei, other


def test_untouched_checkpoint_draws_every_eins_layer(tmp_path: Path) -> None:
    state = _state(tmp_path, (200, 100))
    level, eins, _zwei, other = _with_poses(state.level)
    assert revive_draw_sprites(level, state, level.placed_sprites) == (other, *eins)


def test_touched_checkpoint_draws_every_zwei_layer_and_keeps_them_after_a_death(
    tmp_path: Path,
) -> None:
    state = _state(tmp_path, (200, 100))
    level, eins, zwei, other = _with_poses(state.level)
    _hero_at(state, 195, 95)
    state._touch_revives()
    out = revive_draw_sprites(level, state, level.placed_sprites)
    assert list(out) == [other, *zwei]  # four layers, each with its own palette slot
    assert [s.palette_slot for s in out[1:]] == [6, 7, 8, 9]
    assert not set(map(id, eins)) & set(map(id, out))
    _pit_death(state)
    assert list(revive_draw_sprites(level, state, level.placed_sprites)) == [other, *zwei]


def test_a_checkpoint_without_resolved_poses_keeps_the_static_sprite(tmp_path: Path) -> None:
    state = _state(tmp_path, (200, 100))
    _hero_at(state, 195, 95)
    state._touch_revives()
    sprites = state.level.placed_sprites
    assert revive_draw_sprites(state.level, state, sprites) is sprites


# --- snapshot ---------------------------------------------------------------


def test_snapshot_carries_the_touched_bits(tmp_path: Path) -> None:
    state = _state(tmp_path, (100, 100), (300, 100))
    _hero_at(state, 95, 95)
    state._touch_revives()
    _hero_at(state, 295, 95)
    state._touch_revives()
    snap = capture(state)
    assert snap.touched_revives == (0, 1)
    assert Snapshot.from_dict(snap.to_dict()) == snap
    state.entities.touched_revives = set()
    state.entities.touched_revive = None
    restore(state, snap)
    assert state.entities.touched_revives == {0, 1} and state.entities.touched_revive == 1


def test_old_snapshot_without_the_bits_loads_with_defaults(tmp_path: Path) -> None:
    old = {
        "world": "TEST", "playfield": 0, "tick": 0, "complete": False, "x": 0.0,
        "y": 0.0, "vx": 0.0, "vy": 0.0, "on_ground": False, "collected": [],
        "touched_revive": 0,
    }
    snap = Snapshot.from_dict(old)
    assert snap.touched_revives == ()
    state = _state(tmp_path, (200, 100))
    restore(state, snap)
    assert state.entities.touched_revives == {0}  # the old single index is a touched node


# --- slice report -----------------------------------------------------------


def test_checkpoint_report_line(tmp_path: Path) -> None:
    state = _state(tmp_path, (200, 100))
    assert checkpoint_report(state) == "checkpoint: none touched (1 Revive placed)"
    _hero_at(state, 195, 95)
    state.tick_count = 42
    state._touch_revives()
    assert checkpoint_report(state) == "checkpoint: touched at tick 42, respawn at (200, 100)"
    bare = new_game_state(_level(tmp_path, [_entry(START, 64, 60)]))
    assert checkpoint_report(bare) == ""
