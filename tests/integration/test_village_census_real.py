"""LV-11 census regression for the VILLAGE sub-levels 2.0, 2.1 and 4.0 against a real install (opt-in).

Set ``LOMAX_GAME_DIR`` to run.  Read-only on the install; asserts names, counts and integers only
(no game bytes, no digests).  The VILLAGE bank is the first non-MEDIEVAL art; the draw tables were
built from MEDIEVAL, so this pins, per level and per *name*, what is drawn, what is hidden by
design and what is still missing, against the committed census
(``docs/research/data/first-world-census.csv``).

``EXPECTED_MISSING`` is the work of LV-15..LV-16 (``Clock``,
``ScrollMap``, ``Zoom Colors``): a card that builds one of them must change this table.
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
from lomax_modern.engine.level import PLACEMENT_IDLE_CLIPS, _records_for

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

LEVELS = ["2.0", "2.1", "4.0"]

#: Placements drawn, by name (one entry = one placement, however many layers it has).
EXPECTED_DRAWN = {
    "2.0": {"Exit": 1, "Bridge": 10},
    "2.1": {"Foreground": 1, "Bridge": 1},
    "4.0": {
        "Beestjes": 10, "Henchlemming": 9, "Mega platform": 5, "Revive": 1, "Bridge": 12,
    },
}
#: Hidden by design, by name (drawn by their own module, spawned later, or invisible).
EXPECTED_HIDDEN = {
    "2.0": {
        "Music": 1, "Pots": 4, "Generator": 4, "Start": 1, "Barrel": 6, "Boulders": 2,
        "Clock": 1, "Zoom Colors": 1, "ScrollMap": 1,
    },
    "2.1": {
        "Music": 1, "Flower": 2, "Start": 1, "Pots": 1, "Generator": 1,
        "ScrollMap": 1, "Zoom Colors": 1,
    },
    "4.0": {
        "Generator": 7, "Pots": 6, "Henchlemming": 1, "Music": 1, "Ufos": 2, "Flower": 10,
        "Swing": 5, "Start": 1, "Ballon": 1, "Finish": 1,
        "ScrollMap": 1, "Zoom Colors": 1,
    },
}  # fmt: skip
#: Still missing, by name: nothing since LV-16 built Clock, Zoom Colors and the ScrollMap census role.
EXPECTED_MISSING: dict[str, dict[str, int]] = {"2.0": {}, "2.1": {}, "4.0": {}}


def _rows(level_id: str) -> list[dict]:
    with CENSUS.open(newline="", encoding="utf-8") as handle:
        return [row for row in csv.DictReader(handle) if row["level"] == level_id]


def _load(level_id: str):
    rows = _rows(level_id)
    assert rows, f"no census rows for {level_id}"
    head = rows[0]
    assert head["world"] == "VILLAGE"
    world = Path(GAME_DIR or "") / "WORLDS" / f"{head['world']}.WLD"
    backdrop = tuple(int(p) for p in head["backdrop_planes"].split())
    return rows, load_level(
        world, playfield=int(head["playfield_plane"]), backdrop_planes=backdrop
    )


@pytest.mark.parametrize("level_id", LEVELS)
def test_census_counts_and_classes_by_name(level_id: str) -> None:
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
    drawn_ids = {id(sp.entry) for sp in level.placed_sprites}
    drawn = Counter(e.name for e in level.gnmy if id(e) in drawn_ids)
    missing = Counter(e.name for e in report.missing)
    assert dict(drawn) == EXPECTED_DRAWN[level_id]
    assert dict(missing) == EXPECTED_MISSING[level_id]
    # Every placement falls in exactly one class: drawn, hidden by design, or missing.
    hidden = Counter()
    for name, count, _reason in report.hidden:
        hidden[name] += count
    # a Henchlemming can be both drawn (free) and hidden (generator-spawned): count by placement
    assert (
        sum(drawn.values()) + sum(hidden.values()) + sum(missing.values())
        == report.total
    )
    assert dict(hidden) == EXPECTED_HIDDEN[level_id]


@pytest.mark.parametrize("level_id", LEVELS)
def test_every_row_of_a_modelled_name_is_not_marked_unbuilt(level_id: str) -> None:
    """A name the engine draws or hides by design must not be a census ``not`` row."""
    rows = _rows(level_id)
    modelled = set(EXPECTED_DRAWN[level_id]) | set(EXPECTED_HIDDEN[level_id])
    for row in rows:
        if row["name"] in modelled:
            assert row["engine_status"] in ("tested", "partly"), row["name"]
        if row["name"] in EXPECTED_MISSING[level_id] and row["name"] not in (
            "ScrollMap",
            "Zoom Colors",
        ):
            assert row["engine_status"] == "not", row["name"]


@pytest.mark.parametrize("level_id", LEVELS)
def test_drawn_layers_are_pose_zero_in_their_own_chunk_slot(level_id: str) -> None:
    """Re-derive each drawn placement's layers from the clip table, independently.

    The VILLAGE bank's chunks carry their own palette slots (the walkers and the Mega platform
    differ from the MEDIEVAL ones); the check is that each layer's slot is its chunk's, not a
    constant of the draw table.
    """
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
        record = records[entry.type_index]
        assert record.name == entry.name
        if prefix == "Fore":
            tags = (anim_tag_name(record.anims[0].tag).strip(),)
        else:
            tags = PLACEMENT_IDLE_CLIPS[prefix]
        tag = tags[index % len(tags)]
        anim = next(a for a in record.anims if anim_tag_name(a.tag).strip() == tag)
        pose0 = anim_clip.pose_runs(anim.frames)[0]
        assert len(layers) == len(pose0), f"{entry.name} #{index}: layers != pose run 0"
        expected = sorted(
            anim_clip.sprite_for(sprites, kf[0]).flags & 0x7FFF for kf in pose0
        )
        assert sorted(sp.palette_slot for sp in layers) == expected
        checked += 1
    assert checked == sum(EXPECTED_DRAWN[level_id].values())
