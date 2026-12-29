"""FIX-Q: the ``PLOP`` star is two layers of ONE half-star sprite; the first carries the
keyframe mirror flags ``0x08`` (horizontal) and ``0x10`` (vertical), so the clip must draw it
mirrored in place or the star ends in a hard vertical edge on its right.  Synthetic worlds only.
"""

from __future__ import annotations

from pathlib import Path

from lomax_modern.engine.level import load_burst_clips, load_lemming_clips
from lomax_modern.renderer import Framebuffer, Palette565
from tests.fixtures.synth import anim_frames_payload, backdrop_world

W, H = 4, 2
# row 0: 1 2 3 4   row 1: 5 6 7 8  -- asymmetric both ways, no transparent index
PIXELS = bytes([1, 2, 3, 4, 5, 6, 7, 8])
RAW = tuple(PIXELS)
HFLIP = (4, 3, 2, 1, 8, 7, 6, 5)
VFLIP = (5, 6, 7, 8, 1, 2, 3, 4)
BOTH = (8, 7, 6, 5, 4, 3, 2, 1)


def _world(tmp_path: Path, record: str, flags_first: int) -> Path:
    # The pose is two keyframes of the same sprite, closed by 0x80 on the second one,
    # like the retail PLOP: the first is the flagged (mirrored) half.
    records = (
        (record, 0, (("PLOP", ((2, 1, 0, 0, flags_first), (2, 1, -W, 0, 0x80))),)),
    )
    sprites = (anim_frames_payload(1, (PIXELS,), width=W, height=H, flags=1),)
    path = tmp_path / "MAIN.WLD"
    path.write_bytes(backdrop_world([{"w": 4, "h": 4}], records=records, sprites=sprites))
    return path


def _by_dx(pose):
    return {layer.dx: layer.indices for layer in pose}


def test_horizontal_flag_mirrors_the_layer_in_place(tmp_path: Path) -> None:
    clip = load_lemming_clips(_world(tmp_path, "Lemming", 0x08))["Lemming.PLOP"]
    layers = _by_dx(clip.poses[0])
    assert layers[0] == HFLIP  # the flagged keyframe, dx unchanged
    assert layers[-W] == RAW  # the 0x80 keyframe is not flagged


def test_vertical_flag_mirrors_rows_in_place(tmp_path: Path) -> None:
    clip = load_lemming_clips(_world(tmp_path, "Lemming", 0x10))["Lemming.PLOP"]
    assert _by_dx(clip.poses[0])[0] == VFLIP


def test_both_flags_rotate_the_layer_half_a_turn(tmp_path: Path) -> None:
    clip = load_lemming_clips(_world(tmp_path, "Lemming", 0x18))["Lemming.PLOP"]
    layers = _by_dx(clip.poses[0])
    assert layers[0] == BOTH
    assert layers[-W] == RAW


def test_hero_plop_of_the_death_burst_is_mirrored_too(tmp_path: Path) -> None:
    clips = load_burst_clips(_world(tmp_path, "Hero", 0x18))
    assert _by_dx(clips["PLOP"].poses[0])[0] == BOTH


def test_drawn_star_is_point_symmetric_not_cut(tmp_path: Path) -> None:
    """Both layers drawn: the halves are 180-degree copies of each other, so the union
    of the two layers reads the same rotated by half a turn about its centre."""
    clip = load_lemming_clips(_world(tmp_path, "Lemming", 0x18))["Lemming.PLOP"]
    pal = Palette565(0, tuple(range(1, 257)))
    fb = Framebuffer(16, 6, fill=0)
    for layer in clip.poses[0]:
        fb.blit_sprite(layer.indices, layer.width, layer.height, pal, 8 + layer.dx, 2 + layer.dy)
    rows = [fb.pixels[y * 16 : (y + 1) * 16] for y in range(6)]
    # x 4..7 hold the raw half, x 8..11 the rotated one
    assert rows[2][4:8] == [pal.word(v) for v in RAW[:4]]
    assert rows[2][8:12] == [pal.word(v) for v in BOTH[:4]]
    assert rows[3][4:8] == [pal.word(v) for v in RAW[4:]]
    assert rows[3][8:12] == [pal.word(v) for v in BOTH[4:]]
