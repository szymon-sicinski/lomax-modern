"""Synthetic fixtures for the ``Finish`` lift tests (docs/file-formats.md §2.38.e).  No game bytes.

One plane with a flat floor and a ``Finish`` record placed at ``(LIFT_X, LIFT_Y)``; the ``Start``
carries the 0x4000 role bit as in the real files.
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

W, H, FLOOR_ROW = (
    120,
    40,
    34,
)  # the floor surface is (FLOOR_ROW + 1) * 16 = 560 = LIFT_Y + 102
LIFT_X, LIFT_Y = 800, 458  # as 0.2's lift (5077, 458), moved into a short plane


def finish_world(
    tmp_path: Path,
    *,
    flags: int = 0,
    placements: int = 1,
    floor_row: int = FLOOR_ROW,
) -> Path:
    """``placements`` ``Finish`` placements (each at LIFT_X + 400 * i) over one flat floor."""
    cells = [(0, 0xC0 if row == floor_row else 0) for row in range(H) for _ in range(W)]
    records = [("Start", 0x10, []), ("Finish", 0, [])]
    entries = [(0, 98, 407, 0x4000, (1,), None)] + [
        (1, LIFT_X + 400 * i, LIFT_Y, flags, (), None) for i in range(placements)
    ]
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
    path = tmp_path / "FIN.WLD"
    path.write_bytes(build_container(chunks, endian=">"))
    return path


def finish_state(tmp_path: Path, *, below: int = 102, dx: float = 0.0, **kw):
    """A state with the hero grounded ``below`` px under the lift (feet = lift y + below),
    centred ``dx`` px right of it; no entry sequence, keys free."""
    state = new_game_state(load_level(finish_world(tmp_path, **kw)))
    p = state.player
    p.on_ground = True
    p.x = LIFT_X + dx - p.width / 2
    p.y = LIFT_Y + below - p.height
    state.camera = CameraRig.snap(
        state.level, p, state.view_w
    )  # the pit check reads it
    return state


# --- an asymmetric multi-layer clip for the draw tests ----------------------------------------

#: (dx, dy, width, height, palette slot, pixels): distinct sizes, offsets and slots.
POSE_LAYERS = (
    (-10, -8, 6, 4, 3, (1,) * 24),
    (-2, -3, 3, 2, 7, (0, 5, 6, 7, 0, 8)),
    (4, 1, 2, 5, 5, tuple(range(1, 11))),
)
OTHER_POSE_LAYERS = ((0, 0, 2, 2, 9, (9,) * 4),)  # pose 1: never drawn at pose 0


def asym_clip(rate: int = 0) -> SpriteClip:
    def pose(layers):
        return tuple(
            HudSprite(dx, dy, w, h, px, slot) for dx, dy, w, h, slot, px in layers
        )

    return SpriteClip(rate, (pose(POSE_LAYERS), pose(OTHER_POSE_LAYERS)), None)


def with_clips(state, **clips):
    """``state.level`` with ``entry_clips`` replaced (``Level`` is frozen)."""
    state.level = replace(state.level, entry_clips=dict(clips))
    return state
