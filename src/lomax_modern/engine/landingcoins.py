"""BON-B3c: the coins a landing throws up in the ``BONUS`` world (``docs/file-formats.md`` §2.68.c).

The landing routine ``0x4309F0``, called three times; the update is ``0x430B20``.  Look only: no
collision, no pick-up, the coin counter never moves.  Ground material 2 in the ``BONUS`` world
only; no other world makes landing particles here.  The particles draw from their **own** stream,
never ``GameState.rand``, and are not in the snapshot.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from .confetti import MsvcRand

if TYPE_CHECKING:
    from ..renderer import Framebuffer
    from .state import GameState

WORLD = "BONUS"  # [V] 0x430A17: world kind 5
MATERIAL = 2  # [V] 0x430A0A
PARTICLES = 3  # [V] 0x410E01-0x410E0C
POSES, RATE = 6, 60  # [M] both clips
CLIP_TAGS = ("EINS", "ZWEI")
VX_STEP = 7 << 10  # [V] 7/64 px/tick per unit of r - 15
VX_DECAY = 0x200  # [V] 1/128 px/tick towards 0
VY_BASE, VY_STEP = 0x28000, 1 << 13  # [V] -2.5 - r/8
GRAVITY, GRAVITY_NO_MATERIAL = 0x3000, 0x1800  # [V] 0x430B45: 0.1875, or 0.09375 on word 0
MARGIN = 80  # [V] released by the window, class 0
COIN_SEED = 0x601D  # [H] the original draws from its shared stream
DESPAWN_PERIOD = 3  # [V] the phase cycle; its start is [H]
VIEW_H = 240


@dataclass
class LandingCoin:
    """One particle: 16.16 position and velocity, ``pos`` the 8.8 pose."""

    tag: str
    mirrored: bool
    x16: int
    y16: int
    vx16: int
    vy16: int
    pos: int = 0


@dataclass
class LandingCoins:
    """The live particles, their stream and the hero's material word ``0x46AB40``."""

    coins: list[LandingCoin] = field(default_factory=list)
    rand: MsvcRand = field(default_factory=lambda: MsvcRand(COIN_SEED))
    material: int = 0


def throw_coin(hero_x: int, hero_y: int, hero_vx: float, rand: Callable[[], int]) -> LandingCoin:
    """``0x430A3F``-``0x430AFA``: five draws in the original's order."""
    tag = "EINS" if rand() & 4 else "ZWEI"
    mirrored = bool(rand() & 8)
    x = hero_x + (rand() & 7) - 4
    vx = ((rand() & 31) - 15) * VX_STEP + int(int(hero_vx * 65536) / 2)  # toward zero
    vy = -VY_BASE - (rand() & 31) * VY_STEP
    return LandingCoin(tag, mirrored, x << 16, hero_y << 16, vx, vy)


def update_coin(coin: LandingCoin, material: int) -> None:
    """``0x430B20``: advance the clip, slow ``vx``, add gravity, then move."""
    coin.pos = (coin.pos + RATE) % (POSES << 8)
    if coin.vx16 > 0:
        coin.vx16 = max(coin.vx16 - VX_DECAY, 0)
    else:
        coin.vx16 = min(coin.vx16 + VX_DECAY, 0)
    coin.vy16 += GRAVITY_NO_MATERIAL if material == 0 else GRAVITY
    coin.x16 += coin.vx16
    coin.y16 += coin.vy16


def _inside_window(state: GameState, coin: LandingCoin) -> bool:
    cam = state.camera
    x, y = coin.x16 >> 16, coin.y16 >> 16
    return (
        cam.cam_x - MARGIN <= x <= cam.cam_x + state.view_w + MARGIN
        and cam.cam_y - MARGIN <= y <= cam.cam_y + VIEW_H + MARGIN
    )


def step_coins(state: GameState) -> None:
    """The entity phase, before the hero: it reads last tick's material word."""
    fx = state.landing_coins
    for coin in fx.coins:
        update_coin(coin, fx.material)
    if fx.coins and state.camera is not None and state.tick_count % DESPAWN_PERIOD == 0:
        fx.coins = [c for c in fx.coins if _inside_window(state, c)]


def after_hero(
    state: GameState,
    feet: tuple[int, int],
    start_y: int,
    *,
    landed: bool,
    on_object: bool,
) -> None:
    """The hero's tick: latch the material word, and on a ground landing throw the coins.

    ``0x413B90`` probes at the new x and the start y and leaves the word alone when it finds no
    floor; an object platform zeroes it (``0x410D27``).
    """
    if state.level.name.upper() != WORLD:
        return
    fx = state.landing_coins
    if on_object:
        fx.material = 0
        return
    found = state.level.floor_material(feet[0], start_y)
    if found is not None:
        fx.material = found
    if landed and fx.material == MATERIAL:
        fx.coins += [
            throw_coin(feet[0], feet[1], state.player.vx, fx.rand) for _ in range(PARTICLES)
        ]


def draw_coins(fb: Framebuffer, state: GameState, palettes, cam_x: int, cam_y: int) -> None:
    """Depth 154, in front of the hero; mirrored about the origin column."""
    art = state.level.landing_coin_art
    for coin in state.landing_coins.coins:
        clip = art.get(coin.tag)
        if clip is None:
            continue
        for layer in clip.poses[(coin.pos >> 8) % len(clip.poses)]:
            slot = layer.palette_slot if layer.palette_slot is not None else clip.palette_slot
            indices, dx, width = layer.indices, layer.dx, layer.width
            if coin.mirrored:
                indices = tuple(
                    v
                    for row in range(layer.height)
                    for v in reversed(indices[row * width : (row + 1) * width])
                )
                dx = 1 - width - dx
            fb.blit_sprite(
                indices,
                width,
                layer.height,
                palettes(slot),
                (coin.x16 >> 16) + dx - cam_x,
                (coin.y16 >> 16) + layer.dy - cam_y,
            )
