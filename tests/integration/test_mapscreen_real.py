"""MAP-06 against a real installation (opt-in).  Read-only; integers only."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from lomax_modern.engine.mapscreen import Rect, camera_x, load_map_data

GAME_DIR = os.environ.get("LOMAX_GAME_DIR")

pytestmark = [
    pytest.mark.realgame,
    pytest.mark.skipif(
        not GAME_DIR or not Path(GAME_DIR).is_dir(),
        reason="set LOMAX_GAME_DIR to a Lomax installation to run",
    ),
]

#: The node table of ``docs/file-formats.md`` §2.66.b, section 0 first.
NODES = (
    (88, 181), (139, 170), (162, 166), (168, 181), (198, 180), (230, 164), (274, 156),
    (301, 156), (372, 155), (331, 180), (410, 159), (440, 158), (422, 175), (486, 154),
    (489, 175), (524, 159), (521, 181), (571, 157), (573, 173), (633, 157), (661, 154),
)  # fmt: skip


@pytest.mark.parametrize(("view_w", "panel_x"), [(320, 177), (426, 283)])
def test_real_map_data(view_w: int, panel_x: int) -> None:
    data = load_map_data(GAME_DIR or "", view_w)

    assert (data.plane_w, data.plane_h) == (960, 240)
    assert data.picture_w == 716  # A.6: opaque pixels x 0 ... 715
    assert len(data.nodes) == 21
    assert data.nodes == NODES
    assert data.crate == (50, 53)
    assert data.panel == Rect(panel_x, 39, 134, 38)


def test_real_camera_for_the_first_six_sections() -> None:
    data = load_map_data(GAME_DIR or "", 320)
    cameras = [camera_x(x, data.view_w, data.picture_w) for x, _ in data.nodes[:6]]
    assert cameras == [0, 0, 2, 8, 38, 70]  # the original's targets, §2.66.b
