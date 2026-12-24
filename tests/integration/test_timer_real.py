"""BON-B3a: the ``Timer`` on the five real bonus planes (opt-in, ``LOMAX_GAME_DIR``).

Read-only on the install; asserts counts and tick numbers only (no game bytes, no digests).  The
tick numbers are the original's, measured by running its code (docs/file-formats.md §2.67.d):
tick 1 is the first tick after the level is built.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from lomax_modern.engine import Input, load_level, new_game_state
from lomax_modern.engine.render import render_tiles

GAME_DIR = os.environ.get("LOMAX_GAME_DIR")

pytestmark = [
    pytest.mark.realgame,
    pytest.mark.skipif(
        not GAME_DIR or not Path(GAME_DIR).is_dir(),
        reason="set LOMAX_GAME_DIR to a Lomax installation to run",
    ),
]

#: sub-level -> (first decrement, 0 reached), §2.67.d [M]
ORIGINAL_TICKS = {0: (266, 3505), 1: (267, 3506), 2: (264, 3503), 3: (263, 3502), 4: (264, 3503)}


def _level(plane: int):
    return load_level(Path(GAME_DIR or "") / "WORLDS" / "BONUS.WLD", playfield=plane)


@pytest.mark.parametrize("plane", sorted(ORIGINAL_TICKS))
def test_one_timer_of_54_seconds_counting_on_the_originals_ticks(plane: int) -> None:
    state = new_game_state(_level(plane), entry=True)
    (timer,) = state.entities.timers
    assert timer.ticks == 3240
    first, zero = ORIGINAL_TICKS[plane]
    idle = Input()
    for tick in range(1, zero + 1):
        state.tick(idle)
        if tick == first - 1:
            assert timer.ticks == 3240
        elif tick == first:
            assert timer.ticks == 3239
        elif tick == zero - 1:
            assert timer.ticks == 1 and not state.timed_out
    assert timer.ticks == 0 and state.timed_out
    assert state.lives == 3 and not state.game_over


@pytest.mark.parametrize(("view_w", "scale"), [(320, 1), (426, 1), (320, 2)])
def test_the_real_digits_are_drawn_around_the_bottom_centre(view_w: int, scale: int) -> None:
    level = _level(0)
    clip = level.entry_clips["ZAHL"]
    assert len(clip.poses) == 10 and clip.palette_slot == 6
    state = new_game_state(level, view_w=view_w)

    def picture():
        return list(render_tiles(level, state, sprite_scale=scale).pixels)

    with_clock = picture()
    state.entities.timers[0].ticks = 0
    width = state.view_w * scale
    changed = [
        (i % width // scale, i // width // scale)
        for i, (a, b) in enumerate(zip(with_clock, picture()))
        if a != b
    ]
    centre = 160 + (state.view_w - 320) // 2
    assert changed
    assert all(centre - 20 <= x <= centre + 20 and 205 <= y <= 235 for x, y in changed)
    assert min(x for x, _ in changed) < centre - 6 < centre + 6 < max(x for x, _ in changed)
