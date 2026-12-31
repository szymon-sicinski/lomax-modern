"""Gate G4 of ``docs/roadmap/62``: a replayed demo recording against what the original does with it.

The original's numbers, the tolerances and why they have these values: ``docs/demo-replay.md``.
They are not to be widened to make a recording pass.  The files of ``DEMOS/`` are only read; only
integers leave this module.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from ..exe_tables import read_section_table
from .backdrop_geom import variant_key
from .demo import demo_script, find_recordings, parse_recording, recording_name
from .level import load_level
from .sections import resolve_level
from .state import _feet, new_game_state


@dataclass(frozen=True)
class Original:
    """What the original does with a recording (measured, ``docs/demo-replay.md``)."""

    selection: int  # weapon selection of the playlist entry, §2.70.f
    way_out: int  # the tick the demo ends, §2.70.f
    death: int | None  # the tick the death timer starts
    end: tuple[int, int]  # feet at the last tick alive
    extent: tuple[
        int, int, int, int
    ]  # min x, max x, min y, max y of the feet while alive


#: The recordings measured in the original so far, by ``(section, sub-level)``.
ORIGINAL = {
    (2, 1): Original(0, 2765, 2616, (224, 413), (43, 836, 90, 413)),
    (3, 0): Original(0, 2166, None, (504, 1299), (58, 572, 1283, 2048)),
    (5, 0): Original(1, 1864, None, (238, 1152), (99, 709, 1152, 2640)),
}

#: The hero may die this many ticks before or after the original does.
DEATH_TICK_TOLERANCE = 6
#: Per axis, at the last tick the original's hero is alive: one map cell.
END_TOLERANCE_PX = 16
#: Per side of the box the hero's feet sweep while alive: one map cell.
PROGRESS_TOLERANCE_PX = 16


@dataclass(frozen=True)
class Replay:
    feet: tuple[tuple[int, int], ...]  # after tick 1, 2, ...
    death: int | None
    lives_lost: int
    barrels: dict[
        tuple[int, int, int], tuple[int, int]
    ]  # (placement x, y, tick) -> x, y

    def alive(self) -> tuple[tuple[int, int], ...]:
        return self.feet if self.death is None else self.feet[: self.death - 1]


@dataclass(frozen=True)
class Check:
    name: str  # "death", "progress" or "end"
    ok: bool
    detail: str


def recording_path(game_dir: str | Path, level_id: tuple[int, int]) -> Path | None:
    """The install's recording of a level, or ``None``."""
    name = recording_name(*level_id)
    return next((p for p in find_recordings(game_dir) if p.name.upper() == name), None)


def replay(game_dir: str | Path, level_id: tuple[int, int]) -> Replay:
    """Play the level's recording to the tick at which the original's demo ends."""
    section, sublevel = level_id
    root = Path(game_dir)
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
    path = recording_path(root, level_id)
    if path is None:
        raise FileNotFoundError(f"no recording {recording_name(*level_id)}")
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


def extent(feet: tuple[tuple[int, int], ...]) -> tuple[int, int, int, int]:
    xs, ys = zip(*feet)
    return min(xs), max(xs), min(ys), max(ys)


def check_death(got: Replay, original: Original) -> Check:
    if original.death is None:
        ok = got.death is None and got.lives_lost == 0
    else:
        ok = (
            got.death is not None
            and abs(got.death - original.death) <= DEATH_TICK_TOLERANCE
        )
    engine, theirs = ("none" if t is None else t for t in (got.death, original.death))
    detail = f"death tick {engine}/{theirs}, lives lost {got.lives_lost}"
    return Check("death", ok, detail)


def check_progress(got: Replay, original: Original) -> Check:
    box = extent(got.alive())
    off = max(abs(a - b) for a, b in zip(box, original.extent))
    detail = f"progress off {off} px (<= {PROGRESS_TOLERANCE_PX})"
    return Check("progress", off <= PROGRESS_TOLERANCE_PX, detail)


def check_end(got: Replay, original: Original) -> Check:
    off = max(abs(a - b) for a, b in zip(got.alive()[-1], original.end))
    detail = f"end off {off} px (<= {END_TOLERANCE_PX})"
    return Check("end", off <= END_TOLERANCE_PX, detail)


def checks(got: Replay, original: Original) -> tuple[Check, ...]:
    """The three checks of roadmap 62 §5.3."""
    return tuple(f(got, original) for f in (check_death, check_progress, check_end))
