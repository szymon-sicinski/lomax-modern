"""FL106 / FIN-CAM: hero state bit 0x40 (set by the Finish lift's launch, 0x42B082) skips the
camera's vertical step (0x4121C6) for the whole rise (docs/file-formats.md §2.50.c, §2.50.f item 1).

Synthetic worlds only; the expected numbers are the rule's, not read back from the code.
"""

from __future__ import annotations

from pathlib import Path

from lomax_modern.engine import Input
from tests.fixtures.finish import finish_state

UP = Input(up=True)
IDLE = Input()


def _launch(tmp_path: Path, **kw):
    state = finish_state(tmp_path, **kw)
    state.tick(UP)
    assert state.entities.finishes[0].launched
    return state


def test_vertical_camera_is_frozen_during_the_rise(tmp_path: Path) -> None:
    state = _launch(tmp_path)
    cam_y = state.camera.cam_y
    y0 = state.player.y
    for _ in range(40):
        state.tick(IDLE)
    assert y0 - state.player.y >= 100  # the hero really climbed >= 100 px
    assert state.camera.cam_y == cam_y


def test_horizontal_camera_still_follows_during_the_rise(tmp_path: Path) -> None:
    state = _launch(tmp_path, dx=30.0)  # hero is pulled onto the lift's x
    x0 = state.camera.cam_x
    for _ in range(40):
        state.tick(IDLE)
    assert state.camera.cam_x != x0  # the pull moved the hero, and the view with it
    assert state.camera.cam_x == int(state.player.centre_x) - state.view_w // 2


def test_vertical_camera_follows_before_the_launch(tmp_path: Path) -> None:
    state = finish_state(tmp_path)
    state.player.y -= 60  # a feet error: the eased step must move cam_y
    cam_y = state.camera.cam_y
    for _ in range(30):
        state.tick(IDLE)
    assert state.camera.cam_y != cam_y


def test_the_freeze_stays_through_the_banner(tmp_path: Path) -> None:
    state = _launch(tmp_path)
    cam_y = state.camera.cam_y
    for _ in range(400):
        state.tick(IDLE)
        if state.entities.finishes[0].banner_tick >= 0:
            break
    assert state.entities.finishes[0].banner_tick >= 0
    for _ in range(20):
        state.tick(IDLE)
    assert state.camera.cam_y == cam_y
