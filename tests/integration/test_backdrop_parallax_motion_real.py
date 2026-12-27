"""BON-O7b against the user's install (docs/file-formats.md §2.68.g; opt-in, ``LOMAX_GAME_DIR``).

Read-only on the install; only counts are asserted.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from lomax_modern.cli import _read_exe_table
from lomax_modern.engine import load_level, parallax_bg
from lomax_modern.engine.sections import resolve_level
from lomax_modern.install import check_install, resolve_world

GAME_DIR = os.environ.get("LOMAX_GAME_DIR")
#: The story sub-levels of sections 0-5: none of their backdrop layers needs O7b.
STORY = ((0, 0), (0, 1), (0, 2), (1, 0), (1, 1), (1, 2), (2, 0), (2, 1),
         (3, 0), (3, 1), (3, 2), (4, 0), (5, 0), (5, 1))  # fmt: skip
BONUS = tuple((21, k) for k in range(5))

pytestmark = [
    pytest.mark.realgame,
    pytest.mark.skipif(
        not GAME_DIR or not Path(GAME_DIR).is_dir(),
        reason="set LOMAX_GAME_DIR to a Lomax installation to run",
    ),
]


def _sprites(section: int, sublevel: int):
    manifest = check_install(Path(GAME_DIR or ""))
    res = resolve_level(_read_exe_table(manifest.root), section, sublevel)
    level = load_level(
        resolve_world(manifest, res.world), playfield=res.playfield, backdrop_planes=res.backdrop
    )
    return [s for plane in level.backdrops for s in plane.parallax]


@pytest.mark.parametrize(("section", "sublevel"), STORY)
def test_story_backdrops_stay_on_the_pre_rendered_path(section: int, sublevel: int) -> None:
    sprites = _sprites(section, sublevel)
    assert sprites
    assert all(parallax_bg.is_still(s) and not s.y_offset for s in sprites)
    assert {parallax_bg.depth_offset(s.entry.flags) for s in sprites} == {3}


@pytest.mark.parametrize(("section", "sublevel"), BONUS)
def test_bonus_backdrop_counts(section: int, sublevel: int) -> None:
    sprites = _sprites(section, sublevel)
    animated = [s for s in sprites if len(s.poses) > 1]
    assert len(sprites) == 21
    assert {(len(s.poses), s.rate) for s in animated} == {(6, 64)}
    assert len(animated) == 16
    assert sorted(len(s.poses[0]) for s in sprites if len(s.poses[0]) > 1) == [2, 5]
    assert sum(parallax_bg.depth_offset(s.entry.flags) == 2 for s in sprites) == 4
    assert sum(bool(s.y_offset) for s in sprites) == 5
    assert sum(s.sway for s in sprites) == 2
    assert [s.alpha for s in sprites if s.alpha] == [150, 150]
