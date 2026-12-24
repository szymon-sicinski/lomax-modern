"""BON-B3a: the ``Timer``, the clock of a bonus level (``docs/file-formats.md`` §2.67.d, §2.68.d).

One per placement, made at the level build and again by the rebuild after a lost life.  It counts
``p1`` * 60 ticks down and draws the whole seconds left in screen space.  At 0 with a life left it
raises ``GameState.timed_out``; the hero is locked and cannot be hurt from the next tick.  The
``TIME OUT`` banner and the level end are not here (BON-B4).

The original's "picture is on" word (``0x59F1DC``) has no counterpart here; the weapon wheel stops
the clock because its frozen tick runs no entity update.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from ..anim_nmy import placement_role
from .finish import finish_launched

if TYPE_CHECKING:
    from .level import Level
    from .state import GameState, Snapshot

TICKS_PER_SECOND = 60  # [V] 0x427F33-0x427F3C (50 with the 50 Hz word: not modelled)
DIGIT_Y = 220  # [V] screen space, 240 - 20
DIGIT_XS = {1: (160,), 2: (154, 166), 3: (148, 160, 172)}  # [V] 0x42802B-0x4280D0, left to right
VIEW_W = 320


@dataclass
class Timer:
    """One ``Timer`` placement: the ticks left is its only state."""

    ticks: int

    @property
    def seconds_shown(self) -> int:
        return (self.ticks + TICKS_PER_SECOND - 1) // TICKS_PER_SECOND  # [V]


def new_timers(level: Level) -> list[Timer]:
    """One :class:`Timer` per placement with a ``p1``, in placement order."""
    return [
        Timer(entry.params[0] * TICKS_PER_SECOND)
        for entry in level.gnmy
        if placement_role(entry.name) == "timer" and entry.params
    ]


def timers_held(state: GameState) -> bool:
    """The entry's input lock as the tick *starts*: read this before ``step_entry``.

    So the first count is the first tick whose input counts: after the fresh drop the tick after
    the landing, after a respawn the 61st tick (§2.67.d [M]).
    """
    entry = state.entry
    return entry is not None and (entry.holding or entry.lock > 0 or entry.walk_in)


def step_timers(state: GameState, held: bool) -> None:
    """``0x427F60``.  Run after the lifts: a launch of this tick already stops the count."""
    if (
        held
        or state.paused
        or state.death_timer > 0
        or state.exit_run is not None
        or state.timed_out
        or finish_launched(state)
    ):
        return
    for timer in state.entities.timers:
        if timer.ticks <= 0:
            continue
        timer.ticks -= 1
        if timer.ticks == 0 and state.lives > 0:  # 0x427F9E-0x427FD0
            state.timed_out_tick = state.tick_count


def draw_timers(fb, state: GameState, palette) -> None:
    """``0x427FE0``: the ``ZAHL`` digits, pose = digit; hidden at 0, on a launch and on time-out.

    A wider view keeps the digits centred, as the banners are.
    """
    clip = state.level.entry_clips.get("ZAHL") if state.level.entry_clips else None
    if clip is None or len(clip.poses) < 10 or state.timed_out or finish_launched(state):
        return
    shift = (fb.width - VIEW_W) // 2
    for timer in state.entities.timers:
        if timer.ticks <= 0:
            continue
        digits = str(timer.seconds_shown)
        for digit, x in zip(digits, DIGIT_XS.get(len(digits), ())):
            for layer in clip.poses[int(digit)]:
                slot = layer.palette_slot if layer.palette_slot is not None else clip.palette_slot
                fb.blit_sprite(
                    layer.indices,
                    layer.width,
                    layer.height,
                    palette(slot) if callable(palette) else palette,
                    x + shift + layer.dx,
                    DIGIT_Y + layer.dy,
                )


def capture_timers(state: GameState) -> dict:
    return {
        "timers": tuple((t.ticks,) for t in state.entities.timers),
        "timed_out_tick": state.timed_out_tick,
    }


def restore_timers(state: GameState, snapshot: Snapshot) -> None:
    ents = state.entities
    ents.timers = new_timers(state.level)
    state.timed_out_tick = snapshot.timed_out_tick
    if len(snapshot.timers) == len(ents.timers):
        for timer, data in zip(ents.timers, snapshot.timers):
            timer.ticks = data[0]
