"""LV-09: ``--modelled-through 1.2`` plays 1.0 -> 1.1 -> 1.2 and the ``Finish`` lift of 1.2 ends
section 1 (docs/file-formats.md §2.53, roadmap/56).  Synthetic worlds and tables only: the numbers
are the script's own inputs (a three-level section 1 and a section 2), never read from game data;
the hero is teleported under the lift (as ``test_finish_real`` does on a real install)."""

from __future__ import annotations

from pathlib import Path

import pytest

from lomax_modern.engine import load_level
from lomax_modern.engine import run as run_mod
from lomax_modern.engine import sequence as seq_mod
from lomax_modern.engine.run import run_slice
from lomax_modern.engine.sequence import (
    MODELLED_LIMIT,
    MODELLED_THROUGH,
    LevelCursor,
    parse_modelled_through,
)
from lomax_modern.exe_tables import SectionEntry, SectionTable
from tests.unit.test_sections_chain import (
    _lift_end_ticks,
    _lift_script,
    _world,
)


def _table() -> SectionTable:
    """Section 0: 3 sub-levels (world A); section 1: 3 (1.0, 1.1, 1.2; world B); section 2: 1."""
    return SectionTable(
        world_names=("A.WLD", "B.WLD"),
        entries=(
            SectionEntry(0b11, 0, 0, ((0,), (1,), (2,))),
            SectionEntry(0b11, 0, 1, ((0,), (1,), (2,))),
            SectionEntry(0b11, 0, 0, ((0,),)),
        ),
    )


def _cursor(paths, *, start=(1, 0), limit=(1, 2)) -> LevelCursor:
    return LevelCursor(
        _table(), *start, lambda r: paths[(r.section, r.sublevel)], limit=limit
    )


def test_modelled_through_accepts_1_2_and_the_default_is_5_0(monkeypatch) -> None:
    # LV-26 moved the default to 5.0; the synthetic table is parsed with the old floor of 1.2
    assert MODELLED_THROUGH == (5, 0) and MODELLED_LIMIT == (5, 1)
    monkeypatch.setattr(seq_mod, "MODELLED_THROUGH", (1, 2))
    assert parse_modelled_through("1.2", _table()) == (1, 2)


def test_the_cursor_walks_1_0_1_1_1_2_and_stops() -> None:
    cursor = _cursor({})
    assert cursor.has_next() and cursor.next_label() == "1.1"
    assert cursor.advance().sublevel == 1
    assert cursor.has_next() and cursor.next_label() == "1.2"
    assert cursor.advance().sublevel == 2
    assert (cursor.section, cursor.sublevel) == (1, 2)
    # the limit is 1.2: no hop beyond, no section hand-over to 2.0
    assert not cursor.has_next() and not cursor.has_next_section()
    assert cursor.next_label() is None


def test_a_wider_limit_hands_section_1_over_to_section_2() -> None:
    cursor = LevelCursor(_table(), 1, 2, lambda r: Path(r.world_file), limit=(2, 0))
    assert not cursor.has_next()
    assert cursor.next_section_target() == (2, 0) and cursor.next_label() == "2.0"


@pytest.fixture
def worlds(tmp_path: Path, monkeypatch):
    paths = {
        (1, 0): _world(tmp_path, "S1M0.WLD", finish=False),
        (1, 1): _world(tmp_path, "S1M1.WLD", finish=False),
        (1, 2): _world(tmp_path, "S1M2.WLD"),  # the lift
        (2, 0): _world(tmp_path, "S2M0.WLD"),
    }
    monkeypatch.setattr(
        run_mod, "_load_resolved", lambda path, resolved: load_level(path)
    )
    return paths


def test_the_lift_of_1_2_ends_section_1_at_the_limit(tmp_path: Path, worlds) -> None:
    cursor = _cursor(worlds, start=(1, 2))
    seen: list = []
    report, _ = run_slice(
        tmp_path,
        world_path=worlds[(1, 2)],
        max_ticks=_lift_end_ticks() + 300,
        script=_lift_script(seen, only_level="S1M2"),
        cursor=cursor,
        entry=False,
        stop_on_end=True,
    )
    final = seen[-1]
    assert final.level.name == "S1M2" and final.section_end and final.level_over
    assert not any(
        e.startswith("finish at") for e in report.events
    )  # no hand-over: the cap
    assert report.next_level is None and (cursor.section, cursor.sublevel) == (1, 2)
    assert report.ticks < _lift_end_ticks() + 300  # stop_on_end fired on the lift


def test_with_a_wider_limit_the_same_lift_hands_over_to_2_0(
    tmp_path: Path, worlds
) -> None:
    cursor = _cursor(worlds, start=(1, 2), limit=(2, 0))
    seen: list = []
    report, _ = run_slice(
        tmp_path,
        world_path=worlds[(1, 2)],
        max_ticks=_lift_end_ticks(),
        script=_lift_script(seen, only_level="S1M2"),
        cursor=cursor,
        entry=False,
        stop_on_end=False,
    )
    assert seen[-1].level.name == "S2M0" and (cursor.section, cursor.sublevel) == (2, 0)
    assert any(e.endswith("section 1 -> 2 (world A.WLD)") for e in report.events)
