"""TTL-T2: the title screen: drawing, input, menu and the loop around them.

``docs/roadmap/59-title-screen.md`` (§11, §12) and ``docs/file-formats.md`` §2.70.  The
scene model is :mod:`~lomax_modern.engine.titlescene`; here its frames are drawn from the
user's install and :func:`run_title` returns what the player chose.  Nothing is written.

A view wider than 320 shows more of the level (:func:`~.titlescene.view_camera`), as
levels and the map do; the logo, its stars, the copyright line and this project's words
stay in the middle.  The current choice of the menu and of both questions is in yellow.
A question has two entries, YES and NO; it opens on NO, up/down move, Enter or Space takes
the current one and Esc is NO.

Flow: the scene plays alone, any key (not Esc, not the window's F11) jumps to the hero's
landing and opens the menu; unpressed, the menu opens when the scene has played once.  After
the landing whatever moves goes on moving for ever (roadmap 59 §15): the hero idles, and
birds, insects, water, crate and prompt keep their loops; the camera rests.  No input reaches
the hero.  A question asked before the landing holds the scene, one asked after does not.
Esc asks "quit the game?".  The loop reads only :class:`TitleAction`
values from a :class:`TitleInput`; :class:`KeyboardTitleInput` is the one implementation.

The pad (CTL-C2b) comes in the same ``held`` / ``pressed`` sets: any pad button (the stick and
right trigger too) is "any key", D-pad or stick up/down moves, A or Start selects, Back is Esc,
and B is Esc in the menu only.  In a question A or Start takes the current entry and B or Back
is NO.  Only press edges act, so a pad that leaves chooses nothing, and what a pad brings with
it on arrival does not count until released (:data:`PAD_ARRIVAL_TICKS`).  The title never
rumbles.

The menu is silent: it reuses the map cursor's sounds (Q10), and the map plays none.

Music (§2.34.i items 4 and 7): with a director, :func:`run_title` stops what plays, holds
240 ticks of silence, requests cue 20 once (the scene is built once and never restarts
here) and stops it on leaving.

Sound (§2.70.l): with a sink, :class:`TitleSounds` gives it the lemmings' cries, the crate's
two sounds and the hero's landing and call, each once, in the tick of the original.  Nothing
sounds after tick 745, nothing repeats behind a question, and what a key skips stays silent.

[H] / not drawn: the two credit lines and their comet (the text is not read), the star
bursts at the crate, and the pot that breaks out of the ground in tick 735 (so its sound is
not played either: ``file-formats.md`` §2.70.l).  The draw order of the moving things is a
guess.  The prompt, menu and project line are this project's words in its own glyphs.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, replace
from enum import Enum
from pathlib import Path
from types import SimpleNamespace
from typing import Protocol

from .. import __version__, anim_clip, wld
from ..art import SPRITE_PALETTE_SLOT
from ..confirm import QUIT_GAME, _pad_layout, draw_confirm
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
    idle_poses,
)
from .render import (
    _draw_tile_plane,
    backdrop_cache,
    draw_placed_sprites,
    pack_rgb565,
    slot_palettes,
)
from .rotate import sin_cos
from .sound import SND_FALL1, SoundEvent, sound_volume_pan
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
    view_camera,
)
from .water import draw_water_back, draw_water_front, new_water

__all__ = [
    "KeyboardTitleInput",
    "TitleAction",
    "TitleArt",
    "TitleInput",
    "TitleOutcome",
    "TitleRenderer",
    "TitleSounds",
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
PROJECT_LINE = f"lomax-modern {__version__}"
ERASE_PROGRESS = "ERASE YOUR PROGRESS?"
#: The entries of both questions.  A question opens on NO, the safe one.
ANSWERS = ("YES", "NO")
ANSWER_NO = ANSWERS.index("NO")

PROMPT_Y = 198
PROJECT_Y = 231
MENU_Y, MENU_PITCH = 170, 14
#: The ink of the current choice; every other word is in ``TEXT_RGB``.
CURRENT_RGB = (255, 220, 0)

_CRATE_PUFF_TICK, _CRATE_SHOWN_TICK, _CRATE_OPEN_TICK, _HERO_LANDS_TICK = 600, 616, 721, 744
#: [H] the original's ``rand()`` state at the title is not known.
_TITLE_SEED = 0x3C5D
#: [V] 0x41CE50: each of the two cries starts at most once in this many ticks.
CRY_LOCK = 10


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
        ``UP`` / ``DOWN`` move, ``ACCEPT`` takes the current entry and ``BACK`` is no."""
        ...


_UP = frozenset({0x40000052, PAD_UP})
_DOWN = frozenset({0x40000051, PAD_DOWN})
_ACCEPT = frozenset({0x0D, 0x40000058, PAD_A, PAD_START})  # Return, keypad Enter
_ASK_ACCEPT = _ACCEPT | {ord(" ")}
_ASK_NO = frozenset({PAD_B, PAD_BACK})  # the keyboard's Esc comes as ``esc_pressed``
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
        actions = set()
        if esc or (asking and keys & _ASK_NO):
            actions.add(TitleAction.BACK)
        if keys & _UP:
            actions.add(TitleAction.UP)
        if keys & _DOWN:
            actions.add(TitleAction.DOWN)
        if keys & (_ASK_ACCEPT if asking else _ACCEPT):
            actions.add(TitleAction.ACCEPT)
        if not asking:
            if keys:
                actions.add(TitleAction.ANY)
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
    #: The open question's current entry, an index into :data:`ANSWERS`.
    choice: int = ANSWER_NO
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
        move = (TitleAction.DOWN in actions) - (TitleAction.UP in actions)
        if self.asking:
            no = replace(self, mode=MENU if self.mode == ASK_NEW else self.back)
            if TitleAction.BACK in actions:  # no wins over everything
                return no
            if move:  # a move wins over taking the entry
                return replace(self, choice=max(0, min(self.choice + move, len(ANSWERS) - 1)))
            if TitleAction.ACCEPT in actions:
                if self.choice == ANSWER_NO:
                    return no
                chosen = TitleOutcome.NEW_GAME if self.mode == ASK_NEW else TitleOutcome.QUIT
                return replace(self, outcome=chosen)
            return self
        if TitleAction.BACK in actions or (
            self.mode == MENU and TitleAction.MENU_BACK in actions
        ):
            return replace(self, mode=ASK_QUIT, back=self.mode, choice=ANSWER_NO)
        if self.mode == SCENE:
            # The key that opens the menu does nothing else.
            if TitleAction.ANY in actions or scene_tick >= TITLE_AUTO_MENU_TICKS:
                return replace(self, mode=MENU)
            return self
        if move:
            return replace(self, cursor=max(0, min(self.cursor + move, len(self.entries) - 1)))
        if TitleAction.ACCEPT in actions:
            chosen = self.entries[self.cursor]
            if chosen is TitleOutcome.NEW_GAME and self.save_exists:
                return replace(self, mode=ASK_NEW, choice=ANSWER_NO)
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


def draw_text(
    fb: Framebuffer, text: str, x: int, y: int, rgb: tuple[int, int, int] = TEXT_RGB
) -> None:
    """``text`` in this project's 5x7 glyphs with an outline, top-left ``(x, y)``."""
    on = [
        (x + i * ADVANCE + col, y + row)
        for i, ch in enumerate(text)
        for row, bits in enumerate(FONT.get(ch, FONT["?"]))
        for col in range(GLYPH_W)
        if bits >> (GLYPH_W - 1 - col) & 1
    ]
    outline, ink = pack_rgb565(*OUTLINE_RGB), pack_rgb565(*rgb)
    for px, py in on:  # outline first so neighbours never overpaint ink
        fb.fill_rect(px - 1, py - 1, 3, 3, outline)
    for px, py in on:
        fb.fill_rect(px, py, 1, 1, ink)


def centred_x(text: str, view_w: int = VIEW_W) -> int:
    return (view_w - len(text) * ADVANCE) // 2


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
CURRENT_PALETTES = {
    SPRITE_PALETTE_SLOT: SimpleNamespace(words=(0, pack_rgb565(*CURRENT_RGB)))
}


class TitleRenderer:
    """The scene tick by tick (:meth:`advance`) and its picture (:meth:`picture`)."""

    def __init__(
        self,
        scene: TitleScene,
        art: TitleArt,
        rand: Rand | None = None,
        sprite_scale: int = 1,
        view_w: int = VIEW_W,
    ) -> None:
        level = scene.level
        self.scene, self.art, self.sprite_scale = scene, art, sprite_scale
        self.view_w = view_w
        #: Screen pixels between the view's left edge and the original 320's.
        self.offset = (view_w - VIEW_W) // 2
        self.model = scene.model(rand or MsvcRand(_TITLE_SEED), self.offset)
        head = level.sections[level.playfield].head
        self.sprite_palette = cached_head_palette565(head, SPRITE_PALETTE_SLOT)
        self.palettes = slot_palettes(head, self.sprite_palette)
        #: What the engine's ambient updates and draws read of a ``GameState``.
        self._world = SimpleNamespace(
            level=level,
            view_w=view_w,
            entities=SimpleNamespace(water=new_water(level)),
            critters=new_critters(level),
            camera=None,
            player=SimpleNamespace(x=-10000, y=-10000, width=0, height=0),
            tick_count=0,
            game_over=False,
        )
        self.frame: TitleFrame
        #: This tick's view camera (world pixels), ``view_w`` wide.
        self.camera: tuple[int, int]
        #: The words under the scene; the loop sets them from the last-used device.
        self.prompt = PROMPT
        #: Live stars: ``[born tick, record, keyframe]``.
        self._stars: list[tuple[int, str, int]] = []
        self._born: dict[int, int] = {}  # lemming number -> first tick
        # [H] after the landing he follows the level's idle rule, as on the map.
        self._idle = idle_poses(art.hero)
        self._idle_layers = art.hero.stand.poses[0]
        self._picture: tuple[int, Framebuffer] | None = None
        self.advance()

    @property
    def tick(self) -> int:
        return self.model.tick

    def advance(self) -> None:
        """One tick.  It goes on for ever: past the scene's end the loops keep running."""
        frame = self.frame = self.model.advance()
        world = self._world
        world.tick_count = frame.tick
        self.camera = view_camera(frame.camera, self.view_w, self.scene.level.width_px)
        world.camera = SimpleNamespace(cam_x=self.camera[0], cam_y=self.camera[1])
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
        if frame.tick >= TITLE_SCENE_END_TICK:
            self._idle_layers = next(self._idle)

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
        """The ``view_w`` x 240 scene of this tick, without prompt or menu.  Cached; do not
        paint."""
        if self._picture is None or self._picture[0] != self.tick:
            fb = new_framebuffer(self.view_w, VIEW_H, 0, self.sprite_scale)
            self._draw_world(fb)
            self._draw_screen(fb)
            self._picture = (self.tick, fb)
        return self._picture[1]

    def _draw_world(self, fb: Framebuffer) -> None:
        level, frame, world = self.scene.level, self.frame, self._world
        cam_x, cam_y = self.camera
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
        cam_x, cam_y = self.camera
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
        cam_x, cam_y = self.camera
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
                landing = tick == _HERO_LANDS_TICK
                layers = art.hero.land.poses[0] if landing else self._idle_layers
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
        art, pose, left = self.art, self.frame.logo, self.offset
        if pose is not None:
            x = left + pose.x
            self._layers(fb, (art.logo,), x, pose.y, scale=pose.scale, angle=pose.angle)
        for born, record, keyframe in self._stars:
            clip = art.stars[record]
            dx, dy = art.logo_points[keyframe]
            self._clip(
                fb,
                clip,
                _clip_pose(clip, self.tick - born, loop=False),
                left + pose.x + dx,
                pose.y + dy,
            )
        for entry in self.scene.level.gnmy:
            if entry.name == "Copyright":
                self._clip(fb, art.copyright, 0, left + entry.x, entry.y)


def draw_title(renderer: TitleRenderer, state: TitleState) -> Framebuffer:
    """The ``view_w`` x 240 frame: the scene, then the prompt or the menu (the cursor's
    entry in yellow), and the project line."""
    base, view_w = renderer.picture(), renderer.view_w
    fb = new_framebuffer(view_w, VIEW_H, 0, renderer.sprite_scale)
    fb.pixels[:] = base.pixels
    in_menu = state.mode in (MENU, ASK_NEW) or (state.mode == ASK_QUIT and state.back == MENU)
    if in_menu:
        for i, entry in enumerate(state.entries):
            label = ENTRY_LABELS[entry]
            rgb = CURRENT_RGB if i == state.cursor else TEXT_RGB
            draw_text(fb, label, centred_x(label, view_w), MENU_Y + i * MENU_PITCH, rgb)
    elif renderer.tick >= PAN_START_TICK and renderer.frame.prompt_lit:
        draw_text(fb, renderer.prompt, centred_x(renderer.prompt, view_w), PROMPT_Y)
    draw_text(fb, PROJECT_LINE, centred_x(PROJECT_LINE, view_w), PROJECT_Y)
    return fb


# -- sound ----------------------------------------------------------------------


class TitleSounds:
    """The scene's sounds for a mixer (:meth:`~lomax_modern.audio.SoundMixer.update` reads
    this object as it reads a ``GameState``); §2.70.l."""

    def __init__(self, scene: TitleScene, view_w: int) -> None:
        self.level, self.view_w = scene.level, view_w
        self.sounds: list[SoundEvent] = []
        self.camera = SimpleNamespace(cam_x=0, cam_y=0)
        #: The hero waits in the crate from the first tick; the pan side is his.
        self.player = SimpleNamespace(x=scene.crate[0], width=0)
        self.entry = SimpleNamespace(fade=FADE_TICKS)
        self._crate = scene.crate
        self._cried: dict[int, int] = {}  # sound -> tick of its last start
        self._tick = 0

    def step(self, frame: TitleFrame, camera: tuple[int, int], brightness: int) -> None:
        """Put ``frame``'s sounds in :attr:`sounds`; a tick seen before adds none.

        ``camera`` is the view's, ``brightness`` (0..64) the picture's: sounds fade with it.
        """
        self.camera.cam_x, self.camera.cam_y = camera
        self.entry.fade = FADE_TICKS - brightness
        if frame.tick <= self._tick:
            return
        self._tick = frame.tick
        plane = self.level.playfield
        for cry in frame.cries:
            if frame.tick - self._cried.get(cry.sound, -CRY_LOCK) < CRY_LOCK:
                continue
            # Only a cry that is heard arms the lock (0x40D5B2), so ask before the mixer does.
            if sound_volume_pan(
                cry.sound,
                (cry.x, cry.y),
                scroll=camera,
                hero_x=self.player.x,
                fade=self.entry.fade,
                view_w=self.view_w,
            ):
                self._cried[cry.sound] = frame.tick
                self.sounds.append(
                    SoundEvent(frame.tick, cry.sound, cry.x, cry.y, plane, rate=cry.rate)
                )
        for event in frame.events:
            if event.sound is not None:
                own = event.sound == SND_FALL1
                x, y = HERO_LANDING if own else self._crate
                self.sounds.append(SoundEvent(frame.tick, event.sound, x, y, plane, own=own))

    def skip(self, tick: int) -> None:
        """Everything up to ``tick`` was jumped over: it stays silent."""
        self._tick = max(self._tick, tick)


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
    sound=None,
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

    ``sound`` is ``play``'s :class:`~lomax_modern.audio.SoundMixer` or ``None`` (silent): its
    ``update`` is called once a frame with the scene's :class:`TitleSounds`.
    """
    art = art or load_title_art(scene)
    renderer = TitleRenderer(scene, art, rand, sprite_scale, view_w)
    sounds = TitleSounds(scene, view_w)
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
                if renderer.tick < TITLE_SCENE_END_TICK:
                    renderer.skip_to_end()
                    sounds.skip(renderer.tick)
                fade_from = min(fade_from, tick - 1)
            if music is not None and state.outcome is None and not state.asking:
                cue = delay.tick()
                if cue is not None:
                    music.request(cue)
            brightness = max(0, min(tick - fade_from, FADE_TICKS))
            if state.outcome is not None:
                leaving += 1
                brightness = brightness * (FADE_TICKS - leaving) // FADE_TICKS
            if sound is not None:
                sounds.step(renderer.frame, renderer.camera, brightness)
                sound.update(sounds)
            pad = getattr(source, "pad_layout", None)
            renderer.prompt = PROMPT if pad is None else PAD_PROMPT
            shown = draw_title(renderer, state)
            _apply_fade(shown, brightness)
            if state.asking:
                question = ERASE_PROGRESS if state.mode == ASK_NEW else QUIT_GAME
                shown = draw_confirm(
                    shown,
                    question,
                    DIALOG_FONT,
                    DIALOG_PALETTES,
                    ANSWERS,
                    current=state.choice,
                    current_palettes=CURRENT_PALETTES,
                )
            window.present(shown)
            pacer.wait()
            if state.outcome is not None:
                if leaving >= FADE_TICKS:
                    return state.outcome
            else:
                if not state.asking:  # the fade stands still behind a question
                    tick += 1
                # Behind a question the scene stands still only before the landing.
                if not state.asking or renderer.tick >= TITLE_SCENE_END_TICK:
                    renderer.advance()
    finally:
        if music is not None:
            music.stop()
