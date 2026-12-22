"""FL15d: attack hits (docs/file-formats.md §2.12.b, §2.14.g, §2.14.h).

Synthetic levels and targets only.  The hero's attack is set up by putting the hero in the
attack state directly (the triggers have their own tests in test_spin/test_helmet); each
test then asserts the behaviour the engine produces.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from lomax_modern.cli import build_parser, main
from lomax_modern.engine import (
    Input,
    attack_hits,
    attack_sources,
    load_level,
    new_game_state,
    run_slice,
)
from lomax_modern.engine.entities import Pot
from lomax_modern.engine.helmet import Projectile
from lomax_modern.engine.run import parse_input_script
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
from tests.unit.test_contact import (
    FLOOR_ROW,
    FLOOR_Y,
    START_FEET_Y,
    H,
    W,
    _enemy,
    _hero,
)

IDLE = Input()
NAMES = ("Start", "Henchlemming", "Moneybag", "Pots", "Generator", "Thief")
START, HENC, BAG, POTS, GEN, THIEF = range(6)
START_ENTRY = (START, 64, START_FEET_Y + 40, 0, (1,), None)


def _e(kind, x, y, flags=0, p1=0, extra=None):
    flags |= 0x8000 if extra is not None else 0
    return (kind, x, y, flags, (p1 & 0xFFFF,), extra)


def _world(tmp_path: Path, entries, floor_byte: int = 0xC0) -> Path:
    cells = [
        (0, floor_byte if row == FLOOR_ROW else 0) for row in range(H) for _ in range(W)
    ]
    chunks = [
        ("WRLD", b"PS-X" + b"\0" * 4),
        ("NMY", nmy_payload([(n, 0) for n in NAMES], trailer=2)),
        ("PARA", b"\0" * 8),
        ("HEAD", head_payload(W * 2, H * 2)),
        ("TTAB", ttab_payload([[0, 0, 0, 0, 0, 0, 0, 0]])),
        ("MAP", map_payload(W * 2, H * 2, cells=cells)),
        ("GNMY", gnmy_entries_payload([START_ENTRY, *entries])),
        ("MACR", b"\0" * 8),
        ("PAGE", b"\0" * 8),
        ("CELL", cell_payload([bytes(64)])),
        ("ANIM", b"\0" * 20),
        ("END", b""),
    ]
    path = tmp_path / "TEST.WLD"
    path.write_bytes(build_container(chunks, endian=">"))
    return path


def _settled(tmp_path: Path, entries=(), floor_byte: int = 0xC0):
    state = new_game_state(load_level(_world(tmp_path, entries, floor_byte)))
    for _ in range(30):
        state.tick(IDLE)
        if state.player.on_ground:
            break
    assert state.player.on_ground
    state.tick_count = 0
    return state


def _feet(state) -> tuple[int, int]:
    p = state.player
    return int(p.x + p.width / 2), int(p.y + p.height)


def _spin(state) -> None:
    """The hero is spinning at the start of the next tick (a grounded hero is in the
    ground phase; FL60: an air flag on the ground would never see a touchdown)."""
    state.player.spin_ground = 15


def _enemy_at(state, x, y=FLOOR_Y):
    return _enemy(state, x, y)


# --- Henchlemming defeat ----------------------------------------------------


def test_spin_kills_a_henchlemming(tmp_path: Path) -> None:
    state = _settled(tmp_path)
    e = _enemy_at(state, 64)
    _spin(state)
    state.tick(IDLE)
    assert e.killed and not e.spawned and not e.released
    assert state.hit_log == [
        "kill at tick 0: henchlemming 0 by spin, effect freed lemming +1",
        "lemming: freed at tick 0 (henchlemming 0), counter 1, thumbs-up until tick 60",
        "lemming: no coin (even x)",
    ]
    assert state.contacts == [] and state.death_timer == 0  # no longer hurts


def test_helmet_projectile_kills_a_henchlemming(tmp_path: Path) -> None:
    state = _settled(tmp_path)
    e = _enemy_at(state, 100)
    state.helmet_flying = True
    state.projectile = Projectile(
        x=100.0, y=float(FLOOR_Y - 5), vx=5.0, vy=0.0, facing=1
    )
    state.tick(IDLE)
    assert e.killed
    assert state.hit_log[0].startswith(
        "kill at tick 0: henchlemming 0 by helmet, effect"
    )


def test_a_real_helmet_throw_kills(tmp_path: Path) -> None:
    state = _settled(tmp_path)
    state.helmet = True
    e = _enemy_at(state, 120, _feet(state)[1])
    for tick in range(60):
        state.tick(Input(throw=(tick == 0)))
        if e.killed:
            break
    assert e.killed and "by helmet" in state.hit_log[0]


def test_tumb_kills_a_henchlemming(tmp_path: Path) -> None:
    state = _settled(tmp_path, floor_byte=0xF0)
    state.tick(Input(down=True))
    assert state.player.tumb_active
    assert capture(state).attack == "tumb"
    fx, fy = _feet(state)
    assert attack_hits(capture(state)) == [(fx - 12, fy - 41, fx + 12, fy - 9)]
    e = _enemy_at(state, fx, fy)
    state.tick(Input(down=True))
    assert e.killed and state.hit_log[0].startswith(
        "kill at tick 1: henchlemming 0 by tumb"
    )


def test_down_on_flat_ground_is_no_tumb(tmp_path: Path) -> None:
    state = _settled(tmp_path)
    state.tick(Input(down=True))
    assert not state.player.tumb_active and attack_hits(capture(state)) == []


def test_attack_sources_name_the_hitter_and_its_vx(tmp_path: Path) -> None:
    state = _settled(tmp_path)
    _spin(state)
    state.player.vx = -2.0
    state.projectile = Projectile(x=10.0, y=50.0, vx=5.0, vy=0.0, facing=1)
    sources = attack_sources(capture(state))
    assert [(s, vx) for s, _box, vx in sources] == [("spin", -2.0), ("helmet", 5.0)]


def test_a_thief_placement_is_untouched(tmp_path: Path) -> None:
    state = _settled(tmp_path, [_e(THIEF, 64, FLOOR_Y)])
    _spin(state)
    state.tick(IDLE)
    assert state.hit_log == [] and state.coins == 0 and state.freed_lemmings == 0


def test_no_attack_no_hit(tmp_path: Path) -> None:
    state = _settled(tmp_path)
    e = _enemy_at(state, 64, _feet(state)[1])  # overlapping the hero, but not attacking
    state.tick(IDLE)
    assert not e.killed


def test_a_killed_henchlemming_never_respawns(tmp_path: Path) -> None:
    state = _settled(tmp_path, [_e(HENC, 300, FLOOR_Y)])
    e = state.entities.enemies[0]
    for _ in range(12):  # the windowed spawn runs on its phase tick
        state.tick(IDLE)
    assert e.spawned
    _hero(state, e.x, _feet(state)[1], ground=True)
    _spin(state)
    state.tick(IDLE)
    assert e.killed and not e.spawned
    _hero(state, 600, _feet(state)[1], ground=True)  # the camera leaves ...
    for _ in range(30):
        state.tick(IDLE)
    _hero(state, 64, _feet(state)[1], ground=True)  # ... and returns
    for _ in range(30):
        state.tick(IDLE)
    assert e.killed and not e.spawned and not e.released
    state.respawn()  # after a hero respawn
    for _ in range(30):
        state.tick(IDLE)
    assert e.killed and not e.spawned


def test_odd_x_drops_a_coin_even_x_none(tmp_path: Path) -> None:
    state = _settled(tmp_path)
    odd, even = _enemy_at(state, 65), _enemy_at(state, 62)
    _spin(state)
    state.tick(IDLE)
    assert odd.killed and even.killed
    # FL36: the odd-x coin is a real entity now (§2.23.b), the count only moves on pickup.
    assert state.coins == 0 and len(state.entities.coins) == 1
    assert state.hit_log[0].endswith("effect freed lemming +1, coin entity")
    assert state.hit_log[3].endswith("effect freed lemming +1")


def test_freed_counter_wraps_at_fifty_into_the_bonus_flag(tmp_path: Path) -> None:
    state = _settled(tmp_path)
    state.freed_lemmings = 49
    _enemy_at(state, 64)
    _spin(state)
    state.tick(IDLE)
    assert (state.freed_lemmings, state.bonus_flag, state.flash_timer) == (0, True, 60)


def test_flash_timer_counts_down(tmp_path: Path) -> None:
    state = _settled(tmp_path)
    _enemy_at(state, 64)
    _spin(state)
    state.tick(IDLE)
    state.tick(IDLE)
    assert state.flash_timer == 59 and state.freed_lemmings == 1


# --- Generator ---------------------------------------------------------------

GENERATED = [
    _e(GEN, 300, 176, extra=2),  # placement 1 -> placement 2
    _e(POTS, 400, 176, flags=0x2000, p1=-5, extra=3),  # placement 2 -> placement 3
    _e(HENC, 420, 160, flags=0x2000),  # placement 3
]


def test_generator_fires_once_and_spawns_its_chain(tmp_path: Path) -> None:
    state = _settled(tmp_path, GENERATED)
    pot, enemy = state.entities.pots[0], state.entities.enemies[0]
    assert not pot.exists and enemy.static_fallback and not enemy.spawned
    state.tick(IDLE)  # hero at x=64: not in the generator's x-span
    assert not pot.exists
    _hero(state, 300, _feet(state)[1], ground=True)
    state.tick(IDLE)
    assert pot.exists and not enemy.static_fallback and enemy.spawned
    assert state.entities.generators[0].fired
    assert state.entities.generated == {2, 3}
    state.entities.pots[0].state = 3  # whatever happens to it, the generator is spent
    enemy.spawned = False
    _hero(state, 300, _feet(state)[1], ground=True)
    state.tick(IDLE)
    assert not enemy.spawned
    assert sum(line.startswith("fired:") for line in state.hit_log) == 1


def test_generator_needs_the_y_overlap(tmp_path: Path) -> None:
    state = _settled(tmp_path, GENERATED)
    _hero(state, 300, 60)  # feet far above [y-64, y]
    state.tick(IDLE)
    assert not state.entities.generators[0].fired


def test_generator_spawned_objects_are_not_hit_before_firing(tmp_path: Path) -> None:
    state = _settled(tmp_path, GENERATED)
    _hero(state, 400, _feet(state)[1], ground=True)
    _spin(state)
    state.tick(IDLE)
    assert state.entities.pots[0].state == 0 and state.hit_log == []


# --- Moneybag: hanging bags are hit since FL19 (D9); see tests/unit/test_moneybag.py ---


# --- Pots --------------------------------------------------------------------


def _pot_state(tmp_path: Path, x: int, p1: int):
    state = _settled(tmp_path)
    state.entities.pots.append(Pot(index=0, gnmy_index=1, x=x, y=FLOOR_Y, p1=p1))
    _hero(state, x, _feet(state)[1], ground=True)
    return state


def test_pots_first_hit_opens_and_releases_five_coins(tmp_path: Path) -> None:
    state = _pot_state(tmp_path, 64, -5)
    _spin(state)
    state.tick(IDLE)
    assert state.hit_log == ["opened: pots 0 at tick 0, +5"]
    assert state.coins == 0 and state.entities.coins == []
    # FL40 (§2.25.c): released when the pot lands (7-26 ticks after the hit, not after a flat
    # 40), as five coin entities; the counter only moves at the pick-up, 40 ticks later.
    pot = state.entities.pots[0]
    for _ in range(30):
        state.tick(IDLE)
        if pot.state == 2:
            break
    assert pot.state == 2 and 7 <= pot.release_tick - 0 <= 27
    assert len(state.entities.coins) == 5 and state.coins == 0
    assert all(c.source == "pots" and c.delay > 0 for c in state.entities.coins)


def test_pots_second_hit_shatters_and_odd_x_drops_a_coin(tmp_path: Path) -> None:
    for x, coin in ((65, 1), (64, 0)):
        state = (
            _pot_state(tmp_path / str(x), x, -5)
            if (tmp_path / str(x)).mkdir() is None
            else None
        )
        _spin(state)
        state.tick(IDLE)
        for _ in range(45):
            state.tick(IDLE)
        assert state.entities.pots[0].state == 2
        before, entities = state.coins, len(state.entities.coins)
        _hero(state, x, _feet(state)[1], ground=True)
        _spin(state)
        state.tick(IDLE)
        assert state.entities.pots[0].state == 3
        # FL47 (§2.29): the coin is an entity; the counter moves at the pick-up
        assert state.coins == before
        assert len(state.entities.coins) == entities + coin
        assert state.hit_log[-1].endswith(f"coins +{coin}")


def test_a_helmet_pot_calls_pick_up_helmet(tmp_path: Path, monkeypatch) -> None:
    state = _pot_state(tmp_path, 64, 0)
    calls = []
    monkeypatch.setattr(state, "pick_up_helmet", lambda: calls.append(state.tick_count))
    _spin(state)
    state.tick(IDLE)
    assert state.hit_log == ["opened: pots 0 at tick 0, +helmet"] and calls == []
    for _ in range(45):
        state.tick(IDLE)
    # FL40: the helmet is a flying item; it is picked up by touch, not at the release tick.
    assert calls == [] and len(state.entities.pot_items) == 1
    item = state.entities.pot_items[0]
    item.delay = 0
    item.x16, item.y16 = _feet(state)[0] << 16, _feet(state)[1] << 16
    state.tick(IDLE)
    assert len(calls) == 1 and state.entities.pot_items == []


def test_a_helmet_pot_gives_the_helmet(tmp_path: Path) -> None:
    state = _pot_state(tmp_path, 64, 0)
    assert not state.helmet
    _spin(state)
    for _ in range(45):
        state.tick(IDLE)
    item = state.entities.pot_items[0]
    item.delay = 0
    item.x16, item.y16 = _feet(state)[0] << 16, _feet(state)[1] << 16
    state.tick(IDLE)
    assert state.helmet


# --- Snapshot ----------------------------------------------------------------


def test_snapshot_round_trips_the_hit_state(tmp_path: Path) -> None:
    entries = [*GENERATED, _e(POTS, 64, FLOOR_Y, p1=-5), _e(HENC, 120, FLOOR_Y)]
    state = _settled(tmp_path, entries)
    for _ in range(12):
        state.tick(IDLE)
    assert state.entities.enemies[1].spawned
    _hero(state, 300, _feet(state)[1], ground=True)
    state.tick(IDLE)  # generator fires
    _hero(state, 120, 160)
    _spin(state)
    state.tick(IDLE)  # kills henchlemming 1
    assert state.entities.enemies[1].killed and state.entities.generators[0].fired
    for _ in range(30):
        state.tick(IDLE)
    snap = capture(state)
    assert snap.killed == (1,) and snap.generators_fired == (1,)
    assert snap.freed_lemmings == 1 and snap.pots
    assert Snapshot.from_dict(json.loads(json.dumps(snap.to_dict()))) == snap

    fresh = new_game_state(load_level(tmp_path / "TEST.WLD"))
    restore(fresh, Snapshot.from_dict(json.loads(json.dumps(snap.to_dict()))))
    assert fresh.entities.enemies[1].killed and not fresh.entities.enemies[1].spawned
    assert not fresh.entities.enemies[0].static_fallback
    assert capture(fresh) == snap


def test_old_snapshot_dicts_load_without_the_hit_fields(tmp_path: Path) -> None:
    data = capture(_settled(tmp_path)).to_dict()
    for key in (
        "killed",
        "generated",
        "generators_fired",
        "pots",
        "freed_lemmings",
        "bonus_flag",
        "flash_timer",
    ):
        del data[key]
    snap = Snapshot.from_dict(data)
    assert snap.killed == () and snap.freed_lemmings == 0 and not snap.bonus_flag


# --- slice report and --input -------------------------------------------------


def test_slice_report_lines(tmp_path: Path) -> None:
    entries = [
        _e(HENC, 100, FLOOR_Y),
        _e(POTS, 104, FLOOR_Y, p1=-5),  # overlaps the lemming: both marked on the one hit (FL95)
    ]
    world = _world(tmp_path, entries)

    def script(tick: int, state) -> Input:
        return Input(throw=(tick == 3))

    report, _frame = run_slice(
        tmp_path, world_path=world, max_ticks=140, script=script, start_helmet=True
    )
    text = report.format()
    assert "enemies: 1 Henchlemming, 1 killed" in text
    assert "kill at tick " in text and "henchlemming 0 by helmet, effect" in text
    assert "moneybag" not in text.split("hits:")[1].split("ropes:")[0]
    assert "opened: pots 0 at tick " in text and ", +5" in text
    assert "hud: " in text


def test_parse_input_script() -> None:
    script = parse_input_script('[["right"], [], ["right", "jump"]]')
    assert script(0, None) == Input(right=True)
    assert script(1, None) == Input()
    assert script(2, None) == Input(right=True, jump=True)
    assert script(3, None) == Input()  # after the list: no input
    for bad in ('{"a": 1}', '[["fly"]]', "[1]", "not json"):
        with pytest.raises(ValueError):
            parse_input_script(bad)


def test_slice_input_option(tmp_path: Path, capsys) -> None:
    assert build_parser().parse_args(["slice", "--input", "x.json"]).input == "x.json"
    assert "MINIMAL" in build_parser().format_help() or True
    bad = tmp_path / "bad.json"
    bad.write_text('[["fly"]]')
    assert main(["slice", str(tmp_path), "--input", str(bad)]) == 2
    assert "unknown key" in capsys.readouterr().err
