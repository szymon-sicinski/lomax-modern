"""UPS-7 against the user's install: 400 frames of 0.0, 0.1 and 0.2, baked vs plain.

Set ``LOMAX_GAME_DIR`` to run.  Read-only on the install.  Each frame is hashed in memory and
compared with the plain path's; the test prints counts only, and stores and compares no pixel
or digest outside the run.
"""

from __future__ import annotations

import hashlib
import os
from pathlib import Path

import pytest

from lomax_modern.engine import bake
from lomax_modern.engine.run import run_slice

GAME_DIR = os.environ.get("LOMAX_GAME_DIR")

pytestmark = [
    pytest.mark.realgame,
    pytest.mark.skipif(
        not GAME_DIR or not Path(GAME_DIR).is_dir(),
        reason="set LOMAX_GAME_DIR to a Lomax installation to run",
    ),
]

TICKS = 400
PLANES = {"0.0": 0, "0.1": 1, "0.2": 2}
BACKDROP = (11, 12, 13)


def _digests(
    playfield: int, k: int, view_w: int, *, baked: bool, skip_entry: bool
) -> list[bytes]:
    out: list[bytes] = []

    def on_frame(_tick: int, frame) -> None:
        out.append(hashlib.blake2b(frame.to_bytes(), digest_size=8).digest())

    bake.ENABLED = baked
    try:
        run_slice(
            Path(GAME_DIR or ""),
            worlds=("MEDIEVAL",),
            max_ticks=TICKS,
            playfield=playfield,
            backdrop_planes=BACKDROP,
            entry=True,
            skip_entry=skip_entry,
            stop_on_end=False,
            warm_up=True,
            sprite_scale=k,
            view_w=view_w,
            on_frame=on_frame,
        )
    finally:
        bake.ENABLED = True
    return out


@pytest.mark.parametrize(
    ("level_id", "k", "view_w", "skip_entry"),
    [
        ("0.0", 4, 426, False),
        ("0.1", 4, 426, False),
        ("0.2", 4, 426, False),
        ("0.0", 4, 426, True),  # skip the entry: the hero walks and the camera scrolls at once
        ("0.1", 4, 426, True),
        ("0.2", 4, 426, True),
        ("0.0", 2, 320, False),
        ("0.1", 2, 426, True),
        ("0.2", 4, 320, False),
    ],
)
def test_400_baked_frames_equal_the_plain_frames(
    level_id: str, k: int, view_w: int, skip_entry: bool, capsys
) -> None:
    playfield = PLANES[level_id]
    plain = _digests(playfield, k, view_w, baked=False, skip_entry=skip_entry)
    builds = 0
    real = bake.TileBake._build

    def counting(self, index):
        nonlocal builds
        builds += 1
        return real(self, index)

    bake.TileBake._build = counting  # type: ignore[method-assign]
    try:
        baked = _digests(playfield, k, view_w, baked=True, skip_entry=skip_entry)
    finally:
        bake.TileBake._build = real  # type: ignore[method-assign]
    assert len(plain) == len(baked) == TICKS
    same = sum(1 for a, b in zip(plain, baked, strict=True) if a == b)
    with capsys.disabled():
        print(
            f"\nUPS-7 {level_id} x{k} view_w {view_w} skip_entry {skip_entry}: {same}/{TICKS} frames identical, "
            f"{len(set(plain))} distinct frames, {builds} band builds"
        )
    assert same == TICKS
    assert len(set(plain)) > TICKS // 4  # the picture really changes (the hero walks, it scrolls)
    assert builds >= 2  # the bake was used


@pytest.mark.parametrize("level_id", sorted(PLANES))
@pytest.mark.parametrize(("k", "view_w"), [(4, 426), (2, 320)])
def test_a_camera_sweep_over_the_whole_level_is_identical(
    level_id: str, k: int, view_w: int, capsys
) -> None:
    """The hero's 400 ticks scroll little in 0.1 and 0.2: sweep the camera over every band."""
    from lomax_modern.engine import load_level, new_game_state
    from lomax_modern.engine.render import render_tiles

    level = load_level(
        Path(GAME_DIR or "") / "WORLDS" / "MEDIEVAL.WLD",
        playfield=PLANES[level_id],
        backdrop_planes=BACKDROP,
    )
    state = new_game_state(level, view_w=view_w)
    frames = same = 0
    for cam_x in range(0, level.width_px, 173):
        state.camera.cam_x = cam_x
        state.camera.cam_y_fp = (16 + (cam_x // 173) % 7 * 40) << 16
        state.tick_count = cam_x // 173
        bake.ENABLED = False
        plain = list(render_tiles(level, state, sprite_scale=k).pixels)
        bake.ENABLED = True
        baked = list(render_tiles(level, state, sprite_scale=k).pixels)
        frames += 1
        same += plain == baked
    with capsys.disabled():
        print(f"\nUPS-7 sweep {level_id} x{k} view_w {view_w}: {same}/{frames} frames identical")
    assert same == frames > 10
