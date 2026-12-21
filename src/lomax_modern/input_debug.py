"""``play --debug-input``: report what the keyboard delivered and what the engine did.

Pure: no SDL calls.  Per tick the caller calls :meth:`InputDebugger.before_tick`
(raw key events, folded ``Input``, state) and, once the engine has ticked,
:meth:`InputDebugger.after_tick`.
"""

from __future__ import annotations

import sys
import time
from collections.abc import Callable, Iterable

from .engine.entities import Input
from .sdl_window import SDL_KEYDOWN, SDL_KEYUP

__all__ = ["InputDebugger", "throw_gate_reason"]

_AXES = ("left", "right", "jump", "down", "up", "run", "throw", "select")
#: A longer gap between two ``before_tick`` calls is reported.
_SLOW_POLL_MS = 40


def _emit_stderr(line: str) -> None:
    print(line, file=sys.stderr, flush=True)


def throw_gate_reason(state) -> str | None:
    """Why a new throw press would be ignored on the next tick, or ``None``.

    Mirrors ``GameState.tick``: a dying or hurt hero (and one held in the entry
    trapdoor, or a finished game: ``blocked``) never reaches the throw test;
    ``step_player`` and the rope update then need a worn helmet and no throw in
    progress.  A rope does not block a throw by itself.
    """
    if state.death_timer > 0:
        return "dying"
    if state.hurt_timer > 0:  # negative = blinking, input live again
        return "hurt"
    if state.game_over or (state.entry is not None and state.entry.frozen):
        return "blocked"
    if not state.helmet:
        return "no helmet"
    if state.player.throw_active:
        return "already throwing"
    return None


class InputDebugger:
    """Turns key events, ``Input`` changes and throw presses into report lines."""

    def __init__(
        self,
        key_name: Callable[[int], str],
        emit: Callable[[str], None] = _emit_stderr,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self._key_name = key_name
        self._emit = emit
        self._clock = clock
        self._last_poll: float | None = None
        self._previous = Input()
        #: ``(reason, throw_active, on_rope)`` before the tick of a throw press.
        self._throw: tuple[str | None, bool, bool] | None = None

    def before_tick(
        self, events: Iterable[tuple[int, int, int, int]], inp: Input, state
    ) -> None:
        now = self._clock()
        if self._last_poll is not None:
            gap = round((now - self._last_poll) * 1000)
            if gap > _SLOW_POLL_MS:
                self._emit(f"poll: {gap} ms since the last tick")
        self._last_poll = now
        downs: dict[int, int] = {}  # scancode -> sym of a press not yet released
        taps: list[int] = []
        for event_type, sym, scancode, repeat in events:
            down = event_type == SDL_KEYDOWN
            if down and repeat:
                continue
            if down:
                downs[scancode] = sym
            elif event_type == SDL_KEYUP and scancode in downs:
                taps.append(downs.pop(scancode))
            name = self._key_name(sym)
            label = f" ({name})" if name else ""
            direction = "down" if down else "up"
            self._emit(f"key {direction} sym=0x{sym:x}{label} scancode={scancode}")
        for sym in taps:
            name = self._key_name(sym) or f"0x{sym:x}"
            self._emit(
                f"note: {name} tap shorter than one tick (down and up in the same poll)"
            )
        if inp != self._previous:
            names = [axis for axis in _AXES if getattr(inp, axis)]
            self._emit(f"input: {' '.join(names) or '(none)'}")
        if inp.throw and not self._previous.throw:
            self._throw = (
                throw_gate_reason(state),
                state.player.throw_active,
                state.player.on_rope,
            )
        self._previous = inp

    def after_tick(self, state) -> None:
        if self._throw is None:
            return
        reason, was_active, on_rope = self._throw
        self._throw = None
        # What the tick did wins over the prediction: a helmet picked up this tick
        # can be thrown at once.  The first three reasons skip the throw test, so
        # ``throw_started`` may be stale there.
        player = state.player
        if (
            reason not in ("dying", "hurt", "blocked")
            and not was_active
            and (player.throw_active or player.throw_started)
        ):
            self._emit("throw: started")
            return
        if reason is None:  # the tick let go of the rope, or something else won
            reason = "on rope" if on_rope else "blocked"
        self._emit(f"throw: ignored ({reason})")
