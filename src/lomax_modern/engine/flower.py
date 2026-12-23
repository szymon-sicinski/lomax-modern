"""``Flower`` (§2.56.e, LV-09; ``0x424F30``-``0x4253C0``): a stalk that bends under the hero.

A head the hero stands on, on top of a stalk of length ``p0`` that leans by ``p1 * 16`` units at
rest.  It sits still until a hero lands; the landing kicks it, it sways with a constant-magnitude
restoring force and comes to rest.  A frail placement (flag bit 0) bends at a constant speed under
a standing hero and tips over beyond +-1920 units.  Standing is :func:`platforms.move_to`
(``0x4134D0``) with the opposite-sign tilt callback of :mod:`swing`; the stalk is drawn from the
shared generator of :mod:`vines`.  Tags as in :mod:`platforms`: [V] an instruction carries it,
[M] emulated, [H] a guess; every [H] is named in :data:`RULES_LINE`.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from ..anim_nmy import placement_role
from .level import GENERATOR_SPAWNED_FLAG, PlacedSprite
from .megaplatform import (
    DESPAWN_PERIOD,
    MEGA_MARGINS,
    SPAWN_PERIOD,
    _inside,
    _tdiv,
)
from .platforms import (
    Family,
    ObjectSupport,
    Platform,
    move_to,
    register_family,
)
from .swing import THETA_MASK, THETA_ROUND, THETA_SHIFT, _hero_vx16, _s16, _table
from .vines import TABLE_UNIT, Rope, VineRng, cos_of, rope_points, sin_of, trunc_div

if TYPE_CHECKING:
    from .level import Level
    from .state import GameState, Snapshot

STEP = 3  # [V] a := 3
STEP_FRAIL = 5  # [V] a := 5 when flags & 1
SOUND_ID = 0x51  # [V] 0x425194: alias of 0x3F POTBNCE1 at volume 100, rate 180/256
SOUND_LOCK = 15  # [V] 0x40D570(self, 0x51, 0xF)
SOUND_SWAY = 160  # [V] |s| < 160 ...
SOUND_SPEED = 30  # [V] ... and |u| > 30
TIP_AT = 1920  # [V] a frail stalk beyond +-1920 units is tipped over
KICK_FRAIL = 16  # [V] frail landing: u := +-16
KICK_FRAIL_VX = (
    65536  # [V] hero_vx beyond +-1.0 px/tick picks the side, else the lean's
)
KICK_HERO_DIV = 2560  # [V] u := trunc(hero_vx / 2560) + u +- 20
KICK_LEAN = 20
KICK_MIN = 60  # [V] |u| < 60 -> +-60
KICK_MAX = 100  # [V] u beyond +-100 -> +-100
KICK_WIDE = 1024  # [V] no kick when |theta| >= 1024
CB_DIV = 150  # [V] callback: trunc(((theta + 7) >> 4) * relx / 150)
LEAN_RIGHT_MAX = 512  # [V] idx <= 512 draws the right-lean branch, else the left

RULES_LINE = (
    "flower rules [V §2.56.e, M]: init s := u := on := 0, a := 3 (5 when frail), base := p1 * 16, "
    "the pivot (x, y + p0), the despawn class raised by one when <= 1; per tick a frail flower "
    "with the hero on it bends (s += u), else the flip rule on s and u (limit 0), u += a, s += u, "
    "sound 0x51 (lock 15) while |s| < 160 and |u| > 30; theta := base + s, idx := ((theta + 7) & "
    "0x3FF0) >> 4, position = pivot + trunc(S[idx] * p0 / 16384), - trunc(S[idx + 256] * p0 / "
    "16384); a frail flower beyond +-1920 is not claimed (tipped); the claim (move_to with the "
    "callback trunc(((theta + 7) >> 4) * relx / 150)); a fresh claim kicks: frail u := +-16 by "
    "hero_vx beyond +-1.0 else by the lean, normal u := trunc(hero_vx / 2560) + u +- 20 by the "
    "lean (min 60, max 100, |theta| < 1024, rounded to a multiple of |a|); the claim box is the "
    "STAY clip's, not rotated; the head is turned by -idx, the stalk bends (leaves, then rings) "
    "from the generator seeded by pivot y xor pivot x; "
    '[H, Q109]: the stalk drawn before the head for "one depth step behind"; the wake phase (tick % 4 == field spawns, tick % 3 == class despawns), no pause '
    "gate; the rotation pivot and sign of the head (the entity origin, counter-clockwise "
    "positive, as the trees); the leaf anchor (the keyframe's own offset, turned about the point "
    "by the leaf angle) and a ring's unread last argument; the sound is logged at the "
    "entity's position before the move; a tipped flower keeps its velocity; whether a hero can "
    "stand on a frail flower that hovers at +-1920 again"
)


@dataclass
class Flower(Platform):
    """One ``Flower`` placement; ``s`` = ``+0x84`` (sway), ``u`` = ``+0x90`` (sway speed),
    ``a`` = ``+0x94`` (step, signed), ``theta`` = ``+0x8C`` (1/16384 turn), ``on`` = ``+0x98``
    (the hero was claimed last tick), ``frail`` = ``+0xA4``."""

    index: int = 0
    gnmy_index: int = -1
    place_x: int = 0
    place_y: int = 0
    flags: int = 0
    field: int = 0  # (flags >> 8) & 3: the spawn window
    cls: int = 0  # the despawn class: field + 1 when <= 1 (the init raises +0x62)
    depth: int = 0  # (flags >> 10) & 7
    p0: int = 0  # stalk length
    p1: int = 0  # rest lean, base = p1 * 16
    frail: bool = False
    base: int = 0
    s: int = 0
    u: int = 0
    a: int = 0
    theta: int = 0
    on: int = 0
    spawned: bool = False
    rides: int = 0  # report: ticks on which the hero was claimed

    @property
    def pivot(self) -> tuple[int, int]:
        return self.place_x, self.place_y + self.p0

    @property
    def idx(self) -> int:
        return ((self.theta + THETA_ROUND) & THETA_MASK) >> THETA_SHIFT


def init_flower(f: Flower) -> None:
    """``0x424F30``: the state at the placement.  ``theta`` is not set: the first update does."""
    f.x16, f.y16 = f.place_x << 16, f.place_y << 16
    f.vx16 = f.vy16 = 0
    f.s = f.u = f.on = 0
    f.a = STEP_FRAIL if f.frail else STEP
    f.base = f.p1 << THETA_SHIFT
    f.theta = f.base  # [H] the original leaves it unset; the first update overwrites it


def new_flowers(level: Level) -> list[Flower]:
    """One flower per ``Flower`` placement whose art resolved (``level.flower_art``)."""
    out: list[Flower] = []
    for gnmy_index, entry in enumerate(level.gnmy):
        art = level.flower_art.get(gnmy_index)
        if placement_role(entry.name) != "flower" or art is None:
            continue
        p = tuple(entry.params) + (0,) * 2
        field_ = (entry.flags >> 8) & 3
        f = Flower(
            box=art.box,
            index=len(out),
            gnmy_index=gnmy_index,
            place_x=entry.x,
            place_y=entry.y,
            flags=entry.flags,
            field=field_,
            cls=field_ + 1 if field_ <= 1 else field_,
            depth=(entry.flags >> 10) & 7,
            p0=_s16(p[0]),
            p1=_s16(p[1]),
            frail=bool(entry.flags & 1),
        )
        init_flower(f)
        out.append(f)
    return out


def flower_position(f: Flower, table) -> tuple[int, int]:
    """``pivot + trunc(S[idx] * p0 / 16384)``, ``- trunc(S[idx + 256] * p0 / 16384)`` [V]."""
    px, py = f.pivot
    if not table:  # [H] no table: the upright pose
        return px, py - f.p0
    idx = f.idx
    return (
        px + trunc_div(sin_of(table, idx) * f.p0, TABLE_UNIT),
        py - trunc_div(cos_of(table, idx) * f.p0, TABLE_UNIT),
    )


def flower_cb(f: Flower, relx: int) -> int:
    """``0x425080``: ``trunc(((theta + 7) >> 4) * relx / 150)`` (the surface is lower on the side
    the stalk leans to)."""
    return _tdiv(((f.theta + THETA_ROUND) >> THETA_SHIFT) * relx, CB_DIV)


def _cb(platform: Platform, relx: int) -> int:
    return flower_cb(platform, relx)  # type: ignore[arg-type]


def _kick(f: Flower, hero_vx16: int) -> None:
    """The landing kick of a fresh claim [V §2.56.e]."""
    if f.frail:
        if hero_vx16 > KICK_FRAIL_VX:
            f.u = KICK_FRAIL
        elif hero_vx16 < -KICK_FRAIL_VX:
            f.u = -KICK_FRAIL
        else:
            f.u = KICK_FRAIL if f.theta > 0 else -KICK_FRAIL
    elif abs(f.theta) < KICK_WIDE:
        u = (
            _tdiv(hero_vx16, KICK_HERO_DIV)
            + f.u
            + (KICK_LEAN if f.theta > 0 else -KICK_LEAN)
        )
        if abs(u) < KICK_MIN:
            u = -KICK_MIN if u < 0 else KICK_MIN
        elif u > KICK_MAX:
            u = KICK_MAX
        elif u < -KICK_MAX:
            u = -KICK_MAX
        f.u = _tdiv(u, abs(f.a)) * abs(f.a)


def update_flower(state: GameState, support: ObjectSupport, f: Flower) -> None:
    """Update ``0x4250B0``, once per tick before the hero (§2.56.e)."""
    if f.frail and f.on:
        f.s += f.u  # bending: constant speed, no restoring force
    else:
        # [V] |u| > 0 and the same flip rule as the Swing, on s and u, limit 0
        if (f.u > 0 and f.s >= 0 and f.a > 0) or (f.u < 0 and f.s <= 0 and f.a < 0):
            f.a = -f.a
            f.u += f.a
        f.u += f.a
        f.s += f.u
        if abs(f.s) < SOUND_SWAY and abs(f.u) > SOUND_SPEED:
            state.emit_sound(SOUND_ID, (f.x, f.y), SOUND_LOCK)
    f.theta = f.base + f.s
    tx, ty = flower_position(f, _table(state))
    if f.frail and (f.theta > TIP_AT or f.theta < -TIP_AT):
        f.on = 0  # tipped: no claim, drawn where it is
        f.x16, f.y16 = tx << 16, ty << 16
        return
    claimed = move_to(support, state, f, tx, ty, _cb)
    if not claimed:
        f.on = 0
        return
    f.rides += 1
    if f.on == 0:  # a fresh landing kicks
        _kick(f, _hero_vx16(state))
    f.on = 1


def _step(state: GameState, support: ObjectSupport) -> None:
    flowers = state.entities.flowers
    if not flowers:
        return
    tick = state.tick_count
    for f in flowers:
        if (
            tick % SPAWN_PERIOD == f.field  # [H] phase
            and not f.spawned
            and not f.flags & GENERATOR_SPAWNED_FLAG
            and _inside(state, f.place_x, f.place_y, MEGA_MARGINS[f.field])
        ):
            init_flower(f)
            f.spawned = True
    for f in flowers:
        if f.spawned:
            update_flower(state, support, f)
    for f in flowers:
        if (
            f.spawned
            and f.cls != 3
            and tick % DESPAWN_PERIOD == f.cls  # [H] phase
            and not _inside(state, f.x, f.y, MEGA_MARGINS[f.cls])
        ):
            f.spawned = False
            init_flower(f)  # [V] a despawn re-runs the init: the next spawn starts over
            if support.rider is f:
                support.rider = None


def spawn_by_generator(state: GameState, gnmy_index: int) -> None:
    """The ``Generator`` hook (``hits._spawn_placement``): a ``0x2000`` placement is born."""
    for f in state.entities.flowers:
        if f.gnmy_index == gnmy_index:
            init_flower(f)
            f.spawned = True


register_family(Family("flower", _step, lambda state: state.entities.flowers))


# --- draw (§2.56.f) ----------------------------------------------------------------------------


def flower_head_rot(f: Flower) -> int:
    """The head's rotation argument: ``-idx`` (1/1024 turn)."""
    return -f.idx


def flower_stalk(f: Flower, table):
    """The draw list of the stalk (:class:`vines.Rope`): the direction at distance ``r`` is
    ``k = trunc(m * r / p0)`` with ``m = idx`` (``idx <= 512``, leaning right) or ``1024 - idx``
    (left); the left lean mirrors the x offset and the leaf angle (``-k`` right, ``+k`` left)."""
    if not table or f.p0 <= 0:
        return None
    px, py = f.pivot
    idx = f.idx
    right = idx <= LEAN_RIGHT_MAX
    m = idx if right else 1024 - idx
    ln = f.p0

    def k_of(r: int) -> int:
        return trunc_div(m * r, ln)

    rng = VineRng((py ^ px) & 0xFFFF)
    return rope_points(
        rng,
        table,
        (px, py),
        idx,
        ln,
        k_of,
        sx=1 if right else -1,
        sy=-1,
        leaf_angle=(lambda r: -k_of(r)) if right else k_of,
    )


def flower_draw_sprites(level: Level, state: GameState, sprites, cam_y: int):
    """The placed sprites plus every spawned flower: the stalk's leaves and rings, then the head
    (turned by ``-idx``).  The stalk's depth word is one step behind the head's (§2.56.f), so it
    is listed first [H, Q109: the direction of the depth lists].  ``cam_y`` is unused."""
    flowers = state.entities.flowers
    if not flowers:
        return sprites
    out = list(sprites)
    table = _table(state)
    for f in flowers:
        if not f.spawned:
            continue
        entry = level.gnmy[f.gnmy_index]
        art = level.flower_art[f.gnmy_index]
        rope = flower_stalk(f, table)
        if rope is None:
            rope = Rope()
        if art.leaves:
            for x, y, angle, variant in rope.leaves:
                lay = art.leaves[variant & 1]
                out.append(
                    PlacedSprite(
                        entry,
                        x + lay.dx,  # [H] the keyframe's own anchor, Q109 a
                        y + lay.dy,
                        lay.width,
                        lay.height,
                        lay.indices,
                        lay.palette_slot,
                        angle,
                        (x, y),
                    )
                )
        ring = art.ring
        if ring is not None:
            for x, y in rope.rings:
                out.append(  # [V] top-left = point - (width // 2, height // 2)
                    PlacedSprite(
                        entry,
                        x - ring.width // 2,
                        y - ring.height // 2,
                        ring.width,
                        ring.height,
                        ring.indices,
                        ring.palette_slot,
                    )
                )
        rot, pivot = flower_head_rot(f), (f.x, f.y)
        for lay in art.head:
            out.append(
                PlacedSprite(
                    entry,
                    f.x + lay.dx,
                    f.y + lay.dy,
                    lay.width,
                    lay.height,
                    lay.indices,
                    lay.palette_slot,
                    rot,
                    pivot,
                )
            )
    return out


# --- report and snapshot -----------------------------------------------------------------------


def flower_report(state: GameState) -> str:
    """The ``flower:`` block of the slice report; empty without a flower."""
    flowers = state.entities.flowers
    if not flowers:
        return ""
    lines = [
        (
            f"flower: {len(flowers)} placements, {sum(f.spawned for f in flowers)} spawned, "
            f"{sum(f.rides for f in flowers)} ride ticks"
        )
    ]
    for f in flowers:
        if f.rides:
            lines.append(
                f"flower {f.index}: at ({f.x}, {f.y}), angle {f.theta}, {f.rides} ride ticks"
            )
    lines.append(f"  {RULES_LINE}")
    return "\n".join(lines)


def capture_flowers(state: GameState) -> dict:
    return {
        "flowers": tuple(
            (
                int(f.spawned),
                f.x16,
                f.y16,
                f.vx16,
                f.vy16,
                f.s,
                f.u,
                f.a,
                f.theta,
                f.on,
                f.rides,
            )
            for f in state.entities.flowers
        )
    }


def restore_flowers(state: GameState, snapshot: Snapshot) -> None:
    ents = state.entities
    ents.flowers = new_flowers(state.level)
    if len(snapshot.flowers) != len(ents.flowers):
        return
    for f, d in zip(ents.flowers, snapshot.flowers):
        f.spawned = bool(d[0])
        f.x16, f.y16, f.vx16, f.vy16 = d[1:5]
        f.s, f.u, f.a, f.theta, f.on, f.rides = d[5:11]
