"""Paint order of the keyframes of one pose (docs/file-formats.md §2.6.2 d).

The actor blit prepends every keyframe to its draw bucket (``0x40C86E``) and the renderer walks
the bucket from its head, so the **last keyframe is painted first** (at the back) and the first
one on top.  Size plays no part.  Synthetic data only.
"""

from __future__ import annotations

from lomax_modern import anim_clip
from lomax_modern.anim_clip import BodyPose, OverlayLayer


def test_paint_order_is_the_reverse_of_the_keyframe_order():
    assert list(anim_clip.paint_order(["hand", "other hand", "body"])) == [
        "body",
        "other hand",
        "hand",
    ]


def _pixels(value):
    return anim_clip.AnimPixels(1, 1, (value,))


def test_hero_layers_follow_their_keyframe_positions():
    """``WAHL`` lists the helmet before the body (helmet on top); ``HELI`` lists the body
    before the other layer (body on top).  One rule, both cases."""
    body = BodyPose(1, 1, 0, 0, 0, _pixels(1), order=1)
    before = OverlayLayer(1, 2, 0, 0, 0, _pixels(2), 0, order=0)
    after = OverlayLayer(1, 3, 0, 0, 0, _pixels(3), 0, order=2)
    assert anim_clip.paint_hero_order(body, (before,)) == [body, before]
    assert anim_clip.paint_hero_order(body, (after,)) == [after, body]
    assert anim_clip.paint_hero_order(body, (before, after)) == [after, body, before]

