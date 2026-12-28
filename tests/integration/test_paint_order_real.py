"""The paint order of a pose against the user's install (§2.6.2 d): the ``Barrel``'s hands.

Set ``LOMAX_GAME_DIR`` to run.  Read-only on the install; only orders and counts are asserted.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from lomax_modern.anim_clip import paint_hero_order
from lomax_modern.engine import load_level

GAME_DIR = os.environ.get("LOMAX_GAME_DIR")

pytestmark = [
    pytest.mark.realgame,
    pytest.mark.skipif(
        not GAME_DIR or not Path(GAME_DIR).is_dir(),
        reason="set LOMAX_GAME_DIR to a Lomax installation to run",
    ),
]


def test_the_barrel_hands_are_painted_over_the_barrel():
    """``WAIT`` lists the hands before the barrel (the biggest layer), so they are painted over
    it.  Pose 15 alone lists one arm after the barrel: that arm, and no other, stays behind."""
    art = load_level(Path(GAME_DIR or "") / "WORLDS" / "VILLAGE.WLD").barrel_art
    assert art is not None and len(art.wait.poses) == 17
    behind = []  # layers painted before the barrel, per pose
    for pose in art.wait.poses:
        areas = [layer.width * layer.height for layer in pose]
        behind.append(areas.index(max(areas)))
    assert behind == [0] * 15 + [1, 0]


def test_the_airship_boss_keeps_the_mask_slot_of_every_layer():
    """Its layers on slots 1-3 (the holes) are hidden by the mask until the hits open them."""
    art = load_level(Path(GAME_DIR or "") / "WORLDS" / "MEDIEVAL.WLD", playfield=10).airship_art
    assert art is not None
    (pose,) = art.boss.poses
    assert {layer.flags & 7 for layer in pose} == {0, 1, 2, 3}


def test_the_heros_wheel_paints_the_helmet_over_the_body():
    """``WAHL`` lists the helmet before the ``0x80`` body in every pose that has one."""
    level = load_level(Path(GAME_DIR or "") / "WORLDS" / "MEDIEVAL.WLD")
    worn = [i for i in range(len(level.clips["WAHL"])) if level.clip_overlay("WAHL", i)]
    assert len(worn) == 30
    for i in worn:
        body = level.clip_pose("WAHL", i)
        order = paint_hero_order(body, level.clip_overlay("WAHL", i))
        assert order[0] is body
