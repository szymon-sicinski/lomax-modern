"""``Swing`` (§2.56.d, LV-08; ``0x425780``-``0x425FAF``): a log on a V of vines the hero stands on.

A pendulum platform.  ``p1`` ≠ 0: it swings by itself, never damped, and ignores the hero.
``p1`` = 0: it hangs still until a hero lands on it; the landing kicks it away from the side the
hero is on and the swing then damps out.  Standing is :func:`platforms.move_to` (``0x4134D0``)
with the tilt callback; the head is turned by the rope angle and the vines are drawn from the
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
    _hero_feet,
    move_to,
    register_family,
)
from .vines import TABLE_UNIT, VineRng, cos_of, rope_points, sin_of, trunc_div

if TYPE_CHECKING:
    from .level import Level
    from .state import GameState, Snapshot

THETA_MASK = 0x3FF0  # [V] idx := ((theta + 7) & 0x3FF0) >> 4
THETA_ROUND = 7
THETA_SHIFT = 4  # 16 angle units per sine-table step
KICK_HERO_DIV = 2048  # [V] e := trunc(hero_vx / 2048) ...
KICK_SIDE = 30  # [V] ... + 30 when the new platform x >= hero x, else -30
KICK_MIN = 40  # [V] |e| < 40 -> +-40
KICK_HALVE_AT = 80  # [V] |theta| > 80: e := trunc(e / 2)
KICK_WIDE = 128  # [V] no kick when |theta| >= 128
KICK_VMAX = 80  # [V] v := clamp(v + e, -80, 80)
CB_DIV = 150  # [V] callback: trunc(relx * ((theta + 7) >> 4) / -150)
PRE_ROLL_MIN_K = 5  # [V] the record has K >= 5 parameters and p4 != 0

RULES_LINE = (
    "swing rules [V §2.56.d, M]: init v := trunc(p1 / p2) * p2 (also the limit), a := p2, "
    "theta := 0, the pivot (x, y - p0), the despawn class raised by one when <= 1, K >= 5 and "
    "p4 != 0: p4 integration steps first; per tick integrate (the step flips when the speed is "
    "past the limit on the side the angle is on), idx := ((theta + 7) & 0x3FF0) >> 4, position "
    "= pivot + trunc(S[idx] * p0 / 16384), trunc(S[idx + 256] * p0 / 16384), the claim "
    "(move_to with the callback trunc(relx * ((theta + 7) >> 4) / -150) when p3 > 0), and for "
    "a hero-driven swing (limit 0) a fresh claim kicks: e := trunc(hero_vx / 2048) +- 30 toward "
    "the side the hero is not on (min 40, halved past +-80), no kick at |theta| >= 128, v rounded "
    "to a multiple of |a|; the claim box is the TREE clip's, not rotated; the head is turned by "
    "idx when p3 > 0, the vines are the shared generator seeded by pivot y xor pivot x "
    "(leaves, then rings, per rope); "
    "[H, Q109]: the wake phase (tick % 4 == field spawns, tick % 3 == class despawns), no pause "
    "gate; the rotation pivot and sign of the head (the entity origin, counter-clockwise "
    "positive, as the trees); the leaf anchor (the keyframe's own offset, turned about the "
    "point by the rope angle) and a ring's unread last argument; the draw order head, leaves "
    "and rings of the first vine, those of the second; p2 = 0 faults in the original: here the "
    "swing hangs still (v = a = 0, no kick); no sine table = the straight-down pose"
)


@dataclass
class Swing(Platform):
    """One ``Swing`` placement; ``v`` = ``+0x84``, ``a`` = ``+0x88``, ``theta`` = ``+0x8C``
    (1/16384 turn), ``vmax`` = ``+0x90``, ``on`` = ``+0x94`` (the hero was claimed since the
    last tick without a claim)."""

    index: int = 0
    gnmy_index: int = -1
    place_x: int = 0
    place_y: int = 0
    flags: int = 0
    field: int = 0  # (flags >> 8) & 3: the spawn window
    cls: int = 0  # the despawn class: field + 1 when <= 1 (the init raises +0x62)
    depth: int = 0  # (flags >> 10) & 7
    p0: int = 0  # vine length
    p1: int = 0  # swing speed (0 = hero-driven)
    p2: int = 0  # acceleration step
    p3: int = 0  # hanger
    p4: int = 0  # pre-roll
    k: int = 0  # the record's parameter count
    v: int = 0
    a: int = 0
    theta: int = 0
    vmax: int = 0
    on: int = 0
    spawned: bool = False
    rides: int = 0  # report: ticks on which the hero was claimed

    @property
    def pivot(self) -> tuple[int, int]:
        return self.place_x, self.place_y - self.p0

    @property
    def idx(self) -> int:
        return ((self.theta + THETA_ROUND) & THETA_MASK) >> THETA_SHIFT


def integrate(s: Swing) -> None:
    """``0x4259B0``-``0x425A55``: the speed step and the angle step [V; port verified, M]."""
    if s.vmax < abs(s.v):
        if s.v > 0 and s.theta >= 0 and s.a > 0:
            s.a = -s.a
            if s.vmax < s.v:
                s.v += s.a
        elif s.v < 0 and s.theta <= 0 and s.a < 0:
            s.a = -s.a
            if s.vmax < abs(s.v):
                s.v += s.a
    s.v += s.a
    s.theta += s.v


def init_swing(s: Swing) -> None:
    """``0x425780``: the state at the placement, the pre-roll when the record asks for it."""
    s.x16, s.y16 = s.place_x << 16, s.place_y << 16
    s.vx16 = s.vy16 = 0
    s.a = s.p2
    # [H] p2 = 0 faults in the original (idiv by zero): the swing hangs still instead
    s.v = trunc_div(s.p1, s.p2) * s.p2 if s.p2 else 0
    s.vmax = s.v
    s.theta = 0
    s.on = 0
    if s.k >= PRE_ROLL_MIN_K and s.p4 != 0:
        for _ in range(s.p4):
            integrate(s)


def new_swings(level: Level) -> list[Swing]:
    """One swing per ``Swing`` placement whose art resolved (``level.swing_art``)."""
    out: list[Swing] = []
    for gnmy_index, entry in enumerate(level.gnmy):
        art = level.swing_art.get(gnmy_index)
        if placement_role(entry.name) != "swing" or art is None:
            continue
        p = tuple(entry.params) + (0,) * 5
        field_ = (entry.flags >> 8) & 3
        s = Swing(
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
            p2=_s16(p[2]),
            p3=_s16(p[3]),
            p4=_s16(p[4]),
            k=art.k,
        )
        init_swing(s)
        out.append(s)
    return out


def _s16(v: int) -> int:
    v &= 0xFFFF
    return v - 0x10000 if v & 0x8000 else v


def _table(state: GameState):
    level = getattr(state, "level", None)
    return (
        (getattr(level, "sine_table", None) or getattr(level, "wheel_sine", None))
        if level
        else None
    )


def swing_position(s: Swing, table) -> tuple[int, int]:
    """``pivot + trunc(S[idx] * p0 / 16384)``, ``trunc(S[idx + 256] * p0 / 16384)`` [V]."""
    px, py = s.pivot
    if not table:  # [H] no table: the straight-down pose
        return px, py + s.p0
    idx = s.idx
    return (
        px + trunc_div(sin_of(table, idx) * s.p0, TABLE_UNIT),
        py + trunc_div(cos_of(table, idx) * s.p0, TABLE_UNIT),
    )


def swing_cb(s: Swing, relx: int) -> int:
    """``0x425980``: ``trunc(relx * ((theta + 7) >> 4) / -150)`` when ``p3 > 0``, else 0."""
    if s.p3 <= 0:
        return 0
    return _tdiv(-(relx * ((s.theta + THETA_ROUND) >> THETA_SHIFT)), CB_DIV)


def _cb(platform: Platform, relx: int) -> int:
    return swing_cb(platform, relx)  # type: ignore[arg-type]


def _hero_vx16(state: GameState) -> int:
    return round(state.player.vx * 65536)


def update_swing(state: GameState, support: ObjectSupport, s: Swing) -> None:
    """Update ``0x4259B0``, once per tick before the hero (§2.56.d)."""
    integrate(s)
    tx, ty = swing_position(s, _table(state))
    claimed = move_to(support, state, s, tx, ty, _cb)
    if not claimed:
        s.on = 0
        return
    s.rides += 1
    if s.on != 0 or s.vmax != 0:
        return  # a self-swinging swing never reacts to the hero
    if s.a == 0:  # [H] the p2 = 0 guard: nothing to kick, the swing hangs still
        s.on = 1
        return
    hero_x = _hero_feet(state)[
        0
    ]  # as at the claim: a hero who lands now is not yet carried
    e = _tdiv(_hero_vx16(state), KICK_HERO_DIV) + (
        KICK_SIDE if s.x >= hero_x else -KICK_SIDE
    )
    if abs(e) < KICK_MIN:
        e = KICK_MIN if e >= 0 else -KICK_MIN
    if s.theta > KICK_HALVE_AT or s.theta < -KICK_HALVE_AT:
        e = _tdiv(e, 2)
    if -KICK_WIDE < s.theta < KICK_WIDE:
        s.v = max(-KICK_VMAX, min(KICK_VMAX, s.v + e))
    s.v = _tdiv(s.v, abs(s.a)) * abs(s.a)
    s.on = 1


def _step(state: GameState, support: ObjectSupport) -> None:
    swings = state.entities.swings
    if not swings:
        return
    tick = state.tick_count
    for s in swings:
        if (
            tick % SPAWN_PERIOD == s.field  # [H] phase
            and not s.spawned
            and not s.flags & GENERATOR_SPAWNED_FLAG
            and _inside(state, s.place_x, s.place_y, MEGA_MARGINS[s.field])
        ):
            init_swing(s)
            s.spawned = True
    for s in swings:
        if s.spawned:
            update_swing(state, support, s)
    for s in swings:
        if (
            s.spawned
            and s.cls != 3
            and tick % DESPAWN_PERIOD == s.cls  # [H] phase
            and not _inside(state, s.x, s.y, MEGA_MARGINS[s.cls])
        ):
            s.spawned = False
            init_swing(s)  # [V] a despawn re-runs the init: the next spawn starts over
            if support.rider is s:
                support.rider = None


def spawn_by_generator(state: GameState, gnmy_index: int) -> None:
    """The ``Generator`` hook (``hits._spawn_placement``): a ``0x2000`` placement is born."""
    for s in state.entities.swings:
        if s.gnmy_index == gnmy_index:
            init_swing(s)
            s.spawned = True


register_family(Family("swing", _step, lambda state: state.entities.swings))


# --- draw (§2.56.f) ----------------------------------------------------------------------------


def swing_head_rot(s: Swing) -> int:
    """The head's rotation argument: ``idx`` when ``p3 > 0``, else 0 (1/1024 turn)."""
    return s.idx if s.p3 > 0 else 0


def vine_layout(s: Swing) -> list[tuple[int, int]]:
    """``0x425BC0``-``0x425D31``: ``(angle, pivot x)`` of each vine in draw order."""
    px, _py = s.pivot
    idx = s.idx
    if s.p3 > 0:
        return [(idx + s.p3, px), (idx - s.p3, px)]
    if s.p3 == 0:
        return [(idx, px)]
    return [(idx, px - s.p3), (idx, px + s.p3)]


def swing_vines(s: Swing, table) -> list:
    """The draw lists of the vines (:class:`vines.Rope`), one per vine, the rng running on."""
    if not table:
        return []
    px, py = s.pivot
    rng = VineRng((py ^ px) & 0xFFFF)
    ropes = []
    for angle, vx in vine_layout(s):
        ropes.append(rope_points(rng, table, (vx, py), angle, s.p0))
    return ropes


def swing_draw_sprites(level: Level, state: GameState, sprites, cam_y: int):
    """The placed sprites plus every spawned swing: head (turned by ``idx`` when ``p3 > 0``),
    then for each vine its leaves and its rings.  ``cam_y`` is unused."""
    swings = state.entities.swings
    if not swings:
        return sprites
    out = list(sprites)
    table = _table(state)
    for s in swings:
        if not s.spawned:
            continue
        entry = level.gnmy[s.gnmy_index]
        art = level.swing_art[s.gnmy_index]
        rot, pivot = swing_head_rot(s), (s.x, s.y)
        for lay in art.head:
            out.append(
                PlacedSprite(
                    entry,
                    s.x + lay.dx,
                    s.y + lay.dy,
                    lay.width,
                    lay.height,
                    lay.indices,
                    lay.palette_slot,
                    rot,
                    pivot,
                )
            )
        for rope in swing_vines(s, table):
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
    return out


# --- report and snapshot -----------------------------------------------------------------------


def swing_report(state: GameState) -> str:
    """The ``swing:`` block of the slice report; empty without a swing."""
    swings = state.entities.swings
    if not swings:
        return ""
    lines = [
        (
            f"swing: {len(swings)} placements, {sum(s.spawned for s in swings)} spawned, "
            f"{sum(s.rides for s in swings)} ride ticks"
        )
    ]
    for s in swings:
        if s.rides:
            lines.append(
                f"swing {s.index}: at ({s.x}, {s.y}), angle {s.theta}, {s.rides} ride ticks"
            )
    lines.append(f"  {RULES_LINE}")
    return "\n".join(lines)


def capture_swings(state: GameState) -> dict:
    return {
        "swings": tuple(
            (
                int(s.spawned),
                s.x16,
                s.y16,
                s.vx16,
                s.vy16,
                s.v,
                s.a,
                s.theta,
                s.vmax,
                s.on,
                s.rides,
            )
            for s in state.entities.swings
        )
    }


def restore_swings(state: GameState, snapshot: Snapshot) -> None:
    ents = state.entities
    ents.swings = new_swings(state.level)
    if len(snapshot.swings) != len(ents.swings):
        return
    for s, d in zip(ents.swings, snapshot.swings):
        s.spawned = bool(d[0])
        s.x16, s.y16, s.vx16, s.vy16 = d[1:5]
        s.v, s.a, s.theta, s.vmax, s.on, s.rides = d[5:11]
