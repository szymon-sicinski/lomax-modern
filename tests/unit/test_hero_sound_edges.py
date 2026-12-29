"""The hero's own sounds are not quieter at the edges of a level (synthetic).

A deliberate deviation from the original (§2.21.c), which measures from the screen centre:
once the camera clamps, the hero is off centre and his sounds fade.  Other positional
sounds keep the original rule.  Numbers are worked from §2.21.a/c.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from lomax_modern.audio import SoundMixer
from lomax_modern.engine.sound import sound_volume_pan
from lomax_modern.engine.state import CameraRig
from lomax_modern.engine.water import Water, add_splash
from tests.unit import test_contact as tc
from tests.unit import test_water as tw


class _Backend:
    """Records what each voice was started with."""

    def __init__(self) -> None:
        self.started: list[tuple[int, int, int]] = []

    def open(self, voices):
        pass

    def load(self, sound_id, pcm):
        return sound_id

    def play(self, channel, chunk, *, loop, volume, left, right):
        self.started.append((volume, left, right))
        return True

    def playing(self, channel):
        return False


def _heard(state, tmp_path: Path, sound_id: int, entity, camera_x: int, **kw):
    """``(volume, left, right)`` of one request played through the mixer, or ``None``."""
    state.camera = CameraRig(cam_x=camera_x, cam_y_fp=0)
    backend = _Backend()
    mixer = SoundMixer(backend, tmp_path)
    mixer.chunk = lambda sid, rate=None: sid  # no WAV files: the chunk is the id
    state.sounds.clear()
    state.emit_sound(sound_id, entity, **kw)
    mixer.update(state)
    return backend.started[0] if backend.started else None


def _at(state, screen_x: int, screen_y: int = 120) -> tuple[int, int]:
    """Stand the hero's feet at this screen position (camera at (0, 0))."""
    p = state.player
    p.x, p.y = screen_x - p.width / 2, screen_y - p.height
    return screen_x, screen_y


FULL_200 = (200 * 128 // 255, 255, 255)  # table volume 200, centred


@pytest.mark.parametrize("view_w", [320, 426])
@pytest.mark.parametrize("where", ["left", "centre", "right", "top", "bottom"])
def test_hero_sound_is_the_same_everywhere(tmp_path: Path, view_w, where) -> None:
    state = tc._state(tmp_path)
    state.view_w = view_w
    x, y = {
        "left": (8, 120),
        "centre": (view_w // 2, 120),
        "right": (view_w - 8, 120),
        "top": (view_w // 2, 0),
        "bottom": (view_w // 2, 300),
    }[where]
    _at(state, x, y)
    assert _heard(state, tmp_path, 0x16, 0, 0) == FULL_200  # HUP


@pytest.mark.parametrize(
    "sound_id",  # the hero's actions, requested at the touched/thrown object's position
    [0x30, 0x37, 0x05, 0x03, 0x14, 0x40, 0x2D, 0x2E, 0x0E, 0x1A, 0x20, 0x21],
)
def test_hero_action_sounds_at_an_object_position(tmp_path: Path, sound_id) -> None:
    state = tc._state(tmp_path)
    state.view_w = 426
    xy = _at(state, 418)
    assert _heard(state, tmp_path, sound_id, xy, 0) == FULL_200


def test_hero_splash_is_own_and_an_objects_splash_is_not(tmp_path: Path) -> None:
    state = tc._state(tmp_path)
    state.view_w = 426
    state.camera = CameraRig(cam_x=0, cam_y_fp=0)
    water = Water(x=0, y=115)
    state.sounds.clear()
    add_splash(state, water, 418, own=True)
    add_splash(state, water, 418)
    assert [e.own for e in state.sounds] == [True, False]


def test_the_water_step_marks_the_heros_splash(tmp_path: Path) -> None:
    state, _water, _ = tw.hero(tmp_path, 666, 3.0)  # block 1 splashes
    assert [(e.id, e.own) for e in state.sounds if e.id == 0x2C] == [(0x2C, True)]


@pytest.mark.parametrize(
    ("view_w", "screen_x", "want"),
    [
        # EXPLOS1 (200), the original's rule: dx = |x - view_w//2| >> 3, k = dx - 12,
        # v = 200 * (15 - k) // 15, pan 15 -+ k (hero at the view centre).
        (320, 160, FULL_200),
        (320, 16, (120 * 128 // 255, 255, 153)),  # dx 18, k 6, pan 9
        (320, 304, (120 * 128 // 255, 153, 255)),  # k 6, pan 21
        (426, 16, (40 * 128 // 255, 255, 51)),  # dx 24, k 12, pan 3
        (426, 432, None),  # dx 27, k 15: silent
    ],
)
def test_other_objects_keep_the_original_rule(
    tmp_path: Path, view_w, screen_x, want
) -> None:
    state = tc._state(tmp_path)
    state.view_w = view_w
    _at(state, view_w // 2)
    assert _heard(state, tmp_path, 0x0A, (screen_x, 120), 0) == want


def test_own_keeps_depth_fade_and_master() -> None:
    far = (900, 900)
    assert sound_volume_pan(0x16, far, plane_depth=64, own=True) is None
    assert sound_volume_pan(0x16, far, plane_depth=100, own=True) == (138, 15, 256)
    assert sound_volume_pan(0x16, far, fade=32, own=True) == (100, 15, 256)
    assert sound_volume_pan(0x16, far, master=50, own=True) == (100, 15, 256)
