"""LV-08 / LV-09: the committed census rows of ``Swing``, ``Spikes`` and ``Flower`` (no game needed)."""

from __future__ import annotations

import csv
from pathlib import Path

CENSUS = (
    Path(__file__).resolve().parents[2]
    / "docs"
    / "research"
    / "data"
    / "first-world-census.csv"
)


def _rows() -> list[dict]:
    with CENSUS.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def test_swing_and_spikes_rows_are_modelled() -> None:
    rows = [r for r in _rows() if r["name"] in ("Swing", "Spikes")]
    assert rows
    for r in rows:
        assert r["engine_status"] == "tested"
        assert r["census_role"] == r["name"].lower()
        assert (
            r["engine_ref"].startswith("LV-08 section 2.56.")
            and "engine." in r["engine_ref"]
        )


def test_level_1_1_misses_nothing() -> None:
    rows = [r for r in _rows() if r["level"] == "1.1"]
    assert {int(r["missing"]) for r in rows} == {0}
    head = rows[0]
    assert int(head["drawn"]) + int(head["hidden_by_design"]) == int(head["placements"])


def test_flower_rows_are_modelled() -> None:
    rows = [r for r in _rows() if r["name"] == "Flower"]
    assert {r["level"] for r in rows} >= {"1.2", "2.1", "4.0"}
    for r in rows:
        assert r["engine_status"] == "tested"
        assert r["census_role"] == "flower"
        assert (
            r["engine_ref"].startswith("LV-09 section 2.56.")
            and "engine.flower" in r["engine_ref"]
        )


def test_level_1_2_is_fully_modelled() -> None:
    rows = [r for r in _rows() if r["level"] == "1.2"]
    unbuilt = {r["name"]: int(r["count"]) for r in rows if r["engine_status"] == "not"}
    assert unbuilt == {}  # LV-09 built the Flower; S0-13 had built Foreground
    assert int(rows[0]["missing"]) == sum(unbuilt.values())
    flowers = {r["name"]: int(r["count"]) for r in rows}["Flower"]
    assert flowers == 16
    head = rows[0]
    assert int(head["drawn"]) + int(head["hidden_by_design"]) + int(
        head["missing"]
    ) == int(head["placements"])
