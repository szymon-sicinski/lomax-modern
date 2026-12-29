"""Ambient critters against a real installation (opt-in, read-only, FL29).

Numbers only (docs/file-formats.md §2.19.h item 8f); no pixel data is compared or stored.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from lomax_modern.engine import load_level, new_game_state, run_slice

GAME_DIR = os.environ.get("LOMAX_GAME_DIR")

pytestmark = [
    pytest.mark.realgame,
    pytest.mark.skipif(
        not GAME_DIR or not Path(GAME_DIR).is_dir(),
        reason="set LOMAX_GAME_DIR to a Lomax installation to run",
    ),
]

L1_BACKDROPS = (13, 12, 11)  # planes named by §2.19.a; the birds sit on plane 12


def _medieval() -> Path:
    path = Path(GAME_DIR or "") / "WORLDS" / "MEDIEVAL.WLD"
    if not path.is_file():
        pytest.skip("MEDIEVAL.WLD not present in this install")
    return path


def test_l1_has_two_birds_one_ufo_spawner_nineteen_beestjes() -> None:
    level = load_level(_medieval(), playfield=0, backdrop_planes=L1_BACKDROPS)
    c = new_game_state(level).critters
    assert (len(c.birds), len(c.spawners), len(c.beestjes)) == (2, 1, 19)
    assert {level.backdrops[b.backdrop].plane for b in c.birds} == {12}
    assert (c.spawners[0].interval, c.spawners[0].vx0, c.spawners[0].vy0) == (
        10,
        0,
        -131000,
    )


def test_l1_critter_clips_resolve() -> None:
    clips = load_level(
        _medieval(), playfield=0, backdrop_planes=L1_BACKDROPS
    ).critter_clips
    assert {"EINS", "ZWEI"} <= set(clips["Birds"])
    assert clips["Birds"]["EINS"].rate == 70 and len(clips["Birds"]["EINS"].poses) == 8
    assert set(clips["Ufos"]) >= {"EINS", "ZWEI", "DREI"}
    assert set(clips["Beestjes"]) >= {"EINS", "ZWEI", "DREI", "VIER"}


def test_l1_slice_prints_the_critters_line() -> None:
    report, _ = run_slice(
        GAME_DIR or "",
        world_path=_medieval(),
        max_ticks=200,
        backdrop_planes=L1_BACKDROPS,
    )
    lines = [ln for ln in report.format().splitlines() if ln.startswith("critters:")]
    assert len(lines) == 1
    assert lines[0].startswith("critters: 2 birds, ufo spawner, 19 beestjes, ")
    assert lines[0].endswith(" on screen at tick 200")
