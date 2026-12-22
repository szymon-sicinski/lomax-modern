"""FL68 (B1): the 320-wide view is pinned byte for byte (docs/roadmap/51 §7.1).

``GameState.view_w`` is plumbed through the camera, ``render_tiles``, level entry and
``run_slice``.  At 320 nothing may change, so this module digests 300 rendered frames
plus the end state of a *synthetic* level (our own fixture, no game data) for the
``--textbox readable`` (requested explicitly; no longer the default, FL86) and for ``--authentic`` (``original``), and the
digests were computed on ``main`` before the change.
"""

from __future__ import annotations

import hashlib
from array import array
from pathlib import Path
from types import SimpleNamespace

import pytest

from lomax_modern.engine import Input, run_slice
from lomax_modern.engine.state import _clamp_cam_x
from tests.unit.test_render_tiles import (
    BLUE_CELL,
    BLUE_TILE,
    GREEN15,
    RED15,
    RED_CELL,
    RED_TILE,
    _world,
)

FRAMES = 300
WIDTH_CELLS, HEIGHT_CELLS = 100, 40  # 800 x 320 px: scrolls in x, short in y

#: Pinned on ``main`` before the view_w change; the same at view_w = 320 after it.
GOLDEN = {
    "readable": "58f17948c12c9509a28251aa9e8cf767db5b3756832362ad46efceccdb8ad99d",
    "original": "58f17948c12c9509a28251aa9e8cf767db5b3756832362ad46efceccdb8ad99d",
}


def _world_file(tmp_path: Path) -> Path:
    overrides = {}
    for x in range(WIDTH_CELLS):
        overrides[(x, HEIGHT_CELLS - 1)] = (1, 1)  # the solid floor, blue
        if x % 7 == 0:
            overrides[(x, HEIGHT_CELLS - 2)] = (1, 0)  # blue marks that scroll past
    data = _world(
        WIDTH_CELLS,
        HEIGHT_CELLS,
        cells=[RED_CELL, BLUE_CELL],
        records=[RED_TILE, BLUE_TILE],
        map_overrides=overrides,
        palette_slot1={1: RED15, 2: GREEN15},
    )
    path = tmp_path / "GOLD.WLD"
    path.write_bytes(data)
    return path


def _script(tick: int, state) -> Input:
    """Run right, hop twice, turn back: moves the camera both ways and in y."""
    right = tick < 200
    return Input(
        right=right,
        left=tick >= 230,
        jump=tick % 60 in range(10, 22),
    )


def _digest(tmp_path: Path, text_box: str) -> str:
    world = _world_file(tmp_path)
    h = hashlib.sha256()

    def sink(i: int, frame) -> None:
        h.update(f"{i}:{frame.width}x{frame.height}:".encode())
        h.update(array("H", frame.pixels).tobytes())

    report, final = run_slice(
        tmp_path,
        world_path=world,
        max_ticks=FRAMES,
        on_frame=sink,
        text_box=text_box,
        stop_on_end=False,
    )
    # The end state: the report text carries the hero, the camera and the counters.
    h.update(report.format().encode())
    h.update(array("H", final.pixels).tobytes())
    return h.hexdigest()


@pytest.mark.parametrize("text_box", ["readable", "original"])
def test_320_view_is_byte_identical(tmp_path: Path, text_box: str) -> None:
    assert _digest(tmp_path, text_box) == GOLDEN[text_box]


def test_clamp_cam_x_known_answers() -> None:
    wide = SimpleNamespace(width_px=1000)
    assert _clamp_cam_x(wide, 500, 427) == 287
    assert _clamp_cam_x(wide, 100, 427) == 0
    assert _clamp_cam_x(wide, 990, 427) == 573


def test_view_w_reaches_the_camera_and_the_frame(tmp_path: Path) -> None:
    """At a width other than 320 the frame and the camera follow ``view_w`` (opt-in)."""
    world = _world_file(tmp_path)
    frames = []
    run_slice(
        tmp_path,
        world_path=world,
        max_ticks=40,
        on_frame=lambda i, frame: frames.append(frame),
        view_w=427,
        stop_on_end=False,
    )
    assert {(f.width, f.height) for f in frames} == {(427, 240)}
    narrow = []
    run_slice(
        tmp_path,
        world_path=world,
        max_ticks=40,
        on_frame=lambda i, frame: narrow.append(frame),
        stop_on_end=False,
    )
    assert {(f.width, f.height) for f in narrow} == {(320, 240)}
