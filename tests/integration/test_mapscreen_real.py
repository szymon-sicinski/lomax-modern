"""MAP-06 / MAP-07 against a real installation (opt-in).  The game folder is read-only.

The drawing smoke writes PNGs, which hold game art: to the test's temporary
folder, or to ``LOMAX_MAP_SMOKE_DIR`` (keep it outside Git).
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from lomax_modern import art, png
from lomax_modern.engine.mapscreen import (
    DROP_TICK,
    HERO_X,
    HORN_LAYER,
    STUMP_XY,
    WIZARD_XY,
    MapView,
    Rect,
    camera_x,
    draw_map,
    fall_path,
    hero_frame,
    load_map_art,
    load_map_data,
)
from lomax_modern.presenter import image_to_rgba
from lomax_modern.renderer import new_framebuffer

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


@pytest.mark.parametrize("view_w", [320, 426])
def test_real_map_draws(view_w: int, tmp_path: Path) -> None:
    data, map_art = load_map_data(GAME_DIR or "", view_w), load_map_art(GAME_DIR or "")

    assert len(map_art.front) == 21
    assert [map_art.front[k] for k in (0, 1, 2, 3, 4, 5)] == [True, False, False, True, True, False]
    assert (map_art.arrow.width, map_art.arrow.height) == (13, 9)  # A.2
    assert (len(map_art.strip), len(map_art.font)) == (6, 46)

    fb = new_framebuffer(view_w, 240, 0)
    view = MapView(1, data.nodes[1], True, True, lives=3, lemmings=12, coins=45, tick=1)
    draw_map(fb, data, map_art, view)

    assert len(set(fb.pixels)) > 100
    out = Path(os.environ.get("LOMAX_MAP_SMOKE_DIR") or tmp_path)
    out.mkdir(parents=True, exist_ok=True)
    image = fb.to_image()
    path = out / f"map-{view_w}.png"
    png.write(path, image.width, image.height, image_to_rgba(image))
    print(f"map smoke: {path}")


def test_real_wizard_clips_and_panel_icon_heights() -> None:
    map_art = load_map_art(GAME_DIR or "")

    assert [(c.rate, len(c.poses) > 1) for c in map_art.wizard] == [(80, True), (64, True)]
    heights = {}
    for key in ("Display.ZWEI", "Display.DREI", "Display.VIER"):
        (layer,) = map_art.panel_clips[key].poses[0]
        rows = [i // layer.width for i, v in enumerate(layer.indices) if v]
        heights[key] = max(rows) - min(rows) + 1
    assert set(heights.values()) == {20}


def test_real_hero_clips_and_drop() -> None:
    map_art = load_map_art(GAME_DIR or "")
    hero = map_art.hero

    clips = (hero.fall, hero.land, hero.stand, hero.fidget)
    assert [(len(c.poses), c.rate) for c in clips] == [(5, 64), (1, 64), (30, 64), (76, 68)]
    assert [(len(c.poses), c.rate) for c in map_art.crate] == [(8, 64), (28, 72)]
    assert {len(p) for p in hero.fall.poses} == {2}  # body and slot-2 layer, no helmet
    assert len(fall_path(53 - 40)) == 18  # lands on tick T0 + 199 (§2.66.d)


@pytest.mark.parametrize("view_w", [320, 426])
def test_real_hero_stays_clear_of_the_arrows_label_and_panel(view_w: int) -> None:
    data, map_art = load_map_data(GAME_DIR or "", view_w), load_map_art(GAME_DIR or "")
    header = Rect(data.left_arrow.x, 0, data.right_arrow.x + 13 - data.left_arrow.x, 30)
    seen = 0
    for tick in range(DROP_TICK, DROP_TICK + 2000):
        frame = hero_frame(map_art.hero, tick, data.crate[1])
        assert frame is not None
        layers, y = frame
        for s in layers:
            left, top = HERO_X + s.dx, y + s.dy
            for box in (header, data.panel):
                assert (
                    left + s.width <= box.x or left >= box.x + box.w
                    or top + s.height <= box.y or top >= box.y + box.h
                ), (tick, box)
            seen += 1
    assert seen >= 2000


@pytest.mark.parametrize("view_w", [320, 426, 480, 560])
def test_real_only_the_near_horn_is_over_the_wizard_and_his_stump(view_w: int) -> None:
    """§2.66.d: the island strip (its ship masts) is behind the stump; the one thing in
    front of the wizard is the stump's near horn, as in the original."""
    data = load_map_data(GAME_DIR or "", view_w)
    art_ = load_map_art(GAME_DIR or "")
    right = view_w - 320
    empty = 0xF81F

    def alone(layers, xy) -> dict[int, int]:
        """``{pixel index: colour}`` of the opaque pixels of ``layers`` drawn by themselves."""
        fb = new_framebuffer(view_w, 240, empty)
        for s in layers:
            palette = art_.palettes[s.palette_slot or art.SPRITE_PALETTE_SLOT]
            fb.blit_sprite(
                s.indices, s.width, s.height, palette, xy[0] + right + s.dx, xy[1] + s.dy
            )
        return {i: p for i, p in enumerate(fb.pixels) if p != empty}

    stump = alone([s for s in art_.stump if s.flags & 7 != HORN_LAYER], STUMP_XY)
    horn = alone([s for s in art_.stump if s.flags & 7 == HORN_LAYER], STUMP_XY)
    ticks: dict[tuple[int, int], int] = {}  # the first tick of every wizard pose
    for tick in range(4000):
        ticks.setdefault(art_.wizard_timeline.at(tick), tick)
    assert len(ticks) == sum(len(clip.poses) for clip in art_.wizard)

    covered = 0
    for (which, pose), tick in sorted(ticks.items(), key=lambda item: item[1]):
        wizard = alone(art_.wizard[which].poses[pose], WIZARD_XY)
        want = {**stump, **wizard, **horn}
        covered = max(covered, len(wizard.keys() & horn.keys()))
        for section in (0, 1, 18, 20):  # front and back nodes, both ends of the camera
            fb = new_framebuffer(view_w, 240)
            draw_map(
                fb, data, art_,
                MapView(section, data.nodes[section], True, True, 3, 0, 0, tick=tick),
            )  # fmt: skip
            pixels = fb.pixels
            wrong = sum(pixels[i] != colour for i, colour in want.items())
            assert wrong == 0, (section, which, pose)
    assert 0 < covered <= 30  # his left shoe
