"""``Blowfish`` (§2.55.e, LV-06; ``0x425FB0``-``0x42616F``): a swimming hazard that follows the hero.

Not a platform: touching it hurts the hero (:func:`contact.hurt_hero`), it cannot be stomped and
cannot be killed, ``SPIN`` / ``TUMB`` pass through.  It is spawned at level build, wake class 3
(never despawned), follows the hero horizontally with the chase of §2.42.d
(:func:`ballon.chase`) **integrated twice per tick**, bobs, pulses its scale and blows a bubble
every 8th own tick.  Grades: [V] an instruction carries it, [M] emulated, [H] a guess; every [H]
is named in :data:`RULES_LINE`.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from ..anim_nmy import placement_role
from .ballon import chase, scaled_layer
from .contact import (
    HURT_BY_BLOWFISH,
    boxes_overlap,
    hero_box,
    hero_hurtable,
    hurt_hero,
)
from .lemming import _mirrored_layer
from .megaplatform import _tdiv
from .water import add_bubble

if TYPE_CHECKING:
    from .level import Level
    from .state import GameState, Snapshot

FLAG_MASK = 0xFF00  # [V] +0x58 := flags & 0xFF00 | 0x20
HARMFUL = 0x20  # [V] +0x58 bit 0x20: touching hurts (no 0x10000: no stomp, no kill)
FACING_LEFT = 0x08  # [V] +0x58 bit 0x8: the entity moves left
WAKE_CLASS = 3  # [V] +0x62 := 3: never despawned
LEAD_DIV = 2048  # [V] tx := hero_x + trunc(hero_vx16 / 2048): 32 ticks of his speed
OFFSET_PERIOD = 0x3F  # [V] every 64th own tick a new idle offset
OFFSET_BASE = 40  # [V] offset := (... & 0x7F) - 40
NEAR_DX = 440  # [V] |x - hero_x| <= 440: the slow limit
VMAX_NEAR = 0x18000  # [V] 1.5
VMAX_FAR = 0x48000  # [V] 4.5
CHASE_ACC = 0x600  # [V]
BOB16 = 0x2000  # [V] vy := +-0.125, sign by bit 5 of +0x84
BUBBLE_MASK = 7  # [V] every 8th own tick
SCALE_BASE, SCALE_STEP = 1000, 5  # [V] draw scale 1000 - 5 * |min(+0x80 & 31, 30) - 15|
RNG_SEED = 1  # [H] the private state 0x498F24 at level start (Q108 g)
HURT_BOX = (-15, -21, 15, 12)  # [M] FISH clip box

RULES_LINE = (
    "blowfish rules [V §2.55.e, M]: spawned at build, class 3 (never despawned), +0x58 = "
    "flags & 0xFF00 | 0x20; per tick: own counter, target x = hero x + trunc(hero vx / 2048) "
    "while he moves, else every 64th own tick an idle offset ((a ^ hero y ^ hero x ^ tick) & "
    "0x7F) - 40; chase 0x413AB0 (acc 0x600, vmax 1.5, 4.5 at |dx| > 440) towards (target, own "
    "y), bob vy +-0.125 (bit 5 of its counter), integrated TWICE (chase + handler), facing = "
    "vx < 0, a bubble on every 8th own tick; draw scale 1000 - 5 * |min(counter & 31, 30) - "
    "15|, mirrored on keyframe bit 0x08 xor facing; contact: hurt, no stomp, no kill, "
    "SPIN/TUMB pass; hurt box (-15, -21, 15, 12) mirrored when facing left; "
    "[H]: the idle-offset random state (seeded 1, a := |state + tick| & 0xFF written back, the "
    "tick counter is 0x52C564), the scale pivot (the entity origin) and the nearest-neighbour "
    "scale, the draw depth (behind the hero), no Water = no bubbles, the fish out of water "
    "(all placements are under it, Q108 f)"
)


@dataclass
class Blowfish:
    """One ``Blowfish`` placement; the ``+0x..`` fields are the entity's."""

    index: int = 0
    gnmy_index: int = -1
    place_x: int = 0
    place_y: int = 0
    depth: int = 0  # +0x60 = (flags >> 10) & 7
    flags58: int = 0  # +0x58
    x16: int = 0
    y16: int = 0
    vx16: int = 0
    vy16: int = 0
    cnt: int = 0  # +0x80
    bob: int = 0  # +0x84
    off: int = 0  # +0x88
    rnd: int = RNG_SEED  # 0x498F24 [H]
    box: tuple[int, int, int, int] = HURT_BOX
    hurts: int = 0  # report

    @property
    def x(self) -> int:
        return self.x16 >> 16

    @property
    def y(self) -> int:
        return self.y16 >> 16

    @property
    def facing_left(self) -> bool:
        return bool(self.flags58 & FACING_LEFT)


def init_blowfish(f: Blowfish, flags: int) -> None:
    """``0x425FB0``: position, ``+0x58 |= 0x20``, class 3, counters 0."""
    f.x16, f.y16 = f.place_x << 16, f.place_y << 16
    f.vx16 = f.vy16 = 0
    f.flags58 = (flags & FLAG_MASK) | HARMFUL
    f.depth = (flags >> 10) & 7
    f.cnt = f.bob = f.off = 0
    f.rnd = RNG_SEED


def new_blowfish(level: Level) -> list[Blowfish]:
    """One fish per ``Blowfish`` placement whose art resolved (``level.fish_art``)."""
    out: list[Blowfish] = []
    for gnmy_index, entry in enumerate(level.gnmy):
        art = level.fish_art.get(gnmy_index)
        if placement_role(entry.name) != "blowfish" or art is None:
            continue
        f = Blowfish(
            index=len(out),
            gnmy_index=gnmy_index,
            place_x=entry.x,
            place_y=entry.y,
            box=art.box,
        )
        init_blowfish(f, entry.flags)
        out.append(f)
    return out


def update_blowfish(state: GameState, f: Blowfish) -> None:
    """Update ``0x426000``, steps 1-6."""
    from .state import _feet

    player = state.player
    hx, hy = _feet(player)
    hvx16 = int(player.vx * 65536)
    f.cnt += 1  # 1
    if hvx16 != 0:  # 2
        tx = hx + _tdiv(hvx16, LEAD_DIV)
    else:
        if f.cnt & OFFSET_PERIOD == 0:
            g = state.tick_count
            a = abs(f.rnd + g) & 0xFF
            f.rnd = a
            f.off = ((a ^ hy ^ hx ^ g) & 0x7F) - OFFSET_BASE
        tx = hx + f.off
    vmax = VMAX_NEAR if abs(f.x - hx) <= NEAR_DX else VMAX_FAR  # 3
    chase(f, tx, f.y, vmax, CHASE_ACC)  # integrates once
    f.bob += 1  # 4
    f.vy16 = BOB16 if f.bob & 0x20 else -BOB16
    f.x16 += f.vx16  # ... and a second time
    f.y16 += f.vy16
    if f.vx16 < 0:  # 5
        f.flags58 |= FACING_LEFT
    else:
        f.flags58 &= ~FACING_LEFT
    if f.cnt & BUBBLE_MASK == 0:  # 6
        water = state.entities.water
        if water is not None:
            add_bubble(water, f.x, f.y)


def step_blowfish(state: GameState) -> None:
    """The entity pass: every fish updates every tick (class 3, spawned at build)."""
    for f in state.entities.blowfish:
        update_blowfish(state, f)


def fish_box(f: Blowfish) -> tuple[int, int, int, int]:
    left, top, right, bottom = f.box
    return (-right, top, -left, bottom) if f.facing_left else (left, top, right, bottom)


def step_blowfish_contact(state: GameState) -> None:
    """The contact loop for the fish (§2.55.e): a hurt, never a stomp or a kill; ``SPIN`` /
    ``TUMB`` pass through.  Called right after :func:`contact.step_contact`."""
    fish = state.entities.blowfish
    if not fish or not hero_hurtable(state):
        return
    if state.spin_seen_by_targets or state.tumb_seen_by_targets:
        return
    from .state import _feet, select_clip

    player = state.player
    feet = _feet(player)
    box = hero_box(select_clip(player)[0], player.facing)
    for f in fish:
        if boxes_overlap(box, feet, fish_box(f), (f.x, f.y)):
            effect = hurt_hero(state, feet, f.x, (f.x, f.y), HURT_BY_BLOWFISH)
            f.hurts += 1
            state.contacts.append(
                f"contact at tick {state.tick_count}: blowfish {f.index}, effect {effect}"
            )
            return


# --- draw (§2.55.e) ----------------------------------------------------------------------------


def fish_scale(f: Blowfish) -> int:
    """The draw scale per mille: ``1000 - 5 * |min(+0x80 & 31, 30) - 15|``."""
    return SCALE_BASE - SCALE_STEP * abs(min(f.cnt & 31, 30) - 15)


def draw_blowfish(fb, state: GameState, palettes, cam_x: int, cam_y: int) -> None:
    """Behind the hero [H depth]: every layer of the ``FISH`` pose through its own slot, scaled
    about the entity origin, mirrored (about the origin column) when it moves left."""
    fish = state.entities.blowfish
    if not fish:
        return
    for f in fish:
        art = state.level.fish_art.get(f.gnmy_index)
        if art is None or not art.fish.poses:
            continue
        scale = fish_scale(f)
        for layer in art.fish.poses[0]:
            if f.facing_left:
                layer = _mirrored_layer(layer)
            slot = (
                art.fish.palette_slot
                if layer.palette_slot is None
                else layer.palette_slot
            )
            indices, w, h, dx, dy = scaled_layer(layer, scale)
            fb.blit_sprite(
                indices, w, h, palettes(slot), f.x - cam_x + dx, f.y - cam_y + dy
            )


# --- report and snapshot -----------------------------------------------------------------------


def blowfish_report(state: GameState) -> str:
    """The ``blowfish:`` block of the slice report; empty without a fish."""
    fish = state.entities.blowfish
    if not fish:
        return ""
    lines = [f"blowfish: {len(fish)} placements, {sum(f.hurts for f in fish)} hurts"]
    for f in fish:
        lines.append(
            f"blowfish {f.index}: at ({f.x}, {f.y}), {f.cnt} ticks, "
            f"{'left' if f.facing_left else 'right'}, {f.hurts} hurts"
        )
    lines.append(f"  {RULES_LINE}")
    return "\n".join(lines)


def capture_blowfish(state: GameState) -> dict:
    return {
        "blowfish": tuple(
            (
                f.x16,
                f.y16,
                f.vx16,
                f.vy16,
                f.flags58,
                f.cnt,
                f.bob,
                f.off,
                f.rnd,
                f.hurts,
            )
            for f in state.entities.blowfish
        )
    }


def restore_blowfish(state: GameState, snapshot: Snapshot) -> None:
    ents = state.entities
    ents.blowfish = new_blowfish(state.level)
    if len(snapshot.blowfish) != len(ents.blowfish):
        return
    for f, d in zip(ents.blowfish, snapshot.blowfish):
        (
            f.x16,
            f.y16,
            f.vx16,
            f.vy16,
            f.flags58,
            f.cnt,
            f.bob,
            f.off,
            f.rnd,
            f.hurts,
        ) = d
