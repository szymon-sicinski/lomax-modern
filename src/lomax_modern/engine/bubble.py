"""Weapon selection 4 — the bubble platform: spawn, update, tilted surface, pop (S0-20 part B).

``docs/file-formats.md`` §2.45.e-i.  Spawner ``0x428550``, update ``0x428640``, callback
``0x4285F0``, landing probe ``0x414450``, debris ``0x430690``.  The bubble is a
:class:`~lomax_modern.engine.platforms.Platform` family; the hero's own use is
:mod:`lomax_modern.engine.bui1`.

Tags: [V] read/emulated (§2.45), [H] a guess, listed in :data:`RULES_LINE`.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from .boom import spawn_pieces, trunc_div, update_pieces
from .entities import VIEW_H
from .platforms import Family, ObjectSupport, Platform, claim, register_family

if TYPE_CHECKING:
    from .state import GameState, Snapshot

#: [V] the clip box of ``BUI2`` (all four poses): (left, top, right, bottom).
BOX = (-25, -2, 21, 5)
#: [V] ``0x428583``-``0x42859E``: x ± 25 by the facing, y - 20.
SPAWN_DX = 25
SPAWN_DY = -20
LIFE = 600  # [V] ``+0x84``
CLASS_LIVE = 3  # [V] never window-despawned
CLASS_DEAD = 0  # [V] set at expiry
CLIP_RATE = 33  # [V] ``BUI2``, 4 poses
CLIP_POSES = 4
BOB_VY16 = 0x4000  # [V] ±0.25
BOB_BIT = 0x20
EXPIRY_G16 = 0x1000  # [V] vy += 0.0625 per tick after the life ran out
#: [V] ``0x4285F0``: the tilt table indexed by the pose, divided by 150 (C ``idiv``).
TILT = (0, -32, -64, -32)
TILT_DIV = 150
#: [V] ``0x414450``: a floor more than 7 px above the centre is ignored.
POP_BAND = 7
NO_FLOOR = 20000
PROBE_ROWS = 4
SND_POP = 0x36  # [V] ``WOODBNC1`` 200/180, positional at the bubble
#: [V] ``Hero`` ``BOOM`` pose 0 (chunk 124): (dx, dy) of the 3 keyframes; scale ``0xE00`` = 3584.
DEBRIS_OFFSETS = ((-6, -6), (-12, -10), (-20, -11))
DEBRIS_VY_MUL = 3584
DEBRIS_BLOCKS = 32  # [V] the debris pool
#: [V] the debris leaves the game once no piece is within this margin of the view (§2.29.a).
DEBRIS_MARGIN = 32
#: [V] class-0 despawn: every third tick, outside the 80 px margin window (§2.13.f).
DESPAWN_PERIOD = 3
DESPAWN_MARGIN = 80

RULES_LINE = (
    "bubble rules [V §2.45.e-h]: made at the hero's BUI1 position 0x480 at (x ± 25 by the facing "
    "flag, y - 20) from the hero's position before this tick's move, class 3, flag 0x80000, life "
    "600, clip BUI2 (33/tick, 4 poses); update = clip, life, bob (vy ∓0.25 by counter & 0x20) or "
    "expiry (class 0, vy += 0x1000), claim with the tilt table, landing probe; surface = y - 2 + "
    "trunc(T[pose] * relx / 150); pop = vy >= 0, floor F <= y, y - F <= 7, sound 0x36 and 3 debris "
    "pieces (scale 3584); frozen while paused or the wheel is open; "
    "[H]: the first update is the next tick, the despawn phase is tick % 3 == 0, the debris "
    "uses the engine's own LCG (boom_rand) and counts one pool slot per burst and per bubble, "
    "a probe return of 0 for vy == 0 follows the same band rule, the bubble's rider keeps the "
    "claim of the tick the bubble popped (platform list is rebuilt after it)"
)


@dataclass
class Bubble(Platform):
    """One bubble: ``pos`` = the clip's position word, ``life`` = ``+0x84``, ``bob`` = ``+0x80``."""

    box: tuple[int, int, int, int] = BOX
    pos: int = 0
    life: int = LIFE
    bob: int = 0
    cls: int = CLASS_LIVE

    @property
    def pose(self) -> int:
        return min(self.pos >> 8, CLIP_POSES - 1)


def cb(platform: Bubble, relx: int) -> int:
    """``0x4285F0``: ``trunc(T[pose] * relx / 150)`` (C truncation, not floor)."""
    return trunc_div(TILT[platform.pose] * relx, TILT_DIV)


def floor_at(state: GameState, x: int, y: int) -> int:
    """``0x413B90(plane, x, y, 4)``: the floor's y, ``20000`` when none (the pot icon's call)."""
    found = state.level.floor_probe(x, y, PROBE_ROWS)
    return NO_FLOOR if found is None else found[0]


def pops(vy16: int, y: int, floor: int) -> bool:
    """``0x414450``'s return: only ``vy >= 0``, a floor at or above the centre within 7 px."""
    return vy16 >= 0 and floor <= y and y - floor <= POP_BAND


def spawn_bubble(state: GameState, hero_x: int, hero_y: int, facing_left: bool) -> bool:
    """``0x428550``; ``False`` (no bubble, the charge stays spent) when the pool is full."""
    from .lemming import POOL_SLOTS, pool_used

    if pool_used(state) >= POOL_SLOTS:
        return False
    x = hero_x - SPAWN_DX if facing_left else hero_x + SPAWN_DX
    state.bubbles.append(Bubble(x16=x << 16, y16=(hero_y + SPAWN_DY) << 16))
    return True


def _advance_clip(b: Bubble) -> None:
    """``0x4161B0``: position += 33, loops at pose 4 keeping the low byte."""
    b.pos += CLIP_RATE
    if b.pos >> 8 >= CLIP_POSES:
        b.pos -= CLIP_POSES << 8


def _inside_window(state: GameState, x: int, y: int) -> bool:
    cam = state.camera
    return (
        cam.cam_x - DESPAWN_MARGIN <= x <= cam.cam_x + state.view_w + DESPAWN_MARGIN
        and cam.cam_y - DESPAWN_MARGIN <= y <= cam.cam_y + VIEW_H + DESPAWN_MARGIN
    )


def _pop(state: GameState, b: Bubble, floor: int) -> None:
    """The landing's effects: sound ``0x36``, then the debris (``0x430690``)."""
    b.y16 = floor << 16
    b.vy16 = 0
    state.emit_sound(SND_POP, (b.x, b.y))
    if len(state.bubble_bursts) >= DEBRIS_BLOCKS:  # the 32-block pool is empty: no pieces
        return
    state.bubble_bursts.append(
        spawn_pieces(b.x, b.y, 0, state.boom_rand, DEBRIS_OFFSETS, DEBRIS_VY_MUL)
    )


def update_bubble(state: GameState, support: ObjectSupport, b: Bubble) -> bool:
    """One update (§2.45.f); ``False`` when the bubble is gone (popped or despawned)."""
    _advance_clip(b)  # 1
    if b.life > 0:  # 2
        b.life -= 1
    if b.life > 0:  # 3a
        b.bob += 1
        b.vy16 = -BOB_VY16 if not b.bob & BOB_BIT else BOB_VY16
    else:  # 3b
        b.cls = CLASS_DEAD
        b.vy16 += EXPIRY_G16
    claim(support, state, b, cb)  # 4: y16 += vy
    if b.vy16 < 0:  # 5: ``0x414450``: no probe while rising
        b.vy16 |= 1
    else:
        floor = floor_at(state, b.x, b.y)
        if pops(b.vy16, b.y, floor):
            _pop(state, b, floor)
            return False
    if b.cls == CLASS_DEAD and state.tick_count % DESPAWN_PERIOD == 0:
        return _inside_window(state, b.x, b.y)  # released silently (§2.13.f)
    return True


def _debris_alive(state: GameState, pieces: list[list[int]]) -> bool:
    cam = state.camera
    return any(
        -DEBRIS_MARGIN <= (p[0] >> 16) - cam.cam_x <= state.view_w + DEBRIS_MARGIN
        and -DEBRIS_MARGIN <= (p[1] >> 16) - cam.cam_y <= VIEW_H + DEBRIS_MARGIN
        for p in pieces
    )


def step_bubbles(state: GameState, support: ObjectSupport) -> None:
    """The family's step: debris first (a burst made on tick K first updates on K + 1), then the
    bubbles in slot order.  Frozen while paused or while the wheel is open (§2.45.g)."""
    if state.paused or state.wheel is not None:
        return
    keep_bursts = []
    for pieces in state.bubble_bursts:
        update_pieces(pieces)
        if _debris_alive(state, pieces):
            keep_bursts.append(pieces)
    state.bubble_bursts = keep_bursts
    state.bubbles = [b for b in state.bubbles if update_bubble(state, support, b)]


def register() -> None:
    """Registered last (the bubble's slot is after every placement-spawned platform, §2.45.g)."""
    register_family(Family("bubble", step_bubbles, lambda state: state.bubbles))


# --- draw (§2.45.i) ----------------------------------------------------------------------------


def _blit(fb, clip, pose: int, palette, x: int, y: int) -> None:
    for layer in clip.poses[pose % len(clip.poses)]:
        slot = layer.palette_slot if layer.palette_slot is not None else clip.palette_slot
        fb.blit_sprite(
            layer.indices,
            layer.width,
            layer.height,
            palette(slot) if callable(palette) else palette,
            x + layer.dx,
            y + layer.dy,
        )


def draw_bubbles(fb, level, state: GameState, palette, cam_x: int, cam_y: int) -> None:
    """The bubble (never mirrored) and its debris, each layer through its own chunk's slot."""
    clip = level.bubble_clip
    if clip is not None and clip.poses:
        for b in state.bubbles:
            _blit(fb, clip, b.pose, palette, b.x - cam_x, b.y - cam_y)
    clip = level.bubble_boom_clip
    if clip is not None and clip.poses:
        for pieces in state.bubble_bursts:
            for i, p in enumerate(pieces):  # piece i = keyframe i, the offset is in the start
                for lay in clip.poses[i % len(clip.poses)]:  # no layer offset (already in p)
                    slot = lay.palette_slot if lay.palette_slot is not None else clip.palette_slot
                    pal = palette(slot) if callable(palette) else palette
                    fb.blit_sprite(
                        lay.indices, lay.width, lay.height, pal,
                        (p[0] >> 16) - cam_x, (p[1] >> 16) - cam_y,
                    )


# --- snapshot ----------------------------------------------------------------------------------


def capture_bubbles(state: GameState) -> dict:
    return {
        "bubbles": tuple(
            (b.x16, b.y16, b.vx16, b.vy16, b.pos, b.life, b.bob, b.cls) for b in state.bubbles
        ),
        "bubble_bursts": tuple(tuple(tuple(p) for p in pieces) for pieces in state.bubble_bursts),
    }


def restore_bubbles(state: GameState, snapshot: Snapshot) -> None:
    state.bubbles = [
        Bubble(x16=d[0], y16=d[1], vx16=d[2], vy16=d[3], pos=d[4], life=d[5], bob=d[6], cls=d[7])
        for d in snapshot.bubbles
    ]
    state.bubble_bursts = [[[int(v) for v in p] for p in pieces] for pieces in snapshot.bubble_bursts]
