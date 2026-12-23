"""``Tonnetje`` (§2.55.d, LV-06; ``0x426A10``-``0x42702F``): a barrel the hero stands on and rolls.

A platform (:func:`lomax_modern.engine.platforms.claim` with an arched top surface) with two
states.  The **ground state** probes the floor 27 px below its origin, rolls under a walking
rider, is pushed by a hero who walks into its side, accelerates down shallow slopes and falls off
ledges; the first tick it has no floor and its probe point is below the water it switches to the
**water state** for good (it floats, bobs, splashes and makes bubbles).  Tags as in
:mod:`platforms`: [V] an instruction carries it, [M] emulated, [H] a guess; every [H] is named in
:data:`RULES_LINE`.

Units: the original's 16.16 words; the hero's ``vx`` and ``x`` are the engine's float px/tick and
px, so the handler's ``hero.x16 += d`` is ``player.x += d / 65536`` and ``hero_vx`` is
``round(player.vx * 65536)`` (:func:`_hero_vx16`).
"""

from __future__ import annotations

from dataclasses import dataclass
from dataclasses import field as dc_field
from typing import TYPE_CHECKING

from ..anim_nmy import placement_role
from .enemies import _landing_probe
from .entities import FLOOR_KIND_STEEP, PROBE_ROWS, Input
from .lemming import _blit_pose
from .level import GENERATOR_SPAWNED_FLAG, PlacedSprite
from .megaplatform import (
    DESPAWN_PERIOD,
    MEGA_MARGINS,
    SPAWN_PERIOD,
    _inside,
    _tdiv,
)
from .moneybag import _Probe, wall_blocked
from .platforms import (
    Family,
    ObjectSupport,
    Platform,
    _hero_feet,
    claim,
    register_family,
    solid_box,
)
from .vissekop import Child, _make_droplet, _update_children
from .water import add_bubble, add_splash

if TYPE_CHECKING:
    from .level import Level
    from .state import GameState, Snapshot

PROBE_DY = 27  # [V] the floor is probed 27 px below the origin
GRAVITY16 = 0x2000  # [V] vy += 0.125 without a floor / above the water
BUOYANCY16 = 0x4000  # [V] vy -= 0.25 below the surface
DUNK16 = 0x30000  # [V] vy := +3.0 on the first claim near the surface
SPLASH_VY16 = 0x20000  # [V] the splash helper fires when vy > 2.0 on the crossing tick
MIN_CROSS_VY16 = 0x10000  # [V] vy := max(trunc(vy / 2), 1.0) on the crossing tick
DUNK_BAND = 10  # [V] S + 10 > y
ENTRY_DIV = 4  # [V] vx := trunc(vx / 4) on entering the water state
STEEP_VX16 = 0x18000  # [V] a steep floor forces |vx| = 1.5
CAP_FLAT, CAP_SLOW, CAP_FAST = 2.0, 1.5, 2.5  # [V] the hero's cap (px/tick), 0x49C4B4
DECAY16 = 0x400  # [V] rolling friction / slope acceleration 1/64
WATER_DRAG16 = 0x200  # [V] +0x84 approaches 0 by 1/128 per tick
SPEED_ONE16 = 0x10000  # [V] case [A] threshold and droplet threshold of the water state
CARRY_NUM, CARRY_DEN = 2, 3  # [V] a rider is carried by trunc(2 * speed / 3)
SPIN_DIV = 8192  # [V] +0x80 -= speed >> 13 (C truncation)
CB_DIV = 200  # [V] callback: trunc(T[|relx|] / 200) - 6
CB_BASE = -6
CREEP_MASK = 7  # [V] every 8th global tick the held-key creep nudges the hero 1 px
BUBBLE_PERIOD = 8  # [V] a bubble every 8th global tick at y + 24
BUBBLE_DY = 24
DROPLET_DX = (18, -24)  # [V] SPL4 at x + 18 (moving left) or x - 24 (moving right)
ROT_MASK = 0x3FF  # [V] draw rotation = +0x80 & 0x3FF (1/1024 turn)

GROUND, WATER = 0, 1

RULES_LINE = (
    "tonnetje rules [V §2.55.d, M]: callback trunc(T[|relx|] / 200) - 6 (T = the sine table of "
    "§2.39.h, C idiv), the claim box (-21, -17, 19, 33); ground state per tick: floor probe at "
    "y + 27 (no floor: vy += 0.125 and, when the probe point is below the water surface, the "
    "water state for good with speed := vx and vx := trunc(vx / 4), the tick runs on), the wall "
    "probe zeroes vx on a non-steep floor, the hero's cap 2.0 (flat), 2.0 with vx := +-1.5 (steep), "
    "1.5 / 2.5 by the barrel's vx sign and the slope direction (shallow), spin -= trunc(vx / "
    "8192), vx = 0 for the claim when the hero pushed it last tick, the claim, then one of: [A] "
    "the barrel rolls and the hero is not walking with it: hero.x16 += trunc(2 vx / 3); [B] a "
    "direction key held: vx := -hero_vx, hero.x16 += -hero_vx and every 8th global tick a 1 px "
    "creep of the hero toward the barrel's x; [C] hero.x16 += trunc(2 vx / 3); a newly pressed "
    "jump zeroes the hero's vx; not claimed: the side push (vx := hero_vx when |hero_vx| > "
    "|vx|), the underside bump, walking := 0; friction 1/64 (or +-1/64 on a shallow slope, "
    "uncapped); water state: vy buoyancy -0.25 below the surface and +0.125 above, on crossing "
    "the surface with vy > 2.0 the splash helper (sound 0x2C) and vy := max(trunc(vy / 2), "
    "1.0), the first claim near the surface dunks it (vy := +3.0), speed (= 3 vx) drag 1/128, "
    "SPL4 droplets while |speed| > 1.0 and spin & 3 == 0, a bubble every 8th global tick at "
    "y + 24; the cap is cleared by the draw every frame; "
    "[H, Q108 a]: the rider arithmetic is implemented literally as the three terms (the "
    "claim's carry by the barrel's dx, hero.x16 += -hero_vx, the hero's own integration "
    "+vx), so a hero walking forward on a barrel nets -(barrel dx) per tick, i.e. the world dx "
    "of the barrel [H]; the hero's x16 terms are px = x16 / 65536; the underside bump band "
    "(head within 8 px of the box bottom, airborne, rising) and its order before the side "
    "push; the wall probe at the origin; the slope kind / direction of a tick with no floor is "
    "the last probed one; the droplets' x override keeps the helper's y; the draw rotation "
    "(spin & 1023) is positive = counter-clockwise on screen (as Kippfelsen and Boot, Q93 b / "
    "Q107 b); the wake phase (tick % 4 == class spawns, tick % 3 == class despawns), class 0, "
    "a despawned barrel loses its state; the cap is held in ObjectSupport.speed_cap and "
    "cleared by the render hook; no Water = no splash, droplets or bubbles"
)


@dataclass
class Tonnetje(Platform):
    """One ``Tonnetje`` placement; ``spin`` = ``+0x80``, ``speed`` = ``+0x84``, ``walking`` =
    ``+0x88``, ``latch`` = ``+0x8C``; ``kind`` / ``rising`` = the last floor probe's slope kind
    and ``0x52C5A4``; ``prev_y`` = the y at the start of the previous tick."""

    index: int = 0
    gnmy_index: int = -1
    place_x: int = 0
    place_y: int = 0
    flags: int = 0
    window: int = 0  # (flags >> 8) & 3
    depth: int = 0  # (flags >> 10) & 7; the children use depth + 1
    state: int = GROUND
    spin: int = 0
    speed: int = 0
    walking: int = 0
    latch: int = 0
    kind: int = 0
    rising: bool = False
    prev_y: int = 0
    spawned: bool = False
    rides: int = 0  # report: ticks on which the hero was claimed
    children: list[Child] = dc_field(default_factory=list)  # the SPL4 droplets


def init_tonnetje(t: Tonnetje) -> None:
    """``0x426A10``: the ground state, every counter 0, at the placement."""
    t.x16, t.y16 = t.place_x << 16, t.place_y << 16
    t.vx16 = t.vy16 = 0
    t.state = GROUND
    t.spin = t.speed = t.walking = t.latch = 0
    t.kind, t.rising = 0, False
    t.prev_y = t.place_y


def new_tonnetjes(level: Level) -> list[Tonnetje]:
    """One barrel per ``Tonnetje`` placement whose art resolved (``level.tonn_art``)."""
    out: list[Tonnetje] = []
    for gnmy_index, entry in enumerate(level.gnmy):
        art = level.tonn_art.get(gnmy_index)
        if placement_role(entry.name) != "tonnetje" or art is None:
            continue
        t = Tonnetje(
            box=art.box,
            index=len(out),
            gnmy_index=gnmy_index,
            place_x=entry.x,
            place_y=entry.y,
            flags=entry.flags,
            window=(entry.flags >> 8) & 3,
            depth=(entry.flags >> 10) & 7,
        )
        init_tonnetje(t)
        out.append(t)
    return out


def _table(state: GameState):
    level = getattr(state, "level", None)
    return (
        (getattr(level, "sine_table", None) or getattr(level, "wheel_sine", None))
        if level
        else None
    )


def tonn_cb(t: Tonnetje, relx: int, table) -> int:
    """``0x426A50``: ``trunc(T[|relx|] / 200) - 6``; no table = flat 0 [H]."""
    if not table:
        return 0
    return _tdiv(table[min(abs(relx), len(table) - 1)], CB_DIV) + CB_BASE


def _cb(table):
    """The claim callback of this tick's table."""

    def cb(platform: Platform, relx: int) -> int:
        return tonn_cb(platform, relx, table)  # type: ignore[arg-type]

    return cb


def _surface(state: GameState) -> int:
    from .water import NO_WATER

    water = state.entities.water
    return water.y if water is not None else NO_WATER


def _pad(state: GameState) -> Input:
    return getattr(state, "pad", None) or Input()


def _hero_vx16(state: GameState) -> int:
    return round(state.player.vx * 65536)


def _hero_add16(state: GameState, d16: int) -> None:
    """``hero.x16 += d16`` (the integer x is re-read from the high word)."""
    state.player.x += d16 / 65536


# --- the rider (shared by both states, §2.55.d step 5) ------------------------------------------


def _rider(
    state: GameState,
    support: ObjectSupport,
    t: Tonnetje,
    speed: int,
    threshold: int,
    cap: float | None,
) -> int:
    """The three-way rider logic after a successful claim; returns the barrel's new speed
    (``vx`` in the ground state, ``+0x84`` in the water state)."""
    pad = _pad(state)
    player = state.player
    if cap is not None:
        support.speed_cap = cap
    if not t.walking and cap is not None:
        player.vx = max(-cap, min(cap, player.vx))
    hv = _hero_vx16(state)
    carry = _tdiv(CARRY_NUM * speed, CARRY_DEN)
    rolling = (speed > threshold and (hv > 0 or -hv > speed)) or (
        speed < -threshold and (hv < 0 or -hv < speed)
    )
    if not t.walking and rolling:  # [A]
        _hero_add16(state, carry)
    elif pad.left or pad.right:  # [B] the walk
        t.walking = 1
        speed = -hv
        _hero_add16(state, -hv)
        if state.tick_count & CREEP_MASK == 0:
            hx = _hero_feet(state)[0]
            if hx < t.x:
                player.x += 1
            elif hx > t.x:
                player.x -= 1
    else:  # [C]
        _hero_add16(state, carry)
    if pad.jump and not player.prev_jump:  # the hero leaves the barrel straight up
        player.vx = 0.0
    return speed


def _bump(state: GameState, t: Tonnetje) -> bool:
    """``0x4131C0(barrel, 0, 3)``'s a2 branch: an airborne, rising hero whose head is within 8 px
    of the box bottom and who is in the side window gets ``vy := max(vy, +1.0)`` [H band]."""
    player = state.player
    if player.on_ground or player.vy >= 0:
        return False
    hero_x, hy = _hero_feet(state)
    left, _top, right, bottom = t.box
    x_adj = hero_x + 16 if hero_x < t.x else hero_x - 16
    if not t.x + left <= x_adj <= t.x + right:
        return False
    head = hy - 32
    if not (t.y + bottom - 8 <= head < t.y + bottom):
        return False
    player.vy = max(player.vy, 1.0)
    return True


# --- the ground state (§2.55.d, steps 1-8) -----------------------------------------------------


def _probe_floor(state: GameState, t: Tonnetje) -> int:
    """Step 1: ``y += 27``, the landing probe ``0x414450``, ``y -= 27``; returns its result."""
    level = state.level
    probe = _Probe(t.x, t.y + PROBE_DY, t.y16 + (PROBE_DY << 16), t.vx16, t.vy16)
    found = level.floor_probe(probe.x, probe.y, PROBE_ROWS)
    result = _landing_probe(level, probe)  # type: ignore[arg-type]
    t.y16 = probe.y16 - (PROBE_DY << 16)
    t.vy16, t.vx16 = probe.vy16, probe.vx16
    if result and found is not None:
        t.kind, t.rising = found[1], bool(found[2])
    return result


def update_ground(state: GameState, support: ObjectSupport, t: Tonnetje, table) -> None:
    """Update ``0x426D20``."""
    t.prev_y = t.y  # the water state reads the previous tick's start y
    pad_cap = CAP_FLAT
    if not _probe_floor(state, t):  # 1
        t.vy16 += GRAVITY16
        if t.y + PROBE_DY > _surface(state):
            t.state, t.speed = WATER, t.vx16
            t.vx16 = _tdiv(t.vx16, ENTRY_DIV)
    if t.kind == FLOOR_KIND_STEEP:  # 2
        t.vx16 = -STEEP_VX16 if t.rising else STEEP_VX16
    elif wall_blocked(state.level, t.x, t.y, t.vx16):
        t.vx16 = 0
    if t.kind == 1:
        if t.vx16 > 0:
            pad_cap = CAP_FAST if not t.rising else CAP_SLOW
        else:
            pad_cap = CAP_SLOW if not t.rising else CAP_FAST
    t.spin -= _tdiv(t.vx16, SPIN_DIV)  # 3
    pushed_last = support.prev_pushed is t  # 4
    saved = t.vx16
    if pushed_last:
        t.vx16 = 0
    claimed = claim(support, state, t, _cb(table))  # 5
    if pushed_last:
        t.vx16 = saved
    if claimed:
        t.rides += 1
        t.vx16 = _rider(state, support, t, t.vx16, 0, pad_cap)
    else:  # 6
        if not _bump(state, t) and solid_box(support, state, t):
            hv = _hero_vx16(state)
            if abs(hv) > abs(t.vx16):
                t.vx16 = hv
        t.walking = 0
    if t.kind == 1:  # 7
        t.vx16 += DECAY16 if not t.rising else -DECAY16
    else:
        t.vx16 = _approach(t.vx16, 0, DECAY16)
    if pushed_last:  # 8
        t.x16 += t.vx16


def _approach(v: int, target: int, step: int) -> int:
    if v < target:
        return min(v + step, target)
    return max(v - step, target)


# --- the water state (§2.55.d) -----------------------------------------------------------------


def _splash(state: GameState, t: Tonnetje) -> None:
    """``0x4320E0``: ``SPL2`` + ``SPLA`` at ``(x, S + 5)`` and the sound ``0x2C``."""
    water = state.entities.water
    if water is not None:
        add_splash(state, water, t.x)


def _make_spray(state: GameState, t: Tonnetje) -> None:
    water = state.entities.water
    if water is None:
        return
    _make_droplet(state, t)  # type: ignore[arg-type]  # the fish's routine (0x431700)
    dx = DROPLET_DX[0] if t.speed < 0 else DROPLET_DX[1]
    t.children[-1].x16 = (t.x + dx) << 16


def update_water(state: GameState, support: ObjectSupport, t: Tonnetje, table) -> None:
    """Update ``0x426A80``."""
    surface = _surface(state)
    y_start = t.y
    if t.y > surface:
        if t.prev_y <= surface:  # the surface was just crossed
            if t.vy16 > SPLASH_VY16:
                _splash(state, t)
            t.vy16 = max(_tdiv(t.vy16, 2), MIN_CROSS_VY16)
        t.vy16 -= BUOYANCY16
    else:
        t.vy16 += GRAVITY16
    t.prev_y = y_start
    if wall_blocked(state.level, t.x, t.y, t.vx16):
        t.vx16 = 0
    if claim(support, state, t, _cb(table)):
        t.rides += 1
        t.speed = _rider(state, support, t, t.speed, SPEED_ONE16, None)
        if not t.latch:
            if surface + DUNK_BAND > t.y:
                t.vy16 = DUNK16
            t.latch = 1
    else:
        t.latch = t.walking = 0
    t.speed = _approach(t.speed, 0, WATER_DRAG16)
    t.vx16 = _tdiv(t.speed, 3)
    t.spin -= _tdiv(t.speed, SPIN_DIV)
    if abs(t.speed) > SPEED_ONE16 and t.spin & 3 == 0:
        _make_spray(state, t)
    water = state.entities.water
    if water is not None and state.tick_count % BUBBLE_PERIOD == 0:
        add_bubble(water, t.x, t.y + BUBBLE_DY)


def update_tonnetje(state: GameState, support: ObjectSupport, t: Tonnetje) -> None:
    table = _table(state)
    if t.state == GROUND:
        update_ground(state, support, t, table)
    else:
        update_water(state, support, t, table)


def _step(state: GameState, support: ObjectSupport) -> None:
    barrels = state.entities.tonnetjes
    if not barrels:
        return
    tick = state.tick_count
    support.speed_cap = 0.0  # the previous frame's draw cleared it (0x427030)
    for t in barrels:
        _update_children(t)  # type: ignore[arg-type]  # a droplet first updates the next tick
    for t in barrels:
        if (
            tick % SPAWN_PERIOD == t.window  # [H] phase
            and not t.spawned
            and not t.flags & GENERATOR_SPAWNED_FLAG
            and _inside(state, t.place_x, t.place_y, MEGA_MARGINS[t.window])
        ):
            init_tonnetje(t)  # a re-spawn is a fresh barrel at its placement
            t.spawned = True
    for t in barrels:
        if t.spawned:
            update_tonnetje(state, support, t)
    for t in barrels:
        if (
            t.spawned
            and t.window != 3
            and tick % DESPAWN_PERIOD == t.window  # [H] phase
            and not _inside(state, t.x, t.y, MEGA_MARGINS[t.window])
        ):
            t.spawned = False
            if support.rider is t:
                support.rider = None


register_family(Family("tonnetje", _step, lambda s: s.entities.tonnetjes))


# --- draw (§2.55.d) ----------------------------------------------------------------------------


def tonn_rot(t: Tonnetje) -> int:
    """The draw's rotation argument ``+0x80 & 0x3FF`` (1/1024 turn)."""
    return t.spin & ROT_MASK


def tonnetje_draw_sprites(level: Level, state: GameState, sprites, cam_y: int):
    """The placed sprites plus every spawned barrel: its one layer through its own palette slot,
    turned by the spin about the entity origin.  ``cam_y`` is unused."""
    barrels = state.entities.tonnetjes
    if not barrels:
        return sprites
    out = list(sprites)
    for t in barrels:
        if not t.spawned:
            continue
        entry = level.gnmy[t.gnmy_index]
        rot, pivot = tonn_rot(t), (t.x, t.y)
        for lay in level.tonn_art[t.gnmy_index].layers:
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


def draw_tonnetje_children(
    fb, state: GameState, palettes, cam_x: int, cam_y: int
) -> None:
    """``0x427030`` clears the cap every frame; then the ``SPL4`` droplets (depth + 1 [H])."""
    barrels = state.entities.tonnetjes
    state.support.speed_cap = 0.0
    if not barrels:
        return
    art = state.level.water_art
    spl4 = art.get("SPL4") if art else None
    if spl4 is None:
        return
    for t in barrels:
        for c in t.children:
            _blit_pose(fb, spl4, c.pose, palettes, c.x - cam_x, c.y - cam_y, False)


# --- report and snapshot -----------------------------------------------------------------------


def tonnetje_report(state: GameState) -> str:
    """The ``tonnetje:`` block of the slice report; empty without a barrel."""
    barrels = state.entities.tonnetjes
    if not barrels:
        return ""
    head = (
        f"tonnetje: {len(barrels)} placements, {sum(t.spawned for t in barrels)} spawned, "
        f"{sum(t.state == WATER for t in barrels)} in water, "
        f"{sum(t.rides for t in barrels)} ride ticks"
    )
    lines = [head]
    for t in barrels:
        if t.rides:
            lines.append(
                f"tonnetje {t.index}: at ({t.x}, {t.y}), "
                f"{'water' if t.state == WATER else 'ground'} state, {t.rides} ride ticks"
            )
    lines.append(f"  {RULES_LINE}")
    return "\n".join(lines)


def capture_tonnetjes(state: GameState) -> dict:
    return {
        "tonnetjes": tuple(
            (
                int(t.spawned),
                t.x16,
                t.y16,
                t.vx16,
                t.vy16,
                t.state,
                t.spin,
                t.speed,
                t.walking,
                t.latch,
                t.kind,
                int(t.rising),
                t.prev_y,
                t.rides,
                tuple(
                    (c.kind, c.x16, c.y16, c.vx16, c.vy16, c.pos) for c in t.children
                ),
            )
            for t in state.entities.tonnetjes
        )
    }


def restore_tonnetjes(state: GameState, snapshot: Snapshot) -> None:
    ents = state.entities
    ents.tonnetjes = new_tonnetjes(state.level)
    if len(snapshot.tonnetjes) != len(ents.tonnetjes):
        return
    for t, d in zip(ents.tonnetjes, snapshot.tonnetjes):
        t.spawned = bool(d[0])
        t.x16, t.y16, t.vx16, t.vy16, t.state, t.spin, t.speed = d[1:8]
        t.walking, t.latch, t.kind, t.rising = d[8], d[9], d[10], bool(d[11])
        t.prev_y, t.rides = d[12], d[13]
        t.children = [Child(*c) for c in d[14]]
