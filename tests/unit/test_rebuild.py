"""FL49: the level rebuild after a lost life (docs/file-formats.md §2.31).

Synthetic levels only.  One known answer per object kind of §2.31.c / §2.31.g.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from lomax_modern.engine import Input, load_level, new_game_state, run_slice
from lomax_modern.engine.boom import BoomBurst
from lomax_modern.engine.confetti import DeathBurst
from lomax_modern.engine.entities import Lid
from lomax_modern.engine.helmet import Projectile
from lomax_modern.engine.lemming import Corpse, FreedLemming, SparkleBlock
from lomax_modern.engine.moneybag import Coin
from lomax_modern.engine.pot_items import PotItem
from lomax_modern.engine.rock import RockBurst
from lomax_modern.engine.state import GameState, Snapshot, capture, restore
from tests.fixtures.synth import (
    build_container,
    cell_payload,
    gnmy_entries_payload,
    head_payload,
    map_payload,
    nmy_payload,
    ttab_payload,
)
from tests.unit.test_contact import FLOOR_ROW, FLOOR_Y, START_FEET_Y, H, W, _hero
from tests.unit.test_pit_death import finish_death

IDLE = Input()
NAMES = (
    "Start",
    "Henchlemming",
    "Moneybag",
    "Pots",
    "Generator",
    "Rope",
    "Jumppad",
    "Lorock",
    "Revive",
)
START, HENC, BAG, POTS, GEN, ROPE, PAD, LOROCK, REVIVE = range(9)


def _e(kind, x, y, flags=0, p1=0, extra=None):
    flags |= 0x8000 if extra is not None else 0
    return (kind, x, y, flags, (p1 & 0xFFFF,), extra)


# Placement indices (0 is the Start): the Generator 1 chains pot 2 -> enemy 3.
ENTRIES = [
    _e(GEN, 300, 176, extra=2),
    _e(POTS, 400, FLOOR_Y, flags=0x2000, p1=0, extra=3),
    _e(HENC, 420, FLOOR_Y, flags=0x2000),
    _e(HENC, 500, FLOOR_Y),
    _e(POTS, 200, FLOOR_Y, p1=-5),
    _e(BAG, 560, 60),
    _e(ROPE, 600, 60, p1=60),
    _e(PAD, 620, FLOOR_Y),
    _e(LOROCK, 630, FLOOR_Y),
]


def _world(tmp_path: Path, entries) -> Path:
    cells = [(0, 0xC0 if row == FLOOR_ROW else 0) for row in range(H) for _ in range(W)]
    start = (START, 64, START_FEET_Y + 40, 0, (1,), None)
    gnmy = gnmy_entries_payload([start, *entries])
    gnmy += b"\0" * (-len(gnmy) % 4)
    chunks = [
        ("WRLD", b"PS-X" + b"\0" * 4),
        ("NMY", nmy_payload([(n, 0) for n in NAMES], trailer=2)),
        ("PARA", b"\0" * 8),
        ("HEAD", head_payload(W * 2, H * 2)),
        ("TTAB", ttab_payload([[0, 0, 0, 0, 0, 0, 0, 0]])),
        ("MAP", map_payload(W * 2, H * 2, cells=cells)),
        ("GNMY", gnmy),
        ("MACR", b"\0" * 8),
        ("PAGE", b"\0" * 8),
        ("CELL", cell_payload([bytes(64)])),
        ("ANIM", b"\0" * 20),
        ("END", b""),
    ]
    path = tmp_path / "TEST.WLD"
    path.write_bytes(build_container(chunks, endian=">"))
    return path


def _state(tmp_path: Path, entries=ENTRIES) -> GameState:
    state = new_game_state(load_level(_world(tmp_path, entries)))
    for _ in range(30):
        state.tick(IDLE)
        if state.player.on_ground:
            break
    assert state.player.on_ground
    return state


def _fire_generator(state: GameState) -> None:
    _hero(state, 300, int(state.player.y + state.player.height), ground=True)
    state.tick(IDLE)
    assert state.entities.generators[0].fired


def _pit_death(state: GameState) -> None:
    state.player.y = float(state.level.height_px)
    state._check_fail()
    finish_death(state)  # FIX-T: the pit starts the death sequence; play it to the respawn


def test_pot_is_closed_again_with_its_content(tmp_path: Path) -> None:
    state = _state(tmp_path)
    pot = state.entities.pots[1]
    pot.state, pot.timer, pot.hop_started = 3, 7, True
    _pit_death(state)
    fresh = state.entities.pots[1]
    assert fresh is not pot  # fails if the pot re-creation is skipped
    assert (fresh.exists, fresh.state, fresh.timer, fresh.p1) == (True, 0, 0, -5)
    assert not fresh.hop_started


def test_generator_is_re_armed_and_its_children_are_absent(tmp_path: Path) -> None:
    state = _state(tmp_path)
    _fire_generator(state)
    assert state.entities.pots[0].exists and state.entities.enemies[0].spawned
    state.entities.pots[0].state = 2
    _pit_death(state)
    ents = state.entities
    assert not ents.generators[0].fired and ents.generated == set()
    assert not ents.pots[0].exists
    assert ents.enemies[0].static_fallback and not ents.enemies[0].spawned
    _fire_generator(state)
    assert (ents.pots[0].exists, ents.pots[0].state, ents.pots[0].p1) == (True, 0, 0)
    assert ents.enemies[0].spawned


def test_moneybag_hangs_again_and_its_coins_are_gone(tmp_path: Path) -> None:
    state = _state(tmp_path)
    bag = state.entities.moneybags[0]
    hanging = (bag.state, bag.x16, bag.y16, bag.bursts)
    bag.state, bag.y16, bag.bursts = bag.state + 1, bag.y16 + (50 << 16), 2
    state.entities.coins = [Coin(0, 0, 0, 0, 0, "bags") for _ in range(3)]
    state.coins = 7
    _pit_death(state)
    fresh = state.entities.moneybags[0]
    assert (fresh.state, fresh.x16, fresh.y16, fresh.bursts) == hanging
    assert state.entities.coins == [] and state.coins == 7


def test_enemy_is_alive_at_its_placement(tmp_path: Path) -> None:
    state = _state(tmp_path)
    enemy = state.entities.enemies[1]
    enemy.killed, enemy.hops, enemy.x = True, 4, 100
    state.freed_lemmings = 1
    _pit_death(state)
    fresh = state.entities.enemies[1]
    assert (fresh.killed, fresh.spawned, fresh.hops) == (False, False, 0)
    assert (fresh.x, fresh.y) == (500, FLOOR_Y)
    assert state.freed_lemmings == 1


def test_rope_jumppad_lorock_and_critters_are_new(tmp_path: Path) -> None:
    state = _state(tmp_path)
    ents = state.entities
    rope, pad, lorock = ents.ropes[0], ents.jumppads[0], ents.lorocks[0]
    critters = state.critters
    critters.rng.state = 1234
    rope.delay, pad.touches = 9, 3
    _pit_death(state)
    assert ents.ropes[0] is not rope and ents.ropes[0].delay == 0
    assert ents.jumppads[0] is not pad and ents.jumppads[0].touches == 0
    assert ents.lorocks[0] is not lorock
    assert state.critters is not critters and state.critters.rng.state == 1234


def test_children_are_cleared_and_counted(tmp_path: Path) -> None:
    state = _state(tmp_path)
    ents = state.entities
    ents.coins = [Coin(0, 0, 0, 0, 0, "bags")] * 2
    ents.lids = [Lid(0, 0, 0, 0)]
    ents.pot_items = [PotItem("HELM", 0, 0, 0, 0, 0, 0, 0, 0)]
    state.freed = [FreedLemming(0, 0, 0, 0, False, 0, 0, "WALK", 0, False, 0)]
    state.lemming_fx.corpses = [Corpse(0, 0, 0)]
    state.lemming_fx.blocks = [SparkleBlock([[0], [0]])]
    state.lemming_fx.rng.state = 99
    state.rock_bursts = [RockBurst(line=0, particles=[[0]] * 3)]
    state.boom_bursts = [BoomBurst([[0]] * 4)]
    state.death_burst = DeathBurst.__new__(DeathBurst)
    state.projectile = Projectile.__new__(Projectile)
    _pit_death(state)
    assert (ents.coins, ents.lids, ents.pot_items, state.freed) == ([], [], [], [])
    assert (state.lemming_fx.corpses, state.lemming_fx.blocks) == ([], [])
    assert state.lemming_fx.rng.state == 99  # the stream is not re-seeded
    assert (state.rock_bursts, state.boom_bursts) == ([], [])
    assert state.death_burst is None and state.projectile is None
    # 2 coins + lid + item + freed + corpse + 2 sparkles + 3 rock + 4 boom + projectile
    assert state.rebuilds[-1][2] == 16


def test_hero_counters_persist_and_one_life_is_lost(tmp_path: Path) -> None:
    state = _state(tmp_path, [*ENTRIES, _e(REVIVE, 64, FLOOR_Y)])
    state.entities.touched_revive = 0
    state.coins, state.freed_lemmings, state.bonus_flag = 7, 3, True
    state.flash_timer, state.spare_helmet, state.weapon_select = 5, True, 4
    state.weapon_counts = [1, 0, 0, 0, 0, 0]
    state.coin_sources["bags"] = 7
    exits, revives = state.entities.exits, state.entities.revives
    _pit_death(state)
    assert state.lives == 2 and len(state.events) == 1 and len(state.rebuilds) == 1
    assert (state.coins, state.freed_lemmings, state.bonus_flag) == (7, 3, True)
    assert (state.flash_timer, state.spare_helmet, state.weapon_select) == (5, True, 4)
    assert state.weapon_counts == [1, 0, 0, 0, 0, 0]
    assert state.coin_sources["bags"] == 7
    assert state.entities.exits is exits and state.entities.revives is revives
    assert state.entities.touched_revive == 0
    p = state.player
    assert (p.centre_x, p.y + p.height) == (64, FLOOR_Y)


def test_worn_helmet_is_kept_and_a_flying_one_returns(tmp_path: Path) -> None:
    state = _state(tmp_path)
    state.helmet = True
    _pit_death(state)
    assert state.helmet
    state.helmet, state.helmet_flying = False, True
    state.projectile = Projectile.__new__(Projectile)
    _pit_death(state)
    assert state.helmet and not state.helmet_flying and state.projectile is None
    assert state.rebuilds[-1][2] == 1


def test_pit_death_during_a_knockback_ends_the_hurt_window(tmp_path: Path) -> None:
    state = _state(tmp_path)
    state.hurt_timer = 100
    state.player.y = float(state.level.height_px)
    state.tick(IDLE)
    assert state.death_timer == 300 and state.lives == 3  # FIX-T: the death plays first
    while state.death_timer:
        state.tick(IDLE)
    assert state.lives == 2 and state.hurt_timer == 0


def test_contact_death_rebuilds_at_tick_214(tmp_path: Path) -> None:
    state = _state(tmp_path)
    state.tick_count = 0
    enemy = state.entities.enemies[1]
    x, y = int(state.player.centre_x), int(state.player.y + state.player.height)
    enemy.place_x, enemy.place_y = x + 12, y
    for _ in range(8):  # the window spawn picks it up next to the hero
        state.tick(IDLE)
        if state.death_timer:
            break
    assert state.death_timer
    hit = state.tick_count - 1
    while state.death_timer:
        assert state.rebuilds == [] and state.entities.enemies[1] is enemy
        state.tick(IDLE)
    assert state.tick_count - 1 - hit == 214
    assert state.entities.enemies[1] is not enemy and state.lives == 2
    assert [r[0] for r in state.rebuilds] == [hit + 214]


def test_nothing_else_rebuilds(tmp_path: Path, monkeypatch) -> None:
    calls = []
    monkeypatch.setattr(GameState, "rebuild_level", lambda self: calls.append(1))
    state = _state(tmp_path)
    snapshot = capture(state)
    restore(state, snapshot)
    for _ in range(300):
        state.tick(IDLE)
    assert calls == []
    state.respawn()
    _pit_death(state)
    assert calls == [1, 1]


def test_game_over_pit_death_does_not_rebuild(tmp_path: Path) -> None:
    state = _state(tmp_path)
    state.lives = 1
    _pit_death(state)
    assert state.game_over and state.rebuilds == []


# --- one-time pots (§2.31.c; no L1 pot has placement flag bit 0) ------------------------


@pytest.mark.parametrize("p1, slot", [(2, 3), (3, 4), (4, 5), (5, 0), (6, 1), (7, 2)])
def test_one_time_weapon_pot(tmp_path: Path, p1: int, slot: int) -> None:
    state = _state(tmp_path, [_e(POTS, 200, FLOOR_Y, flags=1, p1=p1)])
    assert state.entities.pots[0].exists
    state.lives = 9
    state.weapon_counts[slot] = 1
    _pit_death(state)
    assert not state.entities.pots[0].exists
    _pit_death(state)  # the bit survives a second death
    assert not state.entities.pots[0].exists
    state.weapon_counts[slot] = 0
    _pit_death(state)
    assert state.entities.pots[0].exists


@pytest.mark.parametrize("held", ["helmet", "helmet_flying"])
def test_one_time_helmet_pot(tmp_path: Path, held: str) -> None:
    state = _state(tmp_path, [_e(POTS, 200, FLOOR_Y, flags=1, p1=0)])
    _pit_death(state)
    assert state.entities.pots[0].exists
    setattr(state, held, True)
    _pit_death(state)
    assert not state.entities.pots[0].exists


def test_one_time_generator_pot_is_withheld_when_the_generator_fires(
    tmp_path: Path,
) -> None:
    entries = [
        _e(GEN, 300, 176, extra=2),
        _e(POTS, 400, FLOOR_Y, flags=0x2001, p1=3),
    ]
    state = _state(tmp_path, entries)
    state.weapon_counts[4] = 1  # 0x4777D4
    _fire_generator(state)
    assert state.entities.pots[0].exists  # first creation: the bit is not set yet
    _pit_death(state)
    snapshot = Snapshot.from_dict(json.loads(json.dumps(capture(state).to_dict())))
    restored = _state(tmp_path, entries)
    restore(restored, snapshot)
    restored.weapon_counts[4] = 1
    _fire_generator(restored)
    assert not restored.entities.pots[0].exists and restored.rock_bursts == []


# --- snapshot and report ----------------------------------------------------------------


def test_snapshot_round_trip_after_a_rebuild(tmp_path: Path) -> None:
    state = _state(tmp_path)
    _fire_generator(state)
    state.coins = 4
    _pit_death(state)
    snapshot = capture(state)
    other = _state(tmp_path)
    restore(other, Snapshot.from_dict(json.loads(json.dumps(snapshot.to_dict()))))
    assert capture(other) == snapshot


def test_rebuild_counts(tmp_path: Path) -> None:
    state = _state(tmp_path)
    state.coins = 7
    _pit_death(state)
    # 1 enemy + 1 pot (the Generator-only ones are absent) + bag, generator, rope, pad, lorock
    assert state.rebuilds == [(state.tick_count, 7, 0, 7)]


def test_slice_report_line(tmp_path: Path) -> None:
    world = _world(tmp_path, [_e(HENC, 100, FLOOR_Y)])
    report, _frame = run_slice(
        tmp_path, world_path=world, max_ticks=400, script=lambda tick, state: IDLE
    )
    text = report.format()
    assert "respawn: rebuild at tick " in text
    assert ", 1 entities re-created, 0 children cleared, coins 0 kept" in text
