"""``Boot`` (§2.55.c, LV-06; ``0x432180``-``0x43244F``): a floating boot that tilts and sinks.

A platform (:func:`lomax_modern.engine.platforms.claim` with a tilting top surface).  A phase
``0..128..0`` tilts the surface and turns the sprite, an idle boot bobs, and the **first claim**
is a one-way trigger: a base sink of +0.25 px/tick it never loses, one ``KURK`` cork and an
``SPL4`` droplet every second tick while the boot is within 19 px under the surface.  Tags as in
:mod:`platforms`: [V] an instruction carries it, [M] emulated, [H] a guess; every [H] is named
in :data:`RULES_LINE`.
"""

from __future__ import annotations

from dataclasses import dataclass
from dataclasses import field as dc_field
from typing import TYPE_CHECKING

from ..anim_nmy import placement_role
from .lemming import _blit_pose
from .level import GENERATOR_SPAWNED_FLAG, PlacedSprite
from .megaplatform import (
    DESPAWN_PERIOD,
    MEGA_MARGINS,
    SPAWN_PERIOD,
    _inside,
    _tdiv,
)
from .platforms import Family, ObjectSupport, Platform, claim, register_family
from .vissekop import Child, _make_droplet, _update_children
from .water import NO_WATER

if TYPE_CHECKING:
    from .level import Level
    from .state import GameState, Snapshot

PHASE_TOP = 128  # [V] the triangle turns at 128 and at 0
PHASE_MASK = 0x7F  # [V] start phase = x & 0x7F (no -15, no parameter)
CB_DIV = 128  # [V] callback: trunc((trunc(phase / 2) - 32) * relx / 128)
BOB16 = 0x2000  # [V] vy := sink -/+ 0.125 by bit 5 of the counter
BOB_BIT = 0x20
SINK16 = 0x4000  # [V] +0x8C := +0.25 at the trigger
SPRAY_BASE = 160  # [V] s := ((S - y) * 5 + 160) * 32
SPRAY_MUL, SPRAY_SCALE = 5, 32
SPRAY_MIN = 2048  # [V] a droplet only when s > 2048 (y <= S + 19)
DROPLET_BASE = 32  # [V] vy := -(32 + (r & 31)) * s
CORK_K = 0x2000  # [V] cork vy := -(32 + (r & 31)) * k
CORK_GRAVITY16 = 0x3000  # [V] vy += 0.1875
CORK_BOUNCE16 = 0x10000  # [V] vy := 1.0 when it falls below the surface
CORK_KIND = 2  # Child.kind of a cork (0 = BUB, 1 = SPL4)

RULES_LINE = (
    "boot rules [V §2.55.c, M]: phase starts x & 127 (no -15: the first claim re-reads y), "
    "direction +1, a triangle 0..128..0 (period 256); per tick: phase, bob counter (vy = sink "
    "+0.125 if bit 5 of the counter else sink -0.125), the claim with box (-45, 1, 44, 10) and "
    "callback trunc((trunc(phase / 2) - 32) * relx / 128), the one-way trigger on the first "
    "claim (sink +0.25 for good, one KURK cork), then every second tick while triggered a SPL4 "
    "droplet when ((S - y) * 5 + 160) * 32 > 2048 (y <= S + 19), vy = -(32 + (r & 31)) * s; "
    "cork vx = ((r & 31) << 12) - 1.0, vy = -(32 + (r & 31)) / 8, vy += 0.1875, below the "
    "surface and falling vy = 1.0 and vx >> 2, never released but by the despawn window; "
    "class 0 wake, a despawned boot loses its state; kf 0 of BOOT has no layer and is skipped; "
    "[H]: the draw rotation 32 - trunc(phase / 2) about the entity origin, positive = "
    "counter-clockwise on screen (as Kippfelsen, Q93 b / Q107 b), the wake phase (tick % 4 == "
    "class spawns, tick % 3 == class despawns) and no pause gate (as the Mega platform), the "
    "children's rands (cork: two, droplet: one for the helper and one for the override, from "
    "the Water's stream) and their first update on the tick AFTER their birth, the children "
    "are drawn behind the hero (depth 1 = 148), no pool limit, no Water = no cork and no "
    "droplets, the hero's resolution order (platforms.RULES_LINE)"
)


@dataclass
class Boot(Platform):
    """One ``Boot`` placement; ``phase`` = ``+0x80``, ``dir`` = ``+0x84``, ``counter`` = ``+0x88``,
    ``sink`` = ``+0x8C``, ``triggered`` = bit 1 of ``+0x70``, ``post`` = ``+0x90``."""

    index: int = 0
    gnmy_index: int = -1
    place_x: int = 0
    place_y: int = 0
    flags: int = 0
    window: int = 0  # (flags >> 8) & 3
    phase: int = 0
    dir: int = 1
    counter: int = 0
    sink: int = 0
    triggered: bool = False
    post: int = 0
    spawned: bool = False
    rides: int = 0  # report: ticks on which the hero was claimed
    droplets: list[Child] = dc_field(default_factory=list)  # the SPL4 children
    corks: list[Child] = dc_field(default_factory=list)  # the KURK children

    #: the droplets, under the name :func:`vissekop._update_children` reads
    @property
    def children(self) -> list[Child]:
        return self.droplets

    @children.setter
    def children(self, value: list[Child]) -> None:
        self.droplets = value


def init_boot(t: Boot) -> None:
    """``0x432180``: phase = x & 0x7F, direction +1, counters 0.  The init's ``-15`` on ``+0x40``
    is undone by the first claim (§2.55.a item 5a), so the boot starts at its placement y."""
    t.x16, t.y16 = t.place_x << 16, t.place_y << 16
    t.vx16 = t.vy16 = 0
    t.phase = t.place_x & PHASE_MASK
    t.dir = 1
    t.counter = t.sink = t.post = 0
    t.triggered = False


def new_boots(level: Level) -> list[Boot]:
    """One boot per ``Boot`` placement whose art resolved (``level.boot_art``)."""
    out: list[Boot] = []
    for gnmy_index, entry in enumerate(level.gnmy):
        art = level.boot_art.get(gnmy_index)
        if placement_role(entry.name) != "boot" or art is None:
            continue
        t = Boot(
            box=art.box,
            index=len(out),
            gnmy_index=gnmy_index,
            place_x=entry.x,
            place_y=entry.y,
            flags=entry.flags,
            window=(entry.flags >> 8) & 3,
        )
        init_boot(t)
        out.append(t)
    return out


def boot_cb(t: Boot, relx: int) -> int:
    """``0x4321E0``: ``trunc((trunc(phase / 2) - 32) * relx / 128)``, both divisions toward 0."""
    return _tdiv((_tdiv(t.phase, 2) - 32) * relx, CB_DIV)


def _surface(state: GameState) -> int:
    water = state.entities.water
    return water.y if water is not None else NO_WATER


# --- the update (§2.55.c, in this order) -------------------------------------------------------


def _make_cork(state: GameState, t: Boot) -> None:
    """``0x432360(boot, 'KURK', 0x2000)``: vx = ((r1 & 31) << 12) - 1.0, vy = -(32 + (r2 & 31)) * k."""
    water = state.entities.water
    if water is None:
        return
    r1, r2 = water.rng(), water.rng()
    t.corks.append(
        Child(
            CORK_KIND,
            t.x << 16,
            t.y << 16,
            ((r1 & 31) << 12) - 0x10000,
            -(32 + (r2 & 31)) * CORK_K,
        )
    )


def _make_spray(state: GameState, t: Boot, s: int) -> None:
    """``0x431700`` then the override: the droplet at the boot's integers, vy by the height."""
    water = state.entities.water
    if water is None:
        return
    _make_droplet(state, t)  # type: ignore[arg-type]  # the fish's routine (0x431700)
    c = t.droplets[-1]
    c.x16, c.y16 = t.x << 16, t.y << 16
    c.vy16 = -(DROPLET_BASE + (water.rng() & 31)) * s


def update_boot(state: GameState, support: ObjectSupport, t: Boot) -> None:
    """Update ``0x432210``, steps 1-5."""
    t.phase += t.dir  # 1
    if t.phase == PHASE_TOP:
        t.dir = -1
    elif t.phase == 0:
        t.dir = 1
    t.counter += 1  # 2
    t.vy16 = t.sink + BOB16 if t.counter & BOB_BIT else t.sink - BOB16
    claimed = claim(support, state, t, boot_cb)  # 3
    if claimed:
        t.rides += 1
        if not t.triggered:  # 4
            t.triggered = True
            t.sink = SINK16
            _make_cork(state, t)
    if t.triggered:  # 5
        t.post += 1
        if t.post % 2 == 0:
            s = ((_surface(state) - t.y) * SPRAY_MUL + SPRAY_BASE) * SPRAY_SCALE
            if s > SPRAY_MIN:
                _make_spray(state, t, s)


def _update_corks(state: GameState, t: Boot) -> None:
    """``0x4323C0``: gravity, the bounce under the surface, then the position."""
    surface = _surface(state)
    for c in t.corks:
        c.vy16 += CORK_GRAVITY16
        if c.vy16 > 0 and c.y > surface:
            c.vy16 = CORK_BOUNCE16
            c.vx16 >>= 2
        c.x16 += c.vx16
        c.y16 += c.vy16


def _step(state: GameState, support: ObjectSupport) -> None:
    boots = state.entities.boots
    if not boots:
        return
    tick = state.tick_count
    for t in boots:
        _update_children(t)  # type: ignore[arg-type]  # a droplet first updates the next tick
        _update_corks(state, t)
    for t in boots:
        if (
            tick % SPAWN_PERIOD == t.window  # [H] phase
            and not t.spawned
            and not t.flags & GENERATOR_SPAWNED_FLAG
            and _inside(state, t.place_x, t.place_y, MEGA_MARGINS[t.window])
        ):
            init_boot(t)  # a re-spawn is a fresh boot at its placement
            t.spawned = True
    for t in boots:
        if t.spawned:
            update_boot(state, support, t)
    for t in boots:
        if t.corks and tick % DESPAWN_PERIOD == t.window:  # [H] phase
            t.corks = [
                c for c in t.corks if _inside(state, c.x, c.y, MEGA_MARGINS[t.window])
            ]
        if (
            t.spawned
            and t.window != 3
            and tick % DESPAWN_PERIOD == t.window  # [H] phase
            and not _inside(state, t.x, t.y, MEGA_MARGINS[t.window])
        ):
            t.spawned = False
            if support.rider is t:
                support.rider = None


register_family(Family("boot", _step, lambda s: s.entities.boots))


# --- draw (§2.55.c) ----------------------------------------------------------------------------


def boot_rot(t: Boot) -> int:
    """The draw's rotation argument ``32 - trunc(phase / 2)`` (1/1024 turn)."""
    return 32 - _tdiv(t.phase, 2)


def boot_draw_sprites(level: Level, state: GameState, sprites, cam_y: int):
    """The placed sprites plus every spawned boot: each resolved layer of the ``BOOT`` pose
    turned about the entity origin through its own palette slot.  ``cam_y`` is unused."""
    boots = state.entities.boots
    if not boots:
        return sprites
    out = list(sprites)
    for t in boots:
        if not t.spawned:
            continue
        entry = level.gnmy[t.gnmy_index]
        rot, pivot = boot_rot(t), (t.x, t.y)
        for lay in level.boot_art[t.gnmy_index].layers:
            out.append(
                PlacedSprite(
                    entry,
                    t.x + lay.dx,
                    t.y + lay.dy,
                    lay.width,
                    lay.height,
                    lay.indices,
                    lay.palette_slot,
                    rot,
                    pivot,
                )
            )
    return out


def draw_boot_children(fb, state: GameState, palettes, cam_x: int, cam_y: int) -> None:
    """The corks (their ``KURK`` layers) and the ``SPL4`` droplets, at depth 1 [H]; a clip that
    did not resolve is not drawn."""
    boots = state.entities.boots
    if not boots:
        return
    art = state.level.water_art
    spl4 = art.get("SPL4") if art else None
    for t in boots:
        boot_art = state.level.boot_art.get(t.gnmy_index)
        if boot_art is not None:
            for c in t.corks:
                for lay in boot_art.kurk_layers:
                    fb.blit_sprite(
                        lay.indices,
                        lay.width,
                        lay.height,
                        palettes(lay.palette_slot),
                        c.x - cam_x + lay.dx,
                        c.y - cam_y + lay.dy,
                    )
        if spl4 is not None:
            for c in t.droplets:
                _blit_pose(fb, spl4, c.pose, palettes, c.x - cam_x, c.y - cam_y, False)


# --- report and snapshot -----------------------------------------------------------------------


def boot_report(state: GameState) -> str:
    """The ``boot:`` block of the slice report; empty without a boot."""
    boots = state.entities.boots
    if not boots:
        return ""
    head = (
        f"boot: {len(boots)} placements, {sum(t.spawned for t in boots)} spawned, "
        f"{sum(t.triggered for t in boots)} triggered, {sum(t.rides for t in boots)} ride ticks"
    )
    lines = [head]
    for t in boots:
        if t.rides:
            lines.append(
                f"boot {t.index}: at ({t.x}, {t.y}), phase {t.phase}, {t.rides} ride ticks, "
                f"{'sinking' if t.triggered else 'idle'}"
            )
    lines.append(f"  {RULES_LINE}")
    return "\n".join(lines)


def capture_boots(state: GameState) -> dict:
    return {
        "boots": tuple(
            (
                int(t.spawned),
                t.x16,
                t.y16,
                t.vx16,
                t.vy16,
                t.phase,
                t.dir,
                t.counter,
                t.sink,
                int(t.triggered),
                t.post,
                t.rides,
                tuple(
                    (c.kind, c.x16, c.y16, c.vx16, c.vy16, c.pos) for c in t.droplets
                ),
                tuple((c.kind, c.x16, c.y16, c.vx16, c.vy16, c.pos) for c in t.corks),
            )
            for t in state.entities.boots
        )
    }


def restore_boots(state: GameState, snapshot: Snapshot) -> None:
    ents = state.entities
    ents.boots = new_boots(state.level)
    if len(snapshot.boots) != len(ents.boots):
        return
    for t, d in zip(ents.boots, snapshot.boots):
        t.spawned = bool(d[0])
        t.x16, t.y16, t.vx16, t.vy16, t.phase, t.dir, t.counter, t.sink = d[1:9]
        t.triggered, t.post, t.rides = bool(d[9]), d[10], d[11]
        t.droplets = [Child(*c) for c in d[12]]
        t.corks = [Child(*c) for c in d[13]]
