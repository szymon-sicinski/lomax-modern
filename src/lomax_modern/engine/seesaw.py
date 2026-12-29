"""The ``Seesaw tree`` (§2.40.f, handler ``0x4290D0``): a plank that tilts toward the hero.

Only the family code; standing on it is :func:`lomax_modern.engine.platforms.claim` (``0x413510``)
with the surface callback of §2.40.f.  Tags as in :mod:`platforms`: [V] an instruction carries
it, [M] emulated, [H] a guess; every [H] is named in :data:`RULES_LINE`.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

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
    _hero_feet,
    claim,
    register_family,
)
from .sound import SND_TREECRK2
from .trees import _placement, _Tree

if TYPE_CHECKING:
    from .level import Level
    from .state import GameState, Snapshot

#: The creak debounce (§2.40.f step 1), the lockout timer and its threshold, the unridden
#: target speed and its dead band, the speed ramp.
CREAK_DEBOUNCE = 30
LOCKOUT_TICKS = 10
LOCKOUT_ANGLE = 80
UNRIDDEN_SPEED = 50
DEAD_BAND = 16
RAMP = 2

RULES_LINE = (
    "seesaw rules [V §2.40.f, M]: a = trunc(s / 100) read first; creak (id 0x47) when a == 0 "
    "and t90 == 0 then t90 = 30; claim only while t8c == 0; ridden = target 4 * (hero x - E.x), "
    "hero x push 4 * s / 65536 px of the OLD s, t8c = 10 when |a| > 80; unridden = target "
    "-50 / +50 beyond +-16 else kept; velocity ramps 2 per tick toward the target, s += vel; "
    "[H]: the wake phase (tick % 4 == field spawns, tick % 3 == field despawns) and the object "
    "pass has no pause gate (as the Mega platform); the rotation pivot = the placement point, "
    "sign (positive = counter-clockwise on screen) and nearest-neighbour sampling (Q93 b; "
    "engine.rotate); what the hero does when the seesaw drops him (the 1-in-10 support beyond "
    "+-80) is decided by the hero hook, not here (Q93 d)"
)


@dataclass
class Seesaw(_Tree):
    """``0x4290D0``: ``s`` angle (x 100), ``vel``, ``tgt`` target speed, ``t8c`` no-support
    timer, ``t90`` creak debounce."""

    s: int = 0
    vel: int = UNRIDDEN_SPEED
    tgt: int = UNRIDDEN_SPEED
    t8c: int = 0
    t90: int = 0


def init_seesaw(t: Seesaw) -> None:
    """``0x4290D0``-``0x429117``: clip ``TREE``; ``s := 0``, ``vel := tgt := 50``, timers 0."""
    t.x16, t.y16 = t.place_x << 16, t.place_y << 16
    t.vx16 = t.vy16 = 0
    t.box = t.boxes["TREE"]
    t.s = 0
    t.vel = t.tgt = UNRIDDEN_SPEED
    t.t8c = t.t90 = 0


def new_seesaws(level: Level) -> list[Seesaw]:
    """One seesaw per ``Seesaw tree`` placement whose art resolved (``level.tree_art``)."""
    out: list[Seesaw] = []
    for gnmy_index, entry, art, _p0 in _placement(level, "seesaw_tree", ("TREE",)):
        t = Seesaw(
            index=len(out),
            gnmy_index=gnmy_index,
            place_x=entry.x,
            place_y=entry.y,
            flags=entry.flags,
            field=(entry.flags >> 8) & 3,
            boxes=dict(art.boxes),
        )
        init_seesaw(t)
        out.append(t)
    return out


def seesaw_cb(t: Seesaw, relx: int) -> int:
    """``0x429120``: ``trunc(trunc(s / 100) * relx / 150)``; positive ``s`` lowers the right
    end."""
    return _tdiv(_tdiv(t.s, 100) * relx, 150)


def update_seesaw(state: GameState, support: ObjectSupport, t: Seesaw) -> None:
    """``0x429150`` in the exact order of §2.40.f."""
    a = _tdiv(t.s, 100)  # at the start of the tick
    if a == 0 and t.t90 == 0:
        state.emit_sound(SND_TREECRK2, (t.x, t.y))
        t.t90 = CREAK_DEBOUNCE
    if t.t90 > 0:
        t.t90 -= 1
    claimed = False
    if t.t8c > 0:
        t.t8c -= 1
    if t.t8c == 0:  # the claim is attempted only now
        claimed = claim(support, state, t, seesaw_cb)
    if claimed:
        t.rides += 1
        t.tgt = (_hero_feet(state)[0] - t.x) << 2  # position only, no weight
        state.player.x += 4 * t.s / 65536  # hero.x16 += 4 * s: the OLD s
        if abs(a) > LOCKOUT_ANGLE:
            t.t8c = LOCKOUT_TICKS
    elif a > DEAD_BAND:
        t.tgt = -UNRIDDEN_SPEED
    elif a < -DEAD_BAND:
        t.tgt = UNRIDDEN_SPEED
    if t.tgt > t.vel:
        t.vel += RAMP
    elif t.tgt < t.vel:
        t.vel -= RAMP
    t.s += t.vel


def _step(state: GameState, support: ObjectSupport) -> None:
    seesaws = state.entities.seesaws
    if not seesaws:
        return
    tick = state.tick_count
    for t in seesaws:
        if (
            tick % SPAWN_PERIOD == t.field  # [H] phase
            and not t.spawned
            and not t.flags & GENERATOR_SPAWNED_FLAG
            and _inside(state, t.place_x, t.place_y, MEGA_MARGINS[t.field])
        ):
            init_seesaw(t)
            t.spawned = True
    for t in seesaws:
        if t.spawned:
            update_seesaw(state, support, t)
    for t in seesaws:
        if (
            t.spawned
            and t.field != 3
            and tick % DESPAWN_PERIOD == t.field  # [H] phase
            and not _inside(state, t.x, t.y, MEGA_MARGINS[t.field])
        ):
            t.spawned = (
                False  # a despawn re-runs the init (vel := 50) at the next spawn
            )
            if support.rider is t:
                support.rider = None  # [H] as the Mega platform (Q92 i)
            if support.pushed is t:
                support.pushed = None


register_family(Family("seesaw_tree", _step, lambda s: s.entities.seesaws))


# --- draw (§2.40.f) --------------------------------------------------------------------------


def seesaw_rot(t: Seesaw) -> int:
    """The ``0x40C270`` argument: ``trunc(s / -100)``."""
    return -_tdiv(t.s, 100)  # _tdiv truncates for a positive divisor only


def seesaw_draw_sprites(level: Level, state: GameState, sprites, cam_y: int):
    """The placed sprites with every seesaw placement replaced by its live seesaw.

    Each layer of the ``TREE`` pose is turned about the placement point and drawn through its
    own palette slot; an unspawned seesaw is not drawn.  ``cam_y`` is unused; the signature
    matches :func:`lomax_modern.engine.trees.tree_draw_sprites`.
    """
    seesaws = state.entities.seesaws
    if not seesaws:
        return sprites
    hidden = {id(level.gnmy[t.gnmy_index]) for t in seesaws}
    out = [sp for sp in sprites if id(sp.entry) not in hidden]
    for t in seesaws:
        if not t.spawned:
            continue
        entry = level.gnmy[t.gnmy_index]
        rot, pivot = seesaw_rot(t), (t.x, t.y)
        for lay in level.tree_art[t.gnmy_index].layers:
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


# --- report and snapshot ---------------------------------------------------------------------


def seesaw_report(state: GameState) -> str:
    """The ``seesaws:`` block of the slice report; empty without a seesaw placement."""
    seesaws = state.entities.seesaws
    if not seesaws:
        return ""
    spawned = sum(t.spawned for t in seesaws)
    rides = sum(t.rides for t in seesaws)
    lines = [
        f"seesaws: {len(seesaws)} placements, {spawned} spawned, {rides} ride ticks"
    ]
    for t in seesaws:
        if t.rides:
            lines.append(
                f"seesaw {t.index}: at ({t.x}, {t.y}), {t.rides} ride ticks, s {t.s}, "
                f"vel {t.vel}"
            )
    lines.append(f"  {RULES_LINE}")
    return "\n".join(lines)


def capture_seesaws(state: GameState) -> dict:
    return {
        "seesaws": tuple(
            (int(t.spawned), t.s, t.vel, t.tgt, t.t8c, t.t90, t.rides)
            for t in state.entities.seesaws
        )
    }


def restore_seesaws(state: GameState, snapshot: Snapshot) -> None:
    ents = state.entities
    ents.seesaws = new_seesaws(state.level)
    if len(snapshot.seesaws) == len(ents.seesaws):
        for t, d in zip(ents.seesaws, snapshot.seesaws):
            t.spawned = bool(d[0])
            t.s, t.vel, t.tgt, t.t8c, t.t90, t.rides = d[1:7]
