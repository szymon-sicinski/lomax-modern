"""Gate G1 for all 47 sub-levels against a real install (opt-in, ``LOMAX_GAME_DIR``).

Read-only; names and integers only.  The totals are those of docs/roadmap/62 §2.2.

A card that builds an object **lowers** the level's number in :data:`EXPECTED_MISSING`, moves the
same count from ``missing`` to ``drawn`` / ``hidden`` in :data:`TOTALS` and :data:`WORLDS`, and
rewrites the CSV with ``python3 scripts/census_all.py``.
"""

from __future__ import annotations

import csv
import importlib.util
import os
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
GAME_DIR = os.environ.get("LOMAX_GAME_DIR")

pytestmark = [
    pytest.mark.realgame,
    pytest.mark.skipif(
        not GAME_DIR or not Path(GAME_DIR).is_dir(),
        reason="set LOMAX_GAME_DIR to a Lomax installation to run",
    ),
]

_spec = importlib.util.spec_from_file_location(
    "census_all", ROOT / "scripts" / "census_all.py"
)
ca = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(ca)

#: Placements with no handler today, per level still to build.  Only ever goes down.
EXPECTED_MISSING = {
    "6.0": 44, "6.1": 24, "7.0": 33, "7.1": 32, "8.0": 24, "9.0": 47, "9.1": 27, "10.0": 7,
    "11.0": 23, "11.1": 36, "12.0": 10, "12.1": 3, "13.0": 21, "13.1": 26, "14.0": 43,
    "15.0": 21, "15.1": 25, "16.0": 58, "17.0": 7, "17.1": 2, "18.0": 56, "18.1": 31,
    "19.0": 11, "20.0": 34, "20.1": 5,
}  # fmt: skip

TOTALS = {"levels": 25, "placements": 1500, "drawn": 235, "hidden": 615, "missing": 650}
WORLDS = {"HAUNTED": (12, 713, 310), "WEST": (8, 564, 203), "ED": (5, 223, 137)}


@pytest.fixture(scope="module")
def rows() -> list[dict]:
    return ca.census(Path(GAME_DIR or ""))


def _by_level(rows) -> dict[str, dict]:
    return {f"{r['section']}.{r['sublevel']}": r for r in rows}


def test_the_section_table_has_47_sub_levels(rows) -> None:
    assert len(_by_level(rows)) == len(rows) == 47, (
        "the install's section table differs"
    )


def test_the_totals_of_the_plan(rows) -> None:
    t = ca.totals(rows)
    assert t["all"] == TOTALS, (
        "the install (or the engine's census) differs from roadmap 62 §2.2"
    )
    got = {
        w: (v["levels"], v["placements"], v["missing"])
        for w, v in t.items()
        if w != "all"
    }
    assert got == WORLDS


def test_every_level_to_build_has_an_expected_number(rows) -> None:
    todo = {k for k, r in _by_level(rows).items() if r["section"] in ca.TODO_SECTIONS}
    assert todo == set(EXPECTED_MISSING)


@pytest.mark.parametrize("level", list(EXPECTED_MISSING))
def test_missing_count_of_a_level_to_build(rows, level: str) -> None:
    row = _by_level(rows)[level]
    want = EXPECTED_MISSING[level]
    assert row["missing"] == want, (
        f"level {level}: {row['missing']} missing, expected {want} ({row['missing_names']}). "
        "Fewer: an object was built, lower the number here and regenerate the CSV. "
        "More: a regression."
    )


def test_the_finished_levels_miss_nothing(rows) -> None:
    done = {
        k: r["missing_names"]
        for k, r in _by_level(rows).items()
        if r["section"] not in ca.TODO_SECTIONS
        and r["world"] not in ca.SCREEN_WORLDS
        and r["missing"]
    }
    assert done == {}


def test_the_committed_csv_is_the_installs_census(rows) -> None:
    with ca.DEFAULT_OUT.open(newline="", encoding="utf-8") as handle:
        committed = list(csv.DictReader(handle))
    assert committed == [{k: str(v) for k, v in r.items()} for r in rows], (
        "docs/research/data/all-levels-census.csv is stale: run scripts/census_all.py"
    )
