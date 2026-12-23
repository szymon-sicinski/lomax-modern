"""``Clock`` (§2.58.f): a static 3-D column.  **Placed, no behaviour; modelled, not drawn.**

The original's handler (``0x4337E0``) installs an update that is a bare ``ret`` and a draw that
runs the §2.65 quad primitive over seven model lists (32 quads) with a constant rotation; the
hero walks through it, nothing hurts, nothing rings, nothing depends on the time.  The engine has
no quad primitive (Q107 a), so the column is not drawn; what is exact is *where* and *when* the
entity exists (its wake windows) and the words its draw would start from.  The model's quads, the
poses and the sprites are game data and are not copied here (Q111 d).  Tags: [V] an instruction
carries it, [M] measured on the install, [derived] arithmetic on those, [H] a guess.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from ..anim_nmy import placement_role
from .level import GENERATOR_SPAWNED_FLAG
from .megaplatform import DESPAWN_PERIOD, MEGA_MARGINS, SPAWN_PERIOD, _inside
from .platforms import Family, register_family

if TYPE_CHECKING:
    from .level import Level
    from .state import GameState, Snapshot

#: [V] ``0x4337E0``: the rotation words ``+0x88``, ``+0x8A``, ``+0x8C`` (``0xFEE0`` in the middle one).
ROTATION = (0, -288, 0)
#: [V] the model-base words ``+0x80``, ``+0x82``, ``+0x84`` after the init (the draw rewrites them).
INIT_BASE = (0, 0, 0)
#: [V] ``+0x62 := max(+0x62, 1)``: despawn class 1, margins 160 x 110 (§2.13.f).
MIN_CLASS = 1
#: [M] the one clip ``FRUS`` has 10 keyframes and the seven model lists use poses 0..9; the loop count
#: of ``0x4163A0`` is the record word ``+0xA`` (10 [derived]).
POSE_COUNT = 10
#: [M] four + four + eight + four + four + four + four quads in seven lists (§2.58.f).
QUAD_COUNT = 32
#: [V] ``0x464424`` = 240 and the 320-wide centre give the draw's ``(x - cam.x - 160, y - cam.y - 120)``.
BASE_DX, BASE_DY = 160, 120

RULES_LINE = (
    "clock rules [V §2.58.f]: MODELLED, NOT DRAWN (the quad primitive is Q107 a): a static 3-D "
    "column, update a bare ret, no hit, no sound, no state; despawn class 1 (160 x 110); rotation "
    "(0, -288, 0); the model is 32 quads of 10 poses (seen only through a synthetic run of 0x433890, "
    "Q111 a/d); [H]: the wake phase (tick % 4 == field spawns, tick % 3 == class despawns), which "
    "spawn branch the zoom flag of 2.0's plane selects (Q111 c; the flag-0 windows are used)"
)


@dataclass
class Clock:
    """One ``Clock`` placement: ``spawned`` is its only state."""

    index: int = 0
    gnmy_index: int = -1
    place_x: int = 0
    place_y: int = 0
    flags: int = 0
    window: int = MIN_CLASS  # +0x62: the despawn class
    spawned: bool = False

    @property
    def field(self) -> int:
        """The placement's spawn field (flags bits 8-9): picks the spawn margins."""
        return (self.flags >> 8) & 3


def new_clocks(level: Level) -> list[Clock]:
    """One :class:`Clock` per placement, in placement order."""
    out: list[Clock] = []
    for gnmy_index, entry in enumerate(level.gnmy):
        if placement_role(entry.name) != "clock":
            continue
        field = (entry.flags >> 8) & 3
        out.append(
            Clock(
                index=len(out),
                gnmy_index=gnmy_index,
                place_x=entry.x,
                place_y=entry.y,
                flags=entry.flags,
                window=max(field, MIN_CLASS),
            )
        )
    return out


def draw_base(place_x: int, place_y: int, cam_x: int, cam_y: int) -> tuple[int, int, int]:
    """The model-base words of the draw (K15): ``(x - cam.x - 160, y - cam.y - 120, 0)``.

    ``cam`` is the origin of the entity's own plane (:meth:`GameState.plane_camera`).  The z
    word is never written, so it stays 0 [V].
    """
    return place_x - cam_x - BASE_DX, place_y - cam_y - BASE_DY, 0


def step_clocks(state: GameState, support) -> None:
    """The family step: spawn and despawn by the wake windows; nothing else ever happens."""
    clocks = state.entities.clocks
    if not clocks or state.camera is None:
        return
    tick = state.tick_count
    for c in clocks:
        if (
            tick % SPAWN_PERIOD == c.field  # [H] phase
            and not c.spawned
            and not c.flags & GENERATOR_SPAWNED_FLAG
            and _inside(state, c.place_x, c.place_y, MEGA_MARGINS[c.field])
        ):
            c.spawned = True  # the init: words are constants, nothing to compute
    for c in clocks:
        if (
            c.spawned
            and c.window != 3
            and tick % DESPAWN_PERIOD == c.window  # [H] phase
            and not _inside(state, c.place_x, c.place_y, MEGA_MARGINS[c.window])
        ):
            c.spawned = False


register_family(Family("clock", step_clocks, lambda s: ()))


def clock_report(state: GameState) -> str:
    """The ``clock:`` block of the slice report; empty without a ``Clock``."""
    clocks = state.entities.clocks
    if not clocks:
        return ""
    head = (
        f"clock: {len(clocks)} Clock placement(s) (modelled, not drawn), "
        f"{sum(c.spawned for c in clocks)} spawned"
    )
    return f"{head}\n  {RULES_LINE}"


def capture_clocks(state: GameState) -> dict:
    return {"clocks": tuple((int(c.spawned),) for c in state.entities.clocks)}


def restore_clocks(state: GameState, snapshot: Snapshot) -> None:
    ents = state.entities
    ents.clocks = new_clocks(state.level)
    if len(snapshot.clocks) == len(ents.clocks):
        for c, d in zip(ents.clocks, snapshot.clocks):
            c.spawned = bool(d[0])
