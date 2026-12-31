#!/usr/bin/env python3
"""Census of all 47 sub-levels (gate G1 of docs/roadmap/62, §5): names and integers only.

One CSV row per ``(section, sub-level)`` of the section table of ``LOMAX.EXE``::

    PYTHONPATH=src python3 scripts/census_all.py <game_dir>   # or $LOMAX_GAME_DIR

Read-only on the game folder.  The counts (``placements`` … ``missing_names``) are those of the
**playfield** plane; ``plane_objects`` (``plane:count``) and ``traversal`` (``name@plane=count``)
cover **every active plane**, so an end of level in a deeper plane is visible.  Plane numbers are
the world file's.  ``airship_kind`` is the section's world-kind byte where an ``Airship`` is placed.
``role`` is the object's name-only role (plan §3.1); ``[H]`` marks behaviour nobody has read.
"""

from __future__ import annotations

import argparse
import csv
import os
import sys
from collections import Counter
from collections.abc import Container, Iterable, Mapping, Sequence
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUT = ROOT / "docs" / "research" / "data" / "all-levels-census.csv"

COLUMNS = (
    "section",
    "sublevel",
    "world",
    "playfield_plane",
    "plane_count",
    "width_px",
    "height_px",
    "plane_objects",
    "placements",
    "drawn",
    "hidden",
    "missing",
    "missing_names",
    "traversal",
    "airship_kind",
    "role",
    "note",
)

TRAVERSAL = (
    "Exit",
    "Finish",
    "Skylift",
    "Superpad",
    "Magic box",
    "Jumppad",
    "Pinball",
    "Bridge",
    "Airship",
)

#: Worlds whose placements are run by their own screen, not by the level loader (§2.1).
SCREEN_WORLDS = ("MAP", "TITLE")
SCREEN_NOTE = "driven by their screens, not a gap"

#: The sections of the 25 levels still to build (§2.2): 6.0 … 20.1.
TODO_SECTIONS = range(6, 21)

#: §3.1, from the object's name only.  Superpad, Bret, Hangover and Onmogelijk have been
#: read since (docs/file-formats.md §2.71, §2.73), so they carry no ``[H]``.
ROLES = {
    "Bats": "enemy [H]",
    "Bret": "plane bridge",
    "Buzzard": "flying enemy [H]",
    "Coffin": "coffin, also spawned by the Airship [H]",
    "Cowboy": "enemy [H]",
    "Doodskist": "coffin-like spawner [H]",
    "Dracula": "enemy, mid-boss candidate [H]",
    "Eviled": "final boss [H]",
    "Fragile": "breakable [H]",
    "Hangover": "plane bridge, 3-D quad",
    "Maja": "unknown [H]",
    "Mast": "ship mast [H]",
    "Mindbender": "enemy or hazard [H]",
    "Mutant": "enemy [H]",
    "Onmogelijk": "inert placement, final boss record",
    "Pile": "pile [H]",
    "Pirat": "enemy [H]",
    "Rotator": "rotating hazard or platform [H]",
    "Shark": "enemy [H]",
    "Skylift": "lift [H]",
    "Slimer": "enemy [H]",
    "Smoke": "unknown [H]",
    "Spitze": "enemy [H]",
    "Superpad": "launcher into the next or previous plane",
    "Trireme": "ship [H]",
    "Wall": "wall or door [H]",
    "Werewolf": "enemy [H]",
    "Whale": "sea creature [H]",
    "Zombie": "enemy [H]",
}


def _counts(counter: Mapping[str, int]) -> str:
    return ";".join(f"{name}={counter[name]}" for name in sorted(counter))


def parse_counts(cell: str) -> dict[str, int]:
    """The inverse of the ``name=count;…`` cells."""
    return {
        k: int(v) for k, v in (part.rsplit("=", 1) for part in cell.split(";") if part)
    }


def build_row(
    *,
    section: int,
    sublevel: int,
    world: str,
    world_kind: int,
    playfield: int,
    width_px: int,
    height_px: int,
    planes: Mapping[int, Sequence[str]],
    drawn: int,
    hidden: int,
    missing: Sequence[str],
) -> dict[str, object]:
    """One CSV row.  ``planes`` maps each active plane to the names placed in it.

    Raises :class:`ValueError` when the playfield's classes do not add up, or when a
    level that is not a screen misses a name that has no role in :data:`ROLES`.
    """
    level = f"{section}.{sublevel}"
    total = len(planes[playfield])
    if drawn + hidden + len(missing) != total:
        raise ValueError(
            f"{level}: drawn {drawn} + hidden {hidden} + missing {len(missing)} != {total}"
        )
    gone = Counter(missing)
    screen = world in SCREEN_WORLDS
    unlisted = sorted(set(gone) - set(ROLES))
    if unlisted and not screen:
        raise ValueError(f"{level}: no role for missing {', '.join(unlisted)}")
    traversal = [
        f"{name}@{plane}={count}"
        for name in TRAVERSAL
        for plane in sorted(planes)
        if (count := list(planes[plane]).count(name))
    ]
    airship = any("Airship" in names for names in planes.values())
    return {
        "section": section,
        "sublevel": sublevel,
        "world": world,
        "playfield_plane": playfield,
        "plane_count": len(planes),
        "width_px": width_px,
        "height_px": height_px,
        "plane_objects": " ".join(f"{p}:{len(planes[p])}" for p in sorted(planes)),
        "placements": total,
        "drawn": drawn,
        "hidden": hidden,
        "missing": len(missing),
        "missing_names": _counts(gone),
        "traversal": ";".join(traversal),
        "airship_kind": world_kind if airship else "",
        "role": "" if screen else ";".join(f"{n}={ROLES[n]}" for n in sorted(gone)),
        "note": SCREEN_NOTE if screen else "",
    }


def totals(
    rows: Iterable[Mapping[str, object]], sections: Iterable[int] = TODO_SECTIONS
) -> dict[str, dict[str, int]]:
    """Sums over the rows of ``sections``: one entry per world, plus ``"all"``."""
    wanted = set(sections)
    out: dict[str, dict[str, int]] = {}
    for row in rows:
        if int(str(row["section"])) not in wanted:
            continue
        for key in ("all", str(row["world"])):
            t = out.setdefault(
                key,
                dict.fromkeys(
                    ("levels", "placements", "drawn", "hidden", "missing"), 0
                ),
            )
            t["levels"] += 1
            for column in ("placements", "drawn", "hidden", "missing"):
                t[column] += int(str(row[column]))
    return out


def write_csv(rows: Iterable[Mapping[str, object]], path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def census(
    game_dir: Path, only: Container[tuple[int, int]] | None = None
) -> list[dict[str, object]]:
    """Load every sub-level of the install's section table (or ``only`` these) as rows."""
    from lomax_modern import exe_tables
    from lomax_modern.engine import load_level
    from lomax_modern.engine.backdrop_geom import variant_key
    from lomax_modern.engine.sections import resolve_level

    table = exe_tables.read_section_table(game_dir / "LOMAX.EXE")
    rows = []
    for section, entry in enumerate(table.entries):
        for sublevel in range(len(entry.sublevels)):
            if only is not None and (section, sublevel) not in only:
                continue
            where = resolve_level(table, section, sublevel)
            level = load_level(
                game_dir / "WORLDS" / f"{where.world}.WLD",
                playfield=where.playfield,
                backdrop_planes=where.backdrop,
                variant_key=variant_key(section, sublevel),
            )
            report = level.placement_report
            planes = {where.playfield: [e.name for e in level.gnmy]}
            planes.update({b.plane: [e.name for e in b.gnmy] for b in level.backdrops})
            rows.append(
                build_row(
                    section=section,
                    sublevel=sublevel,
                    world=where.world,
                    world_kind=entry.world_index,
                    playfield=where.playfield,
                    width_px=level.width_px,
                    height_px=level.height_px,
                    planes=planes,
                    drawn=report.drawn,
                    hidden=report.hidden_count,
                    missing=[e.name for e in report.missing],
                )
            )
    return rows


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n", 1)[0])
    parser.add_argument("game_dir", nargs="?", default=os.environ.get("LOMAX_GAME_DIR"))
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="CSV to write")
    args = parser.parse_args(argv)
    if not args.game_dir or not Path(args.game_dir).is_dir():
        parser.error("give the game folder or set LOMAX_GAME_DIR")
    game_dir = Path(args.game_dir)
    if args.out.resolve().is_relative_to(game_dir.resolve()):
        parser.error("--out must not be inside the game folder")
    rows = census(game_dir)
    write_csv(rows, args.out)
    t = totals(rows)["all"]
    print(
        f"{len(rows)} sub-levels written; to build: "
        + ", ".join(f"{k} {v}" for k, v in t.items())
    )
    return 0


if __name__ == "__main__":
    sys.path.insert(0, str(ROOT / "src"))
    sys.exit(main())
