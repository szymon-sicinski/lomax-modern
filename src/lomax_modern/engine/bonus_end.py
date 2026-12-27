"""BON-B4: how a bonus level ends (``docs/file-formats.md`` §2.67.c).

Three ways out, none of which writes lives, coins, lemmings, helmets or weapons: the level's own
``Finish`` lift (:mod:`finish`), the ``Timer``'s time-out and a fall into a pit.  All of it acts
only on a state with ``in_bonus`` set, so a story level is never touched.

The loading of the level and the carried state are in :mod:`bonus_play`.
"""

from __future__ import annotations

from enum import Enum
from typing import TYPE_CHECKING

from .entry import EINS_FALLBACK_RATE, POSE_UNIT
from .finish import BANNER_TICKS, DISSOLVE_TICKS

if TYPE_CHECKING:
    from .state import GameState

__all__ = ["BonusEnd", "bonus_fading", "draw_time_out_banner", "step_bonus_end"]

TIME_OUT_BANNER_Y = 80  # [V] banner kind 3 (§2.67.c)


class BonusEnd(str, Enum):
    """How a bonus level ended.  ``str`` so ``GameState.bonus_end`` can hold ``""`` for not yet."""

    LIFT = "lift"
    TIME_OUT = "time_out"
    PIT = "pit"
    GAME_OVER = "game_over"  # Q26: back to the map, lives topped up
    QUIT = "quit"  # the run stopped before the level ended


def _dissolve_start(state: GameState) -> tuple[int, BonusEnd] | None:
    """The tick that sets the counter to -64 for a pit or a time-out (the lift has its own)."""
    if state.bonus_pit_tick >= 0:
        return state.bonus_pit_tick, BonusEnd.PIT
    if state.timed_out:
        # The Timer's banner is first updated in the tick after it is made (§2.67.c).
        return state.timed_out_tick + BANNER_TICKS, BonusEnd.TIME_OUT
    return None


def step_bonus_end(state: GameState) -> None:
    """End of tick, after the other dissolves: P + 63 (pit) or E + 183 (time-out) is the fill."""
    if not state.in_bonus or state.bonus_end:
        return
    if state.section_end:  # the lift's own dissolve ended (finish.step_finish_end)
        state.bonus_end = BonusEnd.LIFT.value
        return
    start = _dissolve_start(state)
    if start is None:
        return
    age = state.tick_count - start[0]
    if age < 0:
        return
    state.fade_eval = age - DISSOLVE_TICKS
    state.transition = state.fade_eval + 1
    if state.transition == 0:
        state.bonus_end = start[1].value
        state.complete = True
        state.section_end = True  # as a finished section: the selector stops the CD


def bonus_fading(state: GameState) -> bool:
    """A pit's or a time-out's black-out is running: the music fades with it (§2.67.c)."""
    return (
        state.in_bonus
        and not state.bonus_end
        and state.fade_eval != 0
        and _dissolve_start(state) is not None
    )


def draw_time_out_banner(fb, state: GameState, palette) -> None:
    """Banner kind 3: ``Inserts`` ``VIER`` (``TIME OUT``) at (view_w // 2, 80), 120 ticks."""
    if not state.in_bonus or not state.timed_out:
        return
    age = state.tick_count - 1 - state.timed_out_tick  # the tick just run
    clips = state.level.entry_clips
    clip = clips.get("VIER") if clips else None
    if not 0 <= age < BANNER_TICKS or clip is None or not clip.poses:
        return
    rate = clip.rate if clip.rate > 0 else EINS_FALLBACK_RATE
    for layer in clip.poses[(age * rate // POSE_UNIT) % len(clip.poses)]:
        slot = layer.palette_slot if layer.palette_slot is not None else clip.palette_slot
        fb.blit_sprite(
            layer.indices,
            layer.width,
            layer.height,
            palette(slot) if callable(palette) else palette,
            state.view_w // 2 + layer.dx,
            TIME_OUT_BANNER_Y + layer.dy,
        )
