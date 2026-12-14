"""The flying contents of an opened pot (FL40): the ``HELM`` and ``UP`` items.

Implements ``docs/file-formats.md`` §2.25.c.  Coins are the :class:`moneybag.Coin` entity.
Grades: [V] exe, [H] hypothesis (the item's pick-up box, the ``UP`` wobble turn-around and
its despawn are not read).
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from .contact import boxes_overlap, hero_box
from .entities import MAX_LIVES, PROBE_ROWS
from .moneybag import (
    COIN_BOUNCE_BAND_PX,
    COIN_BOUNCE_VY16,
    COIN_CAP16,
    COIN_DELAY_TICKS,
    COIN_GRAVITY16,
    DESPAWN_PHASE,
    _outside,
    wall_blocked,
)
from .sound import SND_1UP, SND_FANFARE, SND_ITEMBNCE
from .sparkle import SparkleTrail

if TYPE_CHECKING:
    from .state import GameState, Snapshot

HELM, UP = 0, 1
ITEM_DY = -16  # [V] y := pot y - 16
HELM_CLIP_DY = -23  # [V] +0x7C := pot y - 23: clipped to the pot's mouth until vy > 0
HELM_VX16 = 0x14000  # [V] +-1.25
HELM_VY16 = -0x58000  # [V] -5.5
UP_VY16 = -0x8000  # [V] -0.5
UP_WOBBLE = 0x8000  # [V] +-0.5
UP_WOBBLE_STEP = 0x800  # [V] steps of 0x800
ITEM_BOX = (-8, -16, 8, 0)  # [H] pick-up box relative to the item origin
HELM_RATE = 122  # [M] clip HELM rate
#: [H] centre the ring on the helmet sprite (the helmet's rows span y-18..y-1); read from
#: the recording's visual only, not from 0x42E7E0.
STAR_RING_DY = -9
NO_CLIP = -(1 << 30)


@dataclass
class PotItem:
    kind: int
    x16: int
    y16: int
    vx16: int
    vy16: int
    delay: int = COIN_DELAY_TICKS
    #: World y below which rows are not drawn; ``NO_CLIP`` once removed (vy > 0).
    clip_y: int = NO_CLIP
    age: int = 0
    wobble_dir: int = 1
    #: A dropped spare helmet: drawn with the ``Items`` ``STAR`` ring (FL79).
    star: bool = False
    #: FL83 (§2.37.d): the coin's ``TAIL`` emitter; ``None`` on a dropped spare helmet.
    trail: SparkleTrail | None = None

    @property
    def x(self) -> int:
        return self.x16 >> 16

    @property
    def y(self) -> int:
        return self.y16 >> 16


def spawn_item(state: GameState, pot, kind: int) -> PotItem | None:
    """``0x42C3C3`` (HELM) / the ``UP`` branch; ``None`` when the shared pool is full [H]."""
    from .lemming import POOL_SLOTS, pool_used

    if pool_used(state) >= POOL_SLOTS:
        return None
    y16 = (pot.y + ITEM_DY) << 16
    if kind == HELM:
        vx = HELM_VX16 if state.player.vx >= 0 else -HELM_VX16
        item = PotItem(
            HELM,
            pot.x << 16,
            y16,
            vx,
            HELM_VY16,
            clip_y=pot.y + HELM_CLIP_DY,
            trail=SparkleTrail(),
        )
    else:
        item = PotItem(UP, pot.x << 16, y16, 0, UP_VY16, trail=SparkleTrail())
    state.entities.pot_items.append(item)
    return item


def drop_spare(state: GameState) -> bool:
    """FL79 (``0x42E690``): the spare key drops the spare helmet at camera + (view_w // 2, 40).

    ``False`` (nothing changes) without a spare, during a death, without a camera, or when
    the shared pool is full [H] (the spare is kept).
    """
    from .lemming import POOL_SLOTS, pool_used

    if not state.spare_helmet or state.death_timer != 0 or state.camera is None:
        return False
    if pool_used(state) >= POOL_SLOTS:
        return False
    cam = state.camera
    state.spare_helmet = False
    state.entities.pot_items.append(
        PotItem(
            HELM,
            (cam.cam_x + state.view_w // 2) << 16,
            (cam.cam_y + 40) << 16,
            0,
            0x10000,  # +1.0
            star=True,
        )
    )
    return True


def _step_item(state: GameState, item: PotItem) -> bool:
    """One tick (the coin's update ``0x42C6A0`` / ``0x42C970``); ``False`` when picked up."""
    from .state import _feet, select_clip

    level = state.level
    if item.trail is not None:
        item.trail.step(item.x, item.y, True)  # FL83: before the motion
        state.item_trail_spawns += item.trail.spawned_now()
    armed = item.delay == 0
    if item.delay > 0:
        item.delay -= 1
    item.age += 1
    if item.kind == HELM and item.star:
        # [H] constant fall: the recording shows no acceleration; 0x42E760 is not read
        item.x16 += item.vx16
        item.y16 += item.vy16
    elif item.kind == HELM:
        if wall_blocked(level, item.x, item.y, item.vx16):
            item.vx16 = -item.vx16
        item.vy16 = min(item.vy16 + COIN_GRAVITY16, COIN_CAP16)
        item.x16 += item.vx16
        item.y16 += item.vy16
        if item.vy16 > 0:
            item.clip_y = NO_CLIP  # 0x42C753
        if item.vy16 >= 0:
            found = level.floor_probe(item.x, item.y, PROBE_ROWS)
            if found is not None and 0 <= item.y - found[0] < COIN_BOUNCE_BAND_PX:
                item.y16 = (found[0] << 16) | (item.y16 & 0xFFFF)
                item.vy16 = COIN_BOUNCE_VY16
                state.emit_sound(SND_ITEMBNCE, (item.x, item.y))
    else:
        # [H] vx wobbles between -0.5 and +0.5 in steps of 0x800; vy stays -0.5.
        item.vx16 += item.wobble_dir * UP_WOBBLE_STEP
        if abs(item.vx16) >= UP_WOBBLE:
            item.wobble_dir = -item.wobble_dir
        item.x16 += item.vx16
        item.y16 += item.vy16
    if armed and state.death_timer == 0:
        player = state.player
        box = hero_box(select_clip(player)[0], player.facing)
        if boxes_overlap(box, _feet(player), ITEM_BOX, (item.x, item.y)):
            if item.kind == HELM:
                state.pick_up_helmet()
                state.emit_sound(SND_FANFARE, (item.x, item.y))  # 0x42C8E0
            else:
                state.lives = min(state.lives + 1, MAX_LIVES)
                state.emit_sound(SND_1UP, (item.x, item.y))  # 0x42CA45
            if item.trail is not None:  # the sparkles fade in place without the item
                item.trail.x, item.trail.y = item.x, item.y
                state.entities.fading_trails.append(item.trail)
            return False
    return True


def step_pot_items(state: GameState) -> None:
    items = state.entities.pot_items
    if not items:
        return
    state.entities.pot_items = items = [i for i in items if _step_item(state, i)]
    if state.tick_count % 3 == DESPAWN_PHASE and state.camera is not None:
        cam = state.camera
        state.entities.pot_items = [
            i for i in items if not _outside(i.x, i.y, cam.cam_x, cam.cam_y, state.view_w)
        ]


def draw_pot_items(
    fb, level, state: GameState, palette, cam_x: int, cam_y: int
) -> None:
    """``HELM`` / ``UP`` at their origin, the helmet clipped at its world ``clip_y`` while it rises."""
    from .lorock import draw_particles
    from .rock import blit_layers_clipped

    tail = level.tail_clip
    for item in state.entities.pot_items:
        clip = level.helm_item_clip if item.kind == HELM else level.up_item_clip
        if clip is not None and clip.poses:
            pal = palette(clip.palette_slot) if callable(palette) else palette
            pose = clip.poses[((HELM_RATE * item.age) >> 8) % len(clip.poses)]
            line = None if item.clip_y == NO_CLIP else item.clip_y - cam_y
            blit_layers_clipped(fb, pose, pal, item.x - cam_x, item.y - cam_y, line)
        # FL83: the sparkles are not clipped by clip_y; same cull as the coin's (§2.37.b)
        if (
            item.trail is not None
            and tail is not None
            and tail.poses
            and -200 <= item.x - cam_x <= 520
            and -200 <= item.y - cam_y <= 440
        ):
            tail_pal = palette(tail.palette_slot) if callable(palette) else palette
            draw_particles(fb, tail, tail_pal, item.trail.parts, cam_x, cam_y)
        if clip is None or not clip.poses:
            continue
        star = level.star_item_clip
        if item.kind == HELM and item.star and star is not None and star.poses:
            star_pal = palette(star.palette_slot) if callable(palette) else palette
            rate = star.rate if star.rate > 0 else 256
            star_pose = star.poses[((rate * item.age) >> 8) % len(star.poses)]  # [H] timing
            sy = item.y - cam_y + STAR_RING_DY
            blit_layers_clipped(fb, star_pose, star_pal, item.x - cam_x, sy, None)


def capture_pot_items(state: GameState) -> dict:
    return {
        "pot_items": tuple(
            (
                i.kind,
                i.x16,
                i.y16,
                i.vx16,
                i.vy16,
                i.delay,
                i.clip_y,
                i.age,
                i.wobble_dir,
                i.star,
                i.trail.capture() if i.trail is not None else None,
            )
            for i in state.entities.pot_items
        ),
        "item_trail_spawns": state.item_trail_spawns,
    }


def restore_pot_items(state: GameState, snapshot: Snapshot) -> None:
    items = []
    for row in snapshot.pot_items:
        item = PotItem(*row[:10])
        if len(row) > 10:
            item.trail = None if row[10] is None else SparkleTrail.from_capture(row[10])
        elif not item.star:  # a save from before FL83
            item.trail = SparkleTrail()
        items.append(item)
    state.entities.pot_items = items
    state.item_trail_spawns = snapshot.item_trail_spawns
