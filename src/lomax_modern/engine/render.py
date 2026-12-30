"""16-bit ``B5G6R5`` framebuffer and the engine's two render paths.

:func:`render_tiles` composes the visible tile art: it walks the visible
``MAP`` cells, resolves each ``tile_word`` to a ``TTAB`` record, blits the
record's four ``CELL`` blocks (flips applied) with the ``HEAD`` palette and
index-0 transparency into the 320x240 viewport, overlays the playfield's
``GNMY`` placements as markers styled by the placement's ``NMY`` name
(``Start``/``Exit``/``Moneybag`` distinct, every other name one grey "other
type" bucket — Q32 **[V]**), and finally the player — a pose from the level's
clip table, chosen by the pure selector for every case (``STA1`` standing,
``WALK``/``RUN`` by ``|vx|`` on the ground, ``LND1`` after a straight landing,
``JMP1``/``JMP2``/``FLO1``/``FLO2`` in the air), falling back to the marker when
the ``MAIN.WLD`` bank is absent — so the camera-follow and scrolling are visible.
:func:`render` remains the
*geometric* debug path: every non-zero collision cell is drawn in one colour
and the player/entities as markers, with the unresolved bits (Q31) flagged in
the report rather than painted.

Two placements stay hypotheses and are rendered exactly as
:mod:`lomax_modern.renderer` blits them, so a wrong assumption shows up in the
output instead of hiding: the four cells of a ``TTAB`` record are assembled in
the verified 2x2 column-major order (``[V]``, G1) and the flip-axis pairing (``0x2000``
horizontal / ``0x4000`` vertical) is ``[V]`` (Q33, ``docs/file-formats.md`` §2.8).

``Frame`` is a genuine 16-bit buffer: pixels are packed ``B5G6R5`` and
``to_bytes()`` emits little-endian ``u16`` words suitable for a 16-bit surface.
"""

from __future__ import annotations

import struct
import sys
import time
import weakref
from array import array
from collections.abc import Callable
from dataclasses import dataclass

from .. import anim_clip
from ..anim_nmy import placement_role
from ..art import DEFAULT_PALETTE_SLOT, PALETTE_SLOT_COUNT, SPRITE_PALETTE_SLOT
from ..renderer import (
    Framebuffer,
    _scale_bitmap,
    cached_head_palette565,
    derived,
    head_palette565,
    new_framebuffer,
)
from ..upscale import epx_passes
from . import bake, parallax_bg
from .backdrop_geom import (
    DRIFT_16_16,
    _params,
    backdrop_plane_origin,
    first_written_row,
    scroll_map_params,
    trunc_div,
)
from .boom import draw_booms
from .bubble import draw_bubbles
from .hook import draw_hook
from .confetti import draw_burst
from .contact import hero_blink_hidden
from .critters import beestje_draw_sprites, birds_drawer, draw_critters
from .entities import Player
from .entry import (
    _blit_layers,
    apply_exit_fade,
    apply_fade,
    draw_banner,
    draw_puff,
    draw_trapdoor,
)
from .finish import (
    draw_finish_banner,
    draw_finish_lifts,
    draw_finish_puffs,
    draw_finish_sparkles,
    hero_clip_top,
)
from .jumppad import pad_draw_sprites
from .magicbox import draw_magic_box_sparks, magic_box_clip_line, magicbox_draw_sprites
from .risingbubble import draw_rising_bubbles
from .lemming import DEPTH_BEHIND, DEPTH_FRONT, draw_lemmings
from .level import (
    CELL_PX,
    PLAYER_BUI1_ANIM,
    PLAYER_HOOK_ANIMS,
    PLAYER_WATER_ANIM,
    PLAYER_WHEEL_ANIM,
    Level,
)
from .lorock import draw_lorocks, draw_particles, draw_text_boxes, lorock_draw_sprites
from .megaplatform import mega_draw_sprites
from .moneybag import HANG, bag_draw_sprites
from .parallax_fg import draw_parallax_behind, draw_parallax_layers
from .pot_hop import draw_lids, pot_art
from .pot_items import draw_pot_items
from .rock import blit_layers_clipped, draw_rocks
from .rotate import draw_rotated
from .ballon import BEHIND, BELOW, FRONT, draw_ballons
from .airship import BEHIND as AIR_BEHIND
from .airship import BELOW as AIR_BELOW
from .airship import FRONT as AIR_FRONT
from .airship import draw_airship, draw_airship_banner
from .blowfish import draw_blowfish
from .boot import boot_draw_sprites, draw_boot_children
from .barrel import draw_barrel_blasts, draw_barrels
from .boulders import draw_boulder_rocks, draw_boulder_signs
from .flower import flower_draw_sprites
from .swing import swing_draw_sprites
from .tonnetje import draw_tonnetje_children, tonnetje_draw_sprites
from .kippfelsen import draw_kippfelsen_children, kippfelsen_draw_sprites
from .seesaw import seesaw_draw_sprites
from .state import CameraRig, GameState, clamp_cam_y, select_clip
from .wheel_draw import draw_wheel
from .zoombake import zoom_art
from .zoomrender import draw_zoom_world
from .timer import draw_timers
from .bonus_end import draw_time_out_banner
from .flash import draw_flashes
from .landingcoins import draw_coins
from .quad import draw_wide
from .tower import has_towers, tower_pictures
from .thief import draw_clinging_thieves, draw_thieves, thief_draw_sprites
from .trees import tree_draw_sprites
from .vissekop import draw_vissekops
from .water import (
    DROW_POSE_TICKS,
    draw_water_back,
    draw_water_children,
    draw_water_front,
)

#: The original internal resolution (``docs/roadmap/15-strategy-report.md`` §3).
VIEWPORT_WIDTH = 320
VIEWPORT_HEIGHT = 240

#: Draw depths of the hero's plane (§2.11.a, §2.41.g) the 3-D towers are sorted against.
WATER_BACK_DEPTH, TILE_DEPTH, HERO_DEPTH, WATER_FRONT_DEPTH = 134, 144, 150, 158


def pack_rgb565(r: int, g: int, b: int) -> int:
    """Pack 8-bit ``r,g,b`` into a 16-bit ``B5G6R5`` word."""
    return ((r & 0xF8) << 8) | ((g & 0xFC) << 3) | (b >> 3)


def unpack_rgb565(word: int) -> tuple[int, int, int]:
    """Inverse of :func:`pack_rgb565`, returning 8-bit channel values.

    Every channel is widened by *bit replication* — shift up and copy the top
    bits back into the gap, so 0 stays 0 and full scale stays 255::

        r8 = r5 << 3 | r5 >> 2      g8 = g6 << 2 | g6 >> 4      b8 = b5 << 3 | b5 >> 2

    Green is the channel that is easy to get wrong: it has six bits, so the
    replication shift is ``>> 4`` and not ``>> 2``.  ``g6 << 2 | g6 >> 2``
    changes 55 of the 64 green values — over-brightens 46 by up to 12/255, under-brightens 9 by up to 3/255.  Both formulas
    agree on 0 and 255, which is why a primary-only round trip cannot see the
    difference; ``test_unpack_rgb565_widens_green_by_bit_replication`` pins the
    mid-range values instead.
    """
    r = (word >> 11) & 0x1F
    g = (word >> 5) & 0x3F
    b = word & 0x1F
    return ((r << 3) | (r >> 2), (g << 2) | (g >> 4), (b << 3) | (b >> 2))


#: Marker colours (B5G6R5) for the geometric frame.  Purely diagnostic.
COLOUR_SKY = pack_rgb565(16, 24, 48)
COLOUR_SOLID = pack_rgb565(200, 200, 200)
COLOUR_PLAYER = pack_rgb565(255, 220, 0)
COLOUR_COLLECTIBLE = pack_rgb565(255, 140, 0)
COLOUR_COIN = pack_rgb565(255, 230, 0)
COLOUR_EXIT = pack_rgb565(0, 220, 0)

#: Marker colours for the three ``GNMY`` placement roles Q32 evidenced **[V]**
#: (``Start``/``Exit``/``Moneybag``) and one grey bucket for every other ``NMY``
#: name.  Purely diagnostic.
COLOUR_GNMY_START = pack_rgb565(255, 255, 255)
COLOUR_GNMY_EXIT = pack_rgb565(0, 220, 0)
COLOUR_GNMY_MONEYBAG = pack_rgb565(255, 140, 0)
COLOUR_GNMY_OTHER = pack_rgb565(120, 120, 120)


@dataclass(frozen=True)
class MarkerStyle:
    """How one placement is drawn: its evidenced role, colour and pixel size."""

    role: str
    colour: int
    size: int


#: One style per role.  The three evidenced roles differ in colour *and* size
#: so a greyscale capture still separates them; ``other`` is the single bucket
#: for the names whose handlers are unmapped — no per-name glyph is invented.
GNMY_MARKER_STYLES: dict[str, MarkerStyle] = {
    "start": MarkerStyle("start", COLOUR_GNMY_START, 7),
    "exit": MarkerStyle("exit", COLOUR_GNMY_EXIT, 5),
    "moneybag": MarkerStyle("moneybag", COLOUR_GNMY_MONEYBAG, 3),
    "other": MarkerStyle("other", COLOUR_GNMY_OTHER, 3),
}


def gnmy_marker(name: str | None) -> MarkerStyle:
    """The marker style for a placement's ``NMY`` name.

    The name is classified by :func:`lomax_modern.anim_nmy.placement_role`, so
    only ``Start``/``Exit``/``Moneybag`` (Q32 **[V]**) get their own style and
    every other name — including a missing one — falls into the grey ``other``
    bucket instead of inventing a meaning.
    """
    return GNMY_MARKER_STYLES.get(placement_role(name), GNMY_MARKER_STYLES["other"])


@dataclass
class Frame:
    """A width×height framebuffer of ``B5G6R5`` words."""

    width: int
    height: int
    pixels: list[int]
    #: Sprite scale k: ``width`` / ``height`` / ``pixels`` are PHYSICAL (logical size * k).
    scale: int = 1

    def __init__(self, width: int, height: int, fill: int = COLOUR_SKY) -> None:
        self.width = width
        self.height = height
        self.pixels = [fill] * (width * height)

    def set(self, x: int, y: int, value: int) -> None:
        if 0 <= x < self.width and 0 <= y < self.height:
            self.pixels[y * self.width + x] = value

    def fill_rect(self, x0: int, y0: int, w: int, h: int, value: int) -> None:
        for y in range(y0, y0 + h):
            for x in range(x0, x0 + w):
                self.set(x, y, value)

    def pixel(self, x: int, y: int) -> int:
        return self.pixels[y * self.width + x]

    def to_bytes(self) -> bytes:
        """The buffer as little-endian ``u16`` words (a real 16-bit surface)."""
        if isinstance(self.pixels, array):
            if sys.byteorder == "big":
                swapped = array("H", self.pixels)
                swapped.byteswap()
                return swapped.tobytes()
            return self.pixels.tobytes()
        return struct.pack("<" + "H" * len(self.pixels), *self.pixels)


def frame_to_rgba(frame: Frame) -> bytes:
    """Convert a ``B5G6R5`` frame to RGBA8888 bytes (for PNG export, opaque)."""
    out = bytearray()
    for word in frame.pixels:
        r, g, b = unpack_rgb565(word)
        out += bytes((r, g, b, 255))
    return bytes(out)


def camera(
    level: Level,
    player: Player,
    vw: int,
    vh: int,
    rig: CameraRig | None = None,
) -> tuple[int, int]:
    """Viewport top-left in pixels, by the original's camera rule (§2.11.f [V]).

    With ``rig`` the eased state is returned; without it the rule's snapped
    (stateless) value: x = feet - vw/2, y = feet - 2*vh/3, clamped.
    """
    if rig is None:
        rig = CameraRig.snap(level, player, vw, vh)
    return rig.cam_x, rig.cam_y


def plane_copies(cam_x: int, vw: int, plane_w: int) -> tuple[int, ...]:
    """The camera x values to draw the playfield tiles at.

    A clamped camera never runs past the plane (one value, the camera itself).  The camera of a
    ``ForceScrolling`` is not clamped (§2.62.c): past the right edge the tiles wrap, so the view
    is the plane at ``cam_x mod plane_w`` plus a copy one plane width to the left.
    """
    if plane_w < vw or (0 <= cam_x and cam_x + vw <= plane_w):
        return (cam_x,)
    first = cam_x % plane_w
    return (first, first - plane_w) if first + vw > plane_w else (first,)


def shaken_camera(level: Level, state: GameState, vw: int, vh: int) -> tuple[int, int]:
    """:func:`camera` with the landing shake's vertical offset (FL97, §2.46.d) added to y.

    Draw-time only: the rig's eased state is untouched.  y is clamped to the same
    [:data:`CAM_MIN_Y`, plane height - ``vh``] range; x is never shaken.  With
    ``state.shake_y == 0`` the result is exactly :func:`camera`.
    """
    cam_x, cam_y = camera(level, state.player, vw, vh, state.camera)
    if state.shake_y:
        cam_y = clamp_cam_y(level, cam_y + state.shake_y, vh)
    return cam_x, cam_y


def revive_draw_sprites(level: Level, state, sprites):
    """``sprites`` with each touched ``Revive``'s EINS layers swapped for its ZWEI layers."""
    ent = state.entities
    touched = set(ent.touched_revives)
    if ent.touched_revive is not None:
        touched.add(ent.touched_revive)
    touched = {i for i in touched if level.revive_poses.get(i)}
    if not touched:
        return sprites
    gnmy = [e for e in level.gnmy if placement_role(e.name) == "revive"]
    hidden = {id(gnmy[i]) for i in touched if i < len(gnmy)}
    out = [sp for sp in sprites if id(sp.entry) not in hidden]
    for i in sorted(touched):
        out.extend(level.revive_poses[i]["ZWEI"])
    return out


def render(
    level: Level,
    state: GameState,
    *,
    viewport: tuple[int, int] | None = None,
) -> Frame:
    """Compose the visible geometric frame: collision grid + entities."""
    vw, vh = viewport if viewport is not None else (state.view_w, VIEWPORT_HEIGHT)
    cam_x, cam_y = shaken_camera(level, state, vw, vh)
    frame = Frame(vw, vh)

    cx0 = cam_x // CELL_PX
    cy0 = cam_y // CELL_PX
    cx1 = (cam_x + vw - 1) // CELL_PX
    cy1 = (cam_y + vh - 1) // CELL_PX
    for cell_y in range(cy0, cy1 + 1):
        for cell_x in range(cx0, cx1 + 1):
            if level.solid_at(cell_x, cell_y):
                sx = cell_x * CELL_PX - cam_x
                sy = cell_y * CELL_PX - cam_y
                frame.fill_rect(sx, sy, CELL_PX, CELL_PX, COLOUR_SOLID)

    draw_moneybag_markers(frame, state, cam_x, cam_y, hanging=True)

    for exit_ in state.entities.exits:
        sx = exit_.cell_x * CELL_PX - cam_x
        sy = exit_.cell_y * CELL_PX - cam_y
        frame.fill_rect(
            sx, sy, exit_.width_cells * CELL_PX, exit_.height_cells * CELL_PX, COLOUR_EXIT
        )

    sx = int(state.player.x) - cam_x
    sy = int(state.player.y) - cam_y
    frame.fill_rect(sx, sy, state.player.width, state.player.height, COLOUR_PLAYER)
    return frame


def draw_moneybag_markers(
    fb, state: GameState, cam_x: int, cam_y: int, *, hanging: bool = False
) -> None:
    """Markers for the bags and coins (FL19): orange 10 px square per bag, yellow 4 px per coin.

    Used by the geometric frame, which draws every bag (``hanging=True``); the sprite frame
    uses :func:`draw_moneybags` (clips, with these markers only when a clip does not resolve).
    """
    for bag in state.entities.moneybags:
        if bag.released or (bag.state == HANG and not hanging):
            continue
        fb.fill_rect(bag.x - cam_x - 5, bag.y - cam_y - 10, 10, 10, COLOUR_COLLECTIBLE)
    for coin in state.entities.coins:
        fb.fill_rect(coin.x - cam_x - 2, coin.y - cam_y - 8, 4, 4, COLOUR_COIN)


def slot_palettes(head, default):
    """``slot -> Palette565`` for ``head``, built once per slot; ``None`` -> ``default``.

    The one sprite colour rule (§2.11.e [V]): a layer is drawn through its ``ANIM``
    chunk's own palette slot.  Without a ``head`` every slot maps to ``default``.
    """
    cache: dict = {None: default}

    def palette(slot):
        pal = cache.get(slot)
        if pal is None:
            pal = cache[slot] = default if head is None else cached_head_palette565(head, slot)
        return pal

    return palette


def _clip_pose(clip, index: int):
    return clip.poses[min(max(index, 0), len(clip.poses) - 1)]


def draw_moneybags(fb, level, state: GameState, palettes, cam_x: int, cam_y: int) -> None:
    """The fallen bags and the coins from their clips (FL19), markers only without a clip.

    A bag that no longer hangs (and is not released) is the ``JUMP`` clip's pose
    ``min(anim >> 8, last)`` at ``(bag.x, bag.y) + (dx, dy)`` — the placement rule; that
    ``(x, y)`` is the clip origin is [H].  A coin is ``Items`` ``COIN`` at ``(coin.x, coin.y)``
    + ``(dx, dy)``, all coins on one phase: pose = ``tick * rate >> 8`` looped [H].
    """
    bag_clip = level.moneybag_clip if level is not None else None
    coin_clip = level.coin_clip if level is not None else None
    for bag in state.entities.moneybags:
        if bag.released or bag.state == HANG:
            continue
        if bag_clip is None or not bag_clip.poses:
            fb.fill_rect(bag.x - cam_x - 5, bag.y - cam_y - 10, 10, 10, COLOUR_COLLECTIBLE)
            continue
        _blit_layers(
            fb,
            _clip_pose(bag_clip, bag.anim >> 8),
            palettes(bag_clip.palette_slot),
            bag.x - cam_x,
            bag.y - cam_y,
        )
    coins, fading = state.entities.coins, state.entities.fading_trails
    if not coins and not fading:
        return
    pose = pal = None
    if coin_clip is not None and coin_clip.poses:
        rate = coin_clip.rate if coin_clip.rate > 0 else 256
        pose = coin_clip.poses[(state.tick_count * rate >> 8) % len(coin_clip.poses)]
        pal = palettes(coin_clip.palette_slot)
    tail = level.tail_clip if level is not None else None

    def sparkles(trail, x: int, y: int) -> None:
        if tail is None or not tail.poses:
            return
        # [V] 0x42BB23-0x42BB45: an entity far off screen draws none
        if -200 <= x - cam_x <= 520 and -200 <= y - cam_y <= 440:
            draw_particles(
                fb, tail, palettes(tail.palette_slot), trail.parts, cam_x, cam_y
            )

    for coin in coins:
        if pose is None:
            fb.fill_rect(coin.x - cam_x - 2, coin.y - cam_y - 8, 4, 4, COLOUR_COIN)
        else:
            _blit_layers(fb, pose, pal, coin.x - cam_x, coin.y - cam_y)
        sparkles(coin.trail, coin.x, coin.y)
    for trail in fading:
        sparkles(trail, trail.x, trail.y)


def overlay_gnmy(
    frame: Framebuffer,
    entries,
    cam_x: int,
    cam_y: int,
) -> None:
    """Draw one marker per ``GNMY`` placement, styled by its ``NMY`` name.

    ``entries`` are the playfield plane's :class:`lomax_modern.anim_nmy.GnmyEntry`
    placements; each is drawn as a filled square centred on its pixel ``(x, y)``,
    camera-relative (``cam_x``/``cam_y`` are the viewport top-left in level
    pixels).  Colour and size come from :func:`gnmy_marker`: ``Start`` (spawn),
    ``Exit`` and ``Moneybag`` (collectable) are the three roles Q32 resolved
    **[V]**, and every other name — or a missing one — is one grey "other type"
    marker, so no meaning is invented for the unmapped names.  A marker whose
    centre is off the viewport is clipped by the buffer, not drawn.
    """
    for entry in entries:
        style = gnmy_marker(entry.name)
        sx = entry.x - cam_x
        sy = entry.y - cam_y
        d = style.size
        frame.fill_rect(sx - d // 2, sy - d // 2, d, d, style.colour)


def draw_placed_sprites(
    fb: Framebuffer,
    sprites,
    palette,
    cam_x: int,
    cam_y: int,
    skip_henc: bool = False,
    palettes=None,
    skip_bridge: bool = False,
) -> None:
    """Blit the load-time resolved placement sprites that overlap the viewport.

    Off-screen sprites are culled before any pixel work; index 0 is transparent.
    ``skip_henc`` leaves out ``Henc*`` placements (drawn live by
    :func:`draw_enemies`).  ``palettes`` (:func:`slot_palettes`) maps a sprite's
    ``palette_slot`` to its palette; without it every sprite uses ``palette``.
    """
    if skip_henc:
        sprites = [sp for sp in sprites if (sp.entry.name or "")[:4] != "Henc"]
    if skip_bridge:  # its two marker pairs are drawn by :mod:`zoomrender`
        sprites = [sp for sp in sprites if (sp.entry.name or "")[:4] != "Brid"]
    if not sprites:
        return
    vw, vh = fb.width, fb.height
    for sp in sprites:
        slot = sp.palette_slot if palettes is not None else None
        pal = palette if slot is None else palettes(slot)
        if getattr(sp, "rot", 0):  # S0-07, LV-08: only the trees' and the swings' layers are turned
            # rotate THEN upscale, nearest blocks (UPS-2 measured upscale-then-rotate at 4-5x this
            # cost: see docs/roadmap/55 "UPS-2 as built"); the turned layer is kept.
            pivot = sp.pivot
            draw_rotated(
                fb, pal, sp.indices, sp.width, sp.height, (pivot[0] - cam_x, pivot[1] - cam_y),
                sp.x - pivot[0], sp.y - pivot[1], sp.rot,
            )  # fmt: skip
            continue
        sx = sp.x - cam_x
        sy = sp.y - cam_y
        if sx < vw and sy < vh and sx + sp.width > 0 and sy + sp.height > 0:
            fb.blit_sprite(sp.indices, sp.width, sp.height, pal, sx, sy)


def draw_enemies(
    fb: Framebuffer, level, enemies, palette, cam_x: int, cam_y: int
) -> None:
    """Blit each spawned moving Henchlemming from its clip pose (§2.13.b).

    Top-left = ``(x + dx, y + dy)``; facing left mirrors about the origin column,
    ``dx' = 1 - w - dx``, the rule :func:`level.resolve_placed_sprites` uses.
    """
    for e in enemies:
        clip = level.enemy_clips.get(e.clip)
        if not e.spawned or e.static_fallback or clip is None:
            continue
        i = e.pose % len(clip.poses)
        pose = clip.poses[i]
        pixels = clip.mirrored[i] if e.facing_left else pose.pixels
        dx = 1 - pixels.width - pose.dx if e.facing_left else pose.dx
        fb.blit_sprite(
            pixels.indices,
            pixels.width,
            pixels.height,
            palette,
            e.x + dx - cam_x,
            e.y + pose.dy - cam_y,
        )


def draw_pots(fb: Framebuffer, level, state, palette, cam_x: int, cam_y: int) -> None:
    """Blit each live ``Pots`` as ``Krug`` ``CLAY`` pose 0 at its placement origin (§2.14.h).

    A closed pot draws ``poses[hop_pose]`` at the hop y (FL38/FL40, §2.25.g); opened
    pots (state 1/2) draw pose 0 (the open pot) at their post-hit y; the lid
    flight is :func:`pot_hop.draw_lids`, the shatter debris :func:`boom.draw_booms`.  Nothing
    is drawn here without the clip or once shattered.
    ``palette`` is a palette or a :func:`slot_palettes` map; the clip's own slot is used.
    """
    clip = level.pot_clip
    if clip is None or not clip.poses:
        return
    if callable(palette):
        palette = palette(clip.palette_slot)
    for pot in state.entities.pots:
        if not pot.exists or pot.state == 3:  # hits.POT_SHATTERED
            continue
        index, dy = pot_art(pot, len(clip.poses))
        if index is not None:
            # FL40 (§2.25.d): a flag-0x2000 pot keeps every row below its placement y undrawn
            line = pot.y - cam_y if pot.rising else None
            blit_layers_clipped(
                fb, clip.poses[index], palette, pot.x - cam_x, pot.y + dy - cam_y, line
            )


def draw_helmet(fb: Framebuffer, level, projectile, palette, cam_x: int, cam_y: int) -> None:
    """Blit the ``Helmet`` ``EINS`` projectile and its trail images (§2.14.e).

    Poses advance at rate 128, mirrored by the projectile's facing; the trail images
    (4/8/12 ticks old) are drawn opaque, the original's fade is not drawn [H].  Nothing
    is drawn when the clip did not resolve [H: projectile not drawn].

    FL95: the clip follows ``projectile.clip`` (``EINS`` / ``ZWEI`` / ``DREI``; one that did not
    resolve falls back to ``EINS``).  ``palette`` is a palette or a :func:`slot_palettes` map:
    the body layer is drawn through the clip's own slot and every extra layer of the pose
    through its own chunk's slot.
    """
    clip = level.helmet_clips.get(projectile.clip) if projectile is not None else None
    clip = clip or level.helmet_clip
    if projectile is None or clip is None:
        return
    i = (projectile.pose_phase >> 8) % len(clip.poses)
    pose = clip.poses[i]
    left = projectile.facing < 0
    pixels = clip.mirrored[i] if left else pose.pixels
    dx = 1 - pixels.width - pose.dx if left else pose.dx
    body = (pixels, dx, pose.dy, palette(clip.palette_slot) if callable(palette) else palette)
    layers = []
    extras = clip.extras[i] if i < len(clip.extras) else ()
    for layer in anim_clip.paint_hero_order(pose, extras):
        if layer is pose:
            layers.append(body)
            continue
        lpix = anim_clip.mirrored(layer.pixels) if left else layer.pixels
        ldx = 1 - lpix.width - layer.dx if left else layer.dx
        pal = palette(layer.palette_slot) if callable(palette) else palette
        layers.append((lpix, ldx, layer.dy, pal))
    from .helmet import PHASE_CAUGHT, TRAIL_DRAW

    def blit(x: int, y: int) -> None:
        for pix, ldx, ldy, pal in layers:
            fb.blit_sprite(
                pix.indices, pix.width, pix.height, pal,
                x + ldx - cam_x, y + ldy - cam_y,
            )

    for age in reversed(TRAIL_DRAW):
        if projectile.phase == PHASE_CAUGHT and age <= projectile.caught_ticks:
            continue
        tx, ty = projectile.trail[age]
        blit(int(tx), int(ty))
    if projectile.phase != PHASE_CAUGHT:
        blit(int(projectile.x), int(projectile.y))


def pose_origin(player: Player) -> tuple[int, int]:
    """Origin column/row the original places poses on (AN3's chosen mapping).

    A **choice**, not a finding [H]: the column is the collision box's
    horizontal centre, the row is its last row (the feet row).
    ``docs/file-formats.md`` §2.6.2 c.
    """
    return int(player.centre_x), int(player.y + player.height - 1)


def pose_top_left(player: Player, pose: anim_clip.BodyPose) -> tuple[int, int]:
    """Top-left of a pose's drawn layer, in level pixels (y down).

    ``origin + (dx, dy)``; facing -x mirrors about the origin column,
    ``dx' = 1 - w - dx`` (``0x40C696``).  ``dy`` is applied as-is.
    """
    return _layer_top_left(player, pose.dx, pose.dy, pose.pixels.width)


def _layer_top_left(player: Player, dx: int, dy: int, width: int) -> tuple[int, int]:
    """:func:`pose_top_left`'s rule for any layer of a hero pose (body or overlay)."""
    if player.facing < 0:
        dx = 1 - width - dx
    ox, oy = pose_origin(player)
    return ox + dx, oy + dy


#: Marks a transparent pixel in a pre-rendered backdrop bitmap (not a colour word).
_CLEAR = -1


class _Bitmap:
    """A pre-rendered RGB565 bitmap: per-row words plus opaque ``(a, b)`` runs."""

    def __init__(self, width: int, height: int, rows: list[list[int]]) -> None:
        self.width = width
        self.height = height
        self.rows = rows
        self.runs: list[list[tuple[int, int]]] = []
        for row in rows:
            runs: list[tuple[int, int]] = []
            start = -1
            for x, word in enumerate(row):
                if word != _CLEAR:
                    if start < 0:
                        start = x
                elif start >= 0:
                    runs.append((start, x))
                    start = -1
            if start >= 0:
                runs.append((start, width))
            self.runs.append(runs)
        self.empty = not any(self.runs)

    def scaled(self, k: int, wrap_x: bool = False, wrap_y: bool = False) -> _Bitmap:
        """This bitmap ``k`` times bigger (``array('H')`` rows; ``_CLEAR`` -> 0, runs mark opacity).

        ``k == 2`` is EPX, ``k == 4`` EPX twice; on a wrapping axis the bitmap's far edge is the near edge's
        neighbour, so a periodic layer equals the whole-map result with no seam.
        """
        if k in (2, 4):
            passes = 1 if k == 2 else 2
            big = epx_passes(
                self.rows, self.width, self.height, _CLEAR, passes, wrap_x=wrap_x, wrap_y=wrap_y
            )
            out = _Bitmap(self.width * k, self.height * k, big)  # runs from the _CLEAR marks
            out.rows = [array("H", [0 if w == _CLEAR else w for w in r]) for r in big]
            return out
        out = _Bitmap.__new__(_Bitmap)
        out.width, out.height = self.width * k, self.height * k
        out.rows = _scale_bitmap([[0 if w == _CLEAR else w for w in r] for r in self.rows], k)
        out.runs = [[(a * k, b * k) for a, b in runs] for runs in self.runs for _ in range(k)]
        out.empty = self.empty
        return out


def _composite(
    pix,
    vw: int,
    vh: int,
    bm: _Bitmap,
    ox: int,
    oy: int,
    wrap_x: bool,
    wrap_y: bool,
    top: int = 0,
) -> None:
    """Draw ``bm`` into ``pix``: screen pixel ``(sx, sy)`` shows bitmap pixel
    ``(sx + ox, sy + oy)`` (modulo the size on a wrapping axis, absent outside
    it otherwise).  Opaque runs are copied with slice assignment; copies at
    ``a - ox + k * W`` handle the horizontal wrap.  Screen rows above ``top`` are left alone.
    """
    width, height = bm.width, bm.height
    for sy in range(top, vh):
        by = sy + oy
        if wrap_y:
            by %= height
        elif not 0 <= by < height:
            continue
        runs = bm.runs[by]
        if not runs:
            continue
        src = bm.rows[by]
        base = sy * vw
        for a, b in runs:
            n = b - a
            s0 = a - ox
            s = s0 + ((-(s0 + n)) // width + 1) * width if wrap_x else s0
            while s < vw:
                lo = s if s > 0 else 0  # noqa: FURB136 (hottest backdrop loop)
                hi = s + n if s + n < vw else vw  # noqa: FURB136
                if lo < hi:
                    pix[base + lo : base + hi] = src[a + lo - s : a + hi - s]
                if not wrap_x:
                    break
                s += width


def _tile_slot(record, cells) -> int:
    """Palette nibble of a record's last non-empty cell (``0x41561D``, §2.11.e [V]).

    Non-empty = index in range and not all-transparent; none -> the default slot.
    """
    slot = DEFAULT_PALETTE_SLOT
    for cell_slot in record.slots:
        if 0 <= cell_slot.index < len(cells) and any(cells[cell_slot.index].pixels):
            slot = cell_slot.palette
    return slot if slot < PALETTE_SLOT_COUNT else DEFAULT_PALETTE_SLOT


def backdrop_tile_slots(level: Level, plane_number: int) -> tuple[int, ...]:
    """The sorted palette slots a backdrop plane's drawn tile records use."""
    section = level.sections[plane_number]
    cells = level.cells
    used = {
        section.plane.at(x, y).tile_word
        for y in range(section.plane.height_cells)
        for x in range(section.plane.width_cells)
    }
    slots = set()
    for word in used:
        if not 0 <= word < len(section.tiles):
            continue
        record = section.tiles[word]
        if any(0 <= s.index < len(cells) and any(cells[s.index].pixels) for s in record.slots):
            slots.add(_tile_slot(record, cells))
    return tuple(sorted(slots))


def _build_tile_bitmap(level: Level, plane_number: int, palettes) -> _Bitmap:
    """Pre-render one backdrop plane's tiles (each record in its own slot)."""
    section = level.sections[plane_number]
    plane = section.plane
    width, height = plane.width_cells * CELL_PX, plane.height_cells * CELL_PX
    fb = Framebuffer(width, height, fill=_CLEAR)
    for cy in range(plane.height_cells):
        for cx in range(plane.width_cells):
            word = plane.at(cx, cy).tile_word
            if not 0 <= word < len(section.tiles):
                continue
            record = section.tiles[word]
            fb.blit_tile(
                record,
                level.cells,
                palettes(_tile_slot(record, level.cells)),
                cx * CELL_PX,
                cy * CELL_PX,
                layout="2x2",
            )
    rows = [fb.pixels[y * width : (y + 1) * width] for y in range(height)]
    return _Bitmap(width, height, rows)


def _build_sky_bitmap(sprite, period_x: int, period_y: int, palette) -> _Bitmap:
    """The periodic sky bitmap: the sprite copies painted with overlap, k ascending.

    A period of 0 on an axis means "draw once": that axis is the sprite's own
    extent with the sprite at 0 (the keyframe offset goes into the screen offset).
    """
    pixels = sprite.pixels
    w, h = pixels.width, pixels.height
    bw = period_x if period_x > 0 else w
    bh = period_y if period_y > 0 else h
    words = [_CLEAR if i == 0 else palette.word(i) for i in range(256)]
    rows = [[_CLEAR] * bw for _ in range(bh)]

    def origins(period: int, kd: int, size: int) -> list[int]:
        if period <= 0:
            return [0]
        reach = (abs(kd) + size) // period + 2
        return [
            x0
            for k in range(-reach, reach + 1)
            if (x0 := kd + k * period) < period and x0 + size > 0
        ]

    for y0 in origins(period_y, sprite.dy, h):
        for x0 in origins(period_x, sprite.dx, w):
            for sy in range(h):
                y = y0 + sy
                if not 0 <= y < bh:
                    continue
                line = pixels.indices[sy * w : (sy + 1) * w]
                dst = rows[y]
                for sx, index in enumerate(line):
                    x = x0 + sx
                    if index and 0 <= x < bw:
                        dst[x] = words[index]
    return _Bitmap(bw, bh, rows)


class BackdropCache:
    """Pre-rendered backdrop layers of one :class:`Level`, back to front.

    Built once (:func:`backdrop_cache`); :meth:`draw` then composites per row.
    """

    def __init__(self, level: Level) -> None:
        head = level.palette_head
        palettes: dict[int, object] = {}

        def palette(slot: int):
            if slot not in palettes:
                palettes[slot] = head_palette565(head, slot)
            return palettes[slot]

        #: ``("tiles", plane, bitmap)`` / ``("sky", plane, sprite, bitmap)`` /
        #: ``("moving", plane, parallax_bg.Moving)``
        self.layers: list[tuple] = []
        self._scaled_bitmaps: dict[tuple[int, int], _Bitmap] = {}
        self._panoramas: dict[int, dict[int, _Bitmap | None]] = {}
        self._palette = palette
        sway_rand = parallax_bg.new_sway_rand()
        # §2.11.a: the plane with the lowest depth is drawn first, i.e. the
        # reverse of the ``backdrop`` tuple; a plane's Parallax follows its tiles,
        # in the order of their depth indices (§2.68.g).
        for plane in reversed(level.backdrops):
            if plane.plane in level.zoom_planes:
                continue  # drawn at its distance by :mod:`zoomrender`
            bitmap = _build_tile_bitmap(level, plane.plane, palette)
            if not bitmap.empty:
                self.layers.append(("tiles", plane, bitmap))
            for sprite in parallax_bg.in_depth_order(plane.parallax):
                if not parallax_bg.is_still(sprite):
                    sway = parallax_bg.new_sway(sway_rand) if sprite.sway else None
                    self.layers.append(("moving", plane, parallax_bg.Moving(sprite, sway)))
                    continue
                p = _params(sprite.entry, 6)
                slot = sprite.palette_slot
                if slot >= PALETTE_SLOT_COUNT:
                    slot = SPRITE_PALETTE_SLOT
                sky = _build_sky_bitmap(sprite, max(p[0], 0), max(p[1], 0), palette(slot))
                if not sky.empty:
                    self.layers.append(("sky", plane, sprite, sky))

    def _scaled(self, i: int, bm: _Bitmap, k: int) -> _Bitmap:
        """The k-scaled copy of layer ``i``'s bitmap, built once per cache."""
        key = (i, k)
        out = self._scaled_bitmaps.get(key)
        if out is None:
            layer = self.layers[i]
            if layer[0] == "tiles":
                wrap = (True, True)
            else:
                wrap = (_periodic(layer[2], 0), _periodic(layer[2], 1))
            out = self._scaled_bitmaps[key] = bm.scaled(k, *wrap)
        return out

    def _panorama(self, k: int) -> dict[int, _Bitmap | None]:
        """Sky layers that stand side by side and move as one, joined into one bitmap at ``k``.

        The sky of 1.x and 2.x is three sprites, each a third of the period wide.  ``layer -> the
        joined bitmap``, or ``None`` for a layer that is part of the bitmap of an earlier one.
        """
        done = self._panoramas.get(k)
        if done is None:
            groups: dict[tuple, list[int]] = {}
            for i, layer in enumerate(self.layers):
                if layer[0] == "sky":
                    params, oy = _params(layer[2].entry, 6), _sky_offsets(layer[2], 0, 0, 0)[1]
                    if params[0] > 0:
                        like = (layer[1].plane, *params, oy, layer[-1].width, layer[-1].height)
                        groups.setdefault(like, []).append(i)
            done = self._panoramas[k] = {}
            for group in groups.values():
                if len(group) > 1 and group[-1] - group[0] == len(group) - 1:
                    done.update(dict.fromkeys(group))
                    done[group[0]] = self._joined(group, k)
        return done

    def _joined(self, group: list[int], k: int) -> _Bitmap:
        home = _sky_offsets(self.layers[group[0]][2], 0, 0, 0)[0]
        parts = [self._scaled(i, self.layers[i][-1], k) for i in group]
        width = parts[0].width
        rows = [[_CLEAR] * width for _ in parts[0].rows]
        for i, part in zip(group, parts):
            shift = (home - _sky_offsets(self.layers[i][2], 0, 0, 0)[0]) * k
            for row, words, runs in zip(rows, part.rows, part.runs):
                for a, b in runs:
                    for x in range(a, b):
                        row[(x + shift) % width] = words[x]
        out = _Bitmap(width, len(rows), rows)
        out.rows = [array("H", [0 if w == _CLEAR else w for w in row]) for row in rows]
        return out

    def prepare_scaled(self, k: int) -> None:
        """Build every layer's k-scaled art now (rather than on the first frame)."""
        scratch = None
        for i, layer in enumerate(self.layers):
            if layer[0] != "moving":
                self._scaled(i, layer[-1], k)
                continue
            scratch = scratch or new_framebuffer(1, 1, scale=k, words=True)
            parallax_bg.warm(scratch, layer[-1], self._palette)
        self._panorama(k)

    def draw(
        self, fb: Framebuffer, cam_x: int, cam_y: int, ticks: int, birds=None
    ) -> None:
        """Composite the layers back to front.

        ``birds`` (FL29, ``critters.birds_drawer``) is called as ``birds(plane, px, py)`` after
        the last layer of each plane, i.e. a plane's birds sit just above its tiles and sky
        (plane 12: depth 35, §2.19.e).  A plane with no drawn layer gets no birds.
        """
        k = fb.scale
        pix, vw, vh = fb.pixels, fb.width * k, fb.height * k
        layers = self.layers
        # UPS-7: into an array buffer the window-indexed copy; the picture is _composite's.
        flat = isinstance(pix, array)
        composite = bake.composite_window if flat and bake.ENABLED else _composite
        panorama = self._panorama(k) if flat and bake.ENABLED else {}
        for i, layer in enumerate(layers):
            plane = layer[1]
            px, py = backdrop_plane_origin(plane, cam_x, cam_y, ticks)
            if layer[0] == "moving":
                parallax_bg.draw(fb, layer[2], self._palette, px, py, ticks)
            elif panorama.get(i, layer) is not None:
                bm = panorama.get(i) or layer[-1]
                if flat and i not in panorama:
                    bm = self._scaled(i, bm, k)
                if layer[0] == "tiles":
                    top = first_written_row(py) * k  # a negative py does not wrap
                    composite(pix, vw, vh, bm, px * k, py * k, True, True, top)
                else:
                    sprite = layer[2]
                    ox, oy = _sky_offsets(sprite, px, py, ticks)
                    wraps = _periodic(sprite, 0), _periodic(sprite, 1)
                    composite(pix, vw, vh, bm, ox * k, oy * k, *wraps)
            if birds is not None and (
                i + 1 == len(layers) or layers[i + 1][1].plane != plane.plane
            ):
                birds(plane.plane, px, py)


def _periodic(sprite, axis: int) -> bool:
    return _params(sprite.entry, 6)[axis] > 0


def _sky_offsets(sprite, plane_x: int, plane_y: int, ticks: int) -> tuple[int, int]:
    """Bitmap offsets of a sky layer (``Parallax`` draw ``0x42D6B0``, §2.11.c):
    :func:`parallax_bg.grid_origin` reduced modulo the period.
    """
    p = _params(sprite.entry, 6)
    gx, gy = parallax_bg.grid_origin(sprite, plane_x, plane_y, ticks)
    if p[0] > 0:
        ox = -(gx % p[0])
    else:
        ox = -(gx + sprite.dx)
    if p[1] > 0:
        oy = -(gy % p[1])
    else:
        oy = -(gy + sprite.dy)
    return ox, oy


def _backdrop_key(level: Level) -> tuple:
    """All that a zoom section's :class:`BackdropCache` is made from: the colours and the planes
    that are not drawn at a distance."""
    head = level.palette_head
    return (
        tuple(cached_head_palette565(head, slot).words for slot in range(PALETTE_SLOT_COUNT)),
        tuple(id(plane) for plane in level.backdrops if plane.plane not in level.zoom_planes),
    )


_CACHES: dict[int, tuple[weakref.ref, BackdropCache]] = {}


def backdrop_cache(level: Level) -> BackdropCache:
    """The level's :class:`BackdropCache`, built on first use (by identity).

    ``Level`` is frozen and unhashable (it holds a dict), so the cache is a
    module-level map keyed by ``id(level)`` and dropped by a weakref callback.  The plane views of
    a zoom section share one cache when their pictures are the same (:func:`_backdrop_key`), so
    that a hero who changes plane does not pay for a new one.
    """
    key = id(level)
    hit = _CACHES.get(key)
    if hit is not None and hit[0]() is level:
        return hit[1]
    cache = None
    if level.zoom_planes:
        mine = _backdrop_key(level)
        for view in level.planes.values():
            other = _CACHES.get(id(view))
            if other is not None and other[0]() is view and _backdrop_key(view) == mine:
                cache = other[1]
                break
    if cache is None:
        cache = _build_backdrop_cache(level)
    _CACHES[key] = (weakref.ref(level, lambda _r, k=key: _CACHES.pop(k, None)), cache)
    return cache


def prepare_scaled_art(level: Level, k: int, warm: Callable[[], object] | None = None) -> None:
    """Build the level's k-scaled backdrop art up front, with one stderr line (none at k == 1).

    ``warm`` (UPS-8) runs after the backdrops and inside the same message: a discarded draw of
    the level's first frame, which builds the tile bands, the window indexes and the scaled
    stamps of the first view now rather than during the first frame shown.
    """
    if level.zoom_planes:  # the first crossing must not wait for the other plane's art
        zoom_art(level, k, lambda record: _tile_slot(record, level.cells)).prepare()
        for plane in level.hero_planes:
            backdrops = backdrop_cache(level.on_plane(plane))
            if k == 1:
                backdrops.prepare_scaled(1)
    elif k == 1 and has_towers(level):  # drawn as block copies from its first frame on
        backdrop_cache(level).prepare_scaled(1)
    if k <= 1:
        return
    print(f"sprite scale {k}: preparing art ...", file=sys.stderr, flush=True)
    t0 = time.perf_counter()
    for plane in level.hero_planes if level.zoom_planes else (level.playfield,):
        backdrop_cache(level.on_plane(plane)).prepare_scaled(k)
    if warm is not None:
        warm()
    print(f"sprite scale {k}: ... done in {time.perf_counter() - t0:.1f} s", file=sys.stderr, flush=True)


def _build_backdrop_cache(level: Level) -> BackdropCache:
    return BackdropCache(level)


def backdrop_report(level: Level) -> str:
    """The ``backdrop:`` block of the slice report; empty without backdrops."""
    if not level.backdrops:
        return ""
    lines: list[str] = []
    fixed = variants = False
    keyed_planes: list[int] = []
    removed_planes: list[int] = []
    for plane in reversed(level.backdrops):
        n = plane.plane
        slots = backdrop_tile_slots(level, n)
        p = scroll_map_params(plane)
        if not slots:
            tiles = "tiles (empty)"
        else:
            tag = ",".join(str(s) for s in slots)
            if p is None:
                fixed = True
                tiles = f"tiles, fixed at (0, 0) [H], tile slot {tag} [V]"
            else:
                drift = f", drift {p[0]}/{p[2]}" if p[0] or p[2] else ""
                tiles = (
                    f"tiles, scroll {p[1]}%/{p[3]}% {p[4]:+d}/{p[5]:+d}{drift}, "
                    f"tile slot {tag} [V]"
                )
        if sum(1 for e in plane.scroll if e.name == "ScrollMap") > 1:
            variants = True
        if level.variant_key is not None and any(
            e.name == "ScrollMap" and e.flags & 1 and _params(e)[6] == level.variant_key
            for e in plane.scroll
        ):
            keyed_planes.append(n)
        elif p is None and any(e.name == "ScrollMap" for e in plane.gnmy):
            removed_planes.append(n)  # §2.58.b: a keyed placement that does not match is not built
        lines.append(f"backdrop plane {n}: {tiles}")
        for sprite in plane.parallax:
            q = _params(sprite.entry, 6)
            lines.append(
                f"backdrop plane {n}: sky Parallax, {q[0]}x{q[1]} period, "
                f"drift {q[2]}/100 px/tick, ratio {q[3]}%/{q[5]}%, "
                f"palette slot {sprite.palette_slot} [V]"
            )
        missed = sum(1 for e in plane.scroll if e.name == "Parallax") - len(plane.parallax)
        if missed:
            lines.append(
                f"backdrop plane {n}: {missed} Parallax placement(s) unresolved "
                "(no PARA sprite) -> placeholder fill [H]"
            )
    if fixed:
        lines.append("backdrop: plane without ScrollMap stays fixed at (0, 0) [H]")
    key = level.variant_key
    if keyed_planes:
        lines.append(
            f"backdrop: keyed ScrollMap variant (key {key}) selected on planes "
            f"{', '.join(str(n) for n in sorted(keyed_planes))} "
            "(sub-level + 10 * section + 11) [V, §2.58.b]"
        )
    elif key is not None:
        lines.append(
            f"backdrop: no keyed ScrollMap variant matches key {key}: defaults used [V, §2.58.b]"
        )
    elif variants:
        lines.append(
            "backdrop: no variant key given: the default ScrollMap (flags bit 0 clear) is used"
        )
    if removed_planes:
        lines.append(
            "backdrop: keyed ScrollMap that does not match key "
            f"{key} removed (no default to take its place) on planes "
            f"{', '.join(str(n) for n in sorted(removed_planes))} [V, §2.58.b]"
        )
    lines.append(
        "backdrop: palette set = the HEAD of the plane the level is loaded for, in every "
        "plane the hero enters [V, §2.11.e]"
    )
    lines.append(
        "backdrop: playfield Parallax is drawn in front of the hero (S0-13, §2.42.g) "
        "or behind it by its depth index (BON-O6, §2.68.g)"
    )
    return "\n".join(lines)


def _draw_under_tiles(fb, level: Level, state: GameState, palettes, sprite_palette, cam_x: int, cam_y: int) -> None:
    """The objects of one plane whose depth is below its tiles."""
    draw_water_back(fb, state, palettes, cam_x, cam_y)  # S0-10b: WAV1 + BACK, depth 134
    draw_ballons(fb, state, palettes, cam_x, cam_y, BELOW)  # S0-13: a young balloon, depth 136
    draw_airship(fb, state, palettes, cam_x, cam_y, AIR_BELOW)  # LV-31: BOSS 28, smoke 27, bombs 22-9


def _draw_tile_plane(fb, level: Level, state: GameState, palettes, sprite_palette, cam_x: int, cam_y: int) -> None:
    """The tiles of the plane ``level`` is a view of, 1 : 1."""
    section = level.sections[level.playfield]
    plane = section.plane
    tiles = section.tiles
    cells = level.cells
    tile_palette = cached_head_palette565(level.palette_head, DEFAULT_PALETTE_SLOT)
    if bake.ENABLED and isinstance(fb.pixels, array):
        # UPS-7: the tile plane never changes in a level, so in a buffer of words it is baked once
        # (in bands) and only the camera window is copied; every moving thing is drawn below.
        baked = bake.tile_bake(level, fb.scale, CELL_PX)
        for copy_x in plane_copies(cam_x, fb.width, level.width_px):
            baked.draw(fb, copy_x, cam_y)
    else:
        cy0 = max(0, cam_y // CELL_PX)
        cy1 = min(plane.height_cells - 1, (cam_y + fb.height - 1) // CELL_PX)
        for copy_x in plane_copies(cam_x, fb.width, level.width_px):
            cx0 = max(0, copy_x // CELL_PX)
            cx1 = min(plane.width_cells - 1, (copy_x + fb.width - 1) // CELL_PX)
            for cell_y in range(cy0, cy1 + 1):
                for cell_x in range(cx0, cx1 + 1):
                    tile_word = plane.at(cell_x, cell_y).tile_word
                    if 0 <= tile_word < len(tiles):
                        fb.blit_tile(
                            tiles[tile_word],
                            cells,
                            tile_palette,
                            cell_x * CELL_PX - copy_x,
                            cell_y * CELL_PX - cam_y,
                            layout="2x2",
                        )


def _draw_behind_hero(
    fb, level: Level, state: GameState, palettes, sprite_palette, cam_x: int, cam_y: int, live: bool = True
) -> None:
    """The objects of one plane between its tiles and the hero; ``live``: it is the hero's plane."""
    draw_parallax_behind(fb, state, palettes, cam_x, cam_y)  # BON-O6: depth 147/148, on the tiles
    draw_flashes(fb, state, palettes, cam_x, cam_y)  # BON-B3c: depth 147 [H: order within it]
    overlay_gnmy(fb, level.marker_entries(), cam_x, cam_y)
    draw_placed_sprites(
        fb,
        flower_draw_sprites(  # LV-09: after the swings
            level,
            state,
            swing_draw_sprites(  # LV-08: after every other placed sprite
            level,
            state,
            thief_draw_sprites(
            level,
            beestje_draw_sprites(
                bag_draw_sprites(
                    lorock_draw_sprites(
                        level,
                        state,
                        revive_draw_sprites(
                            level,
                            state,
                            kippfelsen_draw_sprites(  # LV-04
                                level,
                                state,
                                seesaw_draw_sprites(
                                    level,
                                    state,
                                    tree_draw_sprites(
                                        level,
                                        state,
                                        mega_draw_sprites(
                                            level,
                                            state,
                                            tonnetje_draw_sprites(  # LV-06
                                                level,
                                                state,
                                                boot_draw_sprites(
                                                    level,
                                                    state,
                                                    magicbox_draw_sprites(  # LV-23
                                                        level,
                                                        state,
                                                        pad_draw_sprites(level, state),
                                                        cam_y,
                                                    ),
                                                    cam_y,
                                                ),
                                                cam_y,
                                            ),
                                            cam_y,
                                        ),
                                        cam_y,
                                    ),
                                    cam_y,
                                ),
                                cam_y,
                            ),
                        ),
                    ),
                    state,
                ),
                state,
            ),
        ),
            cam_y,
        ),
            cam_y,
        ),
        sprite_palette,
        cam_x,
        cam_y,
        skip_henc=bool(level.enemy_clips),
        skip_bridge=bool(level.zoom_planes),
        palettes=palettes,
    )
    draw_enemies(fb, level, state.entities.enemies, sprite_palette, cam_x, cam_y)
    draw_barrels(fb, state, palettes, cam_x, cam_y)  # LV-14a: depth 148, before the hero
    draw_pots(fb, level, state, palettes, cam_x, cam_y)
    draw_rocks(fb, level, state, palettes, cam_x, cam_y)  # FL40: in front of the pot
    draw_booms(fb, level, state, palettes, cam_x, cam_y)  # FL47: no ground clip
    draw_pot_items(fb, level, state, palettes, cam_x, cam_y)
    draw_lids(fb, level, state, palettes, cam_x, cam_y)  # FL38: in front of the pot
    draw_moneybags(fb, level, state, palettes, cam_x, cam_y)
    draw_thieves(fb, level, state, palettes, cam_x, cam_y)  # FL50: depth index 2
    draw_lemmings(fb, state, palettes, cam_x, cam_y, DEPTH_BEHIND)  # FL36: depth 148, before the hero
    draw_lorocks(fb, level, state, sprite_palette, cam_x, cam_y)
    draw_bubbles(fb, level, state, palettes, cam_x, cam_y)  # S0-20: depth index 1, behind the hero
    if live:
        draw_hook(fb, level, state, palettes, sprite_palette, cam_x, cam_y)  # LV-21: links 1, head 2
    if live:
        draw_trapdoor(fb, state, sprite_palette, cam_x, cam_y)  # depth 148, behind the hero (FL30)
    draw_finish_lifts(fb, state, palettes, cam_x, cam_y)  # S0-10: the Finish lift, same depth
    draw_finish_sparkles(fb, state, palettes, cam_x, cam_y)  # FL108: STE1-4, depth 1 [H: here]
    draw_magic_box_sparks(fb, state, palettes, cam_x, cam_y)  # §2.61.c: the same clips and depth
    draw_water_children(fb, state, palettes, cam_x, cam_y, front=False)  # SPLA, depth 147
    draw_vissekops(fb, state, palettes, cam_x, cam_y, front=False)  # S0-11: the fish + BUB [H depth]
    draw_blowfish(fb, state, palettes, cam_x, cam_y)  # LV-06: the follower, scaled [H depth]
    draw_boot_children(fb, state, palettes, cam_x, cam_y)  # LV-06: cork + SPL4, depth 1 [H]
    draw_tonnetje_children(fb, state, palettes, cam_x, cam_y)  # LV-06: SPL4; clears the cap
    draw_ballons(fb, state, palettes, cam_x, cam_y, BEHIND)  # S0-13: balloon 146-148, the bomb 148
    draw_airship(fb, state, palettes, cam_x, cam_y, AIR_BEHIND)  # LV-31: Obstacle 7, EndSpikes 0, hull 1
    if live:
        draw_helmet(fb, level, state.projectile, palettes, cam_x, cam_y)
    # FL29: Ufos bugs of depth 147/148 pass behind the hero (150); 152/154 and Beestjes in front.
    draw_critters(fb, level, state.critters, cam_x, cam_y, front=False)


def _draw_hero(fb, level: Level, state: GameState, palettes, sprite_palette, cam_x: int, cam_y: int) -> None:
    # Clip choice is data: the pure selector names a (tag, pose index) pair, the
    # level's clip table resolves it to a whole-body pose.  No branch per clip
    # lives here, so AN4's air states / AN5's duck / AN6's idle change the
    # selector, not this function.
    tag, pose_index = select_clip(state.player)
    if state.player.in_water or state.player.in_bubble:  # S0-10b: row 6, ``DROW`` (LV-24: 0x800000)
        # absent clip = current pose [H]; a carried hero counts his own ticks (§2.61.e, [H])
        age = state.player.bubble_age if state.player.in_bubble else state.player.water_age
        drown = level.clip_pose(PLAYER_WATER_ANIM, age // DROW_POSE_TICKS)
        if drown is not None:
            tag, pose_index = PLAYER_WATER_ANIM, age // DROW_POSE_TICKS
    pose = level.clip_pose(tag, pose_index)
    # FL30 (§2.20.b): the hero's top clip, a world y line; rows above it are not drawn.
    clip_top = state.entry.hero_clip_top if state.entry is not None else None
    clip_top = hero_clip_top(state, clip_top)  # S0-10: swallowed by the Finish lift
    clip_line = None if clip_top is None else clip_top - cam_y
    box_line = magic_box_clip_line(state)  # LV-23: the sprite is cut below the box's mouth
    box_line = None if box_line is None else box_line - cam_y

    def blit_hero(
        indices, width: int, height: int, x: int, y: int, palette=sprite_palette
    ) -> None:
        if clip_line is not None and y < clip_line:
            cut = min(clip_line - y, height)
            if cut >= height:
                return
            source, start = indices, cut * width
            indices = derived(source, ("from", start), lambda: source[start:])
            height, y = height - cut, y + cut
        if box_line is not None and y + height > box_line:  # rows at or below the line
            keep = max(box_line - y, 0)
            if keep == 0:
                return
            source = indices
            indices = derived(source, ("to", keep * width), lambda: source[: keep * width])
            height = keep
        fb.blit_sprite(indices, width, height, palette, x, y)

    if state.player.hidden:
        # hotspot: FL35 (§2.22.a): flag 0x4 skips the hero; the burst takes its depth slot.
        draw_burst(fb, state, sprite_palette, cam_x, cam_y)
    elif pose is not None and hero_blink_hidden(state.blink_frames):
        pass  # §2.27.a blink: the sprite is skipped on some render frames
    elif pose is not None:
        # One whole-body sprite per pose (anim_clip.resolve_body_poses).  The
        # clip stores a single facing (+x), so left is a horizontal flip of the
        # pixels.  Placement is the original's verified rule: top-left =
        # origin + (dx, dy), y down, mirrored about the origin column for
        # facing -x, dy applied as-is on top of the physics y
        # (docs/file-formats.md 2.6.2 c [V]).  The origin itself is this
        # engine's chosen mapping -- see pose_origin.
        # S0-18 (§2.43.e) WAHL and S0-20 (§2.45.d) BUI1: every layer through its own chunk's
        # palette slot (the overlay only while the helmet is worn).
        wheel_open = tag in (PLAYER_WHEEL_ANIM, PLAYER_BUI1_ANIM, *PLAYER_HOOK_ANIMS)

        def draw_body() -> None:
            pixels = pose.pixels
            if state.player.facing < 0:
                pixels = anim_clip.mirrored(pixels)
            sx, sy = pose_top_left(state.player, pose)
            slot = pose.palette_slot if wheel_open else None  # the body's own chunk's slot
            blit_hero(
                pixels.indices,
                pixels.width,
                pixels.height,
                sx - cam_x,
                sy - cam_y,
                sprite_palette if slot is None else palettes(slot),
            )

        # FL94 (§2.46.e): the pose's other slot-0 layers (CLI3's blink), always drawn, each
        # through its own chunk's palette slot.  §2.28.c: the worn helmet is the pose's slot-1
        # layer.  All are painted with the body in the original's order (§2.6.2 d [V]).
        extra = level.clip_extras(tag, pose_index)
        worn = level.clip_overlay(tag, pose_index) if state.helmet else ()
        for layer in anim_clip.paint_hero_order(pose, (*extra, *worn)):
            if layer is pose:
                draw_body()
                continue
            pixels = layer.pixels
            if state.player.facing < 0:
                pixels = anim_clip.mirrored(pixels)
            sx, sy = _layer_top_left(state.player, layer.dx, layer.dy, pixels.width)
            blit_hero(
                pixels.indices,
                pixels.width,
                pixels.height,
                sx - cam_x,
                sy - cam_y,
                palettes(layer.palette_slot),
            )
    elif (sprite := level.player_sprite) is not None:
        # The clip table has no pose for the chosen tag (a world whose MAIN.WLD
        # lacks the clip): reuse the standing sprite rather than inventing art.
        # No dx/dy here, so this and the marker path keep their centred /
        # bottom-pinned placement.
        # Standing pose: centre the sprite on the player's collision box; feet at
        # its bottom.  Flipped to the facing direction.
        if state.player.facing < 0:
            sprite = anim_clip.mirrored(sprite)
        sx = int(state.player.centre_x - sprite.width / 2) - cam_x
        sy = int(state.player.y + state.player.height - sprite.height) - cam_y
        blit_hero(sprite.indices, sprite.width, sprite.height, sx, sy)
    else:
        # No global bank (synthetic world): fall back to the player marker so
        # camera-follow stays visible without a sprite.
        sx = int(state.player.x) - cam_x
        sy = int(state.player.y) - cam_y
        top = sy if clip_line is None else max(sy, clip_line)
        if top < sy + state.player.height:
            fb.fill_rect(sx, top, state.player.width, sy + state.player.height - top, COLOUR_PLAYER)


def _draw_over_hero(
    fb, level: Level, state: GameState, palettes, sprite_palette, cam_x: int, cam_y: int, live: bool = True,
    before_water: Callable[[], object] | None = None,
) -> None:
    """The objects of one plane in front of the hero; ``live``: it is the hero's plane.

    ``before_water`` draws what lies between the last of them and the water's front (depth 158)."""
    if live:
        draw_puff(fb, state, palettes, cam_x, cam_y)  # depth 154, in front of the hero (FL30)
    draw_finish_puffs(fb, state, palettes, cam_x, cam_y)  # BON-B5b: the lift's change
    if live:
        draw_coins(fb, state, palettes, cam_x, cam_y)  # BON-B3c: landing coins, depth 154
    draw_lemmings(fb, state, palettes, cam_x, cam_y, DEPTH_FRONT)  # FL36: the umbrella, depth 154
    if live:
        origin = pose_origin(state.player)  # FL50: depth key 1000, over the hero
        draw_clinging_thieves(fb, level, state, palettes, origin, cam_x, cam_y)

    draw_critters(fb, level, state.critters, cam_x, cam_y, front=True)
    draw_rising_bubbles(fb, state, palettes, cam_x, cam_y)  # LV-24: the Bubble's EINS [H depth]
    draw_water_children(fb, state, palettes, cam_x, cam_y, front=True)  # BUBL 152, SPL2 154
    draw_vissekops(fb, state, palettes, cam_x, cam_y, front=True)  # SPL4 154
    draw_kippfelsen_children(fb, state, palettes, cam_x, cam_y)  # LV-04: SPL3 + SPL4, 154
    draw_ballons(fb, state, palettes, cam_x, cam_y, FRONT)  # S0-13: explosion 152, big balloon 152/154
    draw_airship(fb, state, palettes, cam_x, cam_y, AIR_FRONT)  # LV-31: bombs from size 1000, debris, blast
    draw_barrel_blasts(fb, state, palettes, cam_x, cam_y)  # LV-14a: EINS, debris, BOOM, 152
    draw_boulder_rocks(fb, state, palettes, cam_x, cam_y)  # LV-14b: the three rocks, 152
    draw_parallax_layers(fb, state, palettes, cam_x, cam_y)  # S0-13: shafts 152, beanstalk 154
    if before_water is not None:
        before_water()
    draw_water_front(fb, state, palettes, cam_x, cam_y)  # S0-10b: WAV2 + WAV3, depth 158


def render_tiles(
    level: Level,
    state: GameState,
    *,
    viewport: tuple[int, int] | None = None,
    text_box: str = "original",
    sprite_scale: int = 1,
) -> Frame:
    """Compose the visible tile art: MAP -> TTAB -> CELL -> HEAD palette.

    Walks the ``MAP`` cells visible under the camera and, for each, resolves
    its ``tile_word`` to the playfield's ``TTAB`` record and blits the record's
    four ``CELL`` blocks in the verified 2x2 column-major order with the ``HEAD`` palette
    (slot 1) and index-0 transparency.  A ``tile_word`` outside the plane's
    ``TTAB`` bank leaves the backdrop untouched — it is never repaired.

    The backdrop (transparent regions) is :data:`COLOUR_SKY`, a placeholder:
    the real parallax/sky layer is a separate plane this card does not draw.
    The playfield's ``GNMY`` placements are overlaid as markers styled by the
    placement's ``NMY`` name — ``Start`` (spawn), ``Exit`` and ``Moneybag``
    (collectable) distinct, every other name one grey "other type" bucket
    (Q32 **[V]**; the remaining handlers are unmapped, so nothing is invented)
    — then the player is overlaid last so camera-follow and scrolling stay
    visible.  The player is drawn from the level's **clip table**
    (:meth:`lomax_modern.engine.level.Level.clip_pose`): the pure
    :func:`lomax_modern.engine.state.select_clip` names a ``(tag, pose index)``
    pair and the table resolves it to a whole-body pose (standing ``STA1``,
    ``WALK``/``RUN`` by ``|vx|`` on the ground, ``LND1`` after a straight
    landing, ``JMP1``/``JMP2``/``FLO1``/``FLO2`` in the air), blitted through the
    ``HEAD`` palette with index-0 transparency.  A world without the global bank
    (a synthetic world) falls back to the marker.
    """
    vw, vh = viewport if viewport is not None else (state.view_w, VIEWPORT_HEIGHT)
    cam_x, cam_y = shaken_camera(level, state, vw, vh)
    # Tiles and sprites resolve their palette indices through *different* slots:
    # tiles through the tile slot (1), ANIM sprites through the sprite slot (0).
    # See ``art.SPRITE_PALETTE_SLOT`` — the hero's true colours live in slot 0.
    sprite_palette = cached_head_palette565(level.palette_head, SPRITE_PALETTE_SLOT)
    # Placed/entity sprites: each through its own ANIM chunk's slot (§2.11.e [V]).
    palettes = slot_palettes(level.palette_head, sprite_palette)

    # A zoom section copies two whole tile planes and four backdrops a frame, a level with 3-D
    # towers thousands of rows of them: block copies.  A widescreen view too: in an array of words
    # a fade works on byte planes and the window takes the frame unconverted, where a list costs a
    # Python step per pixel for both (3.2 at 426 px missed the frame-rate gate with it).
    words = bake.ENABLED and (
        vw > VIEWPORT_WIDTH or bool(level.zoom_planes) or has_towers(level)
    )
    fb = new_framebuffer(vw, vh, COLOUR_SKY, sprite_scale, words=words)
    if level.backdrops:
        # Backdrop planes (and their sky) go under the playfield, back to front.
        birds = birds_drawer(level, state.critters, fb, cam_x, cam_y)
        backdrop_cache(level).draw(fb, cam_x, cam_y, state.tick_count, birds)
    if level.zoom_planes:  # VILLAGE 2.0, 2.1, 4.0 (§2.69): several playfields in depth
        draw_zoom_world(fb, level, state, palettes, sprite_palette, cam_x, cam_y)
    else:
        # §2.65.c: the 3-D towers of 1.0 and 1.1, each part before the first thing of a higher depth.
        towers = tower_pictures(state, cam_x, cam_y, vw, sprite_scale)

        def draw_towers(below: int) -> None:
            while towers and towers[0][0] < below:
                draw_wide(fb, towers.pop(0)[1])

        draw_towers(WATER_BACK_DEPTH)
        _draw_under_tiles(fb, level, state, palettes, sprite_palette, cam_x, cam_y)
        draw_towers(TILE_DEPTH)
        _draw_tile_plane(fb, level, state, palettes, sprite_palette, cam_x, cam_y)
        draw_towers(TILE_DEPTH + 1)
        _draw_behind_hero(fb, level, state, palettes, sprite_palette, cam_x, cam_y)
        draw_towers(HERO_DEPTH)
        _draw_hero(fb, level, state, palettes, sprite_palette, cam_x, cam_y)
        _draw_over_hero(
            fb, level, state, palettes, sprite_palette, cam_x, cam_y,
            before_water=lambda: draw_towers(WATER_FRONT_DEPTH),
        )  # fmt: skip
        draw_towers(256)
    draw_boulder_signs(fb, state, palettes)  # LV-14b: the warning sign, depth -1 (screen-fixed)
    # FL28: the wizard's text box, in screen space, before the HUD.
    draw_text_boxes(fb, level, state, palettes, style=text_box)
    draw_banner(fb, state, palettes)  # LET'S GO!, screen space (FL30)
    draw_finish_banner(fb, state, palettes)  # S0-10: banner kind 4, drawn while locked
    draw_airship_banner(fb, state, palettes)  # LV-32: banner kind 6, the Airship's defeat
    draw_time_out_banner(fb, state, palettes)  # BON-B4: banner kind 3, TIME OUT

    draw_timers(fb, state, palettes)  # BON-B3a: the clock, screen space, depth -1

    # The HUD goes last, in screen coordinates (not camera-relative).
    if level.hud is not None:
        level.hud.draw(fb, state, sprite_palette)
    draw_wheel(fb, level, state, palettes, sprite_palette, cam_x, cam_y)  # S0-18: depth 249
    apply_exit_fade(fb, state)  # [H] S0-02: the dissolve out of an Exit (§2.38.b)
    apply_fade(fb, state)  # [H] uniform fade from black at every (re)start (FL30)

    frame = Frame(1, 1)  # PHYSICAL: logical size * k
    frame.width, frame.height, frame.scale = vw * sprite_scale, vh * sprite_scale, sprite_scale
    frame.pixels = fb.pixels
    return frame
