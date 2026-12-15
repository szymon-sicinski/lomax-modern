"""Render interpolation for ``play --fps 120`` (FPS-2; docs/roadmap/54-high-refresh-120fps.md §3.1).

Pure Python, no SDL.  The simulation is untouched: after each 60 Hz tick the caller
takes a :func:`snapshot` of the *draw-visible* positions and, for the extra sub-frame,
draws the unmodified ``render_tiles`` inside :func:`at_alpha`, which temporarily
overwrites exactly those fields on the live state with ``floor(a + (b - a) * alpha)``
integers and restores the exact original values in a ``finally``.

Interpolated (every family at the SAME alpha; the hero is one origin, so every pose
layer, worn helmet and clinging Thief moves as one group): hero ``int(x)/int(y)``,
camera ``cam_x`` and ``cam_y_fp >> 16``, Henchlemmings, Moneybags, coins, Thieves,
Lorocks and the thrown helmet.

NOT interpolated, so they keep stepping at 60 Hz (roadmap 54 §3.1 table, grade [H]):
animation pose/frame, HUD, text box, fades and dissolves, backdrop sky drift
(``tick_count``), particles, critters, pots, lids, lemmings and pot items.

Teleport guards: with no ``prev``, a different state/level/player/camera object, a
``tick_count`` that is not ``prev + 1``, a hero jump of more than :data:`MAX_STEP` px
on an axis, the exit run / walk-in, ``advance_due`` or a frozen/walk-in level entry,
:func:`at_alpha` overwrites nothing (the sub-frame equals the real frame).  Per entity:
only an id present in BOTH snapshots that moved at most :data:`MAX_STEP` px per axis
is interpolated; a spawn, despawn or reused id stays at its current position.
"""

from __future__ import annotations

import math
from collections.abc import Iterator
from contextlib import contextmanager

#: Largest per-tick move (px, per axis) that is still treated as motion, not a teleport.
MAX_STEP = 32

Pos = tuple[int, int]


class Snap:
    """Draw-visible positions after one tick; no references to entities, only ids."""

    __slots__ = (
        "cam",
        "camera",
        "ents",
        "hero",
        "level",
        "player",
        "state",
        "tick_count",
    )

    def __init__(self, state) -> None:
        self.state = id(state)
        self.level = id(state.level)
        self.player = id(state.player)
        self.camera = id(state.camera)
        self.tick_count = state.tick_count
        player = state.player
        self.hero: Pos = (int(player.x), int(player.y))
        cam = state.camera
        self.cam: Pos | None = None if cam is None else (cam.cam_x, cam.cam_y_fp >> 16)
        self.ents: dict[int, Pos] = {}
        for obj, kind in _movers(state):
            self.ents[id(obj)] = _pos(obj, kind)


# A mover's kind says where the draw reads its position: plain ints ``x``/``y``
# (``"xy"``), 16.16 fields ``x16``/``y16`` (``"fp"``) or floats (``"float"``).
def _movers(state) -> Iterator[tuple[object, str]]:
    ent = state.entities
    for e in ent.enemies:
        yield e, "xy"
    for bag in ent.moneybags:
        yield bag, "fp"
    for coin in ent.coins:
        yield coin, "fp"
    for thief in ent.thieves:
        yield thief, "xy"
    for lorock in ent.lorocks:
        yield lorock, "fp"
    if state.projectile is not None:
        yield state.projectile, "float"


def _pos(obj, kind: str) -> Pos:
    if kind == "fp":
        return obj.x16 >> 16, obj.y16 >> 16
    return int(obj.x), int(obj.y)


def snapshot(state) -> Snap:
    """The draw-visible positions of ``state`` (cheap; not ``state.snapshot()``)."""
    return Snap(state)


def _mix(a: int, b: int, alpha: float) -> int:
    return math.floor(a + (b - a) * alpha)


def _usable(state, prev: Snap | None, cur: Snap) -> bool:
    if prev is None:
        return False
    if (prev.state, prev.level, prev.player, prev.camera) != (
        cur.state,
        cur.level,
        cur.player,
        cur.camera,
    ):
        return False
    if (
        id(state) != cur.state
        or id(state.level) != cur.level
        or id(state.player) != cur.player
        or id(state.camera) != cur.camera
    ):
        return False
    if cur.tick_count != prev.tick_count + 1 or state.tick_count != cur.tick_count:
        return False
    if (
        abs(cur.hero[0] - prev.hero[0]) > MAX_STEP
        or abs(cur.hero[1] - prev.hero[1]) > MAX_STEP
    ):
        return False
    if state.forced_run or state.exit_run is not None or state.advance_due:
        return False
    entry = state.entry
    return not (entry is not None and (entry.frozen or entry.walk_in))


@contextmanager
def at_alpha(state, prev: Snap | None, cur: Snap, alpha: float) -> Iterator[None]:
    """Draw-visible fields of ``state`` at ``alpha`` between ``prev`` and ``cur``.

    Restores every overwritten field to its exact original value on exit, also when
    the body raises.  ``cur`` must be the snapshot of the live ``state``.
    """
    saved: list[tuple[object, str, object]] = []

    def put(obj, attr: str, value) -> None:
        saved.append((obj, attr, getattr(obj, attr)))
        setattr(obj, attr, value)

    try:
        if _usable(state, prev, cur):
            player = state.player
            # The fraction of the live position is kept: the draw floors it, and an
            # odd-width pose origin depends on it, so alpha = 1 stays the real frame.
            hx = _mix(prev.hero[0], cur.hero[0], alpha)
            hy = _mix(prev.hero[1], cur.hero[1], alpha)
            put(player, "x", hx + (player.x - cur.hero[0]))
            put(player, "y", hy + (player.y - cur.hero[1]))
            cam = state.camera
            if prev.cam is not None and cur.cam is not None:
                put(cam, "cam_x", _mix(prev.cam[0], cur.cam[0], alpha))
                put(cam, "cam_y_fp", _mix(prev.cam[1], cur.cam[1], alpha) << 16)
            for obj, kind in _movers(state):
                before = prev.ents.get(id(obj))
                after = cur.ents.get(id(obj))
                if before is None or after is None:
                    continue
                if (
                    abs(after[0] - before[0]) > MAX_STEP
                    or abs(after[1] - before[1]) > MAX_STEP
                ):
                    continue
                ix = _mix(before[0], after[0], alpha)
                iy = _mix(before[1], after[1], alpha)
                if kind == "fp":
                    put(obj, "x16", ix << 16)
                    put(obj, "y16", iy << 16)
                elif kind == "float":
                    put(obj, "x", ix + (obj.x - after[0]))
                    put(obj, "y", iy + (obj.y - after[1]))
                else:
                    put(obj, "x", ix)
                    put(obj, "y", iy)
        yield
    finally:
        for obj, attr, value in reversed(saved):
            setattr(obj, attr, value)
