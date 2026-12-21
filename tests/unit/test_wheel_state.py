"""S0-18: the weapon wheel inside ``GameState.tick`` (§2.43.b–g).  Synthetic levels only."""

from __future__ import annotations

import math
from dataclasses import replace
from pathlib import Path

import pytest

from lomax_modern.engine import Input, load_level, new_game_state
from lomax_modern.engine.enemies import init_enemy
from lomax_modern.engine.entities import Henchlemming
from lomax_modern.engine.hud import _weapon_clip
from lomax_modern.engine.state import GameState, capture, restore, select_clip
from tests.fixtures.synth import (
    build_container,
    cell_payload,
    gnmy_entries_payload,
    head_payload,
    map_payload,
    nmy_payload,
    ttab_payload,
)

W, H, FLOOR_ROW = 40, 15, 10
SINE = tuple(round(16384 * math.sin(2 * math.pi * i / 1024)) for i in range(1024))
TAB = Input(select=True)
IDLE = Input()


def _path(tmp_path: Path) -> Path:
    cells = [(0, 0xC0 if row == FLOOR_ROW else 0) for row in range(H) for _ in range(W)]
    chunks = [
        ("WRLD", b"PS-X" + b"\0" * 4),
        ("NMY", nmy_payload([(n, 0) for n in ("Start", "Henchlemming")], trailer=2)),
        ("PARA", b"\0" * 8),
        ("HEAD", head_payload(W * 2, H * 2)),
        ("TTAB", ttab_payload([[0, 0, 0, 0, 0, 0, 0, 0]])),
        ("MAP", map_payload(W * 2, H * 2, cells=cells)),
        (
            "GNMY",
            gnmy_entries_payload([(0, 64, FLOOR_ROW * 16 - 24 + 40, 0, (1,), None)]),
        ),
        ("MACR", b"\0" * 8),
        ("PAGE", b"\0" * 8),
        ("CELL", cell_payload([bytes(64)])),
        ("ANIM", b"\0" * 20),
        ("END", b""),
    ]
    path = tmp_path / "TEST.WLD"
    path.write_bytes(build_container(chunks, endian=">"))
    return path


def _state(tmp_path: Path, *, sine=SINE) -> GameState:
    level = replace(load_level(_path(tmp_path)), sine_table=sine)
    state = new_game_state(level)
    for _ in range(30):
        state.tick(IDLE)
        if state.player.on_ground:
            break
    assert state.player.on_ground
    state.tick_count = 0
    state.sounds.clear()
    return state


def _sounds(state) -> list[tuple[int, int]]:
    return [(e.tick, e.id) for e in state.sounds if e.id in (0x17, 0x18, 0x41)]


def _opened(tmp_path: Path) -> GameState:
    state = _state(tmp_path)
    state.tick(TAB)  # T = 0
    state.tick(IDLE)
    return state


# --- opening ------------------------------------------------------------------------------


def test_tab_on_the_ground_opens_the_wheel(tmp_path: Path) -> None:
    state = _state(tmp_path)
    x, y = state.player.x, state.player.y

    state.tick(
        Input(select=True, jump=True, left=True)
    )  # the hero's own input is swallowed

    assert state.wheel is not None
    assert _sounds(state) == [(0, 0x17)]
    assert select_clip(state.player)[0] == "WAHL"
    assert (state.player.x, state.player.y) == (x, y)
    assert state.player.vy == 0.0 and state.player.vx == 0.0
    assert (state.wheel.radius, state.wheel.angle, state.wheel.turn) == (0, 300, 0)
    feet_x = int(state.player.x + state.player.width / 2)
    assert state.wheel.cx == feet_x
    assert state.wheel.cy == int(state.player.y + state.player.height) - 20


@pytest.mark.parametrize(
    "case",
    [
        "airborne",
        "run",
        "up",
        "down",
        "locked",
        "paused",
        "dying",
        "hurt",
        "rope",
        "water",
    ],
)
def test_the_wheel_does_not_open(tmp_path: Path, monkeypatch, case: str) -> None:
    state = _state(tmp_path)
    inp = Input(select=True)
    if case == "airborne":
        state.player.on_ground, state.player.vy = False, -3.0
    elif case in ("run", "up", "down"):
        inp = Input(select=True, **{case: True})
    elif case == "locked":
        monkeypatch.setattr(GameState, "_wheel_locked", lambda self: True)
    elif case == "paused":
        state.paused = True
    elif case == "dying":
        state.death_timer = 5
    elif case == "hurt":
        state.hurt_timer = 5
    elif case == "rope":
        state.player.rope = 0
    elif case == "water":
        state.player.in_water = True

    try:
        state.tick(inp)
    except (
        IndexError,
        AttributeError,
    ):  # a stub rope / death state may trip later rules
        pass

    assert state.wheel is None
    assert not [s for s in state.sounds if s.id == 0x17]


def test_no_sine_table_means_no_wheel(tmp_path: Path) -> None:
    state = _state(tmp_path, sine=None)

    state.tick(TAB)

    assert state.wheel is None and not state.sounds


def test_a_held_tab_neither_reopens_nor_recloses(tmp_path: Path) -> None:
    state = _state(tmp_path)

    for _ in range(80):  # Tab stays down the whole time
        state.tick(TAB)

    assert state.wheel is not None and state.wheel.radius == 60
    assert _sounds(state) == [
        (0, 0x17)
    ]  # held at creation: no close next tick (§2.43.f)


def test_a_new_press_after_the_wheel_is_open_does_not_reopen(tmp_path: Path) -> None:
    state = _state(tmp_path)
    state.tick(TAB)  # creation tick
    for _ in range(4):
        state.tick(IDLE)
    state.tick(TAB)  # tick 5: a press closes (turn := 100) — never a second 0x17

    assert _sounds(state) == [(0, 0x17), (5, 0x18)]


# --- closing ------------------------------------------------------------------------------


def test_closing_releases_the_hero_on_the_release_tick(tmp_path: Path) -> None:
    state = _state(tmp_path)
    state.tick(TAB)  # T = 0
    for _ in range(39):  # up to tick 39 (idle)
        state.tick(IDLE)
    state.tick(TAB)  # C = 40: a new press

    assert (40, 0x18) in _sounds(state)
    assert state.wheel is not None and state.wheel.radius == 56
    while state.tick_count < 68:
        state.tick(IDLE)
    assert state.wheel is not None  # C + 27: radius 2
    assert select_clip(state.player)[0] == "WAHL"

    state.tick(
        Input(right=True)
    )  # tick 68 = C + 28: released, the hero acts in the same tick

    assert state.wheel is None
    assert select_clip(state.player)[0] != "WAHL"
    assert state.player.vx > 0 and state.player.facing == 1 or state.player.x > 0
    assert _sounds(state) == [(0, 0x17), (40, 0x18)]


# --- input swallowing and the steps --------------------------------------------------------


def test_keys_do_nothing_to_the_hero_while_open_but_left_steps_the_selection(
    tmp_path: Path,
) -> None:
    state = _opened(tmp_path)
    x, y = state.player.x, state.player.y
    assert state.weapon_select == 1

    for _ in range(29):  # T+2 .. T+30: all keys, no step yet (still opening)
        state.tick(Input(left=True, jump=True, throw=True, spare=True))
    assert state.weapon_select == 1

    state.tick(Input(left=True, jump=True))  # T+31: the first step
    assert state.weapon_select == 2
    assert (0x41) in [s for _, s in _sounds(state)]
    assert (state.player.x, state.player.y) == (x, y)
    assert state.player.vy == 0.0 and not state.player.throw_active


def test_selection_steps_play_0x41_and_follow_into_the_hud(tmp_path: Path) -> None:
    state = _opened(tmp_path)

    for _ in range(80):
        state.tick(Input(left=True))

    steps = [t for t, s in _sounds(state) if s == 0x41]
    assert steps == [31, 46, 61, 76]
    assert state.weapon_select == 5
    assert _weapon_clip(state) == "Icons.DREI"  # the HUD follows the selection at once
    assert (
        state.weapon_counts == [0] * 6
    )  # counts are never consulted: all-zero is selectable


def test_selection_persists_across_close_and_reopen(tmp_path: Path) -> None:
    state = _opened(tmp_path)
    for _ in range(31):
        state.tick(Input(right=True))  # selection 1 -> 0
    assert state.weapon_select == 0
    state.tick(TAB)  # close
    state.tick(IDLE)  # (releases the Tab key)
    while state.wheel is not None:
        state.tick(IDLE)

    state.tick(TAB)  # reopen

    assert state.wheel is not None and state.weapon_select == 0
    assert (
        state.wheel.angle == 6 * 60
    )  # rebuilt from the selection: (6 - 0) * 60 % 360 -> 0
    assert _weapon_clip(state) == "Icons.VIER"


# --- the freeze ---------------------------------------------------------------------------


def _enemy(state) -> Henchlemming:
    e = Henchlemming(len(state.entities.enemies), 600, 160, 0, x=600, y=160)
    init_enemy(e)
    e.rest = 10**6
    state.entities.enemies.append(e)
    return e


def test_the_world_is_frozen_while_open(tmp_path: Path) -> None:
    state = _state(tmp_path)
    enemy = _enemy(state)
    state.tick(IDLE)
    assert enemy.rest == 10**6 - 1  # control: a normal tick counts it down
    state.tick(TAB)  # the wheel opens (T)
    rest, pos = enemy.rest, (enemy.x, enemy.y)
    cam = (state.camera.cam_y_fp, state.camera.speed_fp)
    before = state.tick_count
    state.wheel_ticks = 0

    for _ in range(59):  # open ... full ... still open
        state.tick(IDLE)

    assert state.wheel is not None
    assert (enemy.rest, (enemy.x, enemy.y)) == (rest, pos)
    assert (state.camera.cam_y_fp, state.camera.speed_fp) == cam
    assert state.tick_count == before + 59  # the tick counter keeps counting
    assert state.hurt_timer == 0 and state.death_timer == 0


def test_a_60_tick_open_close_does_not_move_a_parked_enemy(tmp_path: Path) -> None:
    state = _state(tmp_path)
    enemy = _enemy(state)
    state.tick(
        TAB
    )  # T: the entities still run in the creation tick (they precede the hero)
    rest, pos = enemy.rest, (enemy.x, enemy.y)
    for _ in range(31):
        state.tick(IDLE)
    state.tick(TAB)  # close at T+32
    while state.wheel is not None and state.wheel.radius > 2:
        state.tick(IDLE)
    assert state.tick_count >= 60
    assert (enemy.rest, (enemy.x, enemy.y)) == (
        rest,
        pos,
    )  # frozen for the whole open time

    state.tick(IDLE)  # the release tick: the entity loop is not gated any more

    assert state.wheel is None
    assert enemy.rest == rest - 1


def test_the_hero_clip_advances_while_open(tmp_path: Path) -> None:
    state = _opened(tmp_path)

    phases = []
    for _ in range(4):
        phases.append(state.player.wheel_phase)
        state.tick(IDLE)

    assert phases == [
        47,
        94,
        141,
        188,
    ]  # rate 47 per tick; the creation tick reset it to 0
    assert select_clip(state.player) == ("WAHL", 0)
    for _ in range(4):
        state.tick(IDLE)
    assert select_clip(state.player) == ("WAHL", 1)  # 8 * 47 = 376 >> 8


# --- snapshot -----------------------------------------------------------------------------


def test_an_open_wheel_survives_a_snapshot_round_trip(tmp_path: Path) -> None:
    state = _opened(tmp_path)
    for _ in range(40):
        state.tick(Input(left=True))
    snap = capture(state)

    twin = _state(tmp_path)
    restore(twin, snap)

    assert twin.wheel is not None and twin.wheel.radius == state.wheel.radius
    assert (twin.wheel.angle, twin.wheel.turn, twin.wheel.saved_pos) == (
        state.wheel.angle,
        state.wheel.turn,
        state.wheel.saved_pos,
    )
    assert select_clip(twin.player) == select_clip(state.player)
    for _ in range(30):
        state.tick(Input(left=True))
        twin.tick(Input(left=True))
    assert (twin.wheel.angle, twin.wheel.turn, twin.weapon_select) == (
        state.wheel.angle,
        state.wheel.turn,
        state.weapon_select,
    )
    from lomax_modern.engine.state import Snapshot

    assert Snapshot.from_dict(snap.to_dict()).wheel == snap.wheel


def test_a_closed_wheel_snapshot_has_no_wheel(tmp_path: Path) -> None:
    state = _state(tmp_path)

    snap = capture(state)
    state.tick(TAB)
    restore(state, snap)

    assert snap.wheel == () and state.wheel is None and not state.player.wheel_shown
