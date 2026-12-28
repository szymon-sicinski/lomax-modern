"""MAP-08: the map screen's interaction, on top of :mod:`~lomax_modern.engine.mapscreen`.

``docs/roadmap/57-map-and-autosave-milestone.md`` (Q3, Q4, Q8-Q10, Q12, D5).  The original's
map takes no choice (§2.66), so these rules are the port's own.

:class:`MapState` is pure: no SDL, no clock, no files.  :func:`run_map` is the loop around it.
``tick`` counts 60 Hz frames since the map was opened.

LEFT, RIGHT, Enter and Space act on the press, not while held.  LEFT/RIGHT also work during
the fade-in; Enter/Space only after it.  During a glide all four are ignored (nothing is
buffered).  Esc asks "quit the game?" (MAP-10, :mod:`~lomax_modern.confirm`; the map stands
still meanwhile) except during the fade-out, when the choice is made; the window's close
button always quits at once, without asking.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, replace
from pathlib import Path

from ..confirm import CANCEL, CONFIRM, QUIT_GAME, ask
from ..input import SDLK_SPACE, Keymap, keymap_for
from ..install import _child
from ..pacing import FramePacer
from ..pad import PAD_A, PAD_START, last_device
from ..renderer import new_framebuffer
from . import progress as rules
from .entry import FADE_TICKS
from .level import Level, load_level
from .mapscreen import (
    MAP_WORLD_NAME,
    MapArt,
    MapData,
    MapView,
    draw_map,
    fade_level,
    glide_position,
    glide_ticks,
    load_map_art,
    load_map_data,
)

__all__ = [
    "MapAssets",
    "MapInputs",
    "MapResult",
    "MapState",
    "load_map_assets",
    "map_inputs",
    "run_map",
]

#: SDL2's public keysyms (``SDL_keycode.h``): Return and the keypad's Enter.
SDLK_RETURN = 0x0D
SDLK_KP_ENTER = 0x40000058
#: ``P`` pauses the music, as in a level.
SDLK_p = 0x70
START_KEYS = frozenset({SDLK_RETURN, SDLK_KP_ENTER, SDLK_SPACE, PAD_A, PAD_START})

VIEW_H = 240


@dataclass(frozen=True)
class MapInputs:
    """What happened in one tick.  All are press edges."""

    left: bool = False
    right: bool = False
    start: bool = False
    esc: bool = False
    #: The window's close button.
    close: bool = False


def map_inputs(
    keymap: Keymap, pressed: Iterable[int], *, esc: bool = False, close: bool = False
) -> MapInputs:
    """:class:`MapInputs` from this tick's pressed keycodes, under ``keymap``'s layout."""
    keys = frozenset(pressed)
    last_device.note(keys, esc=esc)
    return MapInputs(
        left=bool(keymap.bound("left") & keys),
        right=bool(keymap.bound("right") & keys),
        start=bool(START_KEYS & keys),
        esc=esc,
        close=close,
    )


@dataclass(frozen=True)
class MapState:
    """The map's state.  :meth:`step` returns a new one."""

    #: ``nodes[k]`` is section ``k``'s place on the picture.
    nodes: tuple[tuple[int, int], ...]
    progress: rules.Progress
    selected: int
    modelled_through: rules.Cap = None
    #: The tick the map was opened: the fade-in counts from here.
    opened: int = 0
    #: The last glide: where it came from and when.  It ends at ``selected``.
    glide_from: int | None = None
    glide_start: int = 0
    #: The tick Enter/Space was accepted: the fade-out counts from here.
    start_tick: int | None = None

    @classmethod
    def open(
        cls,
        nodes: tuple[tuple[int, int], ...],
        progress: rules.Progress,
        event: rules.MapEvent,
        modelled_through: rules.Cap = None,
        tick: int = 0,
    ) -> MapState:
        """A freshly opened map, the miniature where Q8 puts it."""
        selected = rules.initial_selection(progress, event, modelled_through)
        return cls(tuple(nodes), progress, selected, modelled_through, opened=tick)

    def gliding(self, tick: int) -> bool:
        if self.glide_from is None:
            return False
        length = glide_ticks(self.nodes[self.glide_from], self.nodes[self.selected])
        return tick - self.glide_start < length

    def miniature(self, tick: int) -> tuple[int, int]:
        """Where the miniature is, plane pixels."""
        if self.glide_from is None:
            return self.nodes[self.selected]
        return glide_position(
            self.nodes[self.glide_from], self.nodes[self.selected], tick - self.glide_start
        )

    def fade(self, tick: int) -> int:
        """Kept brightness, 0 ... 64."""
        if self.start_tick is not None:
            return fade_level(tick - self.start_tick, fade_out=True)
        return fade_level(tick - self.opened)

    def step(self, inputs: MapInputs, tick: int) -> tuple[MapState, str | None]:
        """One tick: ``(new state, signal)``; the signal is ``None``, ``"start"``
        (the fade-out ended: start ``selected``), ``"esc"`` or ``"quit"``."""
        if inputs.close:
            return self, "quit"
        if self.start_tick is not None:
            return self, "start" if tick - self.start_tick >= FADE_TICKS else None
        if inputs.esc:
            return self, "esc"
        if self.gliding(tick):
            return self, None
        if inputs.left != inputs.right:
            move = rules.step_left if inputs.left else rules.step_right
            target = move(self.selected, self.progress, self.modelled_through)
            if target != self.selected:
                moved = replace(self, selected=target, glide_from=self.selected, glide_start=tick)
                return moved, None
        if inputs.start and tick - self.opened >= FADE_TICKS:
            return replace(self, start_tick=tick), None
        return self, None

    def view(self, tick: int) -> MapView:
        """What :func:`~lomax_modern.engine.mapscreen.draw_map` paints at ``tick``."""
        sel, progress, cap = self.selected, self.progress, self.modelled_through
        carried = progress.carried
        return MapView(
            section=sel,
            miniature=self.miniature(tick),
            left_active=rules.step_left(sel, progress, cap) != sel,
            right_active=rules.step_right(sel, progress, cap) != sel,
            lives=carried.lives,
            lemmings=carried.freed_lemmings,
            coins=carried.coins,
            fade=self.fade(tick),
            tick=tick,
        )


@dataclass(frozen=True)
class MapResult:
    """How :func:`run_map` ended."""

    #: ``"start"``, ``"quit"`` (the close button) or ``"esc"`` (Esc, confirmed).
    kind: str
    #: The section to start; only for ``"start"``.
    section: int | None
    #: Hand an ``"esc"`` result back as ``resume`` to carry on where the map was.
    state: MapState
    tick: int


@dataclass(frozen=True)
class MapAssets:
    """What the loop needs from the game folder.  Game data stays in memory only."""

    data: MapData
    art: MapArt
    #: ``MAP.WLD``; its ``Music`` placement is the map's cue.
    level: Level


def load_map_assets(game_dir: str | Path, view_w: int) -> MapAssets:
    """Read the map screen's picture, sprites and cue (read-only)."""
    root = Path(game_dir)
    worlds = _child(root, "WORLDS") or root / "WORLDS"
    level = load_level(_child(worlds, MAP_WORLD_NAME) or worlds / MAP_WORLD_NAME)
    return MapAssets(load_map_data(root, view_w), load_map_art(root), level)


def run_map(
    window,
    assets: MapAssets,
    progress: rules.Progress,
    event: rules.MapEvent,
    *,
    keys: str = "default",
    sprite_scale: int = 1,
    music=None,
    modelled_through: rules.Cap = None,
    pacer: FramePacer | None = None,
    resume: MapResult | None = None,
) -> MapResult:
    """Show the map in ``window`` until the player starts a section, confirms Esc or closes it.

    ``window`` is :class:`~lomax_modern.sdl_window.Window` or anything with its
    ``poll_input``, ``present``, ``set_source_size``, ``close_requested``, ``esc_pressed`` and
    ``focus_events``.  The view width is the one ``assets`` was loaded for.  ``music`` is
    ``play``'s :class:`~lomax_modern.music.MusicDirector` or ``None``; the map's cue starts when
    the map opens (not on ``resume``) and stops when a section starts, as at a level's section
    selector.  The window and the director are not closed here.
    """
    keymap = keymap_for(keys)
    pacer = pacer or FramePacer()
    if resume is None:
        state = MapState.open(assets.data.nodes, progress, event, modelled_through)
        tick = 0
        if music is not None:
            music.load_section(assets.level)
    else:
        state, tick = resume.state, resume.tick

    def music_keys(pressed: frozenset[int]) -> None:
        if music is not None:
            for focused in window.focus_events:
                music.set_focus(focused)
            if SDLK_p in pressed:
                music.toggle_pause()

    fb = new_framebuffer(assets.data.view_w, VIEW_H, scale=sprite_scale)
    window.set_source_size((assets.data.view_w * sprite_scale, VIEW_H * sprite_scale))
    while True:
        _held, pressed, _quit = window.poll_input()
        music_keys(pressed)
        inputs = map_inputs(
            keymap, pressed, esc=window.esc_pressed, close=window.close_requested
        )
        state, signal = state.step(inputs, tick)
        if signal == "esc":
            draw_map(fb, assets.data, assets.art, state.view(tick))
            reply = ask(window, fb, QUIT_GAME, assets.art, pacer, on_poll=music_keys)
            if reply == CANCEL:
                continue  # same state, same tick: a glide goes on where it was
            signal = "esc" if reply == CONFIRM else "quit"
        if signal in ("quit", "esc"):
            return MapResult(signal, None, state, tick)
        draw_map(fb, assets.data, assets.art, state.view(tick))
        window.present(fb)
        pacer.wait()
        tick += 1
        if signal == "start":
            if music is not None:
                music.stop()
            return MapResult("start", state.selected, state, tick)
