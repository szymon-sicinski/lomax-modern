"""The weapon select screen — "the wheel" (S0-18, ``docs/file-formats.md`` §2.43).

A pure model of the original's wheel entity (create ``0x430BA0``, update ``0x430C90``, draw
``0x430FA0``): a ring of the six ``Icons`` clips around the hero that opens over 30 ticks,
turns one entry per 15 ticks on Left/Right and closes over 28 ticks.  No I/O, no game state: the
caller (``GameState.tick``) feeds it the tick's raw inputs and applies the returned events.

Integers only; the divisions truncate toward zero like the original's C (never floor).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field

#: Sound ids (§2.43.h): ``ICONIN`` at creation, ``ICONSLCT`` per accepted step, ``ICONOUT`` per close.
SND_OPEN = 0x17
SND_STEP = 0x41
SND_CLOSE = 0x18

#: The six clips in ring order (§2.43.d step 7); ring index ``i`` sits at angle ``a + 60 i``.
ICON_CLIPS = ("EINS", "ZWEI", "DREI", "VIER", "FUNF", "SECH")
#: Per clip rate (1/256 pose per tick) and pose count [V, §2.43.e table].
ICON_RATES = (60, 34, 80, 64, 68, 64)
ICON_POSES = (10, 8, 8, 12, 4, 19)

MAX_RADIUS = 60
#: ``turn`` while closing (§2.43.c ``+0x90``).
CLOSING = 100
TURN_TICKS = 15
#: ``S`` is the 1024-entry table; the original appends its first 256 again (so ``C = S[i + 256]``).
CIRCLE = 1024
QUARTER = 256
#: ``idx = 28444 * theta / 10000``: a 1024-step circle from degrees.
IDX_NUM, IDX_DEN = 28444, 10000
#: Divisor of ``S * r``: 16384 amplitude · 60 / 24966 = 39.4 px at full radius.
RING_DIV = 24966
#: The front icon: ``idx`` below 10 or above 1010 (θ in 356…359, 0…3).
FRONT_LOW, FRONT_HIGH = 10, 1010
#: Origin of a fresh ring: hero feet x, y − 20 (§2.43.c).
CENTRE_DY = -20
#: The hero's clip while open: 30 poses at rate 47 (§2.43.e, §2.43.b row 2).
HERO_CLIP = "WAHL"
HERO_CLIP_POSES = 30
HERO_CLIP_RATE = 47


def _trunc_div(a: int, b: int) -> int:
    """C ``/`` on ints: truncates toward zero."""
    q = abs(a) // b
    return q if a >= 0 else -q


def extend_sine(table: Sequence[int]) -> tuple[int, ...]:
    """The 1024-entry table followed by its first 256 entries (the original's layout)."""
    if len(table) != CIRCLE:
        raise ValueError(f"sine table must have {CIRCLE} entries, got {len(table)}")
    return (*table, *table[:QUARTER])


@dataclass(frozen=True)
class RingIcon:
    """One icon of the ring: entity origin offset from the hero's feet frame, and the front flag."""

    index: int
    x: int
    y: int
    front: bool


@dataclass
class Wheel:
    """The wheel entity's fields (§2.43.c): radius, angle, turn counter, shared clip state."""

    cx: int
    cy: int
    sine: tuple[int, ...] = field(repr=False, default=())
    radius: int = 0
    angle: int = 0
    turn: int = 0
    #: The front icon's saved clip position (``+0x94``): shared by all six clips, zeroed on an
    #: accepted step (so the new front icon continues the old one's position, §2.43.j).
    saved_pos: int = 0

    @classmethod
    def create(
        cls, hero_x: int, hero_feet_y: int, selection: int, sine: Sequence[int]
    ) -> Wheel:
        """The creation tick's state: radius 0, angle ``(6 - selection) * 60``, centre (x, y - 20)."""
        return cls(
            cx=hero_x,
            cy=hero_feet_y + CENTRE_DY,
            sine=extend_sine(sine),
            angle=(6 - selection) * 60,
        )

    # -- ring ------------------------------------------------------------------------

    def _idx(self, i: int) -> int:
        theta = (self.angle + 60 * i) % 360
        return (IDX_NUM * theta) // IDX_DEN

    def ring_positions(self) -> tuple[RingIcon, ...]:
        """The six icons' entity origins (before the clip's (dx, dy)) and the front flag."""
        r = self.radius
        icons = []
        for i in range(6):
            idx = self._idx(i)
            s = self.sine[idx]
            c = self.sine[idx + QUARTER]
            front = r == MAX_RADIUS and (idx < FRONT_LOW or idx > FRONT_HIGH)
            icons.append(
                RingIcon(
                    i,
                    self.cx + _trunc_div(s * r, RING_DIV),
                    self.cy - _trunc_div(c * r, RING_DIV),
                    front,
                )
            )
        return tuple(icons)

    def front_pose(self) -> int:
        """The pose of the front icon: the saved position >> 8 (drawn after this tick's advance)."""
        return self.saved_pos >> 8

    # -- update ----------------------------------------------------------------------

    def update(
        self,
        held_left: bool,
        held_right: bool,
        new_select: bool,
        lock: bool,
        paused: bool,
        selection: int,
    ) -> list[tuple[str, int]]:
        """One entity tick (§2.43.d); returns ``("sound", id)``, ``("select", s)``, ``("release", 0)``.

        ``selection`` is the global weapon selection before this tick; a ``("select", s)`` event
        gives the new one.  After ``("release", 0)`` the wheel must be dropped.
        """
        events: list[tuple[str, int]] = []
        # 1. close request: not under the lock; not gated by pause, radius or turn.
        if not lock and new_select and self.turn != CLOSING:
            self.turn = CLOSING
            self.radius -= 2
            events.append(("sound", SND_CLOSE))
        if not paused:
            if self.radius < MAX_RADIUS:  # 3. opening / closing; input is not read
                if self.turn != 0:
                    self.radius -= 2
                    if self.radius <= 0:
                        events.append(("release", 0))
                        return events
                else:
                    self.radius += 2
                self.angle += 6
            elif (
                self.turn == 0 and not lock
            ):  # 4. a step (held keys are a level; Left wins)
                step = 0
                if held_left:
                    self.turn, step = TURN_TICKS, 1
                elif held_right:
                    self.turn, step = -TURN_TICKS, -1
                if step:
                    selection = (selection + step) % 6
                    events.append(("sound", SND_STEP))
                    events.append(("select", selection))
                    self.saved_pos = 0
            if (
                self.radius >= MAX_RADIUS
            ):  # 5. the turn (also in the tick the step was accepted)
                if self.turn > 0:
                    self.turn -= 1
                    self.angle -= 4
                elif self.turn < 0:
                    self.turn += 1
                    self.angle += 4
        self.angle %= 360  # 6. (Python's % is already non-negative)
        # 8. the front icon advances its saved clip position unless paused.
        if self.radius == MAX_RADIUS:
            for icon in self.ring_positions():
                if icon.front:
                    if not paused:
                        self.saved_pos = (self.saved_pos + ICON_RATES[icon.index]) % (
                            ICON_POSES[icon.index] << 8
                        )
                    break
        return events
