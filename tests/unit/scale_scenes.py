"""Rich synthetic scenes for the sprite-scale golden tests (UPS-1 step A).

Not a test module.  Every scene is built from synthetic fixtures only (no game bytes) and is
deterministic: no clock, no random, no environment.  ``SCENES[name](scale)`` returns the
finished frame as a :class:`SceneResult`; ``width`` / ``height`` are the LOGICAL size and
``pixels`` are u16 words, row-major at the PHYSICAL size ``width * scale`` x ``height * scale``.

``scale`` is 1 or 2.  Only ``scale == 1`` exists in the engine today; the ``scale > 1``
branches of :func:`make_fb` and :func:`render_level` import the k-times names lazily, so
this module imports (and the 1x goldens run) before those names exist.  Those two helpers are
the only places that change when the engine grows a ``sprite_scale``.
"""

from __future__ import annotations

import tempfile
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from types import SimpleNamespace

from lomax_modern import anim_clip
from lomax_modern.anim_nmy import AnimPixels
from lomax_modern.art import FLIP_H, FLIP_V, Cell, TileRecord, TileSlot
from lomax_modern.engine import Input, load_level, new_game_state, render_tiles
from lomax_modern.engine import lorock as lk
from lomax_modern.engine.entry import apply_exit_fade, apply_fade
from lomax_modern.engine.hud import (
    HUD_ELEMENTS,
    Hud,
    HudClip,
    HudSprite,
    optional_clips,
    required_clips,
)
from lomax_modern.engine.level import PLAYER_CLIMB_HANG_ANIM, PLAYER_CLIP_TAGS
from lomax_modern.engine.render import COLOUR_SKY, backdrop_cache, draw_placed_sprites
from lomax_modern.engine.state import CameraRig
from lomax_modern.engine.water import draw_water_back, draw_water_front
from lomax_modern.renderer import Framebuffer, Palette565
from tests.fixtures.synth import (
    anim_frames_payload,
    anim_payload,
    backdrop_world,
    main_world_with_clips,
)
from tests.fixtures.water import water_state, with_art
from tests.unit.test_backdrop_render import K7, RECORDS, make_level, playfield, scroll
from tests.unit.test_text_box_readable import FONT, LINES
from tests.unit.test_text_box_readable import PALETTE as TEXT_PALETTE

HEIGHT = 240
NARROW, WIDE = 320, 426


@dataclass(frozen=True)
class SceneResult:
    width: int  # logical
    height: int  # logical
    pixels: Sequence[int]  # u16 words at (width * scale) x (height * scale)


# --- the two scale-dependent helpers ------------------------------------------------------


def make_fb(w: int, h: int, fill: int, scale: int):
    """A framebuffer for a ``w`` x ``h`` LOGICAL view at ``scale`` (the one buffer factory)."""
    if scale > 1:
        from lomax_modern.renderer import new_framebuffer

        return new_framebuffer(w, h, fill, scale)
    return Framebuffer(w, h, fill)


def render_level(level, state, scale: int):
    """``render_tiles`` of ``level`` / ``state``; the ``sprite_scale`` keyword only when > 1."""
    if scale > 1:
        return render_tiles(level, state, sprite_scale=scale)
    return render_tiles(level, state)


# --- shared small builders ----------------------------------------------------------------

_PALETTES: dict[int, Palette565] = {}


def pal(slot: int = 0) -> Palette565:
    """A palette whose 256 words differ per (slot, index); index 0 is the transparent key."""
    if slot not in _PALETTES:
        words = tuple((slot * 2477 + i * 263 + 0x0421) & 0xFFFF for i in range(256))
        _PALETTES[slot] = Palette565(slot, words)
    return _PALETTES[slot]


def palettes(slot: int) -> Palette565:
    return pal(slot)


BANDS = (0xF800, 0x07E0, 0x001F, 0xFFE0, 0xF81F, 0x07FF, 0x8410, 0xFD20)


def stripes(fb, w: int, h: int) -> None:
    """A non-uniform backdrop: vertical colour bands crossed by two horizontal ones."""
    for i, x in enumerate(range(0, w, 16)):
        fb.fill_rect(x, 0, 16, h, BANDS[i % len(BANDS)])
    fb.fill_rect(0, 60, w, 14, 0x2104)
    fb.fill_rect(0, 150, w, 9, 0xFFFF)


def bitmap(w: int, h: int, seed: int) -> tuple[int, ...]:
    """Asymmetric palette indices of a ``w`` x ``h`` sprite; some zeros (transparent)."""
    return tuple(
        0 if (x * 5 + y * 3 + seed) % 7 == 0 else 1 + (x * 3 + y * 5 + seed * 2) % 200
        for y in range(h)
        for x in range(w)
    )


def result(fb, w: int, h: int = HEIGHT) -> SceneResult:
    return SceneResult(w, h, fb.pixels)


# --- 1: tiles, cells, clipping ------------------------------------------------------------


def tiles(scale: int) -> SceneResult:
    w = NARROW
    fb = make_fb(w, HEIGHT, 0x18C3, scale)
    stripes(fb, w, HEIGHT)
    cells = tuple(
        Cell(
            n,
            bytes(
                0 if (x + 2 * y + n) % 5 == 0 else 1 + (x * 7 + y * 3 + n * 11) % 250
                for y in range(8)
                for x in range(8)
            ),
        )
        for n in range(4)
    )
    p0, p3 = pal(0), pal(3)
    for i, flip in enumerate((0, FLIP_H, FLIP_V, FLIP_H | FLIP_V)):
        fb.blit_cell(cells[0], p0, 8 + i * 12, 8, flip=flip)
    record = TileRecord(
        0,
        (
            TileSlot(0, 0),
            TileSlot(1, FLIP_H),
            TileSlot(2, FLIP_V),
            TileSlot(3, FLIP_H | FLIP_V),
        ),
    )
    other = TileRecord(
        1, (TileSlot(3, 0), TileSlot(2, 0), TileSlot(1, FLIP_V), TileSlot(0, FLIP_H))
    )
    fb.blit_tile(record, cells, p0, 70, 20, layout="2x2")
    fb.blit_tile(other, cells, p3, 100, 20, layout="2x2")  # another palette slot
    fb.blit_tile(record, cells, p3, 130, 20, layout="strip")
    fb.fill_rect(20, 80, 30, 12, 0x07E0)
    fb.fill_rect(-6, 100, 20, 10, 0xF800)  # off the left edge
    fb.fill_rect(w - 9, 120, 20, 7, 0x001F)  # off the right edge
    for k in range(12):
        fb.set(160 + k, 90 + (k * 3) % 11, 0xFFFF)
    fb.set(-1, 5, 0xFFFF)  # silently clipped
    # clipping at every edge
    fb.blit_tile(record, cells, p0, -5, -5, layout="2x2")
    fb.blit_tile(other, cells, p3, w - 9, 100, layout="2x2")
    fb.blit_tile(record, cells, p0, 150, HEIGHT - 7, layout="2x2")
    fb.blit_tile(other, cells, p3, -12, 180, layout="2x2")
    fb.blit_cell(cells[2], p3, w - 3, -3, flip=FLIP_H)
    fb.blit_cell(cells[1], p0, 200, HEIGHT - 4, flip=FLIP_V)
    return result(fb, w)


# --- 2: backdrop planes with a periodic sky, wrapping ------------------------------------


def _backdrop_level(tmp: Path):
    sprite = anim_payload(1, width=8, height=6, flags=4, pixels=bytes(bitmap(8, 6, 3)))
    records = [
        RECORDS[0],
        ("Parallax", K7, [("PARA", [(1, 1, -3, -2, 0)])]),
        RECORDS[2],
    ]
    sky = {
        "w": 4,
        "h": 4,
        "gnmy": [
            (1, 10, 9, 0, (24, 18, 0, 0, 0, 0, 0), None),
            scroll((0, 100, 0, 100, 0, 0, 0)),
        ],
    }
    far = {
        "w": 20,
        "h": 15,
        "tiles": {
            (0, 0): 1,
            (3, 2): 2,
            (7, 5): 3,
            (12, 1): 4,
            (13, 9): 5,
            (18, 12): 6,
            (19, 0): 7,
            (5, 11): 2,
            (10, 7): 6,
        },
        "gnmy": [scroll((0, 50, 0, 20, 0, 0, 0))],
    }
    return make_level(
        tmp,
        [playfield(), sky, far],
        (1, 2),
        records=records,
        sprites=[sprite],
        tile_slots={1: 1, 2: 2, 3: 3, 4: 4, 5: 5, 6: 6, 7: 7},
    )


def _backdrop_scene(scale: int, cam: tuple[int, int], ticks: int) -> SceneResult:
    fb = make_fb(WIDE, HEIGHT, COLOUR_SKY, scale)
    with tempfile.TemporaryDirectory() as d:
        level = _backdrop_level(Path(d))
        backdrop_cache(level).draw(fb, cam[0], cam[1], ticks)
    return result(fb, WIDE)


def backdrop_wrap_a(scale: int) -> SceneResult:
    return _backdrop_scene(scale, (100, 40), 0)


def backdrop_wrap_b(scale: int) -> SceneResult:
    # the 320 px tile plane (period < 426) always has its seam in view; here the sky's too
    return _backdrop_scene(scale, (437, 97), 7)


# --- 3: asymmetric sprite, mirrored, placed and cut by the edge ---------------------------


def sprite_mirrored(scale: int) -> SceneResult:
    w = NARROW
    fb = make_fb(w, HEIGHT, 0x2945, scale)
    stripes(fb, w, HEIGHT)
    px = AnimPixels(
        7,
        5,
        (
            1,
            1,
            1,
            0,
            2,
            3,
            4,
            1,
            5,
            0,
            0,
            2,
            6,
            4,
            7,
            0,
            8,
            0,
            0,
            0,
            9,
            1,
            0,
            0,
            0,
            0,
            0,
            0,
            0,
            3,
            3,
            0,
            4,
            0,
            5,
        ),
    )
    p = pal(0)
    fb.blit_sprite(px.indices, px.width, px.height, p, 20, 30)
    m = anim_clip.mirrored(px)
    fb.blit_sprite(m.indices, m.width, m.height, p, 50, 30)
    placed = [
        SimpleNamespace(
            x=w - 3,
            y=100,
            width=7,
            height=5,
            indices=px.indices,
            palette_slot=0,
            rot=0,
            entry=SimpleNamespace(name="Beestjes"),
        ),
        SimpleNamespace(
            x=-2,
            y=130,
            width=7,
            height=5,
            indices=m.indices,
            palette_slot=0,
            rot=0,
            entry=SimpleNamespace(name="Beestjes"),
        ),
        SimpleNamespace(
            x=100,
            y=HEIGHT - 3,
            width=7,
            height=5,
            indices=px.indices,
            palette_slot=0,
            rot=0,
            entry=SimpleNamespace(name="Beestjes"),
        ),
        SimpleNamespace(
            x=200,
            y=100,
            width=7,
            height=5,
            indices=px.indices,
            palette_slot=2,
            rot=0,
            entry=SimpleNamespace(name="Beestjes"),
        ),
    ]
    draw_placed_sprites(fb, placed, p, 0, 0, palettes=palettes)
    return result(fb, w)


def placed_rotated(scale: int) -> SceneResult:
    """An asymmetric 11 x 6 sprite placed rotated (rot in 1/1024 turn) about its pivot."""
    w = WIDE
    fb = make_fb(w, HEIGHT, 0x2945, scale)
    stripes(fb, w, HEIGHT)
    sw, sh = 11, 6
    indices = bitmap(sw, sh, 3)

    def put(x: int, y: int, rot: int, slot: int, pivot: tuple[int, int]):
        return SimpleNamespace(
            x=x,
            y=y,
            width=sw,
            height=sh,
            indices=indices,
            palette_slot=slot,
            rot=rot,
            pivot=pivot,
            entry=SimpleNamespace(name="Tree"),
        )

    placed = [
        put(40, 40, 0, 0, (45, 43)),
        put(100, 40, 100, 1, (105, 43)),
        put(160, 100, 256, 2, (165, 103)),
        put(220, 100, 700, 3, (222, 105)),
        put(w - 5, 160, 100, 1, (w, 163)),  # cut by the right edge
        put(300, 60, 256, 0, (300, 60)),  # pivot at the sprite's own corner
    ]
    draw_placed_sprites(fb, placed, pal(0), 0, 0, palettes=palettes)
    return result(fb, w)


# --- 4: the hero pose with several layers, each its own palette slot ----------------------

#: body slot 0 (7x9), helmet slot 6 (5x3), two slot-0 extras with slots 3 (3x5) and 8 (2x6).
_BODY, _HELMET, _EXTRA_A, _EXTRA_B = (
    bitmap(7, 9, 1),
    bitmap(5, 3, 2),
    bitmap(3, 5, 4),
    bitmap(2, 6, 5),
)
_HERO_KEYFRAMES = (
    (1, 1, -4, -9, 0x00),  # body
    (
        3,
        1,
        5,
        -12,
        0x00,
    ),  # extra A, slot 3 (extras are drawn only for the per-pose clips)
    (4, 1, -9, -3, 0x00),  # extra B, slot 8
    (2, 1, -2, -14, 0x81),  # worn helmet (slot-1 layer), closes the run
)
#: every clip the engine looks up carries the same layers, so any pose the hero is in draws them
_HERO_CLIPS = tuple((tag, _HERO_KEYFRAMES) for tag in PLAYER_CLIP_TAGS)


def _hero_sprites() -> tuple[bytes, ...]:
    def frame(ti: int, px: tuple[int, ...], w: int, h: int, slot: int) -> bytes:
        return anim_frames_payload(ti, (bytes(px),), width=w, height=h, flags=slot)

    return (
        frame(0, _BODY, 7, 9, 0),
        frame(1, _HELMET, 5, 3, 6),
        frame(2, _EXTRA_A, 3, 5, 3),
        frame(3, _EXTRA_B, 2, 6, 8),
    )


def _hero_level(tmp: Path, *, tiles_: dict | None = None, planes=None, backdrops=()):
    (tmp / "MAIN.WLD").write_bytes(main_world_with_clips(_HERO_CLIPS, _hero_sprites()))
    path = tmp / "D.WLD"
    path.write_bytes(
        backdrop_world(
            planes or [{"w": 40, "h": 30, "tiles": tiles_ or {}}], records=RECORDS
        )
    )
    return load_level(path, playfield=0, backdrop_planes=backdrops)


def _pose_scene(scale: int, facing: int, view_w: int) -> SceneResult:
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        ground = {(x, 8): 1 + x % 3 for x in range(40)}
        level = _hero_level(tmp, tiles_=ground)
        state = new_game_state(level, spawn_x=150.0, spawn_y=100.0)
        state.view_w = view_w
        state.player.facing = facing
        state.player.rope = (
            0  # hanging: the clip is CLI3, a per-pose clip, so its extras draw
        )
        state.player.rope_clip, state.player.rope_frame = PLAYER_CLIMB_HANG_ANIM, 0
        state.helmet = True
        state.camera = CameraRig.snap(level, state.player, view_w)
        frame = render_level(level, state, scale)
    return SceneResult(view_w, HEIGHT, frame.pixels)


def pose_layers_own_palette(scale: int) -> SceneResult:
    return _pose_scene(scale, -1, WIDE)


def pose_layers_facing_right(scale: int) -> SceneResult:
    return _pose_scene(scale, 1, NARROW)


# --- 5: alpha sprites and the water layers ------------------------------------------------


def alpha_sprite(scale: int) -> SceneResult:
    w = NARROW
    fb = make_fb(w, HEIGHT, 0x4208, scale)
    stripes(fb, w, HEIGHT)
    p = pal(2)
    sprite = bitmap(9, 6, 7)
    for i, alpha in enumerate((30, 90, 138, 200, 255)):
        fb.blit_sprite_alpha(sprite, 9, 6, p, 14 + i * 20, 55 + i * 3, alpha)
    fb.blit_sprite_alpha(sprite, 9, 6, p, w - 4, 150, 138)  # cut by the right edge
    fb.blit_sprite_alpha(sprite, 9, 6, p, -5, 152, 138)  # cut by the left edge
    return result(fb, w)


def water_layers(scale: int) -> SceneResult:
    w = NARROW
    fb = make_fb(w, HEIGHT, 0x39C7, scale)
    stripes(fb, w, HEIGHT)
    with tempfile.TemporaryDirectory() as d:
        state = with_art(water_state(Path(d), feet=300.0))
    state.entities.water.ticks = 21
    draw_water_back(fb, state, palettes, 37, 464)
    draw_water_front(fb, state, palettes, 37, 464)
    return result(fb, w)


# --- 6: fades -------------------------------------------------------------------------------


def _colourful(scale: int) -> tuple[object, int]:
    w = NARROW
    fb = make_fb(w, HEIGHT, 0x4208, scale)
    stripes(fb, w, HEIGHT)
    fb.fill_rect(40, 20, 50, 30, 0xFFE0)
    fb.fill_rect(200, 170, 70, 40, 0x07FF)
    return fb, w


def fade_in(scale: int) -> SceneResult:
    fb, w = _colourful(scale)
    apply_fade(fb, SimpleNamespace(entry=SimpleNamespace(fade=21)))
    return result(fb, w)


def fade_exit(scale: int) -> SceneResult:
    fb, w = _colourful(scale)
    apply_exit_fade(fb, SimpleNamespace(section_end=False, fade_eval=-37))
    return result(fb, w)


def fade_black(scale: int) -> SceneResult:
    """The ``section_end`` fill: the whole multi-colour frame becomes black (one colour)."""
    fb, w = _colourful(scale)
    apply_exit_fade(fb, SimpleNamespace(section_end=True, fade_eval=0))
    return result(fb, w)


# --- 7: HUD ---------------------------------------------------------------------------------


def _hud() -> Hud:
    def clip(key: str, n: int, size: tuple[int, int], seed: int) -> HudClip:
        record, tag = key.split(".")
        poses = []
        for i in range(n):
            w, h = size[0] + i % 2, size[1] + (i // 2) % 2
            poses.append(
                (
                    HudSprite(i % 3 - 1, i % 2, w, h, bitmap(w, h, seed + i), None),
                    HudSprite(2, -1, 2, 3, bitmap(2, 3, seed + 3 * i), None),
                )
            )
        return HudClip(record, tag, tuple(poses))

    clips = {}
    for k, key in enumerate((*required_clips(), *optional_clips())):
        digits = key.endswith(("KLEI", "GROS"))
        clips[key] = clip(
            key, 10 if digits else 8, (7, 9) if key.endswith("GROS") else (5, 7), k
        )
    clips["Display.EINS"] = clip("Display.EINS", 3, (24, 8), 40)  # the three-layer box
    return Hud(clips, HUD_ELEMENTS, bonus_level=True)


def hud(scale: int) -> SceneResult:
    w = WIDE
    fb = make_fb(w, HEIGHT, 0x4208, scale)
    stripes(fb, w, HEIGHT)
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "L.WLD"
        path.write_bytes(backdrop_world([{"w": 40, "h": 30}]))
        state = new_game_state(load_level(path))
    state.tick_count = 9
    state.lives, state.coins, state.freed_lemmings = 7, 42, 13
    state.spare_helmet = True
    state.weapon_select, state.weapon_counts = (
        1,
        [0, 0, 0, 0, 0, 0],
    )  # count 0: the dim icon
    _hud().draw(fb, state, pal(0))
    return result(fb, w)


# --- 8: Lorock text boxes ---------------------------------------------------------------------


def _text_scene(scale: int, style: str, width: int) -> SceneResult:
    fb = make_fb(width, HEIGHT, 0x4208, scale)
    stripes(fb, width, HEIGHT)
    box = SimpleNamespace(spawned=True, box_alive=True, box_visible=True, lines=LINES)
    state = SimpleNamespace(entities=SimpleNamespace(lorocks=[box]))
    lk._TEXT_CACHE.clear()
    lk.draw_text_boxes(
        fb, SimpleNamespace(cset_font=FONT), state, TEXT_PALETTE, style=style
    )
    lk._TEXT_CACHE.clear()
    return result(fb, width)


def text_box_original(scale: int) -> SceneResult:
    return _text_scene(scale, "original", NARROW)


def text_box_readable(scale: int) -> SceneResult:
    return _text_scene(scale, "readable", NARROW)


def text_box_variant(scale: int) -> SceneResult:
    return _text_scene(scale, "plain", NARROW)


# --- 9: whole levels through render_tiles ---------------------------------------------------


def _full_level(scale: int, view_w: int) -> SceneResult:
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        sky = {
            "w": 4,
            "h": 4,
            "gnmy": [
                (1, 10, 9, 0, (24, 18, 0, 0, 0, 0, 0), None),
                scroll((0, 100, 0, 100, 0, 0, 0)),
            ],
        }
        far = {
            "w": 20,
            "h": 15,
            "tiles": {(2, 2): 2, (9, 6): 3, (14, 10): 4, (5, 12): 5},
            "gnmy": [scroll((0, 50, 0, 20, 0, 0, 0))],
        }
        main = {
            "w": 60,
            "h": 30,
            "tiles": {
                **{(x, 12): 1 + x % 3 for x in range(60)},
                **{(x, 9): 4 for x in range(8, 14)},
                (20, 11): 5,
                (21, 11): 5,
            },
        }
        # the sky plane needs the Parallax record and its sprite
        records = [
            RECORDS[0],
            ("Parallax", K7, [("PARA", [(1, 1, -3, -2, 0)])]),
            RECORDS[2],
        ]
        sprite = anim_payload(
            1, width=8, height=6, flags=4, pixels=bytes(bitmap(8, 6, 3))
        )
        (tmp / "MAIN.WLD").write_bytes(
            main_world_with_clips(_HERO_CLIPS, _hero_sprites())
        )
        path = tmp / "F.WLD"
        path.write_bytes(
            backdrop_world(
                [main, sky, far],
                records=records,
                sprites=[sprite],
                tile_slots={1: 1, 2: 2, 3: 3, 4: 4, 5: 5},
            )
        )
        level = load_level(path, playfield=0, backdrop_planes=(1, 2))
        state = new_game_state(level, spawn_x=150.0, spawn_y=120.0)
        state.view_w = view_w
        state.helmet = True
        state.camera = CameraRig.snap(level, state.player, view_w)
        for tick in range(14):
            state.tick(Input(right=tick < 10, jump=tick in (4, 5)))
        frame = render_level(level, state, scale)
    return SceneResult(view_w, HEIGHT, frame.pixels)


def full_level_426(scale: int) -> SceneResult:
    return _full_level(scale, WIDE)


def full_level_320(scale: int) -> SceneResult:
    return _full_level(scale, NARROW)


SCENES: dict[str, Callable[[int], SceneResult]] = {
    "tiles": tiles,
    "backdrop_wrap_a": backdrop_wrap_a,
    "backdrop_wrap_b": backdrop_wrap_b,
    "sprite_mirrored": sprite_mirrored,
    "placed_rotated": placed_rotated,
    "pose_layers_own_palette": pose_layers_own_palette,
    "pose_layers_facing_right": pose_layers_facing_right,
    "alpha_sprite": alpha_sprite,
    "water_layers": water_layers,
    "fade_in": fade_in,
    "fade_exit": fade_exit,
    "fade_black": fade_black,
    "hud": hud,
    "text_box_original": text_box_original,
    "text_box_readable": text_box_readable,
    "text_box_variant": text_box_variant,
    "full_level_426": full_level_426,
    "full_level_320": full_level_320,
}
