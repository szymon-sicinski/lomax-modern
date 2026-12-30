"""The writer and the totals of ``scripts/census_all.py``, on synthetic rows."""

from __future__ import annotations

import csv
import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
COMMITTED = ROOT / "docs" / "research" / "data" / "all-levels-census.csv"


def _load():
    path = ROOT / "scripts" / "census_all.py"
    spec = importlib.util.spec_from_file_location("census_all_under_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ca = _load()


def _row(**over):
    kw = {
        "section": 8,
        "sublevel": 0,
        "world": "HAUNTED",
        "world_kind": 2,
        "playfield": 4,
        "width_px": 5600,
        "height_px": 480,
        "planes": {
            6: ["Finish", "Jumppad", "Jumppad"],
            4: ["Superpad", "Pirat", "Pirat", "Start", "Bats"],
        },
        "drawn": 1,
        "hidden": 1,
        "missing": ["Pirat", "Superpad", "Pirat"],
    }
    kw.update(over)
    return ca.build_row(**kw)


def test_row_counts_the_playfield_and_shows_every_plane() -> None:
    row = _row()
    assert (row["placements"], row["drawn"], row["hidden"], row["missing"]) == (
        5,
        1,
        1,
        3,
    )
    assert row["plane_count"] == 2
    assert row["plane_objects"] == "4:5 6:3"
    assert row["traversal"] == "Finish@6=1;Superpad@4=1;Jumppad@6=2"
    assert row["missing_names"] == "Pirat=2;Superpad=1"
    assert ca.parse_counts(row["missing_names"]) == {"Pirat": 2, "Superpad": 1}
    assert (
        row["role"]
        == "Pirat=enemy [H];Superpad=launcher into the next or previous plane"
    )
    assert row["airship_kind"] == ""
    assert row["note"] == ""


def test_airship_kind_is_the_world_kind_where_an_airship_is_placed() -> None:
    row = _row(planes={4: ["Airship"]}, drawn=0, hidden=1, missing=[], world_kind=0)
    assert row["airship_kind"] == 0
    assert row["traversal"] == "Airship@4=1"


@pytest.mark.parametrize("world", ["MAP", "TITLE"])
def test_screen_worlds_carry_the_note_and_no_role(world: str) -> None:
    row = _row(
        world=world,
        planes={4: ["Map Control"]},
        drawn=0,
        hidden=0,
        missing=["Map Control"],
    )
    assert row["note"] == "driven by their screens, not a gap"
    assert row["role"] == ""
    assert row["missing"] == 1


def test_a_missing_name_without_a_role_fails_loudly() -> None:
    with pytest.raises(ValueError, match="no role for missing Newthing"):
        _row(planes={4: ["Newthing"]}, drawn=0, hidden=0, missing=["Newthing"])


def test_classes_that_do_not_add_up_fail() -> None:
    with pytest.raises(ValueError, match=r"8\.0: .* != 5"):
        _row(drawn=2)


def test_totals_cover_only_the_sections_to_build() -> None:
    rows = [
        _row(),
        _row(section=18, world="ED"),
        _row(section=5),  # done
        _row(section=21, world="BONUS"),  # bonus
    ]
    one = {"levels": 1, "placements": 5, "drawn": 1, "hidden": 1, "missing": 3}
    assert ca.totals(rows) == {
        "all": {k: 2 * v for k, v in one.items()},
        "HAUNTED": one,
        "ED": one,
    }


def test_writer_round_trip(tmp_path: Path) -> None:
    out = tmp_path / "new" / "census.csv"
    ca.write_csv([_row(), _row(section=9)], out)
    with out.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    assert tuple(rows[0]) == ca.COLUMNS
    assert rows == [{k: str(v) for k, v in _row(section=s).items()} for s in (8, 9)]
    assert b"\r" not in out.read_bytes()
    assert ca.totals(rows)["all"]["missing"] == 6  # totals read the CSV's strings too


def test_refuses_to_write_into_the_game_folder(tmp_path: Path) -> None:
    with pytest.raises(SystemExit):
        ca.main([str(tmp_path), "--out", str(tmp_path / "census.csv")])
    assert not (tmp_path / "census.csv").exists()


def test_committed_census_covers_the_section_table_and_the_plan_totals() -> None:
    with COMMITTED.open(newline="", encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    assert len(rows) == len({(r["section"], r["sublevel"]) for r in rows}) == 47
    assert ca.totals(rows)["all"] == {
        "levels": 25,
        "placements": 1500,
        "drawn": 235,
        "hidden": 615,
        "missing": 650,
    }
    screens = [r for r in rows if r["world"] in ca.SCREEN_WORLDS]
    assert [r["section"] for r in screens] == ["22", "23", "23"]
    assert all(r["note"] == ca.SCREEN_NOTE for r in screens)
    assert not any(r["note"] for r in rows if r not in screens)
