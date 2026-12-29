"""``Vissekop``: the swimming fish that is a platform (§2.41.i, S0-11; ``0x428760``-``0x428A3B``).

Not an enemy: no damage, no hit, no drop, the helmet flies through it.  It floats at the water
surface (``y := S + 26``), **sinks 12 px when the hero lands on it, swims 101 px** (a placement
flag decides the direction) while its speed bleeds away, then **dives for good**.  It reacts
once until it is despawned and re-born.  The handler never writes x or y: the position
integrates inside the platform claim :func:`lomax_modern.engine.platforms.claim`.

Children: ``BUB `` (the wake, 40 ticks), ``SPL4`` (a droplet, 27 ticks) and the ``BUBL`` bubbles
of :mod:`lomax_modern.engine.water`.  Grades: [V] an instruction carries it, [H] a guess, named
in :data:`RULES_LINE`.
"""

from __future__ import annotations

from dataclasses import dataclass
from dataclasses import field as dc_field
from typing import TYPE_CHECKING

from ..anim_nmy import placement_role
from .lemming import _blit_pose
from .level import GENERATOR_SPAWNED_FLAG
from .megaplatform import DESPAWN_PERIOD, MEGA_MARGINS, SPAWN_PERIOD, _inside
from .moneybag import wall_blocked
from .platforms import Family, ObjectSupport, Platform, claim, register_family
from .sound import SND_BOUNCE2
from .water import NO_WATER, add_bubble, new_water

if TYPE_CHECKING:
    from .level import Level
    from .state import GameState, Snapshot

SURFACE_OFFSET = 26  # [V] y := S + 26 (0x59F1C4 + 26)
IDLE_VY16 = 0x4000  # [V] +0.25
SINK_VY16 = 0x8000  # [V] +0.5 after the trigger, -0.5 when the target is passed
RISE_VY16 = -0x4000  # [V] the idle bob's -0.25
SWIM_VX16 = 0x20000  # [V] 2.0, negated when mirrored
SWIM_DECAY16 = 0x500  # [V] 0x413A80(vx, 0, 0x500)
DIVE_VY16 = 0x6000  # [V] +0.375
DIVE_DEPTH = 1000  # [V] target := y + 1000
SINK_DEPTH = 12  # [V] target := y + 12
BOB_RANGE = 4  # [V] home + 4 < y
BUBL_PERIOD = 16  # [V] every 16th tick of 0x52C564
DROPLET_PERIOD = 16  # [V] every 16th of the fish's own ticks
VIS_RATE = 64  # [V] 5 poses -> 20 ticks
BUB_RATE, BUB_POSES = 32, 5  # [V] 40 ticks (the record's 72 is replaced at run time)
SPL4_RATE, SPL4_POSES = 76, 8  # [V] 27 ticks
BUB_DX = 16  # [V] x = fish.x -/+ 16
BUB_DY = -8  # [V] y = fish.y - 8
BUB_VX_STEP = 0x200  # [V] vx -> 0 by 0.0078125
BUB_VY_STEP = 0x100  # [V] vy -= 0.0039
SPL4_GRAVITY16 = 0x2000  # [V] vy += 0.125
VIS_DEFAULT_POSES = 5

RULES_LINE = (
    "vissekop rules [V §2.41.i]: not an enemy (no damage, no hit, no drop, the helmet passes); "
    "init y = surface + 26 (the placement's y ignored), mirrored iff flag bit 0, vy +0.25; the "
    "update in the order BUBL every 16th tick, animation advance, swim (vx -> 0 by 0x500, the "
    "wall probe or vx 0 ends it: dive vy +0.375, target y + 1000, else the BUB wake at gaps "
    "2, 3, 4 ...), the platform claim with box (-19, -27, 16, -3) (position integrates in it), "
    "the one-shot trigger on the first claim (vy +0.5, target y + 12, vx +-2.0, sound 0x01, "
    "animation), the vertical control (idle bob 694-700), SPL4 every 16th own tick; "
    "BUB 40 ticks, SPL4 27 ticks; "
    "[H]: the wake window and phase (the Mega family's), a re-born fish keeps its children, the "
    "wall probe is the engine's port of 0x412F50 (moneybag.wall_blocked) called with vx = 0 "
    "(both sides; the doc's second argument 0 is read so), the global counter 0x52C564 is "
    "state.tick_count, one rand per child, children update from the tick after their birth, "
    "the fish and its BUB are drawn behind the hero (depth 148) and SPL4 in front (154), the "
    "children of a fish are not stopped when it despawns, no pool limit, a level without a "
    "Water makes no fish (the surface would be 20000)"
)


@dataclass
class Child:
    """A ``BUB `` (``kind`` 0) or ``SPL4`` (``kind`` 1): 16.16 position and velocity, ``pos`` =
    the 8.8 pose position; released on the wrap of the clip (``0x4161B0``)."""

    kind: int
    x16: int
    y16: int
    vx16: int
    vy16: int
    pos: int = 0

    @property
    def x(self) -> int:
        return self.x16 >> 16

    @property
    def y(self) -> int:
        return self.y16 >> 16

    @property
    def pose(self) -> int:
        return self.pos >> 8


@dataclass
class Vissekop(Platform):
    """One ``Vissekop`` placement (§2.41.i); the ``+0x..`` fields are the entity's."""

    index: int = 0
    gnmy_index: int = -1
    place_x: int = 0
    place_y: int = 0
    flags: int = 0
    window: int = 0  # (flags >> 8) & 3
    mirrored: bool = False  # +0x58 & 8
    poses: int = VIS_DEFAULT_POSES
    home: int = 0  # +0x80
    target: int = 0  # +0x84
    latch: bool = False  # +0x88 (touch latch)
    animating: bool = False  # +0x8C
    triggered: bool = False  # +0x90 (one-shot)
    spawn_cnt: int = 0  # +0x98
    spawn_int: int = 1  # +0x94
    ticks: int = 0  # +0x9C
    pos: int = 0  # the clip position, 8.8
    spawned: bool = False
    released: bool = False
    children: list[Child] = dc_field(default_factory=list)
    rides: int = 0  # report: ticks on which the hero was claimed
    triggers: int = 0  # report


def wall_probe(state: GameState, v: Vissekop) -> bool:
    """``0x412F50(self, 0)`` over the real collision plane (§2.9.c) [H: both sides]."""
    return wall_blocked(state.level, v.x, v.y, 0)


def _level_surface(level: Level) -> int:
    water = new_water(level)
    return water.y if water is not None else NO_WATER


def _surface(state: GameState) -> int:
    water = state.entities.water
    return water.y if water is not None else NO_WATER


def init_vissekop(v: Vissekop, surface: int) -> None:
    """Init ``0x428760``-``0x4287D6``: every row of §2.41.i."""
    v.x16 = v.place_x << 16
    v.y16 = (surface + SURFACE_OFFSET) << 16
    v.home = v.y
    v.target = 0
    v.latch = v.animating = v.triggered = False
    v.spawn_cnt, v.ticks, v.pos = 0, 0, 0
    v.spawn_int = 1
    v.vx16, v.vy16 = 0, IDLE_VY16


def new_vissekops(level: Level) -> list[Vissekop]:
    """One fish per ``Vissekop`` placement when the clip resolved and the level has water."""
    art = level.vissekop_art
    if art is None or new_water(level) is None:
        return []
    surface = _level_surface(level)
    out: list[Vissekop] = []
    for gnmy_index, entry in enumerate(level.gnmy):
        if placement_role(entry.name) != "vissekop":
            continue
        v = Vissekop(
            box=art.box,
            index=len(out),
            gnmy_index=gnmy_index,
            place_x=entry.x,
            place_y=entry.y,
            flags=entry.flags,
            window=(entry.flags >> 8) & 3,
            mirrored=bool(entry.flags & 1),
            poses=max(len(art.vis.poses), 1),
        )
        init_vissekop(v, surface)
        out.append(v)
    return out


def approach(v: int, target: int, step: int) -> int:
    """``0x413A80``: ``v`` moved toward ``target`` by ``step``, not past it."""
    if v < target:
        return min(v + step, target)
    return max(v - step, target)


# --- children --------------------------------------------------------------------------------


def _make_bub(state: GameState, v: Vissekop) -> None:
    """``BUB ``: x = fish.x -/+ 16, y = fish.y - 8, vx = r/32 - 0.5 - fish.vx, vy = r/32 - 0.5."""
    water = state.entities.water
    if water is None:
        return
    r = water.rng() & 31
    spread = r * 2048 - 0x8000
    dx = BUB_DX if v.mirrored else -BUB_DX
    v.children.append(
        Child(0, (v.x + dx) << 16, (v.y + BUB_DY) << 16, spread - v.vx16, spread)
    )


def _make_droplet(state: GameState, v: Vissekop) -> None:
    """``SPL4`` (``0x431700``): x = fish.x + (r & 31) - 16, y = S; vx = (r & 31)/16 - 1.0,
    vy = -1.75 - (r & 15)/16."""
    water = state.entities.water
    if water is None:
        return
    r = water.rng()
    v.children.append(
        Child(
            1,
            (v.x + (r & 31) - 16) << 16,
            water.y << 16,
            (r & 31) * 4096 - 0x10000,
            -0x1C000 - (r & 15) * 4096,
        )
    )


def _update_children(v: Vissekop) -> None:
    alive: list[Child] = []
    for c in v.children:
        if c.kind == 0:  # 0x428A40
            c.vx16 = approach(c.vx16, 0, BUB_VX_STEP)
            c.vy16 -= BUB_VY_STEP
            rate, total = BUB_RATE, BUB_POSES * 256
        else:  # 0x4317A0
            c.vy16 += SPL4_GRAVITY16
            rate, total = SPL4_RATE, SPL4_POSES * 256
        c.x16 += c.vx16
        c.y16 += c.vy16
        c.pos += rate
        if c.pos < total:
            alive.append(c)
    v.children = alive


# --- the update (§2.41.i, in this order) -----------------------------------------------------


def update_vissekop(state: GameState, support: ObjectSupport, v: Vissekop) -> None:
    """Update ``0x4287E0``, steps 1-6."""
    water = state.entities.water
    if state.tick_count % BUBL_PERIOD == 0 and water is not None:  # 1
        add_bubble(water, v.x, v.y)
    if v.animating:  # 2
        v.pos += VIS_RATE
        if v.pos >= v.poses * 256:
            v.pos, v.animating = 0, False
    if v.vx16 != 0:  # 3
        v.vx16 = approach(v.vx16, 0, SWIM_DECAY16)
        if v.vx16 == 0 or wall_probe(state, v):
            v.vx16, v.vy16, v.target = 0, DIVE_VY16, v.y + DIVE_DEPTH
        else:
            v.spawn_cnt += 1
            if v.spawn_int <= v.spawn_cnt:
                v.spawn_int += 1
                v.spawn_cnt = 0
                _make_bub(state, v)
    if claim(support, state, v):  # 4
        v.rides += 1
        if not v.latch and not v.triggered:
            v.vy16 = SINK_VY16
            v.target = v.y + SINK_DEPTH
            v.latch = v.animating = v.triggered = True
            v.vx16 = -SWIM_VX16 if v.mirrored else SWIM_VX16
            v.triggers += 1
            state.emit_sound(SND_BOUNCE2, (v.x, v.y))
    else:
        v.latch = False
    if v.target != 0:  # 5
        if v.y > v.target:
            v.vy16, v.target = -SINK_VY16, 0
    elif v.home + BOB_RANGE < v.y and v.vy16 > 0:
        v.vy16 = RISE_VY16
    elif v.home > v.y:
        v.vy16 = IDLE_VY16
    v.ticks += 1  # 6
    if v.ticks % DROPLET_PERIOD == 0:
        _make_droplet(state, v)


def step_vissekops(state: GameState, support: ObjectSupport) -> None:
    """The family step: children, spawn (window), update in slot order, despawn (window)."""
    fish = state.entities.vissekops
    if not fish:
        return
    tick = state.tick_count
    surface = _surface(state)
    for v in fish:
        _update_children(v)  # a child first updates on the tick after its birth [H]
    for v in fish:
        if (
            tick % SPAWN_PERIOD == v.window  # [H] phase
            and not v.spawned
            and not v.flags & GENERATOR_SPAWNED_FLAG
            and _inside(state, v.place_x, v.place_y, MEGA_MARGINS[v.window])
        ):
            init_vissekop(v, surface)  # a re-birth re-arms the one-shot
            v.spawned, v.released = True, False
    for v in fish:
        if v.spawned:
            update_vissekop(state, support, v)
    for v in fish:
        if (
            v.spawned
            and v.window != 3
            and tick % DESPAWN_PERIOD == v.window  # [H] phase
            and not _inside(state, v.x, v.y, MEGA_MARGINS[v.window])
        ):
            v.spawned, v.released = False, True
            if support.rider is v:
                support.rider = None  # [H] as the Mega platform


register_family(
    Family("vissekop", step_vissekops, lambda state: state.entities.vissekops)
)


# --- draw ------------------------------------------------------------------------------------


def draw_vissekops(
    fb, state: GameState, palettes, cam_x: int, cam_y: int, *, front: bool
) -> None:
    """Behind the hero (``front`` False): the fish (every layer of its pose, mirrored when it
    is) and its ``BUB `` wake; in front: the ``SPL4`` droplets."""
    fish = state.entities.vissekops
    art = state.level.vissekop_art
    if not fish or art is None:
        return
    for v in fish:
        if not front:
            if v.spawned:
                _blit_pose(
                    fb,
                    art.vis,
                    v.pos >> 8,
                    palettes,
                    v.x - cam_x,
                    v.y - cam_y,
                    v.mirrored,
                )
            if art.bub is not None:
                for c in v.children:
                    if c.kind == 0:
                        _blit_pose(
                            fb,
                            art.bub,
                            c.pose,
                            palettes,
                            c.x - cam_x,
                            c.y - cam_y,
                            False,
                        )
        elif art.spl4 is not None:
            for c in v.children:
                if c.kind == 1:
                    _blit_pose(
                        fb, art.spl4, c.pose, palettes, c.x - cam_x, c.y - cam_y, False
                    )


# --- report and snapshot ---------------------------------------------------------------------


def vissekop_report(state: GameState) -> str:
    """The ``vissekop:`` block of the slice report; empty without a fish."""
    fish = state.entities.vissekops
    if not fish:
        return ""
    head = (
        f"vissekop: {len(fish)} placements, {sum(v.spawned for v in fish)} spawned, "
        f"{sum(v.triggers for v in fish)} triggered, {sum(v.rides for v in fish)} ride ticks"
    )
    lines = [head]
    for v in fish:
        if v.triggers:
            lines.append(
                f"vissekop {v.index}: at ({v.x}, {v.y}), {v.rides} ride ticks, "
                f"{'mirrored' if v.mirrored else 'plain'}"
            )
    lines.append(f"  {RULES_LINE}")
    return "\n".join(lines)


def capture_vissekops(state: GameState) -> dict:
    return {
        "vissekops": tuple(
            (
                int(v.spawned),
                int(v.released),
                v.x16,
                v.y16,
                v.vx16,
                v.vy16,
                v.home,
                v.target,
                int(v.latch),
                int(v.animating),
                int(v.triggered),
                v.spawn_cnt,
                v.spawn_int,
                v.ticks,
                v.pos,
                v.rides,
                v.triggers,
                tuple(
                    (c.kind, c.x16, c.y16, c.vx16, c.vy16, c.pos) for c in v.children
                ),
            )
            for v in state.entities.vissekops
        )
    }


def restore_vissekops(state: GameState, snapshot: Snapshot) -> None:
    ents = state.entities
    ents.vissekops = new_vissekops(state.level)
    if len(snapshot.vissekops) != len(ents.vissekops):
        return
    for v, d in zip(ents.vissekops, snapshot.vissekops):
        v.spawned, v.released = bool(d[0]), bool(d[1])
        v.x16, v.y16, v.vx16, v.vy16 = d[2], d[3], d[4], d[5]
        v.home, v.target = d[6], d[7]
        v.latch, v.animating, v.triggered = bool(d[8]), bool(d[9]), bool(d[10])
        v.spawn_cnt, v.spawn_int, v.ticks, v.pos = d[11], d[12], d[13], d[14]
        v.rides, v.triggers = d[15], d[16]
        v.children = [Child(*c) for c in d[17]]
