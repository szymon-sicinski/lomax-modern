"""The ``Thief`` (FL50): chase, lunge, cling and the coin drain.

Implements ``docs/file-formats.md`` §2.30 (handler ``0x4249D0``, ground update ``0x424B70``,
cling update ``0x424A30``, cling draw ``0x424B40``).  [V] unless tagged.  It is never killed,
gives no reward and does no damage; the coins it takes are flung out as ordinary coins.

Positions and velocities are 16.16 integers; y grows downward.  No random number is drawn.

The stored ``WALK``/``JUMP``/``GRAB`` art faces -x (keyframe flag ``0x08``, §2.30.i).

One deliberate departure from the exe (§2.30.j, maintainer 2026-12-28): a Thief that has been on
screen and is then released never appears again until the level is rebuilt.  The original clears
the placement's spawned bit (``0x412C2E``) and creates him again.

[H] choices of this engine (not read from the exe): the hit box (:data:`THIEF_BOX`, §2.30.h c);
the engine has one gameplay plane, so the near test's plane check always passes.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from ..renderer import derived
from .attack import attack_sources
from .contact import boxes_overlap
from .enemies import _landing_probe, look_ahead_turns
from .entities import (
    FLOOR_KIND_STEEP,
    HENCH_DESPAWN_MARGIN,
    HENCH_DESPAWN_PERIOD,
    HENCH_DESPAWN_PHASE_TICK,
    HENCH_SPAWN_MARGIN,
    HENCH_SPAWN_PERIOD,
    HENCH_SPAWN_PHASE_TICK,
    PROBE_ROWS,
    VIEW_H,
    VIEW_W,
)
from .lemming import POOL_SLOTS, pool_used
from .level import GENERATOR_SPAWNED_FLAG
from .moneybag import COIN_DELAY_TICKS, Coin
from .planelife import FAR

if TYPE_CHECKING:
    from ..renderer import Framebuffer
    from .level import Level
    from .state import GameState, Snapshot

ONE = 0x10000
SND_THIEF_JUMP = 0x1D  # 0x424CD0

NEAR_RADIUS = 100  # 0x424C1F-0x424C37: 100 while not near,
NEAR_RADIUS_HELD = 160  # 160 while near
CHASE_SPEED16 = 2 * ONE
CHASE_STEP16 = 0x1000  # 1/16 per tick
AIR_STEP16 = 0x400  # 1/64 per tick
GRAVITY16 = 0x4000
RATE_DIVISOR = 0x600
RATE_FLOOR = 32
LEDGE_PERIOD_MASK = 0xF  # global tick counter 0x52C564
LEDGE_COLUMNS = 3
EVADE_TICKS = 40
LUNGE_DY_LIMIT = 10
LUNGE_DX_LIMIT = 32
LUNGE_VY16 = 3 * ONE
LUNGE_COOLDOWN = 20
GRAB_DX = 4
GRAB_DY_OFFSET = 10
GRAB_DY = 8
HOLD_TICKS = 30
COIN_BUDGET = 10
STEAL_PERIOD = 16  # one coin on every tick of the global counter with (tick % 16) == 0
COIN_DY = -16
RELEASE_VY16 = -4 * ONE
RELEASE_VX16 = 3 * ONE
KNOCK_VX16 = 5 * ONE // 2
KNOCK_VY16 = -4 * ONE
PIT_BELOW_PLANE = 0x118  # 0x424BB5: below plane +0x32 (= height - 240)
PLANE_VIEW_H = 240
COIN_SOURCE = "thief"
THIEF_BOX = (-12, -32, 12, 0)  # [H] the NMY record's box words are not read
SEEN_BOX = (-34, -56, 34, 0)  # [derived] widest, highest keyframe (§2.30.a)

#: ``0x4645E8`` as the thief reads it (vy has 0x8000 subtracted, §2.30.e), 16.16.
THIEF_COIN_VELOCITIES16 = tuple(
    (round(vx * ONE), round(vy * ONE))
    for vx, vy in (
        (1.375, -5.6875),
        (-0.4375, -5.5),
        (1.125, -5.875),
        (-1.0, -6.0),
        (0.5625, -5.4375),
        (-1.1875, -5.75),
        (0.875, -6.125),
        (-1.4375, -5.625),
    )
)

CLIP_STAY, CLIP_WALK, CLIP_JUMP, CLIP_GRAB = "STAY", "WALK", "JUMP", "GRAB"
#: ``NMY`` clip rates [M] §2.30.a, used when the level resolved no clip (JUMP has one pose).
CLIP_RATES = {CLIP_STAY: 51, CLIP_WALK: 64, CLIP_JUMP: 0, CLIP_GRAB: 25}


@dataclass
class Thief:
    """One ``Thief`` placement and its live state (§2.30.b)."""

    index: int
    gnmy_index: int
    place_x: int
    place_y: int
    static_fallback: bool = False  # flag 0x2000: waits for its Generator
    spawned: bool = False
    released: bool = False  # by the despawn window; respawns only if never seen
    removed: bool = False  # by the pit; never respawns
    x: int = 0
    y: int = 0
    x16: int = 0
    y16: int = 0
    vx16: int = 0
    vy16: int = 0
    facing_left: bool = False  # +0x58 bit 8
    clip: str = CLIP_STAY
    pos: int = 0  # 8.8 pose position
    rate: int = CLIP_RATES[CLIP_STAY]  # +0x68
    near: bool = False  # +0x80
    evade_vx16: int = 0  # +0x84
    evade: int = 0  # +0x88
    lunge: bool = False  # +0x8C
    cooldown: int = 0  # +0x90
    hittable: bool = True  # +0x58 bit 0x10000
    hit_vx16: int = 0  # +0x54, written by a hero overlap only (0x413F43)
    clinging: bool = False  # update == 0x424A30
    cursor: int = 0  # +0x94
    hold: int = 0  # +0x98
    budget: int = 0  # +0xA4
    grab_tick: int = -1
    seen: bool = False  # has been on screen (kept last: older snapshots are shorter)

    @property
    def gone(self) -> bool:
        """Never to appear again before the level is rebuilt (§2.30.j)."""
        return self.removed or (self.released and self.seen)


#: The mutable fields, in snapshot order.
STATE_FIELDS = tuple(Thief.__dataclass_fields__)[4:]


def new_thieves(level: Level) -> list[Thief]:
    """One unspawned :class:`Thief` per ``Thief`` placement, in order."""
    out: list[Thief] = []
    for gnmy_index, entry in enumerate(level.gnmy):
        if (entry.name or "")[:4] != "Thie":
            continue
        out.append(
            Thief(
                index=len(out),
                gnmy_index=gnmy_index,
                place_x=entry.x,
                place_y=entry.y,
                static_fallback=bool(entry.flags & GENERATOR_SPAWNED_FLAG),
                x=entry.x,
                y=entry.y,
            )
        )
    return out


def init_thief(t: Thief) -> None:
    """The init ``0x4249D0``, run at every (re)spawn from the placement."""
    fresh = Thief(t.index, t.gnmy_index, t.place_x, t.place_y)
    for name in STATE_FIELDS:
        setattr(t, name, getattr(fresh, name))
    t.x, t.y = t.place_x, t.place_y
    t.x16, t.y16 = t.x << 16, t.y << 16
    t.spawned = True


def generate_thief(state: GameState, gnmy_index: int) -> None:
    """A Generator fired on placement ``gnmy_index``."""
    for t in state.entities.thieves:
        if t.gnmy_index == gnmy_index and not t.gone:
            init_thief(t)


def _set_clip(level: Level, t: Thief, clip: str) -> bool:
    """Set-if-different (``0x416110``); ``True`` when it changed the clip."""
    if t.clip == clip:
        return False
    found = getattr(level, "thief_clips", {}).get(clip)
    t.clip, t.pos = clip, 0
    t.rate = found.rate if found is not None else CLIP_RATES[clip]
    return True


def _approach(value: int, target: int, step: int) -> int:
    """``0x413A80``."""
    if value < target:
        return min(value + step, target)
    return max(value - step, target)


def _hero_feet(state: GameState) -> tuple[int, int]:
    from .state import _feet

    return _feet(state.player)


def is_near(x: int, y: int, hero_x: int, hero_y: int, r: int) -> bool:
    """``0x414770(self, r)`` without the plane and pad gates."""
    return abs(x - hero_x) < r and abs((y - r // 5) - hero_y) < r // 2


def _check_hit(state: GameState, t: Thief) -> None:
    """``0x413E40``: knock away only (no kill, reward or sound)."""
    player = state.player
    if not t.hittable or state.complete or state.death_timer > 0:
        return
    if not (player.spin_active or player.tumb_active or state.projectile is not None):
        return
    from .state import capture

    for source, box, _hitter_vx in attack_sources(capture(state)):
        if not boxes_overlap(box, (0, 0), THIEF_BOX, (t.x, t.y)):
            continue
        state.helmet_marked |= source == "helmet"
        if source != "helmet":
            t.hit_vx16 = int(player.vx * ONE)
        t.vy16 = KNOCK_VY16
        t.vx16 = KNOCK_VX16 if t.hit_vx16 > 0 else -KNOCK_VX16
        t.lunge = False
        t.cooldown = LUNGE_COOLDOWN
        t.hittable = False
        return


def _step_free(state: GameState, t: Thief) -> None:
    """The ground update ``0x424B70``, in the order of §2.30.c."""
    level = state.level
    t.pos += t.rate
    t.x16 += t.vx16
    t.y16 += t.vy16
    if t.evade > 0:
        t.evade -= 1
    t.x, t.y = t.x16 >> 16, t.y16 >> 16
    if t.y > level.height_px - PLANE_VIEW_H + PIT_BELOW_PLANE:
        t.spawned, t.removed = False, True
        return
    _check_hit(state, t)
    hero_x, hero_y = _hero_feet(state)
    near = not state.player.on_pad and is_near(
        t.x, t.y, hero_x, hero_y, NEAR_RADIUS_HELD if t.near else NEAR_RADIUS
    )
    if near and not t.near:
        state.thief_log.append(f"thief: noticed at tick {state.tick_count}")
    t.near = near
    landed = _landing_probe(level, t)  # type: ignore[arg-type]
    if not near and t.vx16 == 0 and t.vy16 == 0 and landed == 1:
        _set_clip(level, t, CLIP_STAY)
        t.evade = 0
    elif landed == 0:
        _step_air(state, t, hero_x, hero_y)
    else:
        _step_ground(state, t, landed, hero_x, hero_y)
    if t.vx16 > 0:  # 0x414750
        t.facing_left = False
    elif t.vx16 < 0:
        t.facing_left = True


def _step_air(state: GameState, t: Thief, hero_x: int, hero_y: int) -> None:
    t.vx16 = _approach(t.vx16, 0, AIR_STEP16)
    t.vy16 += GRAVITY16
    if _set_clip(state.level, t, CLIP_JUMP):
        state.emit_sound(SND_THIEF_JUMP, (t.x, t.y))
    if (
        t.lunge
        and not state.hurt_immune  # 0x59F174 (§2.38.b/c)
        and abs(t.x - hero_x) <= GRAB_DX
        and abs(t.y - hero_y + GRAB_DY_OFFSET) <= GRAB_DY
    ):
        _set_clip(state.level, t, CLIP_GRAB)
        t.cursor = t.x ^ t.y
        t.hittable = False
        t.lunge = False
        t.clinging = True
        t.hold, t.budget = HOLD_TICKS, COIN_BUDGET
        t.grab_tick = state.tick_count
        state.thief_log.append(f"thief: clung at tick {t.grab_tick}")


def _step_ground(
    state: GameState, t: Thief, landed: int, hero_x: int, hero_y: int
) -> None:
    level = state.level
    t.hittable = True
    if landed == FLOOR_KIND_STEEP:
        _set_clip(level, t, CLIP_WALK)
        found = level.floor_probe(t.x, t.y, PROBE_ROWS)
        rising_right = found is not None and found[2]  # 0x52C5A4
        t.vx16 = -CHASE_SPEED16 if rising_right else CHASE_SPEED16
        return
    if t.cooldown > 0:
        t.cooldown -= 1
    t.lunge = False
    if t.evade:
        target = t.evade_vx16
    elif not t.near:
        target = 0
    else:
        target = -CHASE_SPEED16 if t.x > hero_x else CHASE_SPEED16
    t.vx16 = _approach(t.vx16, target, CHASE_STEP16)
    ledge_tick = state.tick_count & LEDGE_PERIOD_MASK == 0
    if ledge_tick and look_ahead_turns(level, t, LEDGE_COLUMNS):  # type: ignore[arg-type]
        t.evade = EVADE_TICKS
        t.evade_vx16 = CHASE_SPEED16 if t.facing_left else -CHASE_SPEED16
    _set_clip(level, t, CLIP_WALK)
    t.rate = max(RATE_FLOOR, abs(t.vx16) // RATE_DIVISOR)
    dx = hero_x - t.x
    ahead = (t.vx16 < 0 and -LUNGE_DX_LIMIT < dx < 0) or (
        t.vx16 > 0 and 0 < dx < LUNGE_DX_LIMIT
    )
    if (
        ahead
        and abs(hero_y - t.y) < LUNGE_DY_LIMIT
        and t.cooldown == 0
        and state.hurt_timer == 0
        and state.death_timer == 0
    ):
        t.vx16 = CHASE_SPEED16 if t.vx16 > 0 else -CHASE_SPEED16
        t.vy16 -= LUNGE_VY16
        t.lunge = True
        t.cooldown = LUNGE_COOLDOWN
        state.thief_log.append(f"thief: lunge at tick {state.tick_count}")


def _release_cause(state: GameState, t: Thief) -> str | None:
    """The tests of ``0x424A50``-``0x424AA8``, in order."""
    player = state.player
    if t.budget == 0:
        return "budget"
    if state.hurt_timer != 0:
        return "hurt"
    if state.death_timer != 0:
        return "dying"
    if player.spin_air or player.spin_ground != 0:
        return "spin"
    if player.on_pad:
        return "pad"
    if state.coins == 0 and t.hold == 0:
        return "empty"
    return None


def _step_cling(state: GameState, t: Thief) -> None:
    """The cling update ``0x424A30``."""
    if t.hold > 0:
        t.hold -= 1
    t.pos += t.rate
    cause = _release_cause(state, t)
    if cause is not None:
        t.clinging = False
        t.vy16 = RELEASE_VY16
        t.vx16 = RELEASE_VX16 if state.player.vx > 0 else -RELEASE_VX16
        state.thief_log.append(f"thief: released at tick {state.tick_count} by {cause}")
        return
    if state.coins == 0 or state.tick_count % STEAL_PERIOD != 0:
        return
    if pool_used(state) >= POOL_SLOTS:
        return  # no entity: nothing is taken
    t.cursor += 1
    vx16, vy16 = THIEF_COIN_VELOCITIES16[t.cursor & 7]
    state.entities.coins.append(
        Coin(
            t.x16,
            t.y16 + (COIN_DY << 16),
            vx16,
            vy16,
            COIN_DELAY_TICKS,
            source=COIN_SOURCE,
        )
    )
    before = state.coins
    state.coins -= 1
    t.budget -= 1
    state.thief_log.append(
        f"thief: coin flung at tick {state.tick_count} "
        f"(coins {before} -> {state.coins})"
    )


def _on_screen(state: GameState, t: Thief) -> bool:
    """Whether the player can see ``t``; a smaller zoom plane shows more than its camera box."""
    if state.sight == FAR:
        return True
    cam = state.camera
    view = (0, 0, state.view_w, VIEW_H)
    return boxes_overlap(view, (cam.cam_x, cam.cam_y), SEEN_BOX, (t.x, t.y))


def step_thieves(state: GameState) -> None:
    """Spawn -> update -> despawn for one tick (wake rule of §2.13.f)."""
    thieves = state.entities.thieves
    if state.game_over or not thieves:
        return
    tick, cam = state.tick_count, state.camera
    cx, cy = cam.cam_x, cam.cam_y
    if tick % HENCH_SPAWN_PERIOD == HENCH_SPAWN_PHASE_TICK:
        mx, my = HENCH_SPAWN_MARGIN
        for t in thieves:
            if t.spawned or t.static_fallback or t.gone:
                continue
            if (
                cx - mx <= t.place_x <= cx + state.view_w + mx
                and cy - my <= t.place_y <= cy + VIEW_H + my
            ):
                init_thief(t)
    for t in thieves:
        if t.spawned:
            (_step_cling if t.clinging else _step_free)(state, t)
            t.seen = t.seen or (t.spawned and (t.clinging or _on_screen(state, t)))
    if tick % HENCH_DESPAWN_PERIOD == HENCH_DESPAWN_PHASE_TICK:
        mx, my = HENCH_DESPAWN_MARGIN
        for t in thieves:
            if (
                t.spawned
                and not t.clinging
                and not (
                    cx - mx <= t.x <= cx + state.view_w + mx
                    and cy - my <= t.y <= cy + VIEW_H + my
                )
            ):
                t.spawned, t.released = False, True


def follow_hero(state: GameState) -> None:
    """The position write of the cling draw ``0x424B40``, once per tick after the hero."""
    for t in state.entities.thieves:
        if t.spawned and t.clinging:
            t.x, t.y = _hero_feet(state)
            t.x16 = (t.x << 16) | (t.x16 & 0xFFFF)
            t.y16 = (t.y << 16) | (t.y16 & 0xFFFF)


def thief_report(state: GameState) -> str:
    """The ``thief:`` event lines of the slice report ("" without events)."""
    return "\n".join(state.thief_log)


# --- snapshot -----------------------------------------------------------------


def capture_thieves(state: GameState) -> dict:
    return {
        "thieves": tuple(
            tuple(getattr(t, name) for name in STATE_FIELDS)
            for t in state.entities.thieves
        ),
        "thief_log": tuple(state.thief_log),
    }


def restore_thieves(state: GameState, snapshot: Snapshot) -> None:
    """Rebuild from the level, then apply the snapshot (empty = fresh, old saves)."""
    thieves = new_thieves(state.level)
    if len(snapshot.thieves) == len(thieves):
        for t, data in zip(thieves, snapshot.thieves):
            for name, value in zip(STATE_FIELDS, data):
                setattr(t, name, value)
    state.entities.thieves = thieves
    state.thief_log = list(snapshot.thief_log)


# --- drawing ------------------------------------------------------------------


def thief_draw_sprites(level: Level, sprites):
    """``sprites`` without the static ``STAY`` placements the live draw replaces."""
    if not level.thief_clips:
        return sprites
    return [sp for sp in sprites if (sp.entry.name or "")[:4] != "Thie"]


def _mirrored(indices, width: int, height: int):
    return derived(
        indices,
        ("rows reversed", width, height),
        lambda: tuple(
            p
            for row in range(height)
            for p in reversed(indices[row * width : (row + 1) * width])
        ),
    )


def _draw(fb: Framebuffer, level, t: Thief, palettes, x: int, y: int) -> None:
    """One pose on the origin ``(x, y)``.

    A layer is mirrored when the actor's mirror bit and the layer's ``flip`` differ
    (§2.6.2): the unmirrored ``WALK``/``JUMP``/``GRAB`` art faces -x, so it is drawn
    raw when facing left and mirrored when facing right.
    """
    clip = level.thief_clips.get(t.clip)
    if clip is None or not clip.poses:
        return
    for layer in clip.poses[(t.pos >> 8) % len(clip.poses)]:
        indices, dx = layer.indices, layer.dx
        if t.facing_left != layer.flip:  # XOR; mirrored about the origin column
            w = layer.width
            indices = _mirrored(indices, w, layer.height)
            dx = 1 - w - dx
        slot = layer.palette_slot
        fb.blit_sprite(
            indices,
            layer.width,
            layer.height,
            palettes(clip.palette_slot if slot is None else slot),
            x + dx,
            y + layer.dy,
        )


def draw_thieves(fb, level, state: GameState, palettes, cam_x: int, cam_y: int) -> None:
    """Free thieves (depth index 2)."""
    for t in state.entities.thieves:
        if t.spawned and not t.clinging:
            _draw(fb, level, t, palettes, t.x - cam_x, t.y - cam_y)


def draw_clinging_thieves(
    fb, level, state: GameState, palettes, origin: tuple[int, int], cam_x, cam_y
) -> None:
    """Clinging thieves (depth key 1000) on ``origin``, the hero's drawn feet origin."""
    for t in state.entities.thieves:
        if t.spawned and t.clinging:
            _draw(fb, level, t, palettes, origin[0] - cam_x, origin[1] - cam_y)
