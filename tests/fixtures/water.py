"""Synthetic fixtures for the ``Water`` tests (docs/file-formats.md §2.41).  No game bytes.

A 120 x 44 cell plane (1920 x 704 px, as 0.2's height) with a ``Water`` placement at
``(WATER_X, 689)`` flag ``0x4000`` (surface ``SURFACE`` = 669) and **no floor**: a pit.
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

W, H = 120, 44
WATER_X, WATER_Y = 125, 689
SURFACE = WATER_Y - 20  # 669
CAM_TOP = H * 16 - 240  # 464, the camera's bottom pin


def water_world(
    tmp_path: Path,
    *,
    flags: int = 0x4000,
    with_water: bool = True,
    floor_row: int | None = None,
) -> Path:
    cells = [(0, 0xC0 if row == floor_row else 0) for row in range(H) for _ in range(W)]
    records = [("Start", 0x10, []), ("Water", 0, [])]
    entries = [(0, 98, 407, 0x4000, (1,), None)]
    if with_water:
        entries.append((1, WATER_X, WATER_Y, flags, (), None))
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
    path = tmp_path / "WAT.WLD"
    path.write_bytes(build_container(chunks, endian=">"))
    return path


def water_state(
    tmp_path: Path, *, feet: float = 569.0, vy: float = 0.0, x: float = 1000.0, **kw
):
    """A state with the hero airborne at ``feet`` (the y of his feet) and the camera pinned."""
    state = new_game_state(load_level(water_world(tmp_path, **kw)))
    p = state.player
    p.on_ground = False
    p.x = x - p.width / 2
    p.y = feet - p.height
    p.vy = vy
    state.camera = CameraRig.snap(state.level, p, state.view_w)
    return state


# --- clips for the draw tests: 12 distinct WAV poses, asymmetric layers ------------------------


def _pose(*layers):
    return tuple(HudSprite(dx, dy, w, h, px, slot) for dx, dy, w, h, slot, px in layers)


def water_art(poses: int = 12) -> dict[str, SpriteClip]:
    """WAV1/WAV2: pose ``i`` has layers at dy ``-i`` (slot 5) and ``-i - 2`` (slot 3);
    WAV3 one layer slot 5 (4 x 3, every index 7), BACK one layer slot 6."""
    wav1 = SpriteClip(
        64,
        tuple(
            _pose((0, -i, 4, 2, 5, (1,) * 8), (0, -i - 2, 3, 2, 3, (2,) * 6))
            for i in range(poses)
        ),
        5,
    )
    wav2 = SpriteClip(
        64,
        tuple(
            _pose((0, -i - 1, 4, 2, 5, (3,) * 8), (0, -i - 3, 3, 2, 3, (4,) * 6))
            for i in range(poses)
        ),
        5,
    )
    wav3 = SpriteClip(0, (_pose((0, 5, 4, 3, 5, (7,) * 12)),), 5)
    back = SpriteClip(0, (_pose((0, 5, 4, 3, 6, (8,) * 12)),), 6)
    spl = SpriteClip(64, tuple(_pose((1, -2, 2, 2, 5, (9,) * 4)) for _ in range(15)), 5)
    bubl = SpriteClip(
        64, (_pose((0, 0, 2, 2, 7, (6,) * 4)), _pose((0, 0, 3, 3, 7, (6,) * 9))), 7
    )
    return {
        "WAV1": wav1,
        "WAV2": wav2,
        "WAV3": wav3,
        "BACK": back,
        "SPL2": spl,
        "SPLA": spl,
        "BUBL": bubl,
    }


def with_art(state, art=None):
    state.level = replace(
        state.level, water_art=art if art is not None else water_art()
    )
    return state


class RecordingFB:
    """A framebuffer that records ``blit_sprite`` calls as ``(x, y, w, h, palette, indices)``."""

    def __init__(self) -> None:
        self.calls: list[tuple] = []
        self.alphas: list[int | None] = []  # parallel to ``calls``

    def blit_sprite(self, indices, width, height, palette, x, y, **_kw) -> None:
        self.calls.append((x, y, width, height, palette, tuple(indices)))
        self.alphas.append(None)

    def blit_sprite_alpha(
        self, indices, width, height, palette, x, y, alpha, **_kw
    ) -> None:
        self.calls.append((x, y, width, height, palette, tuple(indices)))
        self.alphas.append(alpha)


def slot_palette(slot):
    """A palette callable that names its slot, so a test sees which slot a layer used."""
    return ("slot", slot)
