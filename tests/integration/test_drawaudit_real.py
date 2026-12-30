"""Draw audit (G2) on the finished levels 2.1, 3.0 and 5.0 of a real install (opt-in).

Set ``LOMAX_GAME_DIR`` to run.  Read-only on the install; asserts names and pixel counts only
(no frames, no game bytes, no digests).
"""

from __future__ import annotations

import os
import time
from pathlib import Path

import pytest

from lomax_modern import exe_tables
from lomax_modern.engine import backdrop_geom, load_level
from lomax_modern.engine.drawaudit import audit_level
from lomax_modern.engine.sections import resolve_level

GAME_DIR = os.environ.get("LOMAX_GAME_DIR")

pytestmark = [
    pytest.mark.realgame,
    pytest.mark.skipif(
        not GAME_DIR or not Path(GAME_DIR).is_dir(),
        reason="set LOMAX_GAME_DIR to a Lomax installation to run",
    ),
]


@pytest.mark.parametrize(("section", "sublevel"), [(2, 1), (3, 0), (5, 0)])
def test_every_placement_is_seen_or_allowed(section: int, sublevel: int) -> None:
    root = Path(GAME_DIR or "")
    found = resolve_level(exe_tables.read_section_table(root / "LOMAX.EXE"), section, sublevel)
    level = load_level(
        root / "WORLDS" / f"{found.world}.WLD",
        playfield=found.playfield,
        backdrop_planes=found.backdrop,
        variant_key=backdrop_geom.variant_key(section, sublevel),
    )
    started = time.perf_counter()
    audit = audit_level(level)
    print(f"{section}.{sublevel}: {audit.format().splitlines()[0]}, "
          f"{time.perf_counter() - started:.1f} s")  # fmt: skip
    failed = [(p.plane, p.index, p.name, p.pixels) for p in audit.failures]
    assert failed == []
    drawn = [p for p in audit.placements if p.drawn]
    assert drawn
    assert [(p.name, p.pixels) for p in drawn if p.status != "pass"] == []
    assert len(audit.placements) == sum(len(level.on_plane(p).gnmy) for p in level.hero_planes)
    assert len(audit.undrawn) < audit.clips
