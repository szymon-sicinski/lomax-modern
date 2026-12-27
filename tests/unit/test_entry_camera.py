"""The camera does not move during a level entry (§2.20.c): synthetic levels only.

The original seats ``cam.y = floor - 160`` at init (the floor probe scans 100 cell rows) and
skips the vertical step while hero state bit ``0x40`` is set, i.e. until the landing.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from lomax_modern.engine import Input, load_level, new_game_state
from lomax_modern.engine.state import GameState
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

W, H, FLOOR_ROW = 80, 40, 29  # floor surface 480, level 640 px high
FLOOR = 480
CAM_Y = FLOOR - 160  # inside the clamp 16 .. 640 - 240
IDLE = Input()

# Start y: floor within 7 rows of the Start; floor 16 rows below it (beyond the old probe).
STARTS = [407, 221]


def _state(tmp_path: Path, start_y: int) -> GameState:
    cells = [(0, 0xC0 if row == FLOOR_ROW else 0) for row in range(H) for _ in range(W)]
    chunks = [
        ("WRLD", b"PS-X" + b"\0" * 4),
        ("NMY", nmy_records_payload([("Start", 0x10, [])])),
        ("PARA", b"\0" * 8),
        ("HEAD", head_payload(W * 2, H * 2)),
        ("TTAB", ttab_payload([[0, 0, 0, 0, 0, 0, 0, 0]])),
        ("MAP", map_payload(W * 2, H * 2, cells=cells)),
        ("GNMY", gnmy_entries_payload([(0, 89, start_y, 0, (1,), None)])),
        ("MACR", b"\0" * 8),
        ("PAGE", b"\0" * 8),
        ("CELL", cell_payload([bytes(64)])),
        ("ANIM", anim_frames_payload(0, (bytes([5]) * 16,), width=4, height=4)),
        ("END", b""),
    ]
    path = tmp_path / "TEST.WLD"
    path.write_bytes(build_container(chunks, endian=">"))
    return new_game_state(load_level(path), entry=True)


def _cam_ys_to(state: GameState, attr: str, extra: int = 30) -> list[int]:
    """The camera y from before the first tick until ``extra`` ticks past control."""
    ys = [state.camera.cam_y]
    for _ in range(600):
        state.tick(IDLE)
        ys.append(state.camera.cam_y)
        control = getattr(state.entry, attr)
        if control >= 0 and state.tick_count >= control + extra:
            return ys
    raise AssertionError("control not reached")


@pytest.mark.parametrize("start_y", STARTS)
def test_fresh_entry_camera_never_moves(tmp_path: Path, start_y: int) -> None:
    state = _state(tmp_path, start_y)
    assert state.entry.respawn_point == (89, FLOOR)
    ys = _cam_ys_to(state, "control_tick")
    assert set(ys) == {CAM_Y}


@pytest.mark.parametrize("start_y", STARTS)
def test_respawn_camera_never_moves(tmp_path: Path, start_y: int) -> None:
    state = _state(tmp_path, start_y)
    _cam_ys_to(state, "control_tick")
    state.respawn()
    assert state.player.y + state.player.height == FLOOR  # not left in mid-air
    ys = _cam_ys_to(state, "respawn_control_tick")
    assert set(ys) == {CAM_Y}
