"""The hook on a post: the flight's hurt box and the chain's placement (§2.60.c, §2.60.h)."""

from __future__ import annotations

import struct
from pathlib import Path
from types import SimpleNamespace

import pytest

from lomax_modern import anim_clip
from lomax_modern.engine import hook as H
from lomax_modern.engine.contact import step_contact
from lomax_modern.engine.spikes import Spikes
from tests.fixtures.synth import anim_payload
from tests.unit.test_anim_clip import _world_with_clip
from tests.unit.test_hook_state import PRESS, _armed


def _under_a_strip(tmp_path: Path, tag: str):
    """The hero in clip ``tag`` under a ceiling strip whose lowest row is feet - 28."""
    state = _armed(tmp_path)
    state.tick(PRESS)
    state.player.hook_tag = tag
    feet_x, feet_y = H.feet(state.player)
    state.entities.spikes = [Spikes(0, 0, feet_x, feet_y - 28, (-10, -14, 11, 0))]
    step_contact(state)
    return state


def test_the_flat_flight_passes_under_what_the_standing_box_touches(tmp_path: Path) -> None:
    assert _under_a_strip(tmp_path, H.HEL1).hurt_timer == 0  # HEL1 tops out at -26


def test_the_same_strip_hurts_the_standing_hero(tmp_path: Path) -> None:
    assert _under_a_strip(tmp_path, "STA1").hurt_timer != 0


def _pose(dx: int, dy: int, hot: tuple[int, int], width: int = 18):
    pixels = anim_clip.AnimPixels(width, 3, (1,) * (width * 3))
    return anim_clip.BodyPose(1, 1, 0, dx, dy, pixels, hot=hot)


def _blits(variant: str, mirror: bool) -> list[tuple[int, int]]:
    """``draw_hook`` on a 32 px chain at origin (100, 200): the top-left of every blit."""
    seen: list[tuple[int, int]] = []
    fb = SimpleNamespace(blit_sprite=lambda i, w, h, p, x, y: seen.append((x, y)))
    link, head = _pose(-8, -2, (0, 8)), _pose(-16, -9, (0, 1), width=24)
    level = SimpleNamespace(clip_pose=lambda tag, i: link if i == 1 else head)
    hook = H.Hook(variant=variant, mirror=mirror, ox=100, oy=200, x=132, y=202, len=32)
    state = SimpleNamespace(player=SimpleNamespace(hook=hook))
    H.draw_hook(fb, level, state, lambda slot: None, None, 0, 0)
    return seen


@pytest.mark.parametrize(
    ("variant", "mirror", "links", "head"),
    [
        # the links add the frame's hot spot, never the keyframe offsets; the head the reverse
        ("B", False, [(84, 200), (100, 200)], (116, 193)),
        ("B", True, [(100, 200), (84, 200)], (125, 193)),
        ("A", False, [(100, 204), (100, 188)], (116, 193)),
        ("A", True, [(100, 204), (100, 188)], (116, 193)),  # A never mirrors
    ],
)
def test_chain_placement(variant, mirror, links, head) -> None:
    assert _blits(variant, mirror) == [*links, head]


def test_a_resolved_pose_carries_the_frames_hot_spot() -> None:
    chunk = bytearray(anim_payload(width=4, height=4, pixels=b"\x07" * 16))
    struct.pack_into("<HH", chunk, 16, 0xFFFD, 8)  # the frame header's two words
    world = _world_with_clip(((1, 1, -2, 0, 0x80),), sprites={0: bytes(chunk)})
    (pose,) = anim_clip.resolve_body_poses(world, record_name="Hero", clip_tag="WALK")
    assert pose.hot == (-3, 8)
    (run,) = anim_clip.resolve_run_poses(world, record_name="Hero", clip_tag="WALK")
    assert run.body.hot == (-3, 8)
