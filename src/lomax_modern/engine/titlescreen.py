"""TTL-T2: the title screen: drawing, input, menu and the loop around them.

``docs/roadmap/59-title-screen.md`` (§11, §12) and ``docs/file-formats.md`` §2.70.  The
scene model is :mod:`~lomax_modern.engine.titlescene`; here its frames are drawn from the
user's install and :func:`run_title` returns what the player chose.  Nothing is written.

Flow: the scene plays alone, any key (not Esc, not the window's F11) jumps to its final
picture and opens the menu; unpressed, the menu opens when the scene has played once and the
final picture holds.  Esc asks "quit the game?".  The loop reads only :class:`TitleAction`
values from a :class:`TitleInput`; :class:`KeyboardTitleInput` is the one implementation.

The pad (CTL-C2b) comes in the same ``held`` / ``pressed`` sets: any pad button (the stick and
right trigger too) is "any key", D-pad or stick up/down moves, A or Start selects, Back is Esc,
and B is Esc in the menu only.  Questions are answered as :func:`~lomax_modern.confirm.answer`
says.  Only press edges act, so a pad that leaves chooses nothing, and what a pad brings with
it on arrival does not count until released (:data:`PAD_ARRIVAL_TICKS`).  The title never
rumbles.

The menu is silent: it reuses the map cursor's sounds (Q10), and the map plays none.

Music (§2.34.i items 4 and 7): with a director, :func:`run_title` stops what plays, holds
240 ticks of silence, requests cue 20 once (the scene is built once and never restarts
here) and stops it on leaving.

[H] / not drawn: the two credit lines and their comet (the text is not read), the star
bursts at the crate, and the scene's sounds.  The draw order of the moving things is a
guess.  The prompt, menu and project line are this project's words in its own glyphs.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass, replace
from enum import Enum
from pathlib import Path
from types import SimpleNamespace
from typing import Protocol

from .. import __version__, anim_clip, wld
from ..art import SPRITE_PALETTE_SLOT
from ..confirm import (
    CANCEL,
    CONFIRM,
    QUIT_GAME,
    _pad_layout,
    answer,
    draw_confirm,
    key_lines,
)
from ..end_dialog import ADVANCE, FONT, GLYPH_W, OUTLINE_RGB, TEXT_RGB
from ..input import scancode_key
from ..install import _child
from ..music import TitleDelay
from ..pacing import FramePacer
from ..pad import (
    PAD_A,
    PAD_B,
    PAD_BACK,
    PAD_DOWN,
    PAD_FLAG,
    PAD_START,
    PAD_UP,
    last_device,
)
from ..renderer import Framebuffer, cached_head_palette565, new_framebuffer
from ..sdl_window import SDLK_F11
from .confetti import MsvcRand
from .critters import (
    beestje_draw_sprites,
    birds_drawer,
    draw_critters,
    new_critters,
    step_critters,
)
from .entry import FADE_TICKS
from .hud import HudSprite
from .level import (
    SpriteClip,
    _clip_of,
    _keyframe_layer,
    _records_by_name,
    _sprite_clip,
)
from .lorock import glyph_index
from .mapscreen import (
    CRATE_CLIP_TOP,
    DROP_TICK,
    FALL_GRAVITY,
    FALL_VY,
    FALL_VY_MAX,
    HERO_ABOVE_CRATE,
    HERO_TAGS,
    HeroClips,
    _apply_fade,
    _below,
    _hero_clip,
    crate_frame,
    crate_holds_hero,
)
from .render import (
    _draw_tile_plane,
    backdrop_cache,
    draw_placed_sprites,
    pack_rgb565,
    slot_palettes,
)
from .rotate import sin_cos
from .titlescene import (
    HERO_LANDING,
    LOGO_FULL_SCALE,
    PAN_START_TICK,
    TITLE_AUTO_MENU_TICKS,
    TITLE_SCENE_END_TICK,
    Rand,
    TitleFrame,
    TitleScene,
    TitleSceneError,
    camera_at,
)
from .water import draw_water_back, draw_water_front, new_water

__all__ = [
    "KeyboardTitleInput",
    "TitleAction",
    "TitleArt",
    "TitleInput",
    "TitleOutcome",
    "TitleRenderer",
    "TitleState",
    "load_title_art",
    "run_title",
]

VIEW_W, VIEW_H = 320, 240

#: Q27: as the original (§2.70.e), a key held since before the title does not count until it
#: has been released.  ``False``: any held key counts.
TITLE_IGNORE_HELD_KEYS = True

#: [H] Ticks after a pad comes (or goes) in which a press is taken as held since before:
#: SDL reports a held button of a newly opened pad as a press.
PAD_ARRIVAL_TICKS = 15

PROMPT = "PRESS ANY KEY"
PAD_PROMPT = "PRESS ANY BUTTON"
PROJECT_LINE = f"fan project, not the original - version {__version__}"
ERASE_PROGRESS = "ERASE YOUR PROGRESS?"

PROMPT_Y = 198
PROJECT_Y = 231
MENU_Y, MENU_PITCH = 170, 14
HAND_GAP = 16

_CRATE_PUFF_TICK, _CRATE_SHOWN_TICK, _CRATE_OPEN_TICK, _HERO_LANDS_TICK = 600, 616, 721, 744
#: [H] the original's ``rand()`` state at the title is not known.
_TITLE_SEED = 0x3C5D


class TitleOutcome(Enum):
    CONTINUE = "continue"
    NEW_GAME = "new-game"
    QUIT = "quit"


class TitleAction(Enum):
    ANY = "any"
    UP = "up"
    DOWN = "down"
    ACCEPT = "accept"
    BACK = "back"
    #: The pad's B: :attr:`BACK` in the menu, nothing more than :attr:`ANY` on the scene.
    MENU_BACK = "menu-back"


# -- input ----------------------------------------------------------------------


class TitleInput(Protocol):
    """Where the title's actions come from."""

    def poll(self, asking: bool) -> frozenset[TitleAction]:
        """This tick's press edges.  ``asking``: a yes/no question is open, where
        ``ACCEPT`` is yes and ``BACK`` is no."""
        ...


_UP = frozenset({0x40000052, PAD_UP})
_DOWN = frozenset({0x40000051, PAD_DOWN})
_ACCEPT = frozenset({0x0D, 0x40000058, PAD_A, PAD_START})  # Return, keypad Enter
#: The window's own key: F11, by keysym and by scancode (both are in ``pressed``).
_WINDOW_KEYS = frozenset({SDLK_F11, scancode_key(68)})


class KeyboardTitleInput:
    """:class:`TitleInput` over ``window.poll_input`` (keys and pad ids); one poll per tick."""

    def __init__(self, window) -> None:
        self._window = window
        # ``play`` hands over a wrapper; the pads are asked of the real window inside it.
        self._device = window if hasattr(window, "pads") else getattr(window, "_window", window)
        self._stale: set[int] | None = None
        self._arriving = 0
        self._layout = "unknown"

    @property
    def pad_layout(self) -> str | None:
        """The pad's layout while a pad was the last device used, else ``None``."""
        return self._layout if last_device.pad else None

    def poll(self, asking: bool) -> frozenset[TitleAction]:
        held, pressed, _quit = self._window.poll_input()
        if self._stale is None:
            self._stale = set(held) if TITLE_IGNORE_HELD_KEYS else set()
        if getattr(self._device, "pads_changed", False):
            self._arriving = PAD_ARRIVAL_TICKS
        if self._arriving:
            self._arriving -= 1
            self._stale |= {ident for ident in pressed if ident & PAD_FLAG}
        keys = frozenset(pressed) - self._stale - _WINDOW_KEYS
        esc = self._window.esc_pressed
        if PAD_BACK in pressed and PAD_BACK in self._stale:
            esc = False  # the window raises Esc for a pad's Back
        self._stale &= held
        last_device.note(keys, esc=esc)
        self._layout = _pad_layout(self._device, self._layout)
        if asking:
            reply = answer(keys, esc=esc)
            found = {CONFIRM: {TitleAction.ACCEPT}, CANCEL: {TitleAction.BACK}}
            return frozenset(found.get(reply, ()))
        actions = set()
        if esc:
            actions.add(TitleAction.BACK)
        if keys:
            actions.add(TitleAction.ANY)
        if keys & _UP:
            actions.add(TitleAction.UP)
        if keys & _DOWN:
            actions.add(TitleAction.DOWN)
        if keys & _ACCEPT:
            actions.add(TitleAction.ACCEPT)
        if PAD_B in keys:
            actions.add(TitleAction.MENU_BACK)
        return frozenset(actions)


# -- the menu's state -------------------------------------------------------------

SCENE, MENU, ASK_NEW, ASK_QUIT = "scene", "menu", "ask-new", "ask-quit"
ENTRY_LABELS = {
    TitleOutcome.CONTINUE: "CONTINUE",
    TitleOutcome.NEW_GAME: "NEW GAME",
    TitleOutcome.QUIT: "QUIT",
}


@dataclass(frozen=True)
class TitleState:
    """Pure: :meth:`step` returns a new one.  ``outcome`` set = the choice is made."""

    save_exists: bool
    mode: str = SCENE
    cursor: int = 0
    #: Where "no" to the quit question goes back to.
    back: str = SCENE
    outcome: TitleOutcome | None = None

    @property
    def entries(self) -> tuple[TitleOutcome, ...]:
        first = (TitleOutcome.CONTINUE,) if self.save_exists else ()
        return (*first, TitleOutcome.NEW_GAME, TitleOutcome.QUIT)

    @property
    def asking(self) -> bool:
        return self.mode in (ASK_NEW, ASK_QUIT)

    def step(self, actions: Iterable[TitleAction], scene_tick: int) -> TitleState:
        actions = frozenset(actions)
        if self.outcome is not None:
            return self
        if self.asking:
            if TitleAction.BACK in actions:  # no wins over yes
                return replace(self, mode=MENU if self.mode == ASK_NEW else self.back)
            if TitleAction.ACCEPT in actions:
                chosen = TitleOutcome.NEW_GAME if self.mode == ASK_NEW else TitleOutcome.QUIT
                return replace(self, outcome=chosen)
            return self
        if TitleAction.BACK in actions or (
            self.mode == MENU and TitleAction.MENU_BACK in actions
        ):
            return replace(self, mode=ASK_QUIT, back=self.mode)
        if self.mode == SCENE:
            # The key that opens the menu does nothing else.
            if TitleAction.ANY in actions or scene_tick >= TITLE_AUTO_MENU_TICKS:
                return replace(self, mode=MENU)
            return self
        move = (TitleAction.DOWN in actions) - (TitleAction.UP in actions)
        if move:
            return replace(self, cursor=max(0, min(self.cursor + move, len(self.entries) - 1)))
        if TitleAction.ACCEPT in actions:
            chosen = self.entries[self.cursor]
            if chosen is TitleOutcome.NEW_GAME and self.save_exists:
                return replace(self, mode=ASK_NEW)
            return replace(self, outcome=chosen)
        return self


# -- the art --------------------------------------------------------------------


@dataclass(frozen=True)
class TitleArt:
    """What the title draws besides its level.  Game pixels stay in memory only."""

    logo: HudSprite
    #: The logo's attachment points (screen offsets), one per star keyframe.
    logo_points: tuple[tuple[int, int], ...]
    stars: dict[str, SpriteClip]  # "Flash", "Flash2"
    copyright: SpriteClip
    lemming: SpriteClip
    hand: SpriteClip
    crate: tuple[SpriteClip, SpriteClip]  # EINS, ZWEI
    puff: SpriteClip
    hero: HeroClips


def _need(value, what: str):
    if value is None:
        raise TitleSceneError(f"the title needs {what}")
    return value


def _signed16(value: int) -> int:
    return value - 0x10000 if value & 0x8000 else value


def load_title_art(scene: TitleScene) -> TitleArt:
    """Read the title's sprites from the scene's ``TITLE.WLD`` and its ``MAIN.WLD``.

    Raises :class:`~lomax_modern.engine.titlescene.TitleSceneError`.
    """
    title_path = Path(scene.level.path)
    main_path = _child(title_path.parent, "MAIN.WLD") or title_path.parent / "MAIN.WLD"
    try:
        title, main = wld.parse_file(title_path), wld.parse_file(main_path)
        title_sprites, main_sprites = anim_clip.sprite_map(title), anim_clip.sprite_map(main)
        title_records, main_records = _records_by_name(title), _records_by_name(main)

        def clip(records, sprites, record: str, tag: str) -> SpriteClip:
            made = _sprite_clip(
                _clip_of(records.get(record), tag), sprites, per_keyframe=False, slot=True
            )
            return _need(made, f"clip {record}.{tag}")

        anim = _need(_clip_of(title_records.get("Logo"), "LOGO"), "clip Logo.LOGO")
        points = tuple(
            (_signed16(kf[2]), _signed16(kf[3])) for kf in anim.frames if kf[0] == 254
        )
        image = next((kf for kf in anim.frames if kf[0] != 254), None)
        layer = _need(image and _keyframe_layer(title_sprites, image), "the logo's sprite")
        dx, dy, pixels = layer
        chunk = anim_clip.sprite_for(title_sprites, image[0])
        logo = HudSprite(
            dx, dy, pixels.width, pixels.height, tuple(pixels.indices), chunk.flags & 0x7FFF
        )
        return TitleArt(
            logo=logo,
            logo_points=points,
            stars={
                name: clip(title_records, title_sprites, name, "STAR")
                for name in ("Flash", "Flash2")
            },
            copyright=clip(title_records, title_sprites, "Copyright", "COPY"),
            lemming=clip(main_records, main_sprites, "Classic", "CLA6"),
            hand=clip(main_records, main_sprites, "Cset", "HAND"),
            crate=tuple(clip(main_records, main_sprites, "Trapdoor", t) for t in ("EINS", "ZWEI")),
            puff=clip(main_records, main_sprites, "Trapdoor", "PUFF"),
            hero=HeroClips(*(_hero_clip(main, main_sprites, tag) for tag in HERO_TAGS)),
        )
    except TitleSceneError:
        raise
    except (OSError, wld.WLDError, ValueError) as error:
        raise TitleSceneError(f"cannot read the title's art: {error}") from error


# -- drawing --------------------------------------------------------------------


def _clip_pose(clip: SpriteClip, age: int, *, loop: bool) -> int:
    pose = max(age, 0) * clip.rate >> 8
    return pose % len(clip.poses) if loop else min(pose, len(clip.poses) - 1)


def blit_scaled(
    fb: Framebuffer,
    layer: HudSprite,
    palette,
    x: int,
    y: int,
    *,
    scale: int = LOGO_FULL_SCALE,
    angle: int = 0,
    mirrored: bool = False,
) -> None:
    """``layer`` about the origin ``(x, y)``: per-mille ``scale``, ``angle`` in 1/1024 turn,
    mirrored left-right about the origin.  Nearest pixel."""
    w, h = layer.width, layer.height
    if scale == LOGO_FULL_SCALE and not angle and not mirrored:
        fb.blit_sprite(layer.indices, w, h, palette, x + layer.dx, y + layer.dy)
        return
    k = scale / LOGO_FULL_SCALE
    s, c = (v / 65536 for v in sin_cos(angle))
    left, right = layer.dx, layer.dx + w
    if mirrored:
        left, right = -right, -left
    corners = [(cx * k, cy * k) for cx in (left, right) for cy in (layer.dy, layer.dy + h)]
    xs = [cx * c + cy * s for cx, cy in corners]
    ys = [-cx * s + cy * c for cx, cy in corners]
    words, indices = palette.words, layer.indices
    pixels = fb.pixels if fb.__class__ is Framebuffer else None  # else: set k x k blocks
    x0, x1 = max(0, x + int(min(xs)) - 1), min(fb.width, x + int(max(xs)) + 2)
    du, dv = (-c if mirrored else c) / k, s / k
    for py in range(max(0, y + int(min(ys)) - 1), min(fb.height, y + int(max(ys)) + 2)):
        ry, rx = py - y + 0.5, x0 - x + 0.5
        u = (rx * c - ry * s) / k
        u = (-u if mirrored else u) - layer.dx
        v = (rx * s + ry * c) / k - layer.dy
        for px in range(x0, x1):
            if 0 <= u < w and 0 <= v < h:
                index = indices[int(v) * w + int(u)]
                if index:
                    if pixels is None:
                        fb.set(px, py, words[index])
                    else:
                        pixels[py * fb.width + px] = words[index]
            u += du
            v += dv


def draw_text(fb: Framebuffer, text: str, x: int, y: int) -> None:
    """``text`` in this project's 5x7 glyphs with an outline, top-left ``(x, y)``."""
    on = [
        (x + i * ADVANCE + col, y + row)
        for i, ch in enumerate(text)
        for row, bits in enumerate(FONT.get(ch, FONT["?"]))
        for col in range(GLYPH_W)
        if bits >> (GLYPH_W - 1 - col) & 1
    ]
    outline, ink = pack_rgb565(*OUTLINE_RGB), pack_rgb565(*TEXT_RGB)
    for px, py in on:  # outline first so neighbours never overpaint ink
        fb.fill_rect(px - 1, py - 1, 3, 3, outline)
    for px, py in on:
        fb.fill_rect(px, py, 1, 1, ink)


def centred_x(text: str) -> int:
    return (VIEW_W - len(text) * ADVANCE) // 2


def _dialog_font() -> tuple[tuple[HudSprite, ...], ...]:
    """This project's glyphs in ``CSET`` order, for :func:`~lomax_modern.confirm.draw_confirm`."""
    glyphs = {}
    for ch, rows in FONT.items():
        index = glyph_index(ord(ch))
        if index is not None:
            bits = tuple(r >> (GLYPH_W - 1 - c) & 1 for r in rows for c in range(GLYPH_W))
            glyphs[index] = (HudSprite(1, 4, GLYPH_W, len(rows), bits),)
    return tuple(glyphs.get(i, ()) for i in range(max(glyphs) + 1))


DIALOG_FONT = _dialog_font()
DIALOG_PALETTES = {SPRITE_PALETTE_SLOT: SimpleNamespace(words=(0, pack_rgb565(*TEXT_RGB)))}


class TitleRenderer:
    """The scene tick by tick (:meth:`advance`) and its picture (:meth:`picture`)."""

    def __init__(
        self, scene: TitleScene, art: TitleArt, rand: Rand | None = None, sprite_scale: int = 1
    ) -> None:
        level = scene.level
        self.scene, self.art, self.sprite_scale = scene, art, sprite_scale
        self.model = scene.model(rand or MsvcRand(_TITLE_SEED))
        head = level.sections[level.playfield].head
        self.sprite_palette = cached_head_palette565(head, SPRITE_PALETTE_SLOT)
        self.palettes = slot_palettes(head, self.sprite_palette)
        #: What the engine's ambient updates and draws read of a ``GameState``.
        self._world = SimpleNamespace(
            level=level,
            view_w=VIEW_W,
            entities=SimpleNamespace(water=new_water(level)),
            critters=new_critters(level),
            camera=None,
            player=SimpleNamespace(x=-10000, y=-10000, width=0, height=0),
            tick_count=0,
            game_over=False,
        )
        self.frame: TitleFrame
        #: The words under the scene; the loop sets them from the last-used device.
        self.prompt = PROMPT
        #: Live stars: ``[born tick, record, keyframe]``.
        self._stars: list[tuple[int, str, int]] = []
        self._born: dict[int, int] = {}  # lemming number -> first tick
        self._picture: tuple[int, Framebuffer] | None = None
        #: The widescreen border: the commonest colour of the backdrop at the scene's end, so
        #: it does not change as things cross the picture.
        self.border = self._sky_colour()
        self.advance()

    def _sky_colour(self) -> int:
        level = self.scene.level
        fb = new_framebuffer(VIEW_W, VIEW_H, 0, self.sprite_scale)
        if level.backdrops:
            cam_x, cam_y = camera_at(TITLE_SCENE_END_TICK)
            backdrop_cache(level).draw(fb, cam_x, cam_y, TITLE_SCENE_END_TICK)
        return Counter(fb.pixels).most_common(1)[0][0]

    @property
    def tick(self) -> int:
        return self.model.tick

    def advance(self) -> None:
        """One tick; past the scene's end nothing moves (the final picture holds)."""
        if self.tick >= TITLE_SCENE_END_TICK:
            return
        frame = self.frame = self.model.advance()
        world = self._world
        world.tick_count = frame.tick
        world.camera = SimpleNamespace(cam_x=frame.camera[0], cam_y=frame.camera[1])
        if world.entities.water is not None:
            world.entities.water.ticks = frame.tick
        step_critters(world)
        for star in frame.new_stars:
            self._stars.append((frame.tick, star.record, star.keyframe))
        self._stars = [
            s
            for s in self._stars
            if (frame.tick - s[0]) * self.art.stars[s[1]].rate >> 8 < len(self.art.stars[s[1]].poses)
        ]
        for lemming in frame.lemmings:
            self._born.setdefault(lemming.number, frame.tick)

    def skip_to_end(self) -> None:
        while self.tick < TITLE_SCENE_END_TICK:
            self.advance()

    def _layers(self, fb, layers, x: int, y: int, slot: int | None = None, **how) -> None:
        for layer in layers:
            own = layer.palette_slot if layer.palette_slot is not None else slot
            blit_scaled(fb, layer, self.palettes(own), x, y, **how)

    def _clip(self, fb, clip: SpriteClip, pose: int, x: int, y: int) -> None:
        self._layers(fb, clip.poses[pose], x, y, clip.palette_slot)

    def picture(self) -> Framebuffer:
        """The 320x240 scene of this tick, without prompt or menu.  Cached; do not paint."""
        if self._picture is None or self._picture[0] != self.tick:
            fb = new_framebuffer(VIEW_W, VIEW_H, 0, self.sprite_scale)
            self._draw_world(fb)
            self._draw_screen(fb)
            self._picture = (self.tick, fb)
        return self._picture[1]

    def _draw_world(self, fb: Framebuffer) -> None:
        level, frame, world = self.scene.level, self.frame, self._world
        cam_x, cam_y = frame.camera
        critters = world.critters
        if level.backdrops:
            birds = birds_drawer(level, critters, fb, cam_x, cam_y)
            backdrop_cache(level).draw(fb, cam_x, cam_y, frame.tick, birds)
        self._draw_lemmings(fb, 0)
        draw_water_back(fb, world, self.palettes, cam_x, cam_y)
        _draw_tile_plane(fb, level, None, None, None, cam_x, cam_y)
        draw_placed_sprites(
            fb,
            beestje_draw_sprites(level.placed_sprites, world),
            self.sprite_palette,
            cam_x,
            cam_y,
            palettes=self.palettes,
        )
        draw_critters(fb, level, critters, cam_x, cam_y, front=False)
        self._draw_crate_and_hero(fb)
        self._draw_lemmings(fb, 1)
        draw_critters(fb, level, critters, cam_x, cam_y, front=True)
        draw_water_front(fb, world, self.palettes, cam_x, cam_y)
        self._draw_lemmings(fb, 2)

    def _draw_lemmings(self, fb: Framebuffer, layer: int) -> None:
        cam_x, cam_y = self.frame.camera
        clip = self.art.lemming
        for lemming in self.frame.lemmings:
            if lemming.layer != layer:
                continue
            pose = _clip_pose(clip, self.tick - self._born[lemming.number], loop=True)
            self._layers(
                fb,
                clip.poses[pose],
                lemming.x - cam_x,
                lemming.y - cam_y,
                clip.palette_slot,
                scale=lemming.scale,
                mirrored=lemming.mirrored,
            )

    def _draw_crate_and_hero(self, fb: Framebuffer) -> None:
        tick, art = self.tick, self.art
        cam_x, cam_y = self.frame.camera
        crate_x, crate_y = self.scene.crate
        if tick >= _CRATE_SHOWN_TICK:
            # The map's crate rule, counted from this scene's opening tick.
            since = tick - _CRATE_OPEN_TICK + DROP_TICK
            self._layers(fb, crate_frame(art.crate, since), crate_x - cam_x, crate_y - cam_y)
        if tick >= _CRATE_OPEN_TICK:
            x, floor = HERO_LANDING
            if tick < _HERO_LANDS_TICK:
                clip = art.hero.fall
                y, vy = (crate_y - HERO_ABOVE_CRATE) << 16, FALL_VY
                for _ in range(tick - _CRATE_OPEN_TICK + 1):
                    vy = min(vy + FALL_GRAVITY, FALL_VY_MAX)
                    y += vy
                y = min(y >> 16, floor)
                layers = clip.poses[_clip_pose(clip, tick - _CRATE_OPEN_TICK, loop=False)]
            else:
                y = floor
                layers = (art.hero.land if tick == _HERO_LANDS_TICK else art.hero.stand).poses[0]
            if crate_holds_hero(art.crate[0], since):
                line = crate_y - CRATE_CLIP_TOP
                layers = tuple(
                    cut for s in layers if (cut := _below(s, line - y - s.dy)) is not None
                )
            self._layers(fb, layers, x - cam_x, y - cam_y)
        age = tick - _CRATE_PUFF_TICK
        if 0 <= age and age * art.puff.rate >> 8 < len(art.puff.poses):
            pose = _clip_pose(art.puff, age, loop=False)
            self._clip(fb, art.puff, pose, crate_x - cam_x, crate_y - cam_y)

    def _draw_screen(self, fb: Framebuffer) -> None:
        """What sits at fixed screen places: the logo, its stars and the copyright."""
        art, pose = self.art, self.frame.logo
        if pose is not None:
            self._layers(fb, (art.logo,), pose.x, pose.y, scale=pose.scale, angle=pose.angle)
        for born, record, keyframe in self._stars:
            clip = art.stars[record]
            dx, dy = art.logo_points[keyframe]
            self._clip(
                fb, clip, _clip_pose(clip, self.tick - born, loop=False), pose.x + dx, pose.y + dy
            )
        for entry in self.scene.level.gnmy:
            if entry.name == "Copyright":
                self._clip(fb, art.copyright, 0, entry.x, entry.y)


def draw_title(renderer: TitleRenderer, state: TitleState, frame_tick: int) -> Framebuffer:
    """The 320x240 frame: the scene, then the prompt or the menu, and the project line."""
    base = renderer.picture()
    fb = new_framebuffer(VIEW_W, VIEW_H, 0, renderer.sprite_scale)
    fb.pixels[:] = base.pixels
    in_menu = state.mode in (MENU, ASK_NEW) or (state.mode == ASK_QUIT and state.back == MENU)
    if in_menu:
        hand = renderer.art.hand
        for i, entry in enumerate(state.entries):
            label = ENTRY_LABELS[entry]
            x, y = centred_x(label), MENU_Y + i * MENU_PITCH
            draw_text(fb, label, x, y)
            if i == state.cursor:
                pose = _clip_pose(hand, frame_tick, loop=True)
                renderer._clip(fb, hand, pose, x - HAND_GAP, y + 4)
    elif renderer.tick >= PAN_START_TICK and renderer.frame.prompt_lit:
        draw_text(fb, renderer.prompt, centred_x(renderer.prompt), PROMPT_Y)
    draw_text(fb, PROJECT_LINE, centred_x(PROJECT_LINE), PROJECT_Y)
    return fb


def centre(picture: Framebuffer, view_w: int, border: int) -> Framebuffer:
    """``picture`` in the middle of a ``view_w`` wide frame of ``border``, never stretched."""
    if view_w == picture.width:
        return picture
    k = getattr(picture, "scale", 1)
    pw = picture.width * k
    out = new_framebuffer(view_w, picture.height, border, k)
    left, out_pw = (view_w - picture.width) // 2 * k, view_w * k
    for row in range(picture.height * k):
        at = row * out_pw + left
        out.pixels[at : at + pw] = picture.pixels[row * pw : (row + 1) * pw]
    return out


# -- the loop -------------------------------------------------------------------


def run_title(
    window,
    scene: TitleScene,
    save_exists: bool,
    *,
    art: TitleArt | None = None,
    title_input: TitleInput | None = None,
    view_w: int = VIEW_W,
    sprite_scale: int = 1,
    pacer: FramePacer | None = None,
    rand: Rand | None = None,
    music=None,
) -> TitleOutcome:
    """Show the title in ``window`` until the player chooses.

    ``window`` has ``present``, ``set_source_size`` and ``close_requested`` (and, for the
    default keyboard input, ``poll_input`` and ``esc_pressed``).  CONTINUE and NEW_GAME
    come after a 64-tick fade to black; QUIT (the menu, a "yes", the close button) at once.
    ``art`` defaults to :func:`load_title_art`, which raises ``TitleSceneError``.  The
    window is not closed here and the save is not touched.

    ``music`` is ``play``'s :class:`~lomax_modern.music.MusicDirector` or ``None``.  It is
    stopped on entry and on every way out; cue 20 is requested in the tick 240 frame.  The
    240 ticks do not run behind a question, and a key that skips the scene does not shorten
    them.  It gets the window's focus events; it is not closed here.
    """
    renderer = TitleRenderer(scene, art or load_title_art(scene), rand, sprite_scale)
    source = title_input or KeyboardTitleInput(window)
    pacer = pacer or FramePacer()
    state = TitleState(save_exists)
    window.set_source_size((view_w * sprite_scale, VIEW_H * sprite_scale))
    tick = 1  # frames shown outside a question
    fade_from = PAN_START_TICK - 1  # brightness = tick - fade_from: black, then 64 ticks in
    leaving = 0  # frames of the fade-out shown
    delay = TitleDelay()
    delay.tick()  # tick 0, the build: the call in the tick 240 frame returns the cue
    if music is not None:
        music.stop()
    try:
        while True:
            actions = source.poll(state.asking)
            if music is not None:
                for focused in getattr(window, "focus_events", ()):
                    music.set_focus(focused)
            if window.close_requested:
                return TitleOutcome.QUIT
            before = state
            state = state.step(actions, renderer.tick)
            if state.outcome is TitleOutcome.QUIT:
                return TitleOutcome.QUIT
            if before.mode == SCENE and state.mode == MENU and TitleAction.ANY in actions:
                renderer.skip_to_end()
                fade_from = min(fade_from, tick - 1)
            if music is not None and state.outcome is None and not state.asking:
                cue = delay.tick()
                if cue is not None:
                    music.request(cue)
            brightness = max(0, min(tick - fade_from, FADE_TICKS))
            if state.outcome is not None:
                leaving += 1
                brightness = brightness * (FADE_TICKS - leaving) // FADE_TICKS
            pad = getattr(source, "pad_layout", None)
            renderer.prompt = PROMPT if pad is None else PAD_PROMPT
            shown = centre(draw_title(renderer, state, tick), view_w, renderer.border)
            _apply_fade(shown, brightness)
            if state.asking:
                question = ERASE_PROGRESS if state.mode == ASK_NEW else QUIT_GAME
                lines = key_lines(pad)
                shown = draw_confirm(shown, question, DIALOG_FONT, DIALOG_PALETTES, lines)
            window.present(shown)
            pacer.wait()
            if state.outcome is not None:
                if leaving >= FADE_TICKS:
                    return state.outcome
            elif not state.asking:  # the scene stands still behind a question
                tick += 1
                renderer.advance()
    finally:
        if music is not None:
            music.stop()
