"""S0-03: placements resolved by NMY record index, pose runs, and the playfield's own palette.

Every fixture is synthetic (tiny ``NMY``/``ANIM`` banks) — no game bytes.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from lomax_modern import art
from lomax_modern.engine import load_level
from tests.fixtures import synth
from tests.fixtures.synth import anim_payload, backdrop_palettes, backdrop_world

END = 0x80
# Sprite byte b -> ANIM type_index b - 1.
S1 = anim_payload(1, width=2, height=2, type_index=0, pixels=bytes([1]) * 4)
S2 = anim_payload(1, width=2, height=2, type_index=1, pixels=bytes([2]) * 4)


def _write(tmp_path: Path, data: bytes) -> Path:
    path = tmp_path / "L.WLD"
    path.write_bytes(data)
    return path


def _level(tmp_path: Path, records, gnmy, sprites):
    data = backdrop_world([{"w": 40, "h": 30, "gnmy": gnmy}], records=records, sprites=sprites)
    return load_level(_write(tmp_path, data))


def _pad_clip(first_pose):
    """A ``PAD`` clip of 9 poses; pose 0 is ``first_pose``, the others one layer each."""
    return ("PAD", tuple(first_pose) + ((1, 1, 0, 0, END),) * 8)


# --- 1. record by type_index ------------------------------------------------------------


def test_placed_sprite_uses_the_record_its_type_index_points_at(tmp_path: Path) -> None:
    records = (
        ("Beestjes", 0, (("EINS", ((1, 1, 0, 0, END),)), ("DREI", ((1, 1, 0, 0, END),)))),
        ("Beestjes", 0, (("EINS", ((2, 1, 0, 0, END),)), ("DREI", ((2, 1, 0, 0, END),)))),
    )
    gnmy = [(1, 10, 10, 0, (), None), (0, 30, 10, 0, (), None)]
    level = _level(tmp_path, records, gnmy, (S1, S2))
    second, first = level.placed_sprites
    assert second.indices[0] == 2  # type index 1 -> the SECOND Beestjes record
    assert first.indices[0] == 1


def test_pad_and_revive_poses_use_their_type_index_record(tmp_path: Path) -> None:
    def pad(sprite):
        return ("Jumppad", 0, (_pad_clip(((sprite, 1, 0, 0, 0), (sprite, 1, 0, 0, END))),))

    def revive(sprite):
        clip = ((sprite, 1, 0, 0, END),)
        return ("Revive", 0, (("EINS", clip), ("ZWEI", clip)))

    records = (pad(1), pad(2), revive(1), revive(2))
    gnmy = [(1, 10, 10, 0, (), None), (3, 50, 10, 0, (), None)]
    level = _level(tmp_path, records, gnmy, (S1, S2))
    assert level.pad_poses[0][0][0].indices[0] == 2
    assert level.revive_poses[0]["EINS"][0].indices[0] == 2
    assert level.revive_poses[0]["ZWEI"][0].indices[0] == 2
    gnmy = [(0, 10, 10, 0, (), None), (2, 50, 10, 0, (), None)]
    level = _level(tmp_path, records, gnmy, (S1, S2))
    assert level.pad_poses[0][0][0].indices[0] == 1
    assert level.revive_poses[0]["EINS"][0].indices[0] == 1


# --- 2. pose runs and per-layer palette slots -------------------------------------------

# Three layers of decreasing area (base-layer-first sort keeps this order), three slots.
L1 = anim_payload(1, width=3, height=1, type_index=0, flags=3, pixels=bytes([1]) * 3)
L2 = anim_payload(1, width=2, height=1, type_index=1, flags=7, pixels=bytes([2]) * 2)
L3 = anim_payload(1, width=1, height=1, type_index=2, flags=5, pixels=bytes([3]))
POSE = ((1, 1, 0, 0, 0), (2, 1, 0, 0, 0), (3, 1, 0, 0, END))
SLOTS = {1: 3, 2: 7, 3: 5}  # pixel index -> its own ANIM chunk's slot


def _slots_by_pixel(layers) -> dict[int, int | None]:
    return {s.indices[0]: s.palette_slot for s in layers}


def test_pose_is_the_first_0x80_run_not_every_keyframe_of_the_first_step(tmp_path: Path) -> None:
    # Run 1 = two layers (flags 0, END); run 2 reuses step 1 and must not be drawn.
    clip = ((1, 1, 0, 0, 0), (2, 1, 0, 0, END), (3, 1, 0, 0, END))
    records = (("Henchlemming", 0x10, (("STAY", clip),)),)
    level = _level(tmp_path, records, [(0, 10, 10, 0, (0,), None)], (L1, L2, L3))
    assert [s.indices[0] for s in level.placed_sprites] == [1, 2]


def test_placed_sprite_layers_keep_their_own_palette_slots(tmp_path: Path) -> None:
    records = (("Henchlemming", 0x10, (("STAY", POSE),)),)
    level = _level(tmp_path, records, [(0, 10, 10, 0, (0,), None)], (L1, L2, L3))
    assert [s.indices[0] for s in level.placed_sprites] == [1, 2, 3]
    assert _slots_by_pixel(level.placed_sprites) == SLOTS


def test_pad_pose_layers_keep_their_own_palette_slots(tmp_path: Path) -> None:
    records = (("Jumppad", 0x10, (_pad_clip(POSE),)),)
    level = _level(tmp_path, records, [(0, 10, 10, 0, (0,), None)], (L1, L2, L3))
    pose0 = level.pad_poses[0][0]
    assert [s.indices[0] for s in pose0] == [1, 2, 3]
    assert _slots_by_pixel(pose0) == SLOTS


def test_revive_layers_keep_their_own_palette_slots(tmp_path: Path) -> None:
    records = (("Revive", 0x10, (("EINS", POSE), ("ZWEI", POSE))),)
    level = _level(tmp_path, records, [(0, 10, 10, 0, (0,), None)], (L1, L2, L3))
    for tag in ("EINS", "ZWEI"):
        assert _slots_by_pixel(level.revive_poses[0][tag]) == SLOTS


# --- 3. Level.palette is the playfield plane's own palette -------------------------------


def test_level_palette_is_the_playfield_planes_palette(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    real = synth.head_payload
    calls = iter(range(2))

    def head(w, h, *, endian=">", palettes=None):
        plane = next(calls)
        shifted = [[(c + 11 * plane) & 0x7FFF for c in slot] for slot in palettes]
        return real(w, h, endian=endian, palettes=shifted)

    monkeypatch.setattr(synth, "head_payload", head)
    data = backdrop_world([{"w": 4, "h": 4}, {"w": 4, "h": 4}])
    path = _write(tmp_path, data)
    base = backdrop_palettes()[art.DEFAULT_PALETTE_SLOT]
    for plane in (0, 1):
        level = load_level(path, playfield=plane)
        expect = art.Palette(
            slot=art.DEFAULT_PALETTE_SLOT,
            colours=tuple(art.rgb15_to_rgb8((c + 11 * plane) & 0x7FFF) for c in base),
        )
        assert level.palette == expect
    assert load_level(path, playfield=0).palette != load_level(path, playfield=1).palette
    with pytest.raises(art.ArtError):
        load_level(path, playfield=2)
