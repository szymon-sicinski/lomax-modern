"""Synthetic fixtures for the ``Timer`` tests (docs/file-formats.md §2.67.d).  No game bytes.

One plane with a flat floor, a ``Start`` above it, a ``Timer`` with ``p1`` seconds and, on request,
a ``Finish`` lift.  The digit clip is one solid 3 x 2 block per pose, its pixel value = digit + 1.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from lomax_modern.engine import load_level, new_game_state
from lomax_modern.engine.hud import HudSprite
from lomax_modern.engine.level import SpriteClip
from lomax_modern.engine.state import CameraRig
from tests.fixtures.synth import (
    anim_frames_payload,
    build_container,
    cell_payload,
    gnmy_entries_payload,
    head_payload,
    map_payload,
    nmy_records_payload,
    ttab_payload,
)

W, H, FLOOR_ROW = 120, 40, 34  # the floor surface is y 560
START_X, START_Y = 98, 407
LIFT_X, LIFT_Y = 800, 458
DIGIT_DX, DIGIT_DY, DIGIT_W, DIGIT_H, DIGIT_SLOT = -1, -1, 3, 2, 6


def timer_world(
    tmp_path: Path, *, p1: int | None = 54, lift: bool = False, pit_col: int = W
) -> Path:
    """``p1=None`` places no ``Timer`` at all.  Columns from ``pit_col`` on have no floor."""
    cells = [
        (0, 0xC0 if row == FLOOR_ROW and col < pit_col else 0)
        for row in range(H)
        for col in range(W)
    ]
    records = [("Start", 0x10, []), ("Timer", 0x10, []), ("Finish", 0, [])]
    entries = [(0, START_X, START_Y, 0x4000, (1,), None)]
    if p1 is not None:
        entries.append((1, 0, 0, 0x4000, (p1,), None))
    if lift:
        entries.append((2, LIFT_X, LIFT_Y, 0, (), None))
    chunks = [
        ("WRLD", b"PS-X" + b"\0" * 4),
        ("NMY", nmy_records_payload(records)),
        ("PARA", b"\0" * 8),
        ("HEAD", head_payload(W * 2, H * 2)),
        ("TTAB", ttab_payload([[0] * 8])),
        ("MAP", map_payload(W * 2, H * 2, cells=cells)),
        (
            "GNMY",
            gnmy_entries_payload(
                entries, trailer=len(gnmy_entries_payload(entries, trailer=0)) % 4
            ),
        ),
        ("MACR", b"\0" * 8),
        ("PAGE", b"\0" * 8),
        ("CELL", cell_payload([bytes(64)])),
        ("ANIM", anim_frames_payload(0, (bytes([5]) * 16,), width=4, height=4)),
        ("END", b""),
    ]
    path = tmp_path / "TIM.WLD"
    path.write_bytes(build_container(chunks, endian=">"))
    return path


def digit_clip() -> SpriteClip:
    pixels = DIGIT_W * DIGIT_H
    return SpriteClip(
        64,
        tuple(
            (HudSprite(DIGIT_DX, DIGIT_DY, DIGIT_W, DIGIT_H, (d + 1,) * pixels, DIGIT_SLOT),)
            for d in range(10)
        ),
        DIGIT_SLOT,
    )


def timer_state(tmp_path: Path, *, entry: bool = False, **kw):
    """A state on the synthetic plane; without ``entry`` the hero stands on the floor."""
    level = load_level(timer_world(tmp_path, **kw))
    level = replace(level, entry_clips={"ZAHL": digit_clip()})
    state = new_game_state(level, entry=entry)
    if not entry:
        state.player.on_ground = True
        state.player.y = (FLOOR_ROW + 1) * 16 - state.player.height
        state.camera = CameraRig.snap(level, state.player, state.view_w)  # the pit check
    return state
