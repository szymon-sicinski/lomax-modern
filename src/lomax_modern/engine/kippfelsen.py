"""``Kippfelsen`` (§2.54.c): the tilting rock, ROT1 (rocks and slides) and ROT2 (falls once stood on).

Only the family code; standing on a rock is :func:`lomax_modern.engine.platforms.claim`.  Tags as
in :mod:`platforms`: [V] an instruction carries it, [M] emulated, [H] a guess; every [H] is named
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
    _s16,
    _tdiv,
)
from .platforms import Family, ObjectSupport, Platform, claim, register_family
from .vissekop import Child, _make_droplet, _update_children

if TYPE_CHECKING:
    from .level import Level
    from .state import GameState, Snapshot

PHASE_MID = 0x40  # [V] the flat phase; ROT2's start; K = 0 start
PHASE_TOP = 0x80  # [V] ROT1 turns round here ...
PHASE_MASK = 0x7F  # [V] start phase (p0 + 0x40) & 0x7F
ROT2_END = 0x100  # [V] release when the phase (after the increment) exceeds this
FALL_STEP = 0x8000  # [V] +0.5 px/tick on both axes after the ROT2 trigger
SLIDE_SHIFT = 15  # [V] vx = dir << 15
CB_DIV = 128  # [V] callback: trunc((phase - 64) * relx / 128)
LOCKED_WINDOW = 3  # [V] +0x62 := 3 at the ROT2 trigger: never despawned by the window
SPLASH_DX = (-11, 17)  # [V] the two SPL3 draws flank the rock
SPLASH_RELEASE_DY = 30  # [V] the child is released when rock.y > S + 30
DROPLET_EVERY = 8  # [V] one SPL4 per 8th child update
SPL3_RATE = 64  # [M] the clip's rate: one pose per 4 ticks

RULES_LINE = (
    "kippfelsen rules [V §2.54.c, M]: flag bit 0 clear = ROT1: phase += dir, flip at 128 and 0, "
    "vx = dir << 15, THEN the claim (the callback sees the new phase); flag set = ROT2: the "
    "claim FIRST, the first claim triggers (vx = vy = 0x8000, class 3, the SPL3 child), phase "
    "+= 1 from then on, released at phase > 256 (spent: not back until a level rebuild); "
    "callback trunc((phase - 64) * relx / 128) toward zero; start phase (p0 + 64) & 127 "
    "(ROT1, p0 only when the placement has a parameter), ROT2 64; "
    "[H]: the wake phase (tick % 4 == field spawns, tick % 3 == class despawns) and no pause "
    "gate (as the Mega platform); the rotated draw 0x40 - phase about the entity origin, "
    "positive = counter-clockwise on screen (as the trees, Q93 b), depth plane + 3; the SPL3 "
    "child is first updated on the tick AFTER the trigger tick and its clip wraps (Q107 c); "
    "no Water = no child; a child outlives a released rock; the hero's resolution order "
    "(platforms.RULES_LINE)"
)


@dataclass
class Rock(Platform):
    """One ``Kippfelsen`` placement.  ``phase`` = ``+0x80``, ``dir`` = ``+0x84``; ``vx16 != 0``
    on a ROT2 means it has been triggered."""

    index: int = 0
    gnmy_index: int = -1
    place_x: int = 0
    place_y: int = 0
    flags: int = 0
    p0: int = 0
    has_p0: bool = False  # K >= 1
    field: int = 0  # the placement's 2-bit spawn/despawn class
    window: int = 0  # +0x62: the live class (3 after a ROT2 trigger)
    boxes: dict[str, tuple[int, int, int, int]] = dc_field(default_factory=dict)
    rot2: bool = False
    clip: str = "ROT1"
    phase: int = PHASE_MID
    dir: int = 1
    spawned: bool = False
    spent: bool = (
        False  # the persistent node bit: survives the window, reset by a rebuild
    )
    rides: int = 0  # report: ticks on which the hero was claimed
    # the SPL3 child
    child: bool = False
    child_s: int = 0  # the water surface S
    child_age: int = 0  # +0x84
    child_tick: int = -1  # the tick it was made on (first update the next tick, [H])
    children: list[Child] = dc_field(default_factory=list)  # the SPL4 droplets


def init_rock(t: Rock) -> None:
    """``0x431470``-``0x4314EA``: clip by flag bit 0, phase, direction +1, a fresh rock."""
    t.x16, t.y16 = t.place_x << 16, t.place_y << 16
    t.vx16 = t.vy16 = 0
    t.rot2 = bool(t.flags & 1)
    t.clip = "ROT2" if t.rot2 else "ROT1"
    t.box = t.boxes[t.clip]
    t.dir = 1
    t.window = t.field
    if t.rot2:
        t.phase = PHASE_MID  # forced after the flag test, whatever p0 says
    elif t.has_p0:
        t.phase = (t.p0 + PHASE_MID) & PHASE_MASK
    else:
        t.phase = PHASE_MID


def new_kippfelsen(level: Level) -> list[Rock]:
    """One rock per ``Kippfelsen`` placement whose art resolved (``level.kipp_art``)."""
    out: list[Rock] = []
    for gnmy_index, entry in enumerate(level.gnmy):
        art = level.kipp_art.get(gnmy_index)
        if placement_role(entry.name) != "kippfelsen" or art is None:
            continue
        params = tuple(entry.params)[:1]
        t = Rock(
            index=len(out),
            gnmy_index=gnmy_index,
            place_x=entry.x,
            place_y=entry.y,
            flags=entry.flags,
            p0=_s16(params[0]) if params else 0,
            has_p0=bool(params),
            field=(entry.flags >> 8) & 3,
            boxes=dict(art.boxes),
        )
        init_rock(t)
        out.append(t)
    return out


def rock_cb(t: Rock, relx: int) -> int:
    """``0x4314F0``: ``trunc((phase - 64) * relx / 128)`` toward zero."""
    return _tdiv((t.phase - PHASE_MID) * relx, CB_DIV)


# --- update (§2.54.c) --------------------------------------------------------------------------


def update_rot1(state: GameState, support: ObjectSupport, t: Rock) -> None:
    """``0x431510`` ROT1: phase, direction, ``vx``, THEN the claim."""
    t.phase += t.dir
    if t.phase == PHASE_TOP:
        t.dir = -1
    elif t.phase == 0:
        t.dir = 1
    t.vx16 = t.dir << SLIDE_SHIFT
    if claim(support, state, t, rock_cb):
        t.rides += 1


def update_rot2(state: GameState, support: ObjectSupport, t: Rock) -> None:
    """``0x431510`` ROT2: the claim FIRST, the trigger on it, then the fall."""
    if claim(support, state, t, rock_cb):
        t.rides += 1
        if t.vx16 == 0:
            _make_child(state, t)
        t.vx16 = t.vy16 = FALL_STEP
        t.window = LOCKED_WINDOW
    if t.vx16 != 0:
        t.phase += 1
        if t.phase > ROT2_END:
            t.spawned = False  # 0x412C50: released, the placement's bit is NOT cleared
            t.spent = True


def _make_child(state: GameState, t: Rock) -> None:
    """``0x431600``: the ``SPL3`` child at the water surface; no ``Water`` = no child [H]."""
    water = state.entities.water
    if water is None:
        return
    t.child, t.child_s, t.child_age, t.child_tick = True, water.y, 0, state.tick_count


def update_child(state: GameState, t: Rock) -> None:
    """``0x431660``: age, a droplet on every 8th update, release below ``S + 30``."""
    t.child_age += 1
    if t.child_age % DROPLET_EVERY == 0:
        _make_droplet(state, t)  # type: ignore[arg-type]  # the fish's routine (0x431700)
    if t.y > t.child_s + SPLASH_RELEASE_DY:
        t.child = False


def _step(state: GameState, support: ObjectSupport) -> None:
    rocks = state.entities.kippfelsen
    if not rocks:
        return
    tick = state.tick_count
    for t in rocks:
        _update_children(t)  # type: ignore[arg-type]  # a droplet first updates the next tick
    for t in rocks:
        if (
            tick % SPAWN_PERIOD == t.field  # [H] phase
            and not t.spawned
            and not t.spent
            and not t.flags & GENERATOR_SPAWNED_FLAG
            and _inside(state, t.place_x, t.place_y, MEGA_MARGINS[t.field])
        ):
            init_rock(t)  # a re-spawn re-runs the init
            t.spawned = True
    for t in rocks:
        if t.spawned:
            (update_rot2 if t.rot2 else update_rot1)(state, support, t)
            if t.spent and support.rider is t:
                support.rider = None  # [H] as the Mega platform (Q92 i)
    for t in rocks:
        if t.child and t.child_tick != tick:  # [H] the tick after the trigger tick
            update_child(state, t)
    for t in rocks:
        if (
            t.spawned
            and t.window != 3
            and tick % DESPAWN_PERIOD == t.window  # [H] phase
            and not _inside(state, t.x, t.y, MEGA_MARGINS[t.window])
        ):
            t.spawned = False  # a despawn re-runs the init at the next spawn
            if support.rider is t:
                support.rider = None


register_family(Family("kippfelsen", _step, lambda s: s.entities.kippfelsen))


# --- draw (§2.54.c) ----------------------------------------------------------------------------


def rock_rot(t: Rock) -> int:
    """The draw's rotation argument ``0x40 - phase`` (1/1024 turn)."""
    return PHASE_MID - t.phase


def kippfelsen_draw_sprites(level: Level, state: GameState, sprites, cam_y: int):
    """The placed sprites plus every spawned rock: each layer of its clip's pose turned about the
    entity origin and drawn through its own palette slot.  ``cam_y`` is unused (signature as
    :func:`trees.tree_draw_sprites`)."""
    rocks = state.entities.kippfelsen
    if not rocks:
        return sprites
    out = list(sprites)
    for t in rocks:
        if not t.spawned:
            continue
        entry = level.gnmy[t.gnmy_index]
        rot, pivot = rock_rot(t), (t.x, t.y)
        for lay in level.kipp_art[t.gnmy_index].layers[t.clip]:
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


def draw_kippfelsen_children(
    fb, state: GameState, palettes, cam_x: int, cam_y: int
) -> None:
    """In front of the hero (depth 154): the two ``SPL3`` draws at the water line and the
    ``SPL4`` droplets; a clip the ``Water`` record did not resolve is not drawn."""
    rocks = state.entities.kippfelsen
    art = state.level.water_art
    if not rocks or not art:
        return
    spl3, spl4 = art.get("SPL3"), art.get("SPL4")
    for t in rocks:
        if t.child and spl3 is not None and spl3.poses:
            pose = (t.child_age * SPL3_RATE >> 8) % len(spl3.poses)  # wraps [H]
            for dx in SPLASH_DX:
                _blit_pose(
                    fb, spl3, pose, palettes, t.x + dx - cam_x, t.child_s - cam_y, False
                )
        if spl4 is not None:
            for c in t.children:
                _blit_pose(fb, spl4, c.pose, palettes, c.x - cam_x, c.y - cam_y, False)


# --- report and snapshot -----------------------------------------------------------------------


def kippfelsen_report(state: GameState) -> str:
    """The ``kippfelsen:`` block of the slice report; empty without a rock."""
    rocks = state.entities.kippfelsen
    if not rocks:
        return ""
    head = (
        f"kippfelsen: {len(rocks)} placements ({sum(not t.rot2 for t in rocks)} ROT1, "
        f"{sum(t.rot2 for t in rocks)} ROT2), {sum(t.spawned for t in rocks)} spawned, "
        f"{sum(t.spent for t in rocks)} spent, {sum(t.rides for t in rocks)} ride ticks"
    )
    lines = [head]
    for t in rocks:
        if t.rides or t.spent:
            lines.append(
                f"kippfelsen {t.index}: {t.clip} at ({t.x}, {t.y}), phase {t.phase}, "
                f"{t.rides} ride ticks, {'spent' if t.spent else 'live'}"
            )
    lines.append(f"  {RULES_LINE}")
    return "\n".join(lines)


def capture_kippfelsen(state: GameState) -> dict:
    return {
        "kippfelsen": tuple(
            (
                int(t.spawned),
                int(t.spent),
                t.x16,
                t.y16,
                t.vx16,
                t.vy16,
                t.phase,
                t.dir,
                t.window,
                t.rides,
                int(t.child),
                t.child_s,
                t.child_age,
                t.child_tick,
                tuple(
                    (c.kind, c.x16, c.y16, c.vx16, c.vy16, c.pos) for c in t.children
                ),
            )
            for t in state.entities.kippfelsen
        )
    }


def restore_kippfelsen(state: GameState, snapshot: Snapshot) -> None:
    ents = state.entities
    ents.kippfelsen = new_kippfelsen(state.level)
    if len(snapshot.kippfelsen) != len(ents.kippfelsen):
        return
    for t, d in zip(ents.kippfelsen, snapshot.kippfelsen):
        t.spawned, t.spent = bool(d[0]), bool(d[1])
        t.x16, t.y16, t.vx16, t.vy16, t.phase, t.dir, t.window, t.rides = d[2:10]
        t.child, t.child_s, t.child_age, t.child_tick = bool(d[10]), d[11], d[12], d[13]
        t.children = [Child(*c) for c in d[14]]
