"""FL112 (§2.52.c/§2.52.e): the pot's ``UP`` bubble is drawn on every tick.

Synthetic data for the draw; the loader checks run on the user's install and skip without it.
"""

from __future__ import annotations

import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from lomax_modern.engine.hud import HudSprite
from lomax_modern.engine.level import SpriteClip, load_pot_item_clip
from lomax_modern.engine.pot_items import HELM, UP, PotItem, draw_pot_items

TAIL_W, BUBBLE_W = 4, 16
POSE_CHANGES = (7, 14, 20, 27, 33, 40, 46, 53, 60)  # §2.52.c known answers


class _Fb:
    def __init__(self) -> None:
        self.calls: list[tuple[int, int, object]] = []  # width, height, palette

    def blit_sprite(self, indices, width, height, palette, x, y) -> None:
        self.calls.append((width, height, palette))


def _up_clip() -> SpriteClip:
    """4 poses x 2 layers (4x9 tail piece in slot 3, 16x25 bubble in slot 5), rate 39."""
    poses = tuple(
        (
            HudSprite(k, -1, TAIL_W, 9, (1,) * (TAIL_W * 9), 3),
            HudSprite(-8, -20 + k, BUBBLE_W, 25, (2,) * (BUBBLE_W * 25), 5),
        )
        for k in range(4)
    )
    return SpriteClip(39, poses, 3)


def _draw(kind: int, clip: SpriteClip, age: int) -> _Fb:
    fb = _Fb()
    item = PotItem(kind, 100 << 16, 100 << 16, 0, 0, age=age)
    level = SimpleNamespace(
        helm_item_clip=clip if kind == HELM else None,
        up_item_clip=clip if kind == UP else None,
        tail_clip=None,
        star_item_clip=None,
    )
    state = SimpleNamespace(entities=SimpleNamespace(pot_items=[item]))
    draw_pot_items(fb, level, state, lambda slot: ("pal", slot), 0, 0)
    return fb


def test_the_bubble_is_drawn_on_every_tick_0_to_60() -> None:
    for age in range(61):
        widths = [w for w, _h, _p in _draw(UP, _up_clip(), age).calls]
        assert widths == [TAIL_W, BUBBLE_W], age


def test_every_layer_goes_through_its_own_palette_slot() -> None:
    calls = _draw(UP, _up_clip(), 0).calls
    assert [p for _w, _h, p in calls] == [("pal", 3), ("pal", 5)]


def test_the_pose_follows_the_clips_own_rate_and_changes_at_the_known_ticks() -> None:
    clip = _up_clip()
    marked = SpriteClip(
        39,
        tuple(
            tuple(
                HudSprite(
                    layer.dx,
                    layer.dy,
                    layer.width,
                    layer.height + n,
                    (1,) * (layer.width * (layer.height + n)),
                    layer.palette_slot,
                )
                for layer in pose
            )
            for n, pose in enumerate(clip.poses)
        ),
        3,
    )
    poses = [_draw(UP, marked, age).calls[0][1] - 9 for age in range(61)]
    assert poses == [(39 * age >> 8) % 4 for age in range(61)]
    changes = tuple(a for a in range(1, 61) if poses[a] != poses[a - 1])
    assert changes == POSE_CHANGES


def test_helm_keeps_one_pose_per_keyframe_at_its_rate() -> None:
    poses = tuple((HudSprite(0, 0, 2 + n, 2, (1,) * ((2 + n) * 2), 7),) for n in range(15))
    clip = SpriteClip(122, poses, 7)
    for age in (0, 3, 9, 40):
        calls = _draw(HELM, clip, age).calls
        assert [w for w, _h, _p in calls] == [2 + (122 * age >> 8) % 15]


def _main_wld() -> Path | None:
    game = os.environ.get("LOMAX_GAME_DIR")
    if not game:
        return None
    hits = sorted(Path(game).rglob("MAIN.WLD")) + sorted(Path(game).rglob("main.wld"))
    return hits[0] if hits else None


@pytest.mark.realgame
def test_real_clips_have_the_documented_pose_grouping() -> None:
    wld = _main_wld()
    if wld is None:
        pytest.skip("no game install")
    up, helm = load_pot_item_clip(wld, "UP"), load_pot_item_clip(wld, "HELM")
    assert up is not None and helm is not None
    assert up.rate == 39 and [len(p) for p in up.poses] == [2, 2, 2, 2]
    assert helm.rate == 122 and [len(p) for p in helm.poses] == [1] * 15
