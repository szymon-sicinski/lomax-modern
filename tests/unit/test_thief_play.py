"""FIX-N: regression guards for the Thief through the real tick loop (§2.30).

Synthetic level only.  Everything here drives ``state.tick``; the expected numbers are
written out, never read back from the code under test.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from lomax_modern.engine import Input, load_level, new_game_state
from lomax_modern.engine import thief as th
from lomax_modern.engine.state import CameraRig, GameState
from tests.fixtures.synth import (
    build_container,
    cell_payload,
    gnmy_entries_payload,
    head_payload,
    map_payload,
    nmy_payload,
    ttab_payload,
)

W, H, FLOOR_ROW = 64, 48, 31
SURFACE = 512  # a 0xC0 cell is a one-way surface at its bottom edge
THIEF_X = 600
HERO_X = THIEF_X - 300


def _world(tmp_path: Path) -> Path:
    cells = [(0, 0xC0 if row == FLOOR_ROW else 0) for row in range(H) for _ in range(W)]
    entries = [
        (0, 64, SURFACE + 40, 0, (1,), None),
        (1, THIEF_X, SURFACE, 0, (1,), None),
    ]
    chunks = [
        ("WRLD", b"PS-X" + b"\0" * 4),
        ("NMY", nmy_payload([("Start", 0), ("Thief", 0)], trailer=2)),
        ("PARA", b"\0" * 8),
        ("HEAD", head_payload(W * 2, H * 2)),
        ("TTAB", ttab_payload([[0, 0, 0, 0, 0, 0, 0, 0]])),
        ("MAP", map_payload(W * 2, H * 2, cells=cells)),
        ("GNMY", gnmy_entries_payload(entries)),
        ("MACR", b"\0" * 8),
        ("PAGE", b"\0" * 8),
        ("CELL", cell_payload([bytes(64)])),
        ("ANIM", b"\0" * 20),
        ("END", b""),
    ]
    path = tmp_path / "TEST.WLD"
    path.write_bytes(build_container(chunks, endian=">"))
    return path


def _place_hero(state: GameState, x: int) -> None:
    p = state.player
    p.x, p.y = x - p.width // 2, float(SURFACE - p.height)
    p.vx, p.vy = 0.0, 0.0
    state.camera = CameraRig.snap(state.level, p)


def _feet(state: GameState) -> tuple[int, int]:
    p = state.player
    return int(p.x + p.width // 2), int(p.y + p.height)


@pytest.fixture
def state(tmp_path: Path) -> GameState:
    s = new_game_state(load_level(_world(tmp_path)))
    _place_hero(s, HERO_X)
    s.coins = 25
    return s


def _events(state: GameState, word: str, since: int = 0) -> list[int]:
    """Ticks of the ``thief: <word> at tick N`` lines from tick ``since`` on."""
    prefix = f"thief: {word} at tick "
    ticks = [
        int(line[len(prefix) :].split()[0])
        for line in state.thief_log
        if line.startswith(prefix)
    ]
    return [n for n in ticks if n >= since]


def _run_until(state: GameState, word: str, inp: Input, limit: int) -> int:
    since = state.tick_count
    for _ in range(limit):
        state.tick(inp)
        if found := _events(state, word, since):
            return found[0]
    pytest.fail(f"no thief {word!r} within {limit} ticks: {state.thief_log}")


def test_walk_in_is_noticed_inside_100_px(state: GameState) -> None:
    distance: dict[int, int] = {}  # tick -> hero distance as that tick began
    for _ in range(300):
        distance[state.tick_count] = abs(THIEF_X - _feet(state)[0])
        state.tick(Input(right=True))
        if _events(state, "noticed"):
            break
    (noticed,) = _events(state, "noticed")
    assert distance[noticed] < 100
    assert distance[noticed - 1] >= 100


def test_walk_in_lunges_clings_and_flings_every_16th_tick(state: GameState) -> None:
    noticed = _run_until(state, "noticed", Input(right=True), 300)
    lunge = _run_until(state, "lunge", Input(right=True), 120)
    clung = _run_until(state, "clung", Input(right=True), 120)
    assert noticed < lunge < clung <= noticed + 120
    (t,) = state.entities.thieves
    assert t.clinging and (t.x, t.y) == _feet(state)

    fell: list[int] = []
    for _ in range(100):
        n, before = state.tick_count, state.coins
        state.tick(Input(right=True))
        assert t.clinging and (t.x, t.y) == _feet(state)
        if state.coins < before:
            assert state.coins == before - 1
            fell.append(n)
    expected = [n for n in range(clung + 1, clung + 101) if n % 16 == 0]
    assert len(expected) >= 6
    assert _events(state, "coin flung") == expected
    assert fell == expected
    assert state.coins == 25 - len(expected)


def test_knocked_thief_lands_and_lunges_again(state: GameState) -> None:
    _run_until(state, "noticed", Input(right=True), 300)
    (t,) = state.entities.thieves
    _place_hero(state, t.x)
    t.hittable = True
    state.player.spin_air = True
    th._check_hit(state, t)
    assert not t.hittable and t.vy16 == -4 * 65536  # knocked up and away
    state.player.spin_air = False
    knocked = state.tick_count
    lunge = _run_until(state, "lunge", Input(), 200)
    assert knocked < lunge <= knocked + 200
    assert t.hittable  # it had landed: only a ground tick sets this again


def test_rebuild_respawns_the_thief_and_it_attacks_again(state: GameState) -> None:
    _run_until(state, "lunge", Input(right=True), 300)
    state.rebuild_level()
    (t,) = state.entities.thieves
    assert not t.spawned and not t.clinging
    _place_hero(state, HERO_X)
    noticed = _run_until(state, "noticed", Input(right=True), 300)
    assert t.spawned
    assert _run_until(state, "lunge", Input(right=True), 120) > noticed


def test_empty_purse_is_released_after_30_ticks(state: GameState) -> None:
    state.coins = 0
    clung = _run_until(state, "clung", Input(right=True), 400)
    for _ in range(40):
        state.tick(Input(right=True))
    assert f"thief: released at tick {clung + 30} by empty" in state.thief_log
    assert _events(state, "released") == [clung + 30]
    assert _events(state, "coin flung") == []
    assert state.coins == 0
