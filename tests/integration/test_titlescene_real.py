"""TTL-T1: the title scene on a real installation (opt-in, names and integers only)."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from lomax_modern import anim_clip
from lomax_modern.engine import titlescene as ts
from lomax_modern.engine.confetti import MsvcRand

GAME_DIR = os.environ.get("LOMAX_GAME_DIR")

pytestmark = [
    pytest.mark.realgame,
    pytest.mark.skipif(
        not GAME_DIR or not Path(GAME_DIR).is_dir(),
        reason="set LOMAX_GAME_DIR to a Lomax installation to run",
    ),
]


def test_loads_sub_level_1() -> None:
    scene = ts.load_title_scene(GAME_DIR or "")
    names = [entry.name for entry in scene.level.gnmy]
    for name in ("TitleControl", "Logo", "Flummis", "Copyright", "TitTrapdoor", "Water"):
        assert names.count(name) == 1
    assert names.count("Message") == 2
    assert "LanguageMenu" not in names
    assert [b.plane for b in scene.level.backdrops] == [1, 2, 3]
    assert scene.crate == (984, 400)
    assert scene.water_surface == 530
    model = scene.model(MsvcRand(1))
    frames = [model.advance() for _ in range(ts.TITLE_SCENE_END_TICK)]
    assert frames[-1].events[-1].name == "hero_ready"


def test_logo_clip_has_the_star_keyframes() -> None:
    scene = ts.load_title_scene(GAME_DIR or "")
    clip = anim_clip.find_animation(
        anim_clip.wld.parse_file(scene.level.path), record_name="Logo", clip_tag="LOGO"
    )
    assert sum(1 for kf in clip.frames if kf[0] == 254) == ts.STAR_KEYFRAMES
