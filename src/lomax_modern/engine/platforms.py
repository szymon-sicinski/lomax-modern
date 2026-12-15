"""Hero <-> object foundation: standing on, being carried by, walking and jumping off (§2.39.b-e).

No platform family is named here.  A family (the Mega platform today, the falling tree and the
other ``0x413510`` users later) only supplies a :class:`Platform` (position in 16.16, a
velocity, a clip box) and calls :func:`claim` / :func:`move_to` from its own update.

Tags: [V] an instruction carries it (§2.39), [M] emulated, [H] a guess.  Every [H] is named in
:data:`RULES_LINE`.

How to add a family
-------------------
1. Make your entity a :class:`Platform` (subclass) and keep the list on ``state.entities``.
2. Write ``step(state, support)``: spawn/despawn your entities, then for each live one (slot
   order) set its velocity and call :func:`claim` (or :func:`move_to` for a target).
3. ``register_family(Family(name, step, platforms))`` at import time; ``platforms(state)``
   returns the list used to number riders in snapshots.  :func:`step_object_support` calls
   :func:`begin_pass` and then every family in registration order, so ``GameState.tick`` is
   not edited.

The hero side is :func:`resolve_hero_floor`, called by ``step_player`` after the tile floor.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .state import GameState

#: ``0x4E20``: "no surface" of ``0x52C704`` / ``0x59C750`` (§2.39.c).
NO_SURFACE = 0x4E20

RULES_LINE = (
    "platform rules [V §2.39.b-e]: claim = one-way top surface (x window strict both ends on "
    "the feet x, best surface strict <, started-below refused, predicted feet y = "
    "floor(bottom + vy) + 1 must reach the surface, rising faster than 1.0 relative refused), "
    "the rider is carried by the platform's dx before the hero's tick, the platform wins over a "
    "lower tile floor, no velocity inheritance, no side push, no head bump; "
    "[H]: the object pass is not gated by pause / hero states 0x80, 0x4000000 (the engine has "
    "none); slope kind of the predicted feet is 0 and the slope term of §2.39.e rule 1 is not "
    "implemented (Q92 d); the water refusal is not modelled (the engine has no hero water "
    "state); one hero plane; the ledge teeter is suppressed on a platform (§2.33.c probe not "
    "wired); a rider is cleared on a rope, in a forced run and in the entry freeze; "
    "'lockout != 0' at claim time is the engine's jump_lockout > 1 while airborne"
)


@dataclass
class Platform:
    """An object the hero can stand on: 16.16 position and velocity, clip box (§2.39.b)."""

    x16: int = 0
    y16: int = 0
    vx16: int = 0
    vy16: int = 0
    #: Clip box (left, top, right, bottom) relative to the origin.
    box: tuple[int, int, int, int] = (0, 0, 0, 0)
    #: False = the entity's plane differs from the hero's (the engine has one plane) [H].
    plane_ok: bool = True

    @property
    def x(self) -> int:
        return self.x16 >> 16  # arithmetic shift: the high word, signed

    @property
    def y(self) -> int:
        return self.y16 >> 16


@dataclass
class ObjectSupport:
    """The original's globals of the object pass (§2.39.c)."""

    rider: Platform | None = None  # 0x59C744
    prev_surface: int | None = None  # 0x59C750 (None = 0x4E20)
    best: int | None = None  # 0x52C704 this tick (None = 0x4E20)
    y_start: int = 0  # 0x52C6CC
    predicted: int = 0  # 0x59C710
    claimed: Platform | None = None  # the platform that set ``best``


def _hero_feet(state: GameState) -> tuple[int, int]:
    from .state import _feet

    return _feet(state.player)


def begin_pass(support: ObjectSupport, state: GameState) -> None:
    """§2.39.c steps 2-6: last tick's surface, the start y, no surface yet, predicted feet."""
    player = state.player
    support.prev_surface = support.best
    support.y_start = _hero_feet(state)[1]
    support.best = None
    support.claimed = None
    bottom = player.y + player.height
    # high word of (Y + vy) + slope kind [H: 0] + 1
    support.predicted = math.floor(bottom + player.vy) + 0 + 1


def claim(
    support: ObjectSupport,
    state: GameState,
    platform: Platform,
    cb: Callable[[Platform, int], int] | None = None,
) -> bool:
    """``0x413510``: §2.39.d steps 1-14.  Returns whether the hero is on the platform."""
    player = state.player
    hero_x = _hero_feet(state)[0]
    rider = support.rider is platform
    relx = hero_x - platform.x  # 1: before the platform moves
    old_x = platform.x
    y_before = platform.y
    left, top_off, right, _bottom = platform.box
    if platform.vx16 != 1:  # 2 (vx = 1 is the frozen-x sentinel, no writer [H])
        platform.x16 += platform.vx16
    prev_top = (  # 3
        (NO_SURFACE if support.prev_surface is None else support.prev_surface)
        if rider
        else y_before + top_off
    )
    platform.y16 += platform.vy16  # 4
    top = platform.y + top_off
    # 5: refusals (hero state 0x20000 has no engine counterpart [H])
    if state.death_timer > 0 or not platform.plane_ok:
        return False
    if cb is not None:  # 6
        adj = cb(platform, relx)
        top += adj
        if not rider:
            prev_top += adj
    if rider:  # 7: the carry, before the rising gate
        support.predicted = top
        player.x += platform.x - old_x  # integer dx; the hero's fraction is kept
        hero_x = _hero_feet(state)[0]
    # 8: rising gate
    v = 0.0 if (not player.on_ground and player.jump_lockout > 1) else player.vy
    if min(platform.vy16 / 65536.0, 0.0) - 1.0 > v:
        return False
    # 9: strict x window on the feet x
    if not (platform.x + left < hero_x < platform.x + right):
        return False
    # 10: best surface, strict
    if support.best is not None and not top < support.best:
        return False
    # 11: one-way
    if support.y_start > prev_top:
        return False
    # 12: reached
    if support.predicted < top:
        return False
    # 13: water refusal not modelled [H]
    support.best = top  # 14
    support.claimed = platform
    support.rider = platform
    return True


def move_to(
    support: ObjectSupport,
    state: GameState,
    platform: Platform,
    tx: int,
    ty: int,
    cb: Callable[[Platform, int], int] | None = None,
) -> bool:
    """``0x4134D0``: velocity to land on ``(tx, ty)`` this tick, then :func:`claim`."""
    platform.vx16 = (tx - platform.x) << 16
    platform.vy16 = (ty - platform.y) << 16
    return claim(support, state, platform, cb)


def resolve_hero_floor(
    support: ObjectSupport,
    player,
    tile_floor: int | None,
    start_feet_y: int,
) -> bool:
    """§2.39.e floor choice after the tile code.  Returns True when the platform is the floor.

    ``tile_floor`` is the floor the tile code left the hero on (``None`` = none).  On a
    platform win the hero is put on the surface (vy 0, grounded, flat row); the caller
    handles touchdown bookkeeping.  A hero not on a platform clears the rider (rule 4).
    """
    best = support.best
    rule2 = best is not None and (tile_floor is None or tile_floor > best)
    rule3 = (  # the tile floor is above the rider's previous feet
        support.rider is not None
        and best is not None
        and tile_floor is not None
        and tile_floor < start_feet_y
    )
    if best is not None and (rule2 or rule3):
        player.y = best - player.height
        player.vy = 0.0
        player.on_ground = True
        return True
    support.rider = None  # rule 4 (and rider without a claim this tick [H])
    return False


@dataclass(frozen=True)
class Family:
    """A platform family: its per-tick step and its platform list (for snapshots)."""

    name: str
    step: Callable[[GameState, ObjectSupport], None]
    platforms: Callable[[GameState], Sequence[Platform]]


FAMILIES: list[Family] = []


def register_family(family: Family) -> None:
    if all(f.name != family.name for f in FAMILIES):
        FAMILIES.append(family)


def all_platforms(state: GameState) -> list[Platform]:
    """Every family's platforms in registration order (the numbering of ``rider``)."""
    return [p for fam in FAMILIES for p in fam.platforms(state)]


def step_object_support(state: GameState) -> None:
    """The object pass: setup (§2.39.c steps 2-6), then every family in order."""
    support = state.support
    if state.game_over:
        support.best = None  # rider kept
        return
    player = state.player
    if (
        player.on_rope
        or state.forced_run
        or (state.entry is not None and state.entry.frozen)
    ):
        support.rider = None  # [H] the original has no such branch
    begin_pass(support, state)
    for fam in FAMILIES:
        fam.step(state, support)


def capture_support(state: GameState) -> dict:
    """The snapshot fields: rider index (-1), previous surface and best (NO_SURFACE = none)."""
    support = state.support
    plats = all_platforms(state)
    rider = -1
    if support.rider is not None:
        rider = next((i for i, p in enumerate(plats) if p is support.rider), -1)
    return {
        "support": (
            rider,
            NO_SURFACE if support.prev_surface is None else support.prev_surface,
            NO_SURFACE if support.best is None else support.best,
        )
    }


def restore_support(state: GameState, data: Sequence[int]) -> None:
    """Rebuild the globals; the platform lists must already be restored."""
    plats = all_platforms(state)
    support = ObjectSupport()
    if data:
        rider, prev, best = data
        support.rider = plats[rider] if 0 <= rider < len(plats) else None
        support.prev_surface = None if prev == NO_SURFACE else prev
        support.best = None if best == NO_SURFACE else best
    state.support = support
