"""FL81: the L1 ``Revive`` checkpoint on a real installation (opt-in, read-only).

Counts, positions and palette slots only; no frames or pixels are stored.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from lomax_modern.engine import load_level, new_game_state, render_tiles
from lomax_modern.engine.run import run_slice
from tests.unit.test_pit_death import pit_y

GAME_DIR = os.environ.get("LOMAX_GAME_DIR")

pytestmark = [
    pytest.mark.realgame,
    pytest.mark.skipif(
        not GAME_DIR or not Path(GAME_DIR).is_dir(),
        reason="set LOMAX_GAME_DIR to a Lomax installation to run",
    ),
]


@pytest.fixture(scope="module")
def level():
    return load_level(Path(GAME_DIR) / "WORLDS" / "MEDIEVAL.WLD")


def _view(state) -> None:
    state.player.x, state.player.y = 100.0, 100.0  # the hero far from the post
    state.camera.cam_x, state.camera.cam_y_fp = 1300, 300 << 16


def _revive_pixels(frame, level, state):
    """Frame words in the checkpoint's bounding box (camera-relative)."""
    sprites = [s for s in level.placed_sprites if s.entry.name == "Revive"]
    x0 = min(s.x for s in sprites) - state.camera.cam_x
    y0 = min(s.y for s in sprites) - state.camera.cam_y
    return [frame.pixel(x0 + dx, y0 + dy) for dy in range(30) for dx in range(30)]


def test_l1_has_one_revive_drawn_as_every_eins_layer(level) -> None:
    assert level.revives == ((1397, 432),)
    layers = [s for s in level.placed_sprites if s.entry.name == "Revive"]
    assert len(layers) == 3  # EINS: three keyframes closed by one 0x80 flag
    poses = level.revive_poses[0]
    assert len(poses["EINS"]) == 3 and len(poses["ZWEI"]) == 4
    assert {id(s.entry) for s in poses["EINS"] + poses["ZWEI"]} == {id(layers[0].entry)}
    assert all(s.palette_slot is not None for s in poses["EINS"] + poses["ZWEI"])


def test_touching_it_changes_the_drawn_frame_and_keeps_it_after_a_death(level) -> None:
    state = new_game_state(level)
    _view(state)
    before = _revive_pixels(render_tiles(level, state), level, state)
    state.player.x, state.player.y = 1397 - 6.0, 432 - 14.0
    state._touch_revives()
    assert state.entities.touched_revives == {0}
    _view(state)
    after = _revive_pixels(render_tiles(level, state), level, state)
    assert before != after
    state.player.y = pit_y(state)
    state._check_fail()
    _view(state)
    assert _revive_pixels(render_tiles(level, state), level, state) == after
    assert state.entities.touched_revives == {0}
    assert len([s for s in state.sounds if s.id == 0x21]) == 1


def test_slice_reports_the_checkpoint_line() -> None:
    report, _frame = run_slice(GAME_DIR, worlds=("MEDIEVAL",), max_ticks=5, skip_entry=True)
    assert "checkpoint: none touched (1 Revive placed)" in report.format()
