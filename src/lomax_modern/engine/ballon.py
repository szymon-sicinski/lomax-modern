"""``Ballon``: the bombing balloon of 0.1 (§2.42.c-e, S0-13; ``0x429720``-``0x4298D0``).

An invisible spawner (one per placement, awake in the §2.13.f window of its field) makes a
balloon every ``p0`` ticks at the left edge of the view.  The balloon chases the hero 80 px above
his box's middle while it grows, drops one bomb, then climbs away growing and is released.  The
bomb falls, explodes on the first floor it meets (``Explosions`` ``ZWEI``, 10 ticks of ``0x20`` +
``0x200000``: the only thing here that hurts the hero, even while spinning), marks every
``0x10000`` entity in its box as hit (``0x414130``, :func:`hits.apply_attack_sources`), shakes the
camera and throws eight harmless debris.

Grades: [V] an instruction carries it (§2.42), [M] measured by the emulation, [H] a guess, named
in :data:`RULES_LINE`.  All motion is 16.16 integers.
"""

from __future__ import annotations

from dataclasses import dataclass
from dataclasses import field as dc_field
from typing import TYPE_CHECKING

from ..anim_nmy import placement_role
from ..renderer import derived
from .boom import trunc_div
from .confetti import MsvcRand
from .contact import (
    HURT_BY_EXPLOSION,
    boxes_overlap,
    hero_box,
    hero_hurtable,
    hurt_hero,
)
from .hits import apply_attack_sources
from .level import GENERATOR_SPAWNED_FLAG
from .megaplatform import DESPAWN_PERIOD, MEGA_MARGINS, SPAWN_PERIOD, _inside
from .sound import SND_BOMBDROP, SND_EXPLOSION
from .vissekop import approach

if TYPE_CHECKING:
    from .level import Level, SpriteClip
    from .state import GameState, Snapshot

# --- the balloon (§2.42.d) ---
START_SCALE = 500_000  # [V] +0x80 at creation
START_VX16 = 0x20000  # [V] +2.0
START_VY16 = -0x20000  # [V] -2.0
START_DEPTH = 8  # [V] +0x60
BALLOON_CLASS = 1  # [V] +0x62: margins (160, 110)
SPAWN_DX, SPAWN_DY = -32, 100  # [V] x = cam x - (hero x & 31) - 32, y = cam y + (hero x & 31) + 100
HOVER = 80  # [V] ty = hero y + (box top + bottom) / 2 - 80
APPROACH_END = 1_000_000  # [V] s < this: the approach; >= : the drop and the leaving
RELEASE_SCALE = 2_000_000  # [V] s > this: released
APPROACH_GROW = 3000  # [V]
LEAVE_LIFT = 1000  # [V] ty -= 1000
LEAVE_AHEAD = 64  # [V] tx = hero x + 64 + (rand & 63)
LEAVE_MASK = 63
APPROACH_VMAX, APPROACH_ACC = 0x40000, 0x4000  # [V] 4.0, 0.25
LEAVE_VMAX, LEAVE_ACC = 0x10000, 0x1000  # [V] 1.0, 1/16
#: [V] depth index by scale: strictly above the threshold (checked from the largest down).
DEPTH_STEPS = ((1_300_000, 3), (1_200_000, 2), (1_100_000, 1), (1_000_000, 0), (900_000, 7))
# --- the bomb (§2.42.e) ---
BOMB_DX, BOMB_DY = 31, 11  # [V] offset from the balloon's integer position
BOMB_DEPTH = 1  # [V] 148
BOMB_CLASS = 0  # [V] margins (80, 80)
BOMB_GRAVITY16 = 0x2000  # [V] 0.125
BOMB_PROBE_ROWS = 4  # [V] 0x413B90(plane, x, y, 4)
BOMB_EXPLODE_BELOW = 8  # [V] explodes when y - f < 8
SHAKE = 6  # [V] 0x59E93C := 6
# --- the explosion ---
EXPLOSION_TICKS = 10  # [V] +0x80: the flags 0x200020 for 10 hero ticks
EXPLOSION_DEPTH = 2  # [V] 152
ZWEI_RATE = 98  # [M] clip rate (8.8 pose per tick); the resolved clip's own rate wins
ZWEI_POSES = 16  # [M] keyframes of ZWEI
DEBRIS_COUNT = 8  # [V]
DEBRIS_SPREAD = 15  # [V] +-15 px around the bomb
DEBRIS_GRAVITY16 = 0x2000  # [H] as the bomb
DEBRIS_LIFE = 60  # [H] released after 60 ticks
DEBRIS_RATES = (47, 50)  # [M] DEB1 / DEB2 clip rates
BALLON_SEED = 0x2A5F  # [H] any deterministic seed; 0x43AAD0 is not ported
DEBRIS_SEED = 0x1D3B  # [H]

#: Despawn phases per class are [H] (the Mega family's alignment).
RULES_LINE = (
    "ballon rules [V §2.42.c-e]: invisible spawner per placement (field 2, margins (340,140), "
    "countdown restarts at 0 when re-created), a balloon every p0 ticks, the first on the first "
    "tick; balloon at the camera's left edge (cam x - (hero x & 31) - 32, cam y + (hero x & 31) "
    "+ 100) chasing (hero x, hero y + box middle - 80) by 0x413AB0 (vmax 4.0 acc 0.25 below s = "
    "1,000,000, then one bomb, target 64 + (rand & 63) ahead and 1000 higher, vmax 1.0 acc 1/16, "
    "s += (s - 1e6) / 100 + 3000), depth index by s, released above s = 2,000,000; bomb at "
    "balloon + (31, 11) with vx / 2, gravity 0.125, explodes at the floor probe f when f <= y and "
    "y - f < 8; explosion ZWEI hurts for 10 hero ticks even a SPINning hero, marks 0x10000 "
    "entities in its box once, shake 6; "
    "[H]: the scale pivot (the entity's origin), the entity order (a balloon first updates the "
    "tick after its spawner made it, a bomb updates in its creation tick, an explosion from the "
    "next one), the despawn phases, the random streams (own, never GameState.rand), the debris "
    "(position +-15, upward speed, gravity 0.125, 60 ticks, TAI trails not drawn), the blend path"
)


def _hx16(e) -> int:
    return e.x16 >> 16


def _hy16(e) -> int:
    return e.y16 >> 16


def _axis(pos: int, v16: int, target: int, vmax: int, acc: int) -> int:
    d = trunc_div((target - pos) * acc, 4)  # trunc((target - pos) * acc / 4)
    d = max(-vmax, min(vmax, d))
    return approach(v16, d, acc)  # moves toward d by acc, stops at d


def chase(e, tx: int, ty: int, vmax: int, acc: int) -> None:
    """``0x413AB0(self, tx, ty, vmax, acc)`` [V; M]: per axis ``d`` = trunc((target - pos) * acc /
    4) clamped to +-vmax (positions integer, velocities, ``vmax`` and ``acc`` 16.16); the velocity
    moves toward ``d`` by ``acc`` and stops at ``d``; then x16 += vx, y16 += vy.  ``e`` has
    ``x16``/``y16``/``vx16``/``vy16``."""
    e.vx16 = _axis(e.x16 >> 16, e.vx16, tx, vmax, acc)
    e.vy16 = _axis(e.y16 >> 16, e.vy16, ty, vmax, acc)
    e.x16 += e.vx16
    e.y16 += e.vy16


@dataclass
class Balloon:
    x16: int
    y16: int
    vx16: int = START_VX16
    vy16: int = START_VY16
    s: int = START_SCALE  # +0x80: the scale word, drawn at s / 1000 per mille
    depth: int = START_DEPTH  # +0x60
    dropped: bool = False  # +0x70 flag 0x2
    age: int = 0

    @property
    def x(self) -> int:
        return self.x16 >> 16

    @property
    def y(self) -> int:
        return self.y16 >> 16


@dataclass
class Bomb:
    x16: int
    y16: int
    vx16: int
    vy16: int = 0
    age: int = 0

    @property
    def x(self) -> int:
        return self.x16 >> 16

    @property
    def y(self) -> int:
        return self.y16 >> 16


@dataclass
class Explosion:
    """``Explosions`` ``ZWEI`` at the floor: ``age`` counts its own updates, ``pos`` the 8.8
    pose position; ``vx16`` is the bomb's."""

    x: int
    y: int
    vx16: int = 0
    age: int = 0
    pos: int = 0

    @property
    def hurting(self) -> bool:
        return self.age < EXPLOSION_TICKS  # flags 0x200020 until the 10th update clears them


@dataclass
class Debris:
    kind: int  # 0: DEB1, 1: DEB2
    x16: int
    y16: int
    vx16: int
    vy16: int
    pos: int = 0
    age: int = 0


@dataclass
class Ballon:
    """One ``Ball`` placement: the spawner and the entities it made."""

    index: int = 0
    gnmy_index: int = -1
    place_x: int = 0
    place_y: int = 0
    flags: int = 0
    window: int = 0  # (flags >> 8) & 3
    p0: int = 0  # +0x84, a signed word: the period
    cnt: int = 0  # +0x80
    spawned: bool = False
    released: bool = False
    balloons: list[Balloon] = dc_field(default_factory=list)
    bombs: list[Bomb] = dc_field(default_factory=list)
    explosions: list[Explosion] = dc_field(default_factory=list)
    debris: list[Debris] = dc_field(default_factory=list)
    made: int = 0  # report
    bombs_made: int = 0
    explosions_made: int = 0
    hurts: int = 0


def new_ballons(level: Level) -> list[Ballon]:
    """One spawner per ``Ball`` placement when the clips resolved."""
    if level.ballon_art is None:
        return []
    out: list[Ballon] = []
    for gnmy_index, entry in enumerate(level.gnmy):
        if placement_role(entry.name) != "ballon":
            continue
        raw = tuple(entry.params)[:1]
        p0 = raw[0] if raw else 0
        out.append(
            Ballon(
                index=len(out),
                gnmy_index=gnmy_index,
                place_x=entry.x,
                place_y=entry.y,
                flags=entry.flags,
                window=(entry.flags >> 8) & 3,
                p0=p0 - 0x10000 if p0 >= 0x8000 else p0,
            )
        )
    return out


def _hero(state: GameState) -> tuple[int, int, int, int]:
    """``(hero x, hero y, box top, box bottom)``: the feet origin and the hero's current clip box."""
    from .state import _feet, select_clip

    player = state.player
    fx, fy = _feet(player)
    box = hero_box(select_clip(player)[0], player.facing)
    return fx, fy, box[1], box[3]


# --- the spawner (§2.42.c) ---


def make_balloon(state: GameState, b: Ballon) -> Balloon:
    hx = _hero(state)[0]
    cam = state.camera
    k = hx & 31
    balloon = Balloon(
        (cam.cam_x - k + SPAWN_DX) << 16,
        (cam.cam_y + k + SPAWN_DY) << 16,
    )
    b.balloons.append(balloon)
    b.made += 1
    return balloon


def update_spawner(state: GameState, b: Ballon) -> None:
    """``0x429750``: while the countdown is > 0 it runs down (a non-zero result ends the tick);
    at 0 it restarts at p0 and creates a balloon (period p0, the first on the first tick)."""
    if state.player.away:  # [V] 0x42975B: it counts only while the hero is in its plane
        return
    if b.cnt > 0:
        b.cnt -= 1
        if b.cnt != 0:
            return
    b.cnt = b.p0
    make_balloon(state, b)


# --- the balloon (§2.42.d) ---


def update_balloon(state: GameState, b: Ballon, e: Balloon) -> bool:
    """``0x4298D0``, in the order of §2.42.d; ``False`` = released this tick."""
    hx, hy, top, bottom = _hero(state)
    ty = hy + trunc_div(top + bottom, 2) - HOVER  # 1
    tx = hx
    for threshold, depth in DEPTH_STEPS:  # 2
        if e.s > threshold:
            e.depth = depth
            break
    if e.s > RELEASE_SCALE:  # 3
        return False
    if e.s < APPROACH_END:  # 4
        e.s += APPROACH_GROW
        chase(e, tx, ty, APPROACH_VMAX, APPROACH_ACC)
    else:  # 5
        if not e.dropped:
            e.dropped = True
            _make_bomb(state, b, e)
        ty -= LEAVE_LIFT
        tx = hx + LEAVE_AHEAD + (state.ballon_rand() & LEAVE_MASK)  # drawn every tick here
        e.s += trunc_div(e.s - APPROACH_END, 100) + APPROACH_GROW
        chase(e, tx, ty, LEAVE_VMAX, LEAVE_ACC)
    e.age += 1
    return True


# --- the bomb (§2.42.e) ---


def _make_bomb(state: GameState, b: Ballon, e: Balloon) -> Bomb:
    """``0x42997A``: at the balloon's integer position + (31, 11), vy 0, vx = the balloon's vx / 2
    from the end of the previous tick (before this tick's chase); sound ``0x44`` at the bomb."""
    bomb = Bomb(
        (e.x + BOMB_DX) << 16, (e.y + BOMB_DY) << 16, trunc_div(e.vx16, 2)
    )
    b.bombs.append(bomb)
    b.bombs_made += 1
    state.emit_sound(SND_BOMBDROP, (bomb.x, bomb.y))
    return bomb


def update_bomb(state: GameState, b: Ballon, bomb: Bomb) -> bool:
    """``0x429840``: vy += 0.125, then y16 += vy, x16 += vx; the floor probe
    ``0x413B90(plane, x, y, 4)``: explodes when ``f <= y and y - f < 8`` (a bomb deeper under a
    floor never does).  ``False`` = it exploded."""
    bomb.vy16 += BOMB_GRAVITY16
    bomb.y16 += bomb.vy16
    bomb.x16 += bomb.vx16
    bomb.age += 1
    x, y = bomb.x, bomb.y
    found = state.level.floor_at(x, y, BOMB_PROBE_ROWS)
    if found is None:
        return True
    f = found[0]
    if f <= y and y - f < BOMB_EXPLODE_BELOW:
        explode(state, b, x, f, bomb.vx16)
        return False
    return True


def explode(state: GameState, b: Ballon, x: int, y: int, vx16: int) -> Explosion:
    """``0x42FD40(self, 1)`` + ``0x414130`` + shake 6 (§2.42.e)."""
    art = state.level.ballon_art
    ex = Explosion(x, y, vx16)
    b.explosions.append(ex)
    b.explosions_made += 1
    state.emit_sound(SND_EXPLOSION, (x, y))
    left, top, right, bottom = art.zwei_box if art is not None else (-31, -44, 30, 2)
    apply_attack_sources(
        state, [("bomb", (x + left, y + top, x + right, y + bottom), vx16 / 65536)]
    )  # 0x414130: every 0x10000 entity in the box, not the hero
    state.shake = SHAKE
    b.debris.extend(make_debris(state, x, y))
    return ex


def make_debris(state: GameState, x: int, y: int) -> list[Debris]:
    """The eight harmless debris of ``0x42FD40`` around (x, y); shared with the ``Barrel``."""
    rand = state.ballon_debris_rand
    out: list[Debris] = []
    for i in range(DEBRIS_COUNT):  # [H] motion: see RULES_LINE
        rx, ry, rv = rand() & 31, rand() & 31, rand() & 63
        out.append(
            Debris(
                i & 1,
                (x + rx - DEBRIS_SPREAD) << 16,
                (y + ry - DEBRIS_SPREAD) << 16,
                (rx - 16) * 2048,
                -(0x10000 + rv * 4096),
            )
        )
    return out


def advance_explosion(ex: Explosion, clip: SpriteClip | None) -> bool:
    """``0x42FED0``: one update of an explosion that plays ``clip``; ``False`` = the clip ended."""
    ex.age += 1
    ex.pos += clip.rate if clip is not None else ZWEI_RATE
    poses = len(clip.poses) if clip is not None else ZWEI_POSES
    return ex.pos < poses * 256  # released when the clip ends


def advance_debris(d: Debris) -> bool:
    d.vy16 += DEBRIS_GRAVITY16
    d.x16 += d.vx16
    d.y16 += d.vy16
    d.pos += DEBRIS_RATES[d.kind]
    d.age += 1
    return d.age < DEBRIS_LIFE


# --- the pass ---


def step_ballons(state: GameState) -> None:
    """The entity pass: explosions, debris, balloons, bombs, then the spawner [H order]: a balloon
    first updates on the tick after its spawner made it, a bomb in its creation tick (§2.42.i: 45
    ticks to a floor 130 px down means 46 updates), an explosion from the next tick."""
    spawners = state.entities.ballons
    if not spawners:
        return
    tick = state.tick_count
    art = state.level.ballon_art
    zwei = art.zwei if art is not None else None
    for b in spawners:
        b.explosions = [ex for ex in b.explosions if advance_explosion(ex, zwei)]
        b.debris = [d for d in b.debris if advance_debris(d)]
        keep: list[Balloon] = []
        for e in b.balloons:
            if update_balloon(state, b, e) and not (
                tick % DESPAWN_PERIOD == BALLOON_CLASS
                and not _inside(state, e.x, e.y, MEGA_MARGINS[BALLOON_CLASS])
            ):
                keep.append(e)
        b.balloons = keep
        i = 0
        while i < len(b.bombs):  # a bomb made this tick updates now
            bomb = b.bombs[i]
            gone = not update_bomb(state, b, bomb) or (
                tick % DESPAWN_PERIOD == BOMB_CLASS
                and not _inside(state, bomb.x, bomb.y, MEGA_MARGINS[BOMB_CLASS])
            )
            if gone:
                b.bombs.pop(i)
            else:
                i += 1
    for b in spawners:
        if (
            tick % SPAWN_PERIOD == b.window  # [H] phase
            and not b.spawned
            and not b.flags & GENERATOR_SPAWNED_FLAG
            and _inside(state, b.place_x, b.place_y, MEGA_MARGINS[b.window])
        ):
            b.spawned, b.released = True, False
            b.cnt = 0  # a re-created spawner restarts at 0
        if b.spawned:
            update_spawner(state, b)
        if (
            b.spawned
            and b.window != 3
            and tick % DESPAWN_PERIOD == b.window  # [H] phase
            and not _inside(state, b.place_x, b.place_y, MEGA_MARGINS[b.window])
        ):
            b.spawned, b.released = False, True


def step_explosion_contact(state: GameState) -> None:
    """The explosion as a hurt source: flags ``0x20`` + ``0x200000`` for 10 hero ticks.  The
    contact loop's gates apply (a hurt hero is skipped) but **not** the SPIN/TUMB exemption
    (``0x200000``, §2.42.e).  Called right after :func:`contact.step_contact`."""
    spawners = state.entities.ballons
    if not spawners or not any(ex.hurting for b in spawners for ex in b.explosions):
        return
    if not hero_hurtable(state):
        return
    from .state import _feet, select_clip

    player = state.player
    feet = _feet(player)
    box = hero_box(select_clip(player)[0], player.facing)
    art = state.level.ballon_art
    zbox = art.zwei_box if art is not None else (-31, -44, 30, 2)
    for b in spawners:
        for ex in b.explosions:
            if ex.hurting and boxes_overlap(box, feet, zbox, (ex.x, ex.y)):
                effect = hurt_hero(state, feet, ex.x, (ex.x, ex.y), HURT_BY_EXPLOSION)
                b.hurts += 1
                state.contacts.append(
                    f"contact at tick {state.tick_count}: balloon bomb, effect {effect}"
                )
                return


# --- draw (§2.42.d: the depth rule) ---

#: Draw buckets: below the playfield tiles (depth 136), behind the hero (146-148), in front.
BELOW, BEHIND, FRONT = 0, 1, 2


def balloon_bucket(depth_index: int) -> int:
    """``0x416920``: an index >= 8 is plane depth - index (8 -> 136, below the tiles 144); an
    index < 8 adds the table [3, 4, 8, 10, 12, 14, 6, 2]: 7 -> 146, 0 -> 147, 1 -> 148 (behind the
    hero, 150), 2 -> 152, 3 -> 154 (in front)."""
    if depth_index >= 8:
        return BELOW
    return BEHIND if depth_index in (7, 0, 1) else FRONT


def scaled_layer(layer, per_mille: int):
    """``(indices, width, height, dx, dy)`` of a layer scaled by ``per_mille``/1000, nearest
    neighbour, about the entity's origin [H pivot]: offsets and size scale, floor division."""
    if per_mille == 1000:
        return layer.indices, layer.width, layer.height, layer.dx, layer.dy
    w = max(1, layer.width * per_mille // 1000)
    h = max(1, layer.height * per_mille // 1000)
    px = layer.indices

    def scale() -> tuple:
        rows = [
            min(layer.height - 1, j * 1000 // per_mille) * layer.width for j in range(h)
        ]
        cols = [min(layer.width - 1, i * 1000 // per_mille) for i in range(w)]
        return tuple(px[r + c] for r in rows for c in cols)

    # once per (art, size): a new tuple every frame would rebuild its stamp (and EPX) every frame
    out = derived(px, ("per-mille", per_mille, layer.width, layer.height), scale)
    return out, w, h, layer.dx * per_mille // 1000, layer.dy * per_mille // 1000


#: a layer whose ``flags & 7`` == 1 is skipped once ``+0x70`` has bit 2 (the drop; §2.52.b)
HELD_BOMB_MASK = 0x7


def _blit_scaled(
    fb, clip, pose: int, palettes, x: int, y: int, per_mille: int, dropped: bool = False
) -> None:
    if clip is None or not clip.poses or per_mille <= 0:
        return
    for layer in clip.poses[min(max(pose, 0), len(clip.poses) - 1)]:
        if dropped and layer.flags & HELD_BOMB_MASK == 1:  # 0x40C72A-0x40C740
            continue
        slot = clip.palette_slot if layer.palette_slot is None else layer.palette_slot
        indices, w, h, dx, dy = scaled_layer(layer, per_mille)
        fb.blit_sprite(indices, w, h, palettes(slot), x + dx, y + dy)


def draw_ballons(
    fb, state: GameState, palettes, cam_x: int, cam_y: int, bucket: int
) -> None:
    """The balloons / bombs / explosions / debris of one depth bucket; in ``BEHIND`` in the order
    146, 147, 148; in ``FRONT`` the hero's own 150 is already drawn: 152 then 154."""
    spawners = state.entities.ballons
    art = state.level.ballon_art
    if not spawners or art is None:
        return
    order = {BELOW: (8,), BEHIND: (7, 0, 1), FRONT: (2, 3)}[bucket]
    for b in spawners:
        for depth in order:
            for e in b.balloons:
                if depth == (8 if e.depth >= 8 else e.depth):
                    _blit_scaled(
                        fb,
                        art.ball,
                        0,
                        palettes,
                        e.x - cam_x,
                        e.y - cam_y,
                        e.s // 1000,
                        e.dropped,
                    )
            if depth == BOMB_DEPTH and bucket == BEHIND:
                for bomb in b.bombs:
                    _blit_scaled(
                        fb, art.bomb, 0, palettes, bomb.x - cam_x, bomb.y - cam_y, 1000
                    )
            if depth == EXPLOSION_DEPTH and bucket == FRONT:
                for ex in b.explosions:
                    _blit_scaled(
                        fb, art.zwei, ex.pos >> 8, palettes, ex.x - cam_x, ex.y - cam_y, 1000
                    )
                for d in b.debris:  # [H] depth: the explosion's
                    clip = art.deb[d.kind]
                    if clip is not None and clip.poses:
                        _blit_scaled(
                            fb,
                            clip,
                            (d.pos >> 8) % len(clip.poses),
                            palettes,
                            (d.x16 >> 16) - cam_x,
                            (d.y16 >> 16) - cam_y,
                            1000,
                        )


# --- report and snapshot ---


def ballon_report(state: GameState) -> str:
    """The ``ballon:`` block of the slice report; empty without a spawner."""
    spawners = state.entities.ballons
    if not spawners:
        return ""
    head = (
        f"ballon: {len(spawners)} placements, {sum(b.spawned for b in spawners)} awake, "
        f"{sum(b.made for b in spawners)} balloons, {sum(b.bombs_made for b in spawners)} bombs, "
        f"{sum(b.explosions_made for b in spawners)} explosions, "
        f"{sum(b.hurts for b in spawners)} hurts"
    )
    return "\n".join([head, f"  {RULES_LINE}"])


def capture_ballons(state: GameState) -> dict:
    return {
        "ballons": tuple(
            (
                int(b.spawned),
                int(b.released),
                b.cnt,
                b.made,
                b.bombs_made,
                b.explosions_made,
                b.hurts,
                tuple(
                    (e.x16, e.y16, e.vx16, e.vy16, e.s, e.depth, int(e.dropped), e.age)
                    for e in b.balloons
                ),
                tuple((m.x16, m.y16, m.vx16, m.vy16, m.age) for m in b.bombs),
                tuple((x.x, x.y, x.vx16, x.age, x.pos) for x in b.explosions),
                tuple(
                    (d.kind, d.x16, d.y16, d.vx16, d.vy16, d.pos, d.age) for d in b.debris
                ),
            )
            for b in state.entities.ballons
        ),
        "ballon_rngs": (
            getattr(state.ballon_rand, "state", BALLON_SEED),
            getattr(state.ballon_debris_rand, "state", DEBRIS_SEED),
        ),
    }


def restore_ballons(state: GameState, snapshot: Snapshot) -> None:
    ents = state.entities
    ents.ballons = new_ballons(state.level)
    if snapshot.ballon_rngs:
        state.ballon_rand = MsvcRand(snapshot.ballon_rngs[0])
        state.ballon_debris_rand = MsvcRand(snapshot.ballon_rngs[1])
    else:
        state.ballon_rand = MsvcRand(BALLON_SEED)
        state.ballon_debris_rand = MsvcRand(DEBRIS_SEED)
    if len(snapshot.ballons) != len(ents.ballons):
        return
    for b, d in zip(ents.ballons, snapshot.ballons):
        b.spawned, b.released = bool(d[0]), bool(d[1])
        b.cnt, b.made, b.bombs_made, b.explosions_made, b.hurts = d[2:7]
        b.balloons = [
            Balloon(c[0], c[1], c[2], c[3], c[4], c[5], bool(c[6]), c[7]) for c in d[7]
        ]
        b.bombs = [Bomb(*c) for c in d[8]]
        b.explosions = [Explosion(*c) for c in d[9]]
        b.debris = [Debris(*c) for c in d[10]]
