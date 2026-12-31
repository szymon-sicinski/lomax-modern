"""Draw audit (G2) on finished and bonus levels of a real install (opt-in).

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


#: The finished levels with a late object (the Airship of 5.1, the twinkles of the bonus levels).
LEVELS = [(2, 1), (3, 0), (5, 0), (5, 1), (21, 0), (21, 1), (21, 2), (21, 3), (21, 4)]


@pytest.mark.parametrize(("section", "sublevel"), LEVELS)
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
    assert any(p.status == "pass" for p in audit.placements)
    # the late objects are seen, not excused
    late = [p for p in audit.placements if p.name in ("Flash", "Airship")]
    assert [p for p in late if p.status != "pass"] == []
    assert late or (section, sublevel) not in ((5, 1), (21, 0), (21, 1), (21, 2), (21, 4))
    drawn = [p for p in audit.placements if p.drawn]
    assert [(p.name, p.pixels) for p in drawn if p.status != "pass"] == []
    assert len(audit.placements) == sum(len(level.on_plane(p).gnmy) for p in level.hero_planes)
    assert len(audit.undrawn) < audit.clips
