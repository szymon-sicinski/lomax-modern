"""LV-32 against a real install (opt-in): the Airship's defeat, the end of 5.1 and the hand-over to the
End-of-demo dialog (docs/file-formats.md §2.64).

Set ``LOMAX_GAME_DIR`` to run.  Read-only on the install; asserts numbers only (ticks, counts, flags:
no frames, no game bytes, no digests).

**The defeat is reached by a teleport.**  Nothing in the engine lets a test win the fight by playing
it (§2.64.h d: whether a player can steer a bomb into an ``Obstacle`` is unsolved), so these tests SET
the hit count to the last hit but one and flag the Airship, exactly the state a returning bomb leaves
(the original's ``+0x58 |= 0x20000``).  What follows (the counter, the window, the defeat, the banner,
the dissolve, the end) is the engine's own code.  This proves the glue and the numbers of §2.64.d on
the real level, not that the fight can be won by hand.
"""

from __future__ import annotations

import csv
import os
from pathlib import Path

import pytest

from lomax_modern.engine import Input, load_level, new_game_state
from lomax_modern.engine.backdrop_geom import variant_key
from lomax_modern.engine.run import run_slice
from lomax_modern.engine.sections import resolve_level
from lomax_modern.engine.sequence import MODELLED_THROUGH, LevelCursor
from lomax_modern.exe_tables import read_section_table

GAME_DIR = os.environ.get("LOMAX_GAME_DIR")

pytestmark = [
    pytest.mark.realgame,
    pytest.mark.skipif(
        not GAME_DIR or not Path(GAME_DIR).is_dir(),
        reason="set LOMAX_GAME_DIR to a Lomax installation to run",
    ),
]

CENSUS = Path(__file__).resolve().parents[2] / "docs" / "research" / "data" / "first-world-census.csv"
FLOOR = 224


@pytest.fixture(scope="module")
def level():
    with CENSUS.open(newline="", encoding="utf-8") as handle:
        row = next(r for r in csv.DictReader(handle) if r["level"] == "5.1")
    return load_level(
        Path(GAME_DIR or "") / "WORLDS" / f"{row['world']}.WLD",
        playfield=int(row["playfield_plane"]),
        backdrop_planes=tuple(int(p) for p in row["backdrop_planes"].split()),
        variant_key=variant_key(int(row["section"]), int(row["sublevel"])),
    )


def _pin_hero(state) -> None:
    """Glue: the scroll would crush a standing hero against the first wall."""
    p = state.player
    p.x, p.y, p.vx, p.vy, p.on_ground = (
        state.camera.cam_x + 100 - p.width / 2, FLOOR - p.height, 0.0, 0.0, True,
    )  # fmt: skip
    state.hurt_timer = 5


def _wake(state) -> None:
    for _ in range(120):
        state.tick(Input(right=True))
        if state.entities.finale.scrolling:
            return
    raise AssertionError("ForceScrolling did not wake")


def test_the_default_cap_is_5_1() -> None:
    assert MODELLED_THROUGH == (5, 1)


def test_the_defeat_the_banner_and_the_end_of_5_1_by_teleport(level) -> None:
    state = new_game_state(level)
    air = state.entities.airship
    _wake(state)
    for _ in range(400):  # until the Airship exists as a BOSS with a hover timer above 30
        _pin_hero(state)
        state.tick(Input())
        if air.spawned and air.form == 0 and air.state == 0 and air.timer > 30:
            break
    assert air.spawned and air.timer > 30 and state.airship_hits == 0
    lives = state.lives
    # --- the teleport: one hit already counted, the second returns now ---------------------------
    state.airship_hits = 1
    air.hit_pending = True
    t = state.tick_count
    cam_at_defeat = None
    for _ in range(400):
        _pin_hero(state)
        state.tick(Input())
        if air.defeated and cam_at_defeat is None:
            cam_at_defeat = state.camera.cam_x
            assert state.tick_count - 1 == t  # the very update that read the flag
        if state.section_end:
            break
    assert air.defeated and state.airship_defeated and state.airship_hits == 2
    assert air.defeat_tick == t
    assert air.banner_tick == t + 60 and air.end_tick == t + 303  # §2.64.d: 60 / 240 / 304 +- 2
    assert state.complete and state.section_end and state.level_over
    assert state.death_timer == 0 and state.lives == lives  # immune from the defeat on
    assert air.form == 0 and air.bombs_made >= 1  # the form never ended, the bombs went on
    jingles = [e for e in state.sounds if e.id == 0x102]
    assert len(jingles) == 1 and jingles[0].tick == t + 60  # WORLDEND, once
    assert state.camera.cam_x - cam_at_defeat <= 1  # the scroll stopped at the next update (§2.64.c)
    print(
        f"defeat tick {t}, banner {air.banner_tick - t}, end {air.end_tick - t}, "
        f"puffs {air.puffs_made}, explosions {air.blasts_made}"
    )
    assert 17 <= air.blasts_made <= 20 and 130 <= air.puffs_made <= 135  # §2.64.c: 18-19 and 132-133 (+ edges)


def test_the_slice_ends_5_1_in_the_end_of_demo_not_a_map_or_section_6() -> None:
    table = read_section_table(Path(GAME_DIR or "") / "LOMAX.EXE")
    resolved = resolve_level(table, 5, 1)

    def world_path(r):
        return Path(GAME_DIR or "") / "WORLDS" / r.world_file

    cursor = LevelCursor(table, 5, 1, world_path)  # the default cap
    assert cursor.next_label() is None and not cursor.has_next() and not cursor.has_next_section()
    seen: list = []
    flagged = [False]

    def script(tick, state):
        seen.append(state)
        air = state.entities.airship
        if not state.entities.finale.scrolling:  # the scroll wakes only once the hero has walked
            return Input(right=True)
        _pin_hero(state)
        if not flagged[0] and air is not None and air.spawned and air.form == 0 and air.timer > 30:
            flagged[0] = True
            state.airship_hits = 1  # the teleport (see the module docstring)
            air.hit_pending = True
        return Input()

    report, _frame = run_slice(
        GAME_DIR,
        world_path=world_path(resolved),
        playfield=resolved.playfield,
        backdrop_planes=resolved.backdrop,
        max_ticks=2400,
        script=script,
        cursor=cursor,
        skip_entry=True,
    )
    final = seen[-1]
    print(f"ticks {report.ticks}, level_over {final.level_over}, complete {report.complete}")
    assert flagged[0] and final.level_over and report.complete and not report.game_over
    assert not final.has_next_section and final.section_end
    assert final.entities.airship.end_tick - final.entities.airship.defeat_tick == 303
    assert report.ticks < 2400  # the run stopped at the end (stop_on_end), it did not run out
