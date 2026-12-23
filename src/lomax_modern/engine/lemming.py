"""The freed lemming, the enemy's corpse and its sparkles (FL36).

Implements ``docs/file-formats.md`` §2.23 (b-f, i).  Tags: [V] verified in the exe,
[M] measured, [H] hypothesis, [derived] computed.  Each ``[H]`` is named in :data:`RULES_LINE`.

A defeat (:func:`hits.kill_enemy`) calls :func:`spawn_freed` (``0x42CD00``) and then
:func:`spawn_corpse` (``0x430320``).  :func:`step_freed` updates the lemmings, the corpses and
the sparkles once per tick, before the attack hits, so a lemming made on tick K first updates
on K + 1.

Random numbers: the lemming's walk count and the sparkles draw from :class:`LemmingRng`, the
module's own MSVC-style stream seeded with :data:`LEMMING_SEED` [H]; ``GameState.rand`` (the
hero's idle cycle) is never touched.  The stream is part of the snapshot.

Positions and velocities are 16.16 integers; y grows downward.  C division truncates toward
zero, Python's ``>>`` and ``//`` do not, so :func:`_cdiv` is used wherever the original has
``idiv`` or ``cdq / sar``.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from .entities import PROBE_ROWS, VIEW_H, VIEW_W
from .moneybag import COIN_DELAY_TICKS, COIN_POOL, Coin
from .sound import SND_DIEXPLOS, SND_YIPPEE

if TYPE_CHECKING:
    from .barrel import Barrel
    from .entities import Henchlemming
    from .state import GameState, Snapshot

# --- the freed lemming (§2.23.b/c/h) ---------------------------------------------------------
POOL_SLOTS = 61  # [V] the shared child pool of 0x412800 (critter bugs, coins, lemmings)
SPAWN_DY = -2  # [V] 0x42CD80-0x42CD89
SPAWN_VY16 = -0x40000  # [V] -4.0
SQUAT_TICKS = 7  # [V] 0x42CDB3
WALK_BASE, WALK_MASK = 40, 63  # [V] 40 + (rand & 63)
GRAVITY16 = 0x4000  # [V] 0.25, no cap
WALK_SPEED16 = 0x28000  # [V] 2.5, set at every landing
HOP_VY16 = -0x30000  # [V] -3.0
LEAVE_VY16 = -0x40000  # [V] -4.0
UMBRELLA_VY16 = 0x1C000  # [V] 1.75 each CLA6 tick, so 2.0 px/tick net
LAND_BAND_PX = 8  # [V] 0 <= y - floor < 8 (air); y - floor < 8 (ground)
STEEP_KIND = 2  # floor kind of a steep cell (level.floor_kind)
DEPTH_BEHIND, DEPTH_FRONT = 1, 3  # [V] 148 (behind the hero) -> 154 (in front)
COIN_DY = -16  # [V] 0x42C240
COIN_VY16 = -0x60000  # [V] -6.0
#: Despawn class 1 (§2.13.f [V]): released outside camera x -160..+480, y -110..+350.
RELEASE_X = (-160, 480)
RELEASE_Y = (-110, 350)

#: ``Classic`` clips: ``(rate in 1/256 poses per tick, pose count)`` [M, §2.23.d].
CLIP_RATE_POSES: dict[str, tuple[int, int]] = {
    "CLA1": (64, 5),
    "CLA2": (64, 1),
    "CLA3": (72, 10),
    "CLA4": (64, 4),
    "CLA5": (64, 6),
    "CLA6": (64, 12),
}

# --- the corpse and the sparkles (§2.23.e) -------------------------------------------------------
CORPSE_DY = -10  # [V] the caller moves the corpse 10 px up
PLOP_RATE, PLOP_POSES = 92, 5  # [M] wraps on its 14th advance
SPARKLE_BLOCKS = 2
SPARKLE_BLOCK_POOL = 32  # [V] 0x412D10
SPARKLES_PER_BLOCK = 16
SPARKLE_SETS = ("DREI", "ZWEI", "EINS")  # [V] set (DREI, ZWEI, EINS)[k mod 3]
SPARKLE_POSES = 8
SPARKLE_GRAVITY16 = 0x1800  # [V] 0.09375
SPARKLE_DRAG16 = 0x100  # [V] vx moves toward 0 by 1/256
SPARKLE_VX_STEP16 = 0x3000  # [V] 0.1875
SPARKLE_VY_STEP16 = 0x1800  # [V] 0.09375
SPARKLE_MARGIN = (
    16  # [H] a block is released when none of its particles is this near the view
)

# --- the module's own random stream [H] ---------------------------------------------------------
#: [H] The original's seed was not read (Q66); any fixed value.  Not ``GameState.rand``.
LEMMING_SEED = 0x1E33A5
_RNG_A, _RNG_C, _RNG_MASK = 214013, 2531011, 0xFFFFFFFF  # [V] 0x43AAD5-0x43AAFB

RULES_LINE = (
    "lemming rules [V §2.23]: freed Classic CLA1 one-shot at (x, y-2), vy -4.0, vx = hero vx / 2 "
    "(C truncation), squat 7, walk 40 + (rand & 63) ground ticks at 2.5 px/tick, hop vy -3.0, "
    "leave vy -4.0 + CLA6 umbrella 2.0 px/tick; odd-x coin entity at (x, y-16) vy -6.0; "
    "corpse PLOP + 2 x 16 sparkles; "
    "[H]: LEMMING_SEED stream (not the hero's rand), 61-slot pool counts lemmings + coins + "
    "Ufos bugs, a child first updates on the next tick (the kill coin updates on the kill tick), "
    "release tested every tick, sparkle blocks released when off-screen, 16 sparkle counters "
    "shared by both blocks (145 draws), bonus section 21 not modelled"
)


def _cdiv(a: int, b: int) -> int:
    """C ``idiv``: the quotient truncated toward zero."""
    q = abs(a) // abs(b)
    return q if (a < 0) == (b < 0) else -q


class LemmingRng:
    """MSVC ``rand``: ``s = s * 214013 + 2531011 (mod 2^32)``, return ``(s >> 16) & 0x7FFF``."""

    def __init__(self, seed: int = LEMMING_SEED) -> None:
        self.state = seed & _RNG_MASK

    def next(self) -> int:
        self.state = (self.state * _RNG_A + _RNG_C) & _RNG_MASK
        return (self.state >> 16) & 0x7FFF


@dataclass
class FreedLemming:
    """One freed ``Classic`` lemming (§2.23.i item 1); ``pos`` is the 8.8 clip position."""

    x16: int
    y16: int
    vx16: int
    vy16: int
    airborne: bool = True
    squat: int = SQUAT_TICKS
    walk: int = WALK_BASE
    clip: str = "CLA1"
    pos: int = 0
    one_shot: bool = True
    depth_index: int = DEPTH_BEHIND
    mirrored: bool = False
    alive: bool = True

    @property
    def x(self) -> int:
        return self.x16 >> 16

    @property
    def y(self) -> int:
        return self.y16 >> 16


@dataclass
class Corpse:
    """``Lemming`` ``PLOP`` at ``(x, y)`` (already 10 px up); ``pos`` is the 8.8 position."""

    x: int
    y: int
    pos: int = 0


@dataclass
class SparkleBlock:
    """16 particles ``[x16, y16, vx16, vy16, counter]``."""

    parts: list[list[int]] = field(default_factory=list)


@dataclass
class LemmingFx:
    """Everything FL36 owns besides the lemmings: stream, corpses, sparkles."""

    rng: LemmingRng = field(default_factory=LemmingRng)
    corpses: list[Corpse] = field(default_factory=list)
    blocks: list[SparkleBlock] = field(default_factory=list)


def pool_used(state: GameState) -> int:
    """Slots of the shared 61-slot pool in use [H: lemmings + coins + Ufos bugs]."""
    used = len(state.freed) + len(state.entities.coins)
    used += len(state.rock_bursts) + len(state.entities.pot_items)  # FL40
    used += len(state.boom_bursts)  # FL47
    used += len(getattr(state, "bubbles", ())) + len(getattr(state, "bubble_bursts", ()))  # S0-20
    used += sum(bool(b.pieces) for b in getattr(state.entities, "barrels", ()))  # LV-14a
    used += sum(len(b.showers) for b in getattr(state.entities, "boulders", ()))  # LV-14b
    if state.critters is not None:
        used += len(state.critters.bugs)
    return used


# --- spawn --------------------------------------------------------------------------------------


def spawn_freed(
    state: GameState, e: Henchlemming | Barrel, hero_vx16: int
) -> str | None:
    """The lemming, its sounds and the odd-x coin of ``0x42CD00`` steps 6-8 (§2.23.b).

    A full pool makes no lemming, no sound and no coin (the counter and flash have happened).
    Returns ``None`` then, else the slice's coin line.
    """
    if pool_used(state) >= POOL_SLOTS:
        return None
    vx16 = _cdiv(hero_vx16, 2)
    lem = FreedLemming(
        x16=e.x << 16,
        y16=(e.y + SPAWN_DY) << 16,
        vx16=vx16,
        vy16=SPAWN_VY16,
        walk=WALK_BASE + (state.lemming_fx.rng.next() & WALK_MASK),
        mirrored=vx16 < 0,
    )
    state.freed.append(lem)
    state.emit_sound(SND_DIEXPLOS, (e.x, e.y))  # 0x42CDD1
    state.emit_sound(SND_YIPPEE, (e.x, e.y))  # 0x42CDDC
    if not e.x & 1:
        return "lemming: no coin (even x)"
    if len(state.entities.coins) >= COIN_POOL:
        return "lemming: no coin (coin pool full)"
    lem.vx16 = vx16 + 0x8000 if vx16 >= 0 else vx16 - 0x8000
    state.entities.coins.append(
        Coin(
            e.x << 16,
            (e.y + COIN_DY) << 16,
            _cdiv(2 * lem.vx16, 3),
            COIN_VY16,
            COIN_DELAY_TICKS,
        )
    )
    return f"lemming: coin at ({e.x}, {e.y + COIN_DY})"


def spawn_corpse(state: GameState, e: Henchlemming | Barrel, hero_vx16: int) -> None:
    """``0x430320``: the ``PLOP`` burst and its 2 x 16 sparkles (§2.23.e), 145 draws in all."""
    fx = state.lemming_fx
    fx.corpses.append(Corpse(e.x, e.y + CORPSE_DY))
    blocks: list[SparkleBlock] = []
    for _ in range(SPARKLE_BLOCKS):
        if len(fx.blocks) + len(blocks) >= SPARKLE_BLOCK_POOL:
            continue  # a full pool skips the block
        block = SparkleBlock()
        for _k in range(SPARKLES_PER_BLOCK):
            x = e.x - 12 + (fx.rng.next() & 15)
            y = e.y - (fx.rng.next() & 15)
            vx = ((fx.rng.next() & 15) - 8) * SPARKLE_VX_STEP16 + _cdiv(hero_vx16, 2)
            vy = -(20 + (fx.rng.next() & 31)) * SPARKLE_VY_STEP16
            block.parts.append([x << 16, y << 16, vx, vy, 0])
        blocks.append(block)
    counters = [fx.rng.next() & 15 for _ in range(SPARKLES_PER_BLOCK)]
    for block in blocks:
        for part, counter in zip(block.parts, counters):
            part[4] = counter
    fx.blocks.extend(blocks)


# --- per tick ------------------------------------------------------------------------------------


def _set_clip(lem: FreedLemming, clip: str, one_shot: bool = False) -> None:
    if lem.clip != clip or one_shot:
        lem.clip, lem.pos, lem.one_shot = clip, 0, one_shot


def _advance(lem: FreedLemming) -> bool:
    """``0x4161B0``: ``True`` when the clip wrapped or a one-shot clip has ended."""
    rate, poses = CLIP_RATE_POSES[lem.clip]
    total = poses * 256
    lem.pos += rate
    if lem.pos < total:
        return False
    lem.pos = total - 1 if lem.one_shot else lem.pos - total
    return True


def _air_move(lem: FreedLemming) -> None:
    lem.vy16 += GRAVITY16
    lem.x16 += lem.vx16
    lem.y16 += lem.vy16


def _step_lemming(state: GameState, lem: FreedLemming) -> None:
    level = state.level
    wrapped = _advance(lem)
    if lem.airborne and lem.walk != 0:  # §2.23.c item 1
        _air_move(lem)
        found = level.floor_probe(lem.x, lem.y, PROBE_ROWS)
        if lem.vy16 >= 0 and found is not None and 0 <= lem.y - found[0] < LAND_BAND_PX:
            lem.y16 = (found[0] << 16) | (lem.y16 & 0xFFFF)
            lem.vy16 = 0
            lem.airborne = False
            if lem.squat != 0 and lem.clip == "CLA1":
                _set_clip(lem, "CLA2")
            lem.vx16 = -WALK_SPEED16 if lem.mirrored else WALK_SPEED16
        elif wrapped and lem.clip == "CLA5":
            _set_clip(lem, "CLA4")
    elif lem.airborne:  # item 3: the leave, no landing test
        _air_move(lem)
        if wrapped and lem.clip == "CLA1":
            _set_clip(lem, "CLA6")
            lem.depth_index = DEPTH_FRONT
        if lem.clip == "CLA6":
            lem.vy16 = UMBRELLA_VY16
    else:  # item 2: on the ground
        lem.x16 += lem.vx16
        found = level.floor_probe(lem.x, lem.y, PROBE_ROWS)
        # steep slope the lemming walks up (rising_right stands for 0x52C5A4 [H]): turn, no floor
        if (
            found is not None
            and found[1] == STEEP_KIND
            and ((found[2] and lem.vx16 > 0) or (not found[2] and lem.vx16 < 0))
        ):
            lem.vx16 = -lem.vx16
            found = None
        if found is not None and lem.y - found[0] < LAND_BAND_PX:
            lem.walk -= 1
            if lem.walk == 0:  # the leave; y is not snapped on this tick
                lem.vy16 = LEAVE_VY16
                lem.vx16 = _cdiv(lem.vx16, 2)
                lem.airborne = True
                _set_clip(lem, "CLA1", one_shot=True)
            else:
                if lem.squat > 0:
                    lem.squat -= 1
                else:
                    _set_clip(lem, "CLA3")
                lem.y16 = (found[0] << 16) | (lem.y16 & 0xFFFF)
        else:  # no floor, a step of 8 px or more, or the steep turn: hop
            lem.vy16 = HOP_VY16
            lem.airborne = True
            _set_clip(lem, "CLA5")
    if lem.vx16 > 0:  # 0x414750: vx = 0 keeps the facing
        lem.mirrored = False
    elif lem.vx16 < 0:
        lem.mirrored = True


def _outside_release(x: int, y: int, cam_x: int, cam_y: int, view_w: int = VIEW_W) -> bool:
    return not (
        cam_x + RELEASE_X[0] <= x <= cam_x + RELEASE_X[1] + (view_w - VIEW_W)
        and cam_y + RELEASE_Y[0] <= y <= cam_y + RELEASE_Y[1]
    )


def _step_sparkles(state: GameState) -> None:
    fx = state.lemming_fx
    for corpse in fx.corpses:
        corpse.pos += PLOP_RATE
    fx.corpses = [c for c in fx.corpses if c.pos < PLOP_POSES * 256]
    cam = state.camera
    keep: list[SparkleBlock] = []
    for block in fx.blocks:
        visible = False
        for part in block.parts:
            vx = part[2]
            part[2] = (
                vx - SPARKLE_DRAG16
                if vx > SPARKLE_DRAG16
                else (vx + SPARKLE_DRAG16 if vx < -SPARKLE_DRAG16 else 0)
            )
            part[3] += SPARKLE_GRAVITY16
            part[0] += part[2]
            part[1] += part[3]
            part[4] += 1
            if cam is not None:
                px, py = part[0] >> 16, part[1] >> 16
                if (
                    cam.cam_x - SPARKLE_MARGIN
                    <= px
                    <= cam.cam_x + state.view_w + SPARKLE_MARGIN
                    and cam.cam_y - SPARKLE_MARGIN
                    <= py
                    <= cam.cam_y + VIEW_H + SPARKLE_MARGIN
                ):
                    visible = True
        if visible or cam is None:
            keep.append(block)
    fx.blocks = keep


def step_freed(state: GameState) -> None:
    """Update every lemming, corpse and sparkle; release lemmings outside the class-1 window."""
    for lem in state.freed:
        _step_lemming(state, lem)
    _step_sparkles(state)
    cam = state.camera
    if cam is not None:
        for lem in state.freed:
            if _outside_release(lem.x, lem.y, cam.cam_x, cam.cam_y, state.view_w):
                lem.alive = False
                state.hit_log.append(f"lemming: left at tick {state.tick_count}")
    if any(not lem.alive for lem in state.freed):
        state.freed = [lem for lem in state.freed if lem.alive]


# --- snapshot --------------------------------------------------------------------------------------


def capture_freed(state: GameState) -> dict:
    """The FL36 fields of a :class:`Snapshot` (JSON-safe)."""
    fx = state.lemming_fx
    return {
        "freed": tuple(
            (
                lem.x16,
                lem.y16,
                lem.vx16,
                lem.vy16,
                int(lem.airborne),
                lem.squat,
                lem.walk,
                lem.clip,
                lem.pos,
                int(lem.one_shot),
                lem.depth_index,
                int(lem.mirrored),
                int(lem.alive),
            )
            for lem in state.freed
        ),
        "lemming_fx": {
            "rng": fx.rng.state,
            "corpses": [[c.x, c.y, c.pos] for c in fx.corpses],
            "blocks": [[list(p) for p in b.parts] for b in fx.blocks],
        },
    }


def restore_freed(state: GameState, snapshot: Snapshot) -> None:
    state.freed = [
        FreedLemming(
            d[0],
            d[1],
            d[2],
            d[3],
            bool(d[4]),
            d[5],
            d[6],
            d[7],
            d[8],
            bool(d[9]),
            d[10],
            bool(d[11]),
            bool(d[12]),
        )
        for d in snapshot.freed
    ]
    data = snapshot.lemming_fx
    fx = LemmingFx()
    fx.rng.state = data.get("rng", LEMMING_SEED)
    fx.corpses = [Corpse(*c) for c in data.get("corpses", ())]
    fx.blocks = [SparkleBlock([list(p) for p in b]) for b in data.get("blocks", ())]
    state.lemming_fx = fx


# --- drawing -------------------------------------------------------------------------------------

_MIRROR_CACHE: dict[int, tuple[object, object]] = {}


def _mirrored_layer(layer):
    """``layer`` flipped about the origin column: ``dx' = 1 - w - dx``, rows reversed."""
    from .hud import HudSprite

    hit = _MIRROR_CACHE.get(id(layer))
    if hit is not None and hit[0] is layer:
        return hit[1]
    w = layer.width
    rows = (layer.indices[i : i + w][::-1] for i in range(0, len(layer.indices), w))
    flipped = HudSprite(
        1 - w - layer.dx,
        layer.dy,
        w,
        layer.height,
        tuple(v for row in rows for v in row),
        layer.palette_slot,
    )
    _MIRROR_CACHE[id(layer)] = (layer, flipped)
    return flipped


def _blit_pose(
    fb, clip, pose_index: int, palettes, x: int, y: int, mirrored: bool
) -> None:
    if not clip.poses:
        return
    for layer in clip.poses[min(max(pose_index, 0), len(clip.poses) - 1)]:
        if mirrored:
            layer = _mirrored_layer(layer)
        slot = clip.palette_slot if layer.palette_slot is None else layer.palette_slot
        palette = palettes(slot)
        fb.blit_sprite(
            layer.indices,
            layer.width,
            layer.height,
            palette,
            x + layer.dx,
            y + layer.dy,
        )


def draw_lemmings(
    fb, state: GameState, palettes, cam_x: int, cam_y: int, depth_index: int
) -> None:
    """Lemmings of ``depth_index`` (1: behind the hero, 3: in front); depth 1 also draws the
    corpses and sparkles.  A missing clip draws nothing."""
    clips = state.level.lemming_clips
    if not clips:
        return
    if depth_index == DEPTH_BEHIND:
        plop = clips.get("Lemming.PLOP")
        if plop is not None:
            for c in state.lemming_fx.corpses:
                _blit_pose(
                    fb, plop, c.pos >> 8, palettes, c.x - cam_x, c.y - cam_y, False
                )
        for block in state.lemming_fx.blocks:
            for k, part in enumerate(block.parts):
                clip = clips.get(f"Lemming.{SPARKLE_SETS[k % 3]}")
                if clip is not None:
                    _blit_pose(
                        fb,
                        clip,
                        (part[4] >> 1) & (SPARKLE_POSES - 1),
                        palettes,
                        (part[0] >> 16) - cam_x,
                        (part[1] >> 16) - cam_y,
                        False,
                    )
    for lem in state.freed:
        if lem.depth_index != depth_index:
            continue
        clip = clips.get(f"Classic.{lem.clip}")
        if clip is not None:
            _blit_pose(
                fb,
                clip,
                lem.pos >> 8,
                palettes,
                lem.x - cam_x,
                lem.y - cam_y,
                lem.mirrored,
            )
