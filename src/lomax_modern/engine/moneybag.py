"""Moneybag and coin (FL19): the swing, the hit-started fall, the bursts, the coins.

Implements ``docs/file-formats.md`` §2.16 (a-e, g).  Tags: [V] verified in the exe (VA given),
[M] measured, [H] hypothesis, [derived] computed.  Each ``[H]`` is named in :data:`RULES_LINE`,
which the slice report prints.

Order of a tick (``GameState.tick``): the bags and coins update right after the attack hits,
before the hero, so the hero box a coin tests is last tick's.  Coins update before the bags, so
a coin made by a burst first moves on the next tick [H].

Positions and velocities are 16.16 integers (like ``Henchlemming``); y grows downward.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from ..anim_nmy import placement_role
from .contact import boxes_overlap, hero_box
from .enemies import _landing_probe
from .entities import MONEYBAG_BURST_COINS, PROBE_ROWS
from .lorock import PARTICLE_START_AGES
from .sound import LOCK_COINS, SND_BAGLAND, SND_COINBNCE, SND_COINS
from .sparkle import SparkleTrail

if TYPE_CHECKING:
    from .level import Level
    from .state import GameState, Snapshot

# --- switches (D9, §2.16.a) -------------------------------------------------------------
#: A hit starts the fall (§2.16.a [V]).  ``False``: a hit changes nothing, bags hang for ever.
MONEYBAG_FALLS_ON_HIT = True
#: Only a swinging bag can be hit (D9).  A hanging bag always swings, so this gates on HANG.
MONEYBAG_HIT_REQUIRES_SWING = True

# --- bag states -------------------------------------------------------------------------
HANG, FALL, LAND, RELEASED = range(4)

# --- numbers (16.16 where named *16) ----------------------------------------------------
HANG_BOX = (
    -8,
    -3,
    8,
    44,
)  # [M] clip HANG box, unrotated, about the placement; the engine
#                             exposes no clip table for it, so the constant stands in
COIN_BOX = (-3, -11, 3, -5)  # [M] clip COIN box (§2.16.e)
SWING_LIMIT = 400  # [V] 0x428226-0x428280
SWING_START_VELOCITY = 30  # [V] 0x4281C8-0x4281FF
SWING_TARGET_BASE = 28  # [V] target := 28 + (rand & 7)
FALL_DROP_PX = 32  # [V] y += 32 on the hit, 0x428297-0x4282FC
FALL_GRAVITY16 = 0x3000  # [V] 0.1875, 0x42837A-0x4283D9
FALL_CAP16 = 0x50000  # [V] 5.0
HOP_VY16 = -0x40000  # [V] -4.0 on landing, 0x4283DB
LAND_TICKS = 12  # [V] 6 poses at 0.5 pose/tick (rate 128), 0x4161B0
BURST_TICK = 4  # [derived] pose position 0x200 after 4 animation ticks, 0x428323
BURST_DY = -16  # [V] coin y := bag y - 16 (0x42C240)
POSE_RATE = 128  # [V] JUMP clip rate; 8.8 pose position, 256 per pose

COIN_DELAY_TICKS = 40  # [V] 0x42C240 / 0x42C6DD
COIN_GRAVITY16 = 0x4000  # [V] 0.25
COIN_CAP16 = 0x60000  # [V] 6.0
COIN_BOUNCE_VY16 = -0x50000  # [V] -5.0, no damping
COIN_BOUNCE_BAND_PX = 8  # [V] 0 <= y - floor < 8
COIN_POOL = 29  # [V] 0x412820-0x4128D4: the child pool; a full pool skips the coin
#: Velocity pairs (vx, vy) in px/tick of ``0x4645E8`` [M], as 16.16 ints.
COIN_VELOCITIES16 = tuple(
    (round(vx * 65536), round(vy * 65536))
    for vx, vy in (
        (1.375, -5.1875),
        (-0.4375, -5.0),
        (1.125, -5.375),
        (-1.0, -5.5),
        (0.5625, -4.9375),
        (-1.1875, -5.25),
        (0.875, -5.625),  # entries 6-7: only a pot with p1 <= -7 reads them (§2.25.c)
        (-1.4375, -5.125),
    )
)
BAG_TABLE_ENTRIES = 6  # [V] the Moneybag uses entries 0-5 only (s, s+1, s+2 mod 6)

# --- class 2 despawn window (§2.16.d, §2.13.f) ------------------------------------------
DESPAWN_X = (-340, 660)  # [V] relative to the camera x
DESPAWN_Y = (-140, 380)  # [V] relative to the camera y
DESPAWN_PHASE = 2  # [H] tick_count % 3 == 2: one class per call, cycling 0, 1, 2

# --- the bag's own random source [H] ------------------------------------------------------
#: The engine's ``GameState.rand`` yields bits only and drives the hero's idle cycle; the bag
#: uses a separate generator (a 31-bit LCG) so that stream is not perturbed.  The original's
#: ``0x43AAD0`` algorithm is not ported [H].
BAG_RNG_SEED = 0x5EED  # [H]
_LCG_A, _LCG_C, _LCG_MASK = 1103515245, 12345, 0x7FFFFFFF

COIN_SOURCE = "bags"

RULES_LINE = (
    "moneybag rules [V §2.16]: hangs and swings from its first tick (angle += velocity, "
    "limits +-400, velocity steps 1 toward the target), hit only while hanging by SPIN/TUMB/"
    "helmet boxes vs the HANG box (-8,-3,8,44); a hit drops it 32 px, |vx| = 1.0+(x&31)/64 "
    "signed by the hitter's vx; gravity 0.1875 cap 5.0, wall probe 0x412F50, landing probe "
    "0x414450, vy -4.0, 12 animation ticks, 3 coins on the 4th, hop on the 13th, a burst on "
    "every landing; coins: delay 40, gravity 0.25 cap 6.0, bounce vy -5.0, pickup +1, pool 29; "
    "class-2 window cam x -340..+660, y -140..+380 tested every third tick; "
    "[H]: the random source (own LCG), rotation not drawn (unrotated HANG), phase 2 of the "
    "despawn cadence, class-1 re-init cadence not modelled, fall starts with vy 0 on the tick "
    "after the hit, coins first move the tick after their burst, clip line and "
    "the steep-cell turn of the coin not modelled, fallen bag and coin drawn as markers when "
    "no clip resolves"
)


def _next_rng(rng: int) -> int:
    return (rng * _LCG_A + _LCG_C) & _LCG_MASK


def _bits(bag: Moneybag) -> int:
    """One draw from the bag's generator (the high bits of the LCG)."""
    bag.rng = _next_rng(bag.rng)
    return bag.rng >> 16


@dataclass
class Moneybag:
    """One ``Moneybag`` placement and its live state (§2.16)."""

    index: int
    gnmy_index: int
    px: int  # placement
    py: int
    state: int = HANG
    x16: int = 0
    y16: int = 0
    vx16: int = 0
    vy16: int = 0
    angle: int = 0
    velocity: int = SWING_START_VELOCITY
    target: int = SWING_TARGET_BASE
    anim: int = 0  # pose position, 8.8
    bursts: int = 0
    rng: int = 0
    hit_tick: int = -1
    landings: list[int] = field(default_factory=list)

    @property
    def x(self) -> int:
        return self.x16 >> 16

    @property
    def y(self) -> int:
        return self.y16 >> 16

    @property
    def is_swinging(self) -> bool:
        """A hanging bag always swings (§2.16.b), so swinging == hanging."""
        return self.state == HANG

    @property
    def released(self) -> bool:
        return self.state == RELEASED

    @property
    def can_be_hit(self) -> bool:
        if MONEYBAG_HIT_REQUIRES_SWING:
            return self.is_swinging
        return not self.released


@dataclass
class Coin:
    x16: int
    y16: int
    vx16: int
    vy16: int
    delay: int = COIN_DELAY_TICKS
    #: Which counter the pick-up credits (``state.coin_sources``): bags, pots, ...
    source: str = "bags"
    #: The ``TAIL`` sparkle emitter inside the coin (§2.32); no pool slot of its own.
    trail: SparkleTrail = field(default_factory=SparkleTrail)

    @property
    def x(self) -> int:
        return self.x16 >> 16

    @property
    def y(self) -> int:
        return self.y16 >> 16


@dataclass
class _Probe:
    """The fields ``enemies._landing_probe`` reads and writes."""

    x: int
    y: int
    y16: int
    vx16: int
    vy16: int
    facing_left: bool = False


def new_moneybags(level: Level) -> list[Moneybag]:
    """One hanging :class:`Moneybag` per ``Moneybag`` placement, init as ``0x428190``."""
    out: list[Moneybag] = []
    for gnmy_index, entry in enumerate(level.gnmy):
        if placement_role(entry.name) != "moneybag":
            continue
        bag = Moneybag(
            index=len(out),
            gnmy_index=gnmy_index,
            px=entry.x,
            py=entry.y,
            x16=entry.x << 16,
            y16=entry.y << 16,
            rng=(BAG_RNG_SEED + len(out) * 7919) & _LCG_MASK,  # [H]
        )
        bag.angle = (5 * (_bits(bag) & 31) - 80) * 2  # [V] 0x4281C8-0x4281FF
        bag.velocity = SWING_START_VELOCITY
        bag.target = SWING_TARGET_BASE + (_bits(bag) & 7)
        out.append(bag)
    return out


def wall_blocked(level: Level, x: int, y: int, vx16: int) -> bool:
    """``0x412F50`` (§2.9.c [V]): the wall cell ahead at ``y - 1``, ``y - 17``, ``y - 33``.

    Moving left tests ``x - 8`` with mask ``0x10``, right ``x + 8`` with ``0x20``, ``vx`` = 0
    both.  A hit is ``(b & 0xC0) == 0x80`` and ``b & mask``.  The plane flag ``+0x48`` and
    the x-fraction pin are not modelled [H].
    """
    sides = []
    if vx16 <= 0:
        sides.append((x - 8, 0x10))
    if vx16 >= 0:
        sides.append((x + 8, 0x20))
    for px, mask in sides:
        for dy in (1, 17, 33):
            b = level.collision_at(px >> 4, (y - dy) >> 4)
            if (b & 0xC0) == 0x80 and b & mask:
                return True
    return False


def _fall_tick(level: Level, bag: Moneybag) -> bool:
    """One airborne tick: wall -> gravity -> move -> landing probe; ``True`` on landing."""
    if wall_blocked(level, bag.x, bag.y, bag.vx16):
        bag.vx16 = -bag.vx16
    bag.vy16 = min(bag.vy16 + FALL_GRAVITY16, FALL_CAP16)
    bag.y16 += bag.vy16
    bag.x16 += bag.vx16
    probe = _Probe(bag.x, bag.y, bag.y16, bag.vx16, bag.vy16)
    landed = _landing_probe(level, probe) != 0  # type: ignore[arg-type]
    bag.y16, bag.vy16, bag.vx16 = probe.y16, probe.vy16, probe.vx16
    return landed


def hit_bag(state: GameState, bag: Moneybag, hitter_vx: float) -> None:
    """The hit of ``0x428297`` (§2.16.c): sign from the hitter's vx, drop 32 px, class 2."""
    if not MONEYBAG_FALLS_ON_HIT or not bag.can_be_hit:
        return
    speed = 65536 + (bag.x & 31) * 1024  # [V] 1.0 + (x & 31) / 64
    bag.vx16 = -speed if hitter_vx < 0 else speed  # 0 -> right
    bag.vy16 = 0  # [H]
    bag.y16 += FALL_DROP_PX << 16
    bag.state = FALL
    bag.hit_tick = state.tick_count
    bag.anim = 0


def _burst(state: GameState, bag: Moneybag) -> None:
    """3 coins at (bag x, bag y - 16), velocity pairs s, s+1, s+2 mod 6, s = rand & 3."""
    start = _bits(bag) & 3
    bag.bursts += 1
    coins = state.entities.coins
    for k in range(MONEYBAG_BURST_COINS):
        if len(coins) >= COIN_POOL:
            continue  # [V] a full pool skips the coin (0x428351)
        vx16, vy16 = COIN_VELOCITIES16[(start + k) % BAG_TABLE_ENTRIES]
        coins.append(Coin(bag.x16, bag.y16 + (BURST_DY << 16), vx16, vy16))


def _step_bag(state: GameState, bag: Moneybag) -> None:
    level = state.level
    if bag.state == HANG:
        bag.angle += bag.velocity
        if bag.angle >= SWING_LIMIT:
            bag.target = -abs(bag.target)
        if bag.angle <= -SWING_LIMIT:
            bag.target = abs(bag.target)
        if bag.velocity < bag.target:
            bag.velocity += 1
        elif bag.velocity > bag.target:
            bag.velocity -= 1
    elif bag.state == FALL:
        if bag.hit_tick == state.tick_count:
            return  # the hit tick itself only sets the state [H]
        if _fall_tick(level, bag):
            bag.vy16 = HOP_VY16
            bag.state = LAND
            bag.anim = 0
            bag.landings.append(state.tick_count)
            state.emit_sound(SND_BAGLAND, (bag.x, bag.y))  # 0x4283DE
    elif bag.state == LAND:
        bag.anim += POSE_RATE
        if bag.anim == BURST_TICK * POSE_RATE:
            _burst(state, bag)
        if bag.anim >= LAND_TICKS * POSE_RATE:  # the clip wrapped: hop on the next tick
            bag.state = FALL
            bag.anim = 0


def _outside(x: int, y: int, cam_x: int, cam_y: int, view_w: int = 320) -> bool:
    return not (
        cam_x + DESPAWN_X[0] <= x <= cam_x + DESPAWN_X[1] + (view_w - 320)
        and cam_y + DESPAWN_Y[0] <= y <= cam_y + DESPAWN_Y[1]
    )


def _step_coin(state: GameState, coin: Coin) -> bool:
    """One coin tick; ``False`` when it is picked up."""
    from .state import _feet, select_clip

    level = state.level
    coin.trail.step(coin.x, coin.y, True)  # [V] first, before the physics (§2.32)
    _count_sparkles(state, coin.trail)
    # [V] while +0x80 > 0 it only counts down; that the tick on which it reaches 0 is still
    # unarmed (first pickup on tick 41) is [H].
    armed = coin.delay == 0
    if coin.delay > 0:
        coin.delay -= 1
    if wall_blocked(level, coin.x, coin.y, coin.vx16):
        coin.vx16 = -coin.vx16
    coin.vy16 = min(coin.vy16 + COIN_GRAVITY16, COIN_CAP16)
    coin.x16 += coin.vx16
    coin.y16 += coin.vy16
    if coin.vy16 >= 0:
        found = level.floor_probe(coin.x, coin.y, PROBE_ROWS)
        if found is not None and 0 <= coin.y - found[0] < COIN_BOUNCE_BAND_PX:
            coin.y16 = (found[0] << 16) | (coin.y16 & 0xFFFF)
            coin.vy16 = COIN_BOUNCE_VY16
            state.emit_sound(SND_COINBNCE, (coin.x, coin.y))  # 0x42C925
            # [V] 0x42C93B-0x42C96A (§2.51.d): on a steep cell (kind 2) an uphill vx is
            # reflected downhill, same speed; shallow/flat cells and vx 0 never turn.
            # The probe is the one that decided the bounce, not a second one.
            if found[1] == 2 and (coin.vx16 > 0 if found[2] else coin.vx16 < 0):
                coin.vx16 = -coin.vx16
    if armed and state.death_timer == 0:
        player = state.player
        box = hero_box(select_clip(player)[0], player.facing)
        if boxes_overlap(box, _feet(player), COIN_BOX, (coin.x, coin.y)):
            state._add_coins(1, source=coin.source)
            state.emit_sound(SND_COINS, (coin.x, coin.y), LOCK_COINS)  # 0x42C8D3
            # [V] the sparkles fade in place without the coin (0x42C915)
            coin.trail.x, coin.trail.y = coin.x, coin.y
            state.entities.fading_trails.append(coin.trail)
            return False
    return True


def _count_sparkles(state: GameState, trail: SparkleTrail) -> None:
    spawned = trail.spawned_now()
    if spawned and state.trail_first_tick < 0:
        state.trail_first_tick = state.tick_count
    state.trail_spawns += spawned


def step_moneybags(state: GameState) -> None:
    """Fading trails, coins, bags, then the class-2 despawn test on its cadence."""
    ents = state.entities
    if state.game_over or not (ents.moneybags or ents.coins or ents.fading_trails):
        return
    ents.fading_trails = [t for t in ents.fading_trails if t.step(t.x, t.y, False)]
    ents.coins = [c for c in ents.coins if _step_coin(state, c)]
    for bag in ents.moneybags:
        if bag.state != RELEASED:
            _step_bag(state, bag)
    if state.tick_count % 3 == DESPAWN_PHASE and state.camera is not None:
        cam_x, cam_y = state.camera.cam_x, state.camera.cam_y
        for bag in ents.moneybags:
            if bag.state in (FALL, LAND) and _outside(bag.x, bag.y, cam_x, cam_y, state.view_w):
                bag.state = RELEASED
        ents.coins = [c for c in ents.coins if not _outside(c.x, c.y, cam_x, cam_y, state.view_w)]


# --- report ------------------------------------------------------------------------------


def moneybags_report(state: GameState) -> str:
    """The ``moneybags:`` block of the slice report."""
    bags = state.entities.moneybags
    hit = sum(b.hit_tick >= 0 for b in bags)
    landings = sum(len(b.landings) for b in bags)
    lines = [f"moneybags: {len(bags)} placements, {hit} hit, {landings} landings"]
    for b in bags:
        lines.append(
            f"moneybag {b.index}: hit at tick {b.hit_tick if b.hit_tick >= 0 else '-'}"
        )
        for tick in b.landings:
            lines.append(
                f"moneybag {b.index}: landed at tick {tick}, +{MONEYBAG_BURST_COINS} coins"
            )
    lines.append(f"  {RULES_LINE}")
    return "\n".join(lines)


def coins_line(state: GameState) -> str:
    src = state.coin_sources
    return (
        f"coins: {state.coins} (from bags {src.get('bags', 0)}, pots {src.get('pots', 0)}, "
        f"enemies {src.get('enemies', 0)}"
        + (f", thief {src['thief']}" if src.get("thief") else "")
        + ")"
    )


def coin_trail_report(state: GameState) -> str:
    """The ``coin trail:`` lines of the slice report (§2.32)."""
    line = (
        f"coin trail: {len(PARTICLE_START_AGES)} particles per coin, "
        f"{state.trail_spawns} spawned"
    )
    if state.trail_first_tick >= 0:
        line += f"\ncoin trail: first coin burst sparkles from tick {state.trail_first_tick}"
    if state.item_trail_spawns > 0:
        line += f"\ncoin trail: pot items {state.item_trail_spawns} sparkles spawned"
    return line


# --- snapshot ------------------------------------------------------------------------------


def capture_moneybags(state: GameState) -> dict:
    """The FL19 fields of a :class:`Snapshot`."""
    ents = state.entities
    return {
        "moneybags": tuple(
            (
                b.state,
                b.x16,
                b.y16,
                b.vx16,
                b.vy16,
                b.angle,
                b.velocity,
                b.target,
                b.anim,
                b.bursts,
                int(b.released),
                b.rng,
                b.hit_tick,
                tuple(b.landings),
            )
            for b in ents.moneybags
        ),
        "coins_live": tuple(
            (c.x16, c.y16, c.vx16, c.vy16, c.delay, c.source) for c in ents.coins
        ),
        "coin_sources": dict(state.coin_sources),
        "coin_trails": tuple(c.trail.capture() for c in ents.coins),
        "fading_trails": tuple(t.capture() for t in ents.fading_trails),
        "trail_spawns": state.trail_spawns,
        "trail_first_tick": state.trail_first_tick,
    }


def restore_moneybags(state: GameState, snapshot: Snapshot) -> None:
    """Rebuild the bags from the level, then apply the snapshot's FL19 fields."""
    ents = state.entities
    ents.moneybags = new_moneybags(state.level)
    if len(snapshot.moneybags) == len(ents.moneybags):
        for bag, d in zip(ents.moneybags, snapshot.moneybags):
            (
                bag.state,
                bag.x16,
                bag.y16,
                bag.vx16,
                bag.vy16,
                bag.angle,
                bag.velocity,
            ) = d[:7]
            bag.target, bag.anim, bag.bursts = d[7], d[8], d[9]
            if d[10]:
                bag.state = RELEASED
            bag.rng, bag.hit_tick = d[11], d[12]
            bag.landings = list(d[13])
    ents.coins = [Coin(*c) for c in snapshot.coins_live]
    if len(snapshot.coin_trails) == len(ents.coins):  # old saves keep fresh trails
        for coin, data in zip(ents.coins, snapshot.coin_trails):
            coin.trail = SparkleTrail.from_capture(data)
    ents.fading_trails = [SparkleTrail.from_capture(d) for d in snapshot.fading_trails]
    state.trail_spawns = snapshot.trail_spawns
    state.trail_first_tick = snapshot.trail_first_tick
    state.coin_sources = {"bags": 0, "pots": 0, "enemies": 0, **snapshot.coin_sources}


# --- drawing -------------------------------------------------------------------------------


def bag_draw_sprites(sprites, state: GameState):
    """``sprites`` without the HANG sprite of every bag that no longer hangs.

    The hanging bag is the level's placed ``HANG`` sprite, drawn unrotated (the rotation unit and
    pivot are [H]); a fallen or released bag leaves its placement.
    """
    gone = {
        id(state.level.gnmy[b.gnmy_index])
        for b in state.entities.moneybags
        if b.state != HANG
    }
    if not gone:
        return sprites
    return [sp for sp in sprites if id(sp.entry) not in gone]
