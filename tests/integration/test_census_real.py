"""S0-03 census regression for sub-levels 0.0, 0.1 and 0.2 against a real install (opt-in).

Set ``LOMAX_GAME_DIR`` to run.  Read-only on the install; asserts names, counts and
integers only (no game bytes, no digests).  The expected counts are the committed
census (``docs/research/data/first-world-census.csv``), so the file and the engine
cannot drift apart silently.
"""

from __future__ import annotations

import csv
import os
from collections import Counter
from pathlib import Path

import pytest

from lomax_modern import anim_clip, wld
from lomax_modern.anim_nmy import anim_tag_name
from lomax_modern.engine import load_level
from lomax_modern.engine.level import (
    GENERATOR_SPAWNED_FLAG,
    PLACEMENT_HIDDEN,
    PLACEMENT_IDLE_CLIPS,
    _records_for,
)

GAME_DIR = os.environ.get("LOMAX_GAME_DIR")

pytestmark = [
    pytest.mark.realgame,
    pytest.mark.skipif(
        not GAME_DIR or not Path(GAME_DIR).is_dir(),
        reason="set LOMAX_GAME_DIR to a Lomax installation to run",
    ),
]

CENSUS = (
    Path(__file__).resolve().parents[2]
    / "docs"
    / "research"
    / "data"
    / "first-world-census.csv"
)

#: The names section 0 still lacks a handler for (roadmap 53 §3): the S0 object list.
S0_MISSING = {
    "0.0": set(),
    "0.1": set(),  # S0-13 built Foreground, the playfield Parallax and the Ballon
    "0.2": set(),
    "1.0": set(),  # LV-06: Boot, Tonnetje and Blowfish built; nothing of 1.0 is missing
    "3.0": set(),  # LV-14a built the Barrel
    "3.1": set(),
    "3.2": set(),  # LV-24 built the Bubble: 3.2 is fully modelled
    "5.1": set(),  # LV-30 built Lock, ForceScrolling, Pinball, EndSpikes and Obstacle; LV-31 the Airship
}


def _rows(level_id: str) -> list[dict]:
    with CENSUS.open(newline="", encoding="utf-8") as handle:
        return [row for row in csv.DictReader(handle) if row["level"] == level_id]


def _load(level_id: str):
    rows = _rows(level_id)
    assert rows, f"no census rows for {level_id}"
    head = rows[0]
    world = Path(GAME_DIR or "") / "WORLDS" / f"{head['world']}.WLD"
    backdrop = tuple(int(p) for p in head["backdrop_planes"].split())
    return rows, load_level(
        world, playfield=int(head["playfield_plane"]), backdrop_planes=backdrop
    )


def _is_hidden(entry) -> bool:
    prefix = (entry.name or "")[:4]
    spawned = prefix == "Pots" or (
        prefix in ("Henc", "Mega", "Loos") and entry.flags & GENERATOR_SPAWNED_FLAG
    )
    return spawned or prefix in PLACEMENT_HIDDEN


@pytest.mark.parametrize("level_id", ["0.0", "0.1", "0.2", "1.0", "3.0", "3.1", "3.2", "5.1"])
def test_census_counts_and_classes(level_id: str) -> None:
    rows, level = _load(level_id)
    report = level.placement_report
    assert report is not None
    # Counts per name equal the committed census.
    assert Counter(e.name for e in level.gnmy) == {
        r["name"]: int(r["count"]) for r in rows
    }
    head = rows[0]
    assert (report.total, report.drawn, report.hidden_count, len(report.missing)) == (
        int(head["placements"]),
        int(head["drawn"]),
        int(head["hidden_by_design"]),
        int(head["missing"]),
    )
    # Every placement is drawn, hidden by design, or listed as missing: exactly one.
    drawn_ids = {id(sp.entry) for sp in level.placed_sprites}
    missing_ids = {id(e) for e in report.missing}
    hidden_ids = {id(e) for e in level.gnmy if _is_hidden(e)}
    assert not drawn_ids & missing_ids and not drawn_ids & hidden_ids
    assert not missing_ids & hidden_ids
    assert drawn_ids | missing_ids | hidden_ids == {id(e) for e in level.gnmy}
    # ... and the missing names are exactly the S0 object list.
    assert {e.name for e in report.missing} == S0_MISSING[level_id]


@pytest.mark.parametrize("level_id", ["0.0", "0.1", "0.2"])
def test_drawn_layers_are_pose_zero_in_their_own_chunk_slot(level_id: str) -> None:
    """Re-derive each drawn placement's layers from the clip table, independently."""
    _, level = _load(level_id)
    world = wld.parse_file(level.path)
    records = _records_for(world)
    sprites = anim_clip.sprite_map(world)
    by_entry: dict[int, list] = {}
    for sp in level.placed_sprites:
        by_entry.setdefault(id(sp.entry), []).append(sp)
    checked = 0
    for index, entry in enumerate(level.gnmy):
        layers = by_entry.get(id(entry))
        if not layers:
            continue
        prefix = entry.name[:4]
        record = records[entry.type_index]  # the record the placement points at
        assert record.name == entry.name
        if prefix == "Fore":  # S0-13, §2.42.f: the record's FIRST clip
            tags = (anim_tag_name(record.anims[0].tag).strip(),)
        else:
            tags = PLACEMENT_IDLE_CLIPS[prefix]
        tag = tags[index % len(tags)]
        anim = next(a for a in record.anims if anim_tag_name(a.tag).strip() == tag)
        if prefix == "Rope":
            continue  # a stack of keyframe 0 plus the tip, pinned by the synthetic tests
        pose0 = anim_clip.pose_runs(anim.frames)[0]
        assert len(layers) == len(pose0), f"{entry.name} #{index}: layers != pose run 0"
        expected = sorted(
            anim_clip.sprite_for(sprites, kf[0]).flags & 0x7FFF for kf in pose0
        )
        assert sorted(sp.palette_slot for sp in layers) == expected
        checked += 1
    assert checked > 0


@pytest.mark.parametrize("level_id", ["0.0", "0.1", "0.2"])
def test_modelled_clips_use_one_slot_per_pose(level_id: str) -> None:
    """Draw paths that carry one slot per clip are right only if no pose mixes slots.

    Pins that fact for every clip of every modelled record the level places; a world
    where a pose mixed slots would need the per-layer path in those modules.
    """
    _, level = _load(level_id)
    world = wld.parse_file(level.path)
    records = _records_for(world)
    sprites = anim_clip.sprite_map(world)
    modelled = {
        "Beestjes", "Ufos", "Generator", "Henchlemming", "Jumppad", "Lorock",
        "Moneybag", "Revive", "Rope", "Thief", "Exit", "Birds",
    }  # fmt: skip
    seen = 0
    for name in {e.name for e in level.gnmy} & modelled:
        for entry in (e for e in level.gnmy if e.name == name):
            for anim in records[entry.type_index].anims:
                for run in anim_clip.pose_runs(anim.frames):
                    slots = {
                        anim_clip.sprite_for(sprites, kf[0]).flags & 0x7FFF
                        for kf in run
                        if anim_clip.sprite_for(sprites, kf[0]) is not None
                    }
                    assert len(slots) <= 1, (
                        f"{name} {anim_tag_name(anim.tag)} mixes slots"
                    )
                    seen += 1
    assert seen > 0


def test_the_finish_rows_are_modelled() -> None:
    """S0-10: ``Finish`` is the ``finish`` role, tested, in every level that has one."""
    with CENSUS.open(newline="", encoding="utf-8") as handle:
        rows = [r for r in csv.DictReader(handle) if r["name"] == "Finish"]
    assert rows
    assert {(r["census_role"], r["engine_status"]) for r in rows} == {
        ("finish", "tested")
    }


#: LV-04: after the Kippfelsen / Turm / Tumble family levels 1.0 and 1.1 are no longer missing
#: any of the three (Turm and Tumble are drawn by engine.tower, §2.54.l).
LV04_NAMES = {"Kippfelsen", "Turm", "Tumble"}
LV04_STILL_MISSING = {
    "1.0": set(),  # LV-06 built Blowfish, Boot and Tonnetje
    "1.1": set(),  # LV-08 built Swing (hidden: drawn by engine.swing); 1.1 is fully modelled
}


@pytest.mark.parametrize("level_id", ["1.0", "1.1"])
def test_levels_1_0_and_1_1_miss_none_of_the_lv04_names(level_id: str) -> None:
    rows, level = _load(level_id)
    report = level.placement_report
    assert report is not None
    assert Counter(e.name for e in level.gnmy) == {
        r["name"]: int(r["count"]) for r in rows
    }
    head = rows[0]
    assert (report.total, report.drawn, report.hidden_count, len(report.missing)) == (
        int(head["placements"]),
        int(head["drawn"]),
        int(head["hidden_by_design"]),
        int(head["missing"]),
    )
    missing = {e.name for e in report.missing}
    assert not missing & LV04_NAMES
    assert missing == LV04_STILL_MISSING[level_id]
    for row in rows:
        if row["name"] in LV04_NAMES:
            assert row["engine_status"] in ("tested", "partly")
            assert "engine." in row["engine_ref"]


#: LV-08: ``Swing`` (hidden by design: engine.swing draws it) and ``Spikes`` (drawn as their static
#: ``OUCH`` clip, hurting through engine.contact) are no longer missing in any level.
LV08_NAMES = {"Swing", "Spikes"}


def test_level_1_1_is_fully_modelled() -> None:
    rows, level = _load("1.1")
    report = level.placement_report
    assert report is not None
    assert int(rows[0]["missing"]) == 0 and len(report.missing) == 0
    swings = {r["name"]: int(r["count"]) for r in rows}["Swing"]
    assert swings == 3 and len(level.swing_art) == 3
    assert {n for n, _c, _r in report.hidden} >= {"Swing"}


def test_level_1_2_is_fully_modelled() -> None:
    rows, level = _load("1.2")
    report = level.placement_report
    assert report is not None
    assert len(report.missing) == 0  # LV-09 built the Flower
    counts = {r["name"]: int(r["count"]) for r in rows}
    assert (counts["Swing"], counts["Spikes"], counts["Flower"]) == (6, 15, 16)
    assert len(level.swing_art) == 6 and len(level.spikes_box) == 15
    assert len(level.flower_art) == 16
    assert int(rows[0]["missing"]) == len(report.missing) == 0
    assert {n for n, _c, _r in report.hidden} >= {"Flower"}


def test_the_lv09_rows_name_their_engine_code() -> None:
    with CENSUS.open(newline="", encoding="utf-8") as handle:
        rows = [r for r in csv.DictReader(handle) if r["name"] == "Flower"]
    assert rows
    for row in rows:
        assert row["engine_status"] == "tested"
        assert (
            row["engine_ref"].startswith("LV-09 section 2.56.")
            and "engine.flower" in row["engine_ref"]
        )


def test_the_lv08_rows_name_their_engine_code() -> None:
    with CENSUS.open(newline="", encoding="utf-8") as handle:
        rows = [r for r in csv.DictReader(handle) if r["name"] in LV08_NAMES]
    assert rows
    for row in rows:
        assert row["engine_status"] == "tested"
        assert (
            row["engine_ref"].startswith("LV-08 section 2.56.")
            and "engine." in row["engine_ref"]
        )
