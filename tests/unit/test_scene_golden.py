"""UPS-1 step A: golden digests of rich SYNTHETIC scenes at today's 1x scale.

``tests/unit/scale_scenes.py`` builds a set of deterministic scenes (tiles, wrapping
backdrops, mirrored and placed sprites, a multi-layer hero pose with one palette slot per
layer, alpha sprites, water, fades, HUD, text boxes, whole levels) from synthetic fixtures
only -- no game bytes.  Their 1x frames are pinned here *before* any ``sprite_scale`` code
exists, so the default path is provably byte-identical afterwards, and the same scenes can
later be rendered at k = 2 and compared with the 1x frame replicated 2 x 2.

The digest is sha256 of ``"<name>:<width>x<height>:"`` followed by the frame as little-endian
``u16`` words.
"""

from __future__ import annotations

import hashlib
from array import array

import pytest

from tests.unit.scale_scenes import SCENES

GOLDEN = {
    "tiles": "34696719474aa72ef6d3ddf4458fca3f763b124ad0036759766e5507eb8d0d2b",
    "backdrop_wrap_a": "eb884235e940bf9a3f580924b72464fdd0e95d6a0396242062296eaeb104bac1",
    "backdrop_wrap_b": "46e93937192504ebfdd13086e174361026b62400fce6ca5d30a4e4ae5b6f655d",
    "sprite_mirrored": "12f5dab937b88f4269eee4f04cd99cb07bca1486b3fb75bc618b9a69212116cc",
    "placed_rotated": "50cc5df2c5ca36a4af519aaa3de1169ac91526eb6f2e50cc7ad4d8ab99cc63c4",
    "pose_layers_own_palette": "24bf91f6ef14d0ba21419764e41b6879d2fabc88633005ea19bc8c158808f8a2",
    "pose_layers_facing_right": "687ad734867294fed325b9fde25402b6aa49bdbb5f04b89e77a577e88f5bd181",
    "alpha_sprite": "a077bbf5b0bbf77238590a7d17d8e7d08129ef0336a172f8ec1dd74e4e8736af",
    "water_layers": "10bb9767a5041fe1c7f8b4dbecefcbcbeeb09ac1fbc5ae85a014b03bcf165853",
    "fade_in": "a3fee03554efbc7766a34c2aebdd32f62a85916ef4affdff5dc2d6a1f94deef0",
    "fade_exit": "26ee56a24e524cb1a7625cc1ebfb123cdf0fdfd46276d832f92b902078aa6f4e",
    "fade_black": "9dae659f2563ae52086f331642318fd1329d5f8ce78d58fd852bb9774a6427d5",
    "hud": "9297da3115741eeb8da50a1ae63772bcdfad38f0b039941e0655ad711c97cb41",
    "text_box_original": "a5d0cca48e2bb7aff954e0accefb4b191dbbdfe59fba8d3620c5c398c0210ab6",
    "text_box_readable": "72fbe32153dc6edc42f52e59a6272d49aedb5c966ebfd60dec5479f5d627204a",
    "text_box_variant": "3d6624c2b30c8c3539c760cc26638ec3b0db6da2f19e10a1664c9a5a6d298c91",
    "full_level_426": "82606562ecd793753bb39acf3450dcab14bd26e263cb7493fcd0b810f8b41f43",
    "full_level_320": "22121f94dd2156c1e4d2cdf3ea3785bf7a8528d897b7c6d97247a110bb509c0f",
}

#: ``section_end`` blacks the whole frame out: one colour by design (the scene itself starts
#: from a multi-colour frame).
SINGLE_COLOUR = {"fade_black"}


def _digest(name: str) -> str:
    scene = SCENES[name](1)
    assert len(scene.pixels) == scene.width * scene.height
    h = hashlib.sha256(f"{name}:{scene.width}x{scene.height}:".encode())
    h.update(array("H", scene.pixels).tobytes())
    return h.hexdigest()


def test_scene_set_is_rich_and_pinned() -> None:
    assert len(SCENES) >= 9
    assert set(SCENES) == set(GOLDEN)
    assert {SCENES[n](1).width for n in SCENES} >= {320, 426}


@pytest.mark.parametrize("name", sorted(SCENES))
def test_scene_digest_is_pinned(name: str) -> None:
    assert _digest(name) == GOLDEN[name]


def test_scenes_differ_and_are_not_blank() -> None:
    assert len({GOLDEN[n] for n in SCENES}) == len(
        SCENES
    )  # pinned digests are distinct
    assert len({_digest(n) for n in SCENES}) == len(
        SCENES
    )  # ... and so are the real ones
    for name in SCENES:
        colours = set(SCENES[name](1).pixels)
        if name in SINGLE_COLOUR:
            assert colours == {0}
        else:
            assert len(colours) > 1, f"{name} is a single colour"


def test_scenes_are_deterministic() -> None:
    for name in SCENES:
        assert _digest(name) == _digest(name)
