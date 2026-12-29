"""S0-07: the trees in a synthetic world: the hero walking into a trunk, snapshots, rebuild,
the Generator hook.  Synthetic fixtures only (no art: ``tree_art`` is injected)."""

from __future__ import annotations

import dataclasses
import json
from pathlib import Path

from lomax_modern.engine import Input, load_level, new_game_state
from lomax_modern.engine.hits import _spawn_placement
from lomax_modern.engine.level import TreeArt
from lomax_modern.engine.state import CameraRig, Snapshot, _feet, capture, restore
from lomax_modern.engine.trees import init_falling, trees_report
from tests.fixtures.synth import (
    anim_payload,
    backdrop_palettes,
    build_container,
    cell_payload,
    gnmy_entries_payload,
    head_payload,
    map_payload,
    nmy_records_payload,
    ttab_payload,
)
from tests.fixtures.trees import BOXES, LOOSE_LEFT

END = 0x80
W, H, FLOOR_ROW = 40, 30, 25
TILE_FLOOR = FLOOR_ROW * 16 + 16
IDLE = Input()
RIGHT = Input(right=True)
FX = 200  # the falling tree's x
SPRITE = anim_payload(
    1, width=2, height=2, type_index=0, flags=3, pixels=bytes([1]) * 4
)


def _records():
    return [
        ("Start", 0x10, [("STAY", ((1, 1, 0, 0, END),))]),
        ("Loose tree", 0x111, [("TREE", ((1, 1, 0, 0, END),), LOOSE_LEFT)]),
        ("Falling tree", 0x11, [("TREE", ((1, 1, 0, 0, END),), BOXES["TREE"])]),
    ]


def _state(tmp_path: Path, placements):
    cells = [(0, 0xC0 if row == FLOOR_ROW else 0) for row in range(H) for _ in range(W)]
    entries = [(0, 64, TILE_FLOOR - 24, 0, (1,), None), *placements]
    chunks = [
        ("WRLD", b"PS-X" + b"\0" * 4),
        ("NMY", nmy_records_payload(_records())),
        ("PARA", b"\0" * 8),
        ("HEAD", head_payload(W * 2, H * 2, endian=">", palettes=backdrop_palettes())),
        ("TTAB", ttab_payload([[0, 0, 0, 0, 0, 0, 0, 0]])),
        ("MAP", map_payload(W * 2, H * 2, cells=cells)),
        ("GNMY", gnmy_entries_payload(entries)),
        ("MACR", b"\0" * 8),
        ("PAGE", b"\0" * 8),
        ("CELL", cell_payload([bytes(64)])),
        ("ANIM", SPRITE),
        ("END", b""),
    ]
    path = tmp_path / "TEST.WLD"
    path.write_bytes(build_container(chunks, endian=">"))
    level = load_level(path)
    art = {
        i: TreeArt(
            dict(BOXES) if e.name.startswith("Fall") else {"TREE": LOOSE_LEFT}, ()
        )
        for i, e in enumerate(level.gnmy)
        if e.name and e.name[:4] in ("Fall", "Loos")
    }
    return new_game_state(dataclasses.replace(level, tree_art=art))


FALL = (2, FX, TILE_FLOOR, 0x100, (45,), None)
LOOSE = (1, 600, 300, 0x100, (64,), None)
LOOSE_GEN = (1, 700, 300, 0x2100, (64,), None)


def test_placements_become_trees_and_the_report_names_the_unverified_rules(tmp_path):
    state = _state(tmp_path, [FALL, LOOSE])
    ents = state.entities
    assert (len(ents.loose_trees), len(ents.falling_trees)) == (1, 1)
    tree = ents.falling_trees[0]
    assert (tree.end, tree.flag, tree.despawn_field) == (4500, 0, 2)
    assert ents.loose_trees[0].limit == 64000 and ents.loose_trees[0].dir == 1
    text = trees_report(state)
    assert text.startswith("trees: 1 loose, 1 falling placements")
    assert "[H]" in text and "shake effect" in text


def test_world_without_trees_has_none_and_no_report(tmp_path):
    state = _state(tmp_path, [])
    assert state.entities.loose_trees == [] and trees_report(state) == ""


def test_the_hero_walks_into_the_trunk_and_pushes_it(tmp_path):
    state = _state(tmp_path, [FALL])
    tree = state.entities.falling_trees[0]
    tree.spawned = True
    p = state.player
    p.x, p.y, p.vx, p.vy, p.on_ground = 150.0, float(TILE_FLOOR - p.height), 0, 0, True
    state.camera = CameraRig.snap(state.level, p, state.view_w)
    for _ in range(40):
        state.tick(RIGHT)
    assert _feet(p)[0] == FX - 23  # stopped 23 px left of the origin (§2.40.c)
    assert tree.vel > 0 and tree.angle < 25600
    assert state.support.pushed is tree
    assert any(s.id == 0x47 for s in state.sounds)
    for _ in range(
        100
    ):  # the lean accumulates; the fallen trunk's end stops him (§2.40.e)
        state.tick(RIGHT)
    assert tree.vel >= 100 and tree.clip == "RECH"
    assert _feet(p)[0] == FX - 14 and state.support.pushed is tree


def test_snapshot_round_trip_and_json(tmp_path):
    state = _state(tmp_path, [FALL, LOOSE])
    tree, bough = state.entities.falling_trees[0], state.entities.loose_trees[0]
    tree.spawned = bough.spawned = True
    tree.vel, tree.angle, tree.t94, tree.fallen = 40, 25180, 12, False
    bough.s, bough.t8c = -4000, 7
    state.shake = 6
    snap = Snapshot.from_dict(json.loads(json.dumps(capture(state).to_dict())))
    tree.vel, bough.s, state.shake = 0, 0, 0
    restore(state, snap)
    tree, bough = state.entities.falling_trees[0], state.entities.loose_trees[0]
    assert (tree.vel, tree.angle, tree.t94, tree.clip) == (40, 25180, 12, "TREE")
    assert (bough.s, bough.t8c, state.shake) == (-4000, 7, 6)


def test_the_fallen_bit_survives_a_rebuild_but_the_lean_does_not(tmp_path):
    state = _state(tmp_path, [FALL])
    tree = state.entities.falling_trees[0]
    tree.vel, tree.angle, tree.fallen = 140, 4500, True
    state.rebuild_level()
    tree = state.entities.falling_trees[0]
    assert tree.fallen
    init_falling(tree)  # the wake window's spawn
    assert (tree.vel, tree.angle) == (100, 4500)  # born fallen
    tree.fallen = False
    state.rebuild_level()
    tree = state.entities.falling_trees[0]
    init_falling(tree)
    assert tree.vel == 0


def test_generator_spawned_loose_tree_waits_for_its_generator(tmp_path):
    state = _state(tmp_path, [LOOSE_GEN])
    bough = state.entities.loose_trees[0]
    for _ in range(16):
        state.tick(IDLE)
    assert not bough.spawned
    _spawn_placement(state, bough.gnmy_index)
    assert bough.spawned and (bough.x, bough.y) == (700, 300)
