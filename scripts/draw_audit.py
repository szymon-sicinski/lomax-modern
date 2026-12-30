#!/usr/bin/env python3
"""Draw audit (G2) of one level of an install: names and pixel counts, nothing written.

    python3 scripts/draw_audit.py --game-dir <install> --section 2 --sublevel 1

Exit status 0 when every placement is seen or allowed, 1 when not.  See
``lomax_modern.engine.drawaudit``.
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from lomax_modern import exe_tables
from lomax_modern.engine import backdrop_geom, load_level
from lomax_modern.engine.drawaudit import audit_level
from lomax_modern.engine.sections import resolve_level


def load_section(game_dir: Path, section: int, sublevel: int):
    table = exe_tables.read_section_table(game_dir / "LOMAX.EXE")
    found = resolve_level(table, section, sublevel)
    return load_level(
        game_dir / "WORLDS" / f"{found.world}.WLD",
        playfield=found.playfield,
        backdrop_planes=found.backdrop,
        variant_key=backdrop_geom.variant_key(section, sublevel),
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--game-dir", type=Path, required=True)
    parser.add_argument("--section", type=int, required=True)
    parser.add_argument("--sublevel", type=int, default=0)
    args = parser.parse_args(argv)
    level = load_section(args.game_dir, args.section, args.sublevel)
    started = time.perf_counter()
    audit = audit_level(level)
    print(f"level {args.section}.{args.sublevel}")
    print(audit.format())
    print(f"took {time.perf_counter() - started:.1f} s")
    return 1 if audit.failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
