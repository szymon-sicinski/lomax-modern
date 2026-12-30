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

#: 5.0 parts from the original at a ``Barrel`` (Q127): its end and progress checks fail.
BARREL = pytest.mark.xfail(
    reason="Q127: the engine's Barrel turns where the original's walks on",
    raises=AssertionError,
    strict=True,
)
LEVELS = [pytest.param(level, id=f"{level[0]}.{level[1]}") for level in ORIGINAL]
LEVELS_TO_THE_END = [
    pytest.param((2, 1), id="2.1"),
    pytest.param((3, 0), id="3.0"),
    pytest.param((5, 0), id="5.0", marks=BARREL),
]


@dataclass(frozen=True)
class Replay:
    feet: tuple[tuple[int, int], ...]  # after tick 1, 2, ...
    death: int | None
    lives_lost: int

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
    for tick in range(ORIGINAL[level_id].way_out):
        state.tick(script(tick, state))
        state.sounds.clear()
        feet.append(_feet(state.player))
        if death is None and state.death_timer > 0:
            death = tick + 1
    return Replay(tuple(feet), death, lives - state.lives)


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


@pytest.mark.parametrize("level_id", LEVELS_TO_THE_END)
def test_the_hero_gets_as_far_as_in_the_original(level_id) -> None:
    original, got = ORIGINAL[level_id], _extent(_replay(level_id).alive())
    print("extent", got, "original", original.extent)
    assert max(abs(a - b) for a, b in zip(got, original.extent)) <= PROGRESS_TOLERANCE_PX


@pytest.mark.parametrize("level_id", LEVELS_TO_THE_END)
def test_the_hero_ends_near_where_the_original_does(level_id) -> None:
    original, got = ORIGINAL[level_id], _replay(level_id).alive()[-1]
    print("end", got, "original", original.end)
    assert max(abs(a - b) for a, b in zip(got, original.end)) <= END_TOLERANCE_PX


def test_5_0_agrees_until_the_barrel() -> None:
    # Keeps the 1,400 ticks that do agree from being hidden by the two xfails of 5.0.
    got = _replay((5, 0)).feet[1400 - 1]
    assert max(abs(a - b) for a, b in zip(got, (578, 1549))) <= END_TOLERANCE_PX
