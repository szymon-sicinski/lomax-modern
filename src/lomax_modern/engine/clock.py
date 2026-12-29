"""``Clock`` (§2.58.f): the 3-D clock tower of 2.0.  **Placed and drawn, no behaviour.**

The original's handler (``0x4337E0``) installs an update that is a bare ``ret`` and a draw that
runs the §2.65 quad primitive over seven model lists (32 quads) with a constant rotation; the
hero walks through it, nothing hurts, nothing rings, nothing depends on the time.  The model's
quads, the poses and the sprites are game data: they are read from the user's install (Q111 d).
Tags: [V] an instruction carries it, [M] measured on the install, [derived] arithmetic on those,
[H] a guess.
"""

from __future__ import annotations

from dataclasses import dataclass
from itertools import islice
from typing import TYPE_CHECKING

from ..anim_nmy import placement_role
from ..renderer import StampCache
from . import quad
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
    "clock rules [V §2.58.f]: drawn as textured 3-D quads (§2.65) in its plane: a static 3-D "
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


BIAS = 5  # [V] 0x59C714 during the draw
#: The place in the draw's seven lists (``0x433890``) of the eaves; the others are plain blocks.
EAVES = 2

_MODELS = StampCache(80)


def clock_nodes(art, w: int, sine) -> list[list[quad.Node]]:
    """The quads of a clock tower at (0, 0) of the screen, list by list; one bucket for all."""
    parts = [(quads, 0, 0) for quads in art.lists]
    base = (0, -BASE_DY, 0)
    nodes = iter(quad.queue_model(parts, ROTATION, base, w, sine, bias=BIAS, centre_x=0))
    return [list(islice(nodes, len(quads))) for quads in art.lists]


def back_to_front(lists: list[list[quad.Node]], y: int) -> list[quad.Node]:
    """The order :func:`quad.paint` needs, for a tower ``y`` px down the screen.

    Of two blocks the one nearer to the height of the viewer's eye hides the other.  The eaves
    slope away from the tower on all four sides (two quads a side): at the clock's fixed turn the
    last two sides are behind the blocks, the second and then the first before them.
    """
    eye = 120 - y
    blocks = [part for i, part in enumerate(lists) if i != EAVES and part]

    def away(part) -> int:
        ys = [v[1] for node in part for v in node.verts]
        return min(abs(min(ys) - eye), abs(max(ys) - eye)) if not min(ys) < eye < max(ys) else -1

    blocks.sort(key=away, reverse=True)
    eaves = lists[EAVES]
    return [*eaves[4:], *(node for part in blocks for node in part), *eaves[2:4], *eaves[:2]]


#: The tower stands at the depth of its island, so while the camera moves it slides along with the
#: tiles and its shape hardly changes.  A picture is made for the middle of a square of camera
#: places of this size and copied for the others: an edge is at most half a pixel off [derived].
CELL = 8
#: Quads of the next square's picture painted per frame, so that no frame pays for all of it.
QUADS_AHEAD = 12


class _Painter:
    """The clock tower's pictures: the one shown and the next one in the direction of the walk."""

    def __init__(self) -> None:
        self.pictures = StampCache(12)
        self.job: tuple | None = None  # (key, the steps, the picture they fill, refs)
        self.last: tuple[int, int] | None = None

    def _start(self, key, refs, make) -> tuple:
        out: dict = {}
        return key, make(key, out), out, refs

    def _finish(self, key, refs, make) -> dict:
        job = self.job if self.job is not None and self.job[0] == key else self._start(key, refs, make)
        self.job = None if job is self.job else self.job
        for _quad in job[1]:
            pass
        return job[2]

    def get(self, model, at: tuple[int, int], refs, make) -> tuple[dict, tuple[int, int]]:
        """The picture for ``at`` and the square's middle it was made for."""
        cell = tuple((a // CELL) * CELL + CELL // 2 for a in at)
        key = (model, cell)
        ready = key in self.pictures.entries
        picture = self.pictures.get(key, refs, lambda: self._finish(key, refs, make))
        if ready and self.last is not None and self.last != at:
            self._ahead(model, cell, at, refs, make)
        self.last = at
        return picture, cell

    def _ahead(self, model, cell, at, refs, make) -> None:
        step = [(a > b) - (a < b) for a, b in zip(at, self.last)]
        step = (step[0], 0) if step[0] else (0, step[1])
        key = (model, (cell[0] + step[0] * CELL, cell[1] + step[1] * CELL))
        if key in self.pictures.entries:
            return
        if self.job is None or self.job[0] != key:
            self.job = self._start(key, refs, make)
        if len(list(islice(self.job[1], QUADS_AHEAD))) < QUADS_AHEAD:
            _key, _steps, picture, _refs = self.job
            self.job = None
            self.pictures.get(key, refs, lambda: picture)


_PAINTER = _Painter()


def clock_pictures(state: GameState, cam_x: int, cam_y: int, view_w: int, scale: int = 1):
    """``[(bucket, runs)]`` of the clock towers of the plane ``state`` is a view of."""
    level = state.level
    art, sine = level.clock_art, level.wheel_sine or level.sine_table
    if art is None or not sine:
        return []
    w, refs, out = state.zoom_offset, (art, sine), []

    def make(key, picture):
        cell = key[1]
        lists = _MODELS.get((id(art), id(sine), w), refs, lambda: clock_nodes(art, w, sine))
        # half a square wider than the view on every side
        return quad.painting(
            picture, back_to_front(lists, cell[1]), art.textures, view_w + CELL,
            (-CELL // 2, 240 + CELL // 2), (cell[0] + CELL // 2, cell[1]), scale,
        )  # fmt: skip

    for c in state.entities.clocks:
        at = (c.place_x - cam_x, c.place_y - cam_y)
        if c.spawned and abs(at[0] - view_w // 2) < view_w:
            model = (id(art), id(sine), w, view_w, scale)
            picture, cell = _PAINTER.get(model, at, refs, make)
            dx, dy = at[0] - cell[0] - CELL // 2, at[1] - cell[1]
            for bucket, runs in sorted(picture.items()):
                out.append((bucket, quad.moved(runs, dx, dy, view_w, 240, scale)))
    return out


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
        f"clock: {len(clocks)} Clock placement(s), "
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
