"""The replayer against the original on the three recordings of levels the engine has (G4).

Rules, reasons and measured numbers: ``docs/demo-replay.md``.  Set ``LOMAX_GAME_DIR`` to a
game folder with ``DEMOS/`` to run these.  The files are only read; the output is integers.
"""

from __future__ import annotations

import functools
import os
from dataclasses import dataclass
from pathlib import Path

import pytest

from lomax_modern.engine.backdrop_geom import variant_key
from lomax_modern.engine.demo import (
    demo_script,
    find_recordings,
    parse_recording,
    recording_name,
)
from lomax_modern.engine.level import load_level
from lomax_modern.engine.sections import resolve_level
from lomax_modern.engine.state import _feet, new_game_state
from lomax_modern.exe_tables import read_section_table

GAME_DIR = os.environ.get("LOMAX_GAME_DIR")
RECORDINGS = find_recordings(GAME_DIR) if GAME_DIR else ()

pytestmark = [
    pytest.mark.realgame,
    pytest.mark.skipif(
        not RECORDINGS, reason="set LOMAX_GAME_DIR to a Lomax installation with DEMOS/ to run"
    ),
]

#: The hero may die this many ticks before or after the original does.
DEATH_TICK_TOLERANCE = 6
#: Per axis, at the last tick the original's hero is alive: one map cell.
END_TOLERANCE_PX = 16
#: Per side of the box the hero's feet sweep while alive: one map cell.
PROGRESS_TOLERANCE_PX = 16


@dataclass(frozen=True)
class Original:
    """What the original does with a recording (measured, ``docs/demo-replay.md``)."""

    selection: int  # weapon selection of the playlist entry, §2.70.f
    way_out: int  # the tick the demo ends, §2.70.f
    death: int | None  # the tick the death timer starts
    end: tuple[int, int]  # feet at the last tick alive
    extent: tuple[int, int, int, int]  # min x, max x, min y, max y of the feet while alive


ORIGINAL = {
    (2, 1): Original(0, 2765, 2616, (224, 413), (43, 836, 90, 413)),
    (3, 0): Original(0, 2166, None, (504, 1299), (58, 572, 1283, 2048)),
    (5, 0): Original(1, 1864, None, (238, 1152), (99, 709, 1152, 2640)),
}

#: Per axis, for one object at one tick (Q127, Q128); measured 0-2.
OBJECT_TOLERANCE_PX = 4
LEVELS = [pytest.param(level, id=f"{level[0]}.{level[1]}") for level in ORIGINAL]


@dataclass(frozen=True)
class Replay:
    feet: tuple[tuple[int, int], ...]  # after tick 1, 2, ...
    death: int | None
    lives_lost: int
    barrels: dict[tuple[int, int, int], tuple[int, int]]  # (placement x, y, tick) -> x, y

    def alive(self) -> tuple[tuple[int, int], ...]:
        return self.feet if self.death is None else self.feet[: self.death - 1]


@functools.cache
def _replay(level_id: tuple[int, int]) -> Replay:
    section, sublevel = level_id
    root = Path(GAME_DIR)
    found = resolve_level(read_section_table(root / "LOMAX.EXE"), section, sublevel)
    level = load_level(
        root / "WORLDS" / f"{found.world}.WLD",
        playfield=found.playfield,
        backdrop_planes=found.backdrop,
        variant_key=variant_key(section, sublevel),
    )
    # A demo is a fresh start (the trapdoor entry), for a sub-level above 0 too.
    state = new_game_state(level, entry=True)
    state.weapon_select = ORIGINAL[level_id].selection
    name = recording_name(section, sublevel)
    path = next(p for p in RECORDINGS if p.name.upper() == name)
    script = demo_script(parse_recording(path.read_bytes()))
    lives = state.lives
    feet: list[tuple[int, int]] = []
    death = None
    barrels = {}
    for tick in range(ORIGINAL[level_id].way_out):
        state.tick(script(tick, state))
        state.sounds.clear()
        feet.append(_feet(state.player))
        for b in state.entities.barrels:
            barrels[b.place_x, b.place_y, tick + 1] = (b.x, b.y)
        if death is None and state.death_timer > 0:
            death = tick + 1
    return Replay(tuple(feet), death, lives - state.lives, barrels)


def _extent(feet: tuple[tuple[int, int], ...]) -> tuple[int, int, int, int]:
    xs, ys = zip(*feet)
    return min(xs), max(xs), min(ys), max(ys)


@pytest.mark.parametrize("level_id", LEVELS)
def test_the_hero_lives_as_long_as_in_the_original(level_id) -> None:
    original, got = ORIGINAL[level_id], _replay(level_id)
    print("death", got.death, "lives lost", got.lives_lost)
    if original.death is None:
        assert got.death is None
        assert got.lives_lost == 0
    else:
        assert got.death is not None
        assert abs(got.death - original.death) <= DEATH_TICK_TOLERANCE


@pytest.mark.parametrize("level_id", LEVELS)
def test_the_hero_gets_as_far_as_in_the_original(level_id) -> None:
    original, got = ORIGINAL[level_id], _extent(_replay(level_id).alive())
    print("extent", got, "original", original.extent)
    assert max(abs(a - b) for a, b in zip(got, original.extent)) <= PROGRESS_TOLERANCE_PX


@pytest.mark.parametrize("level_id", LEVELS)
def test_the_hero_ends_near_where_the_original_does(level_id) -> None:
    original, got = ORIGINAL[level_id], _replay(level_id).alive()[-1]
    print("end", got, "original", original.end)
    assert max(abs(a - b) for a, b in zip(got, original.end)) <= END_TOLERANCE_PX


def _near(got: tuple[int, int], want: tuple[int, int]) -> bool:
    return max(abs(a - b) for a, b in zip(got, want)) <= OBJECT_TOLERANCE_PX


@pytest.mark.parametrize(
    ("tick", "want"),
    [(1450, (395, 1392)), (1475, (381, 1390)), (1525, (352, 1376)), (1600, (313, 1346))],
)
def test_the_barrel_of_5_0_walks_up_the_slope(tick, want) -> None:
    """Q127: it turned at x 386, stayed there and the hero bounced off it at tick 1599."""
    assert _near(_replay((5, 0)).barrels[394, 1392, tick], want)


@pytest.mark.parametrize(("tick", "x"), [(2624, 242), (2645, 257), (2765, 257)])
def test_the_body_of_2_1_drifts_on_after_the_pit(tick, x) -> None:
    """Q128: only x; the engine's hop starts one tick later than the original's."""
    assert abs(_replay((2, 1)).feet[tick - 1][0] - x) <= OBJECT_TOLERANCE_PX
