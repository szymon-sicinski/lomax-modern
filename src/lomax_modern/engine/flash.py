"""BON-B3c: ``Flash``, the hidden twinkle of the bonus levels (``docs/file-formats.md`` §2.68.b).

Look only: a flash reads the camera and writes nothing the hero or the rules use.  It is dark for
60 + (``rand`` & 127) ticks, shows one pass of its ``STAR`` clip and goes dark again; the clip
position is not reset between passes, so the leftover fraction carries over.  It draws from its
**own** stream, never ``GameState.rand``.  Its state is not in the snapshot.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING

from ..anim_nmy import placement_role
from .confetti import MsvcRand

if TYPE_CHECKING:
    from ..renderer import Framebuffer
    from .level import Level
    from .state import GameState

DARK_BASE = 60  # [V] 0x42810D
DARK_MASK = 127  # [V] 0x428105
MARGIN = 80  # [V] spawn and release window, class 0
FLASH_SEED = 0xF1A5  # [H] the original draws from its shared stream
SPAWN_PERIOD, DESPAWN_PERIOD = 4, 3  # [V] the phase cycles; their start is [H]
VIEW_H = 240


@dataclass
class Flash:
    """One ``Flash`` placement: ``dark`` is ``+0x80``, ``hidden`` bit 0x4, ``pos`` the 8.8 pose."""

    index: int
    x: int
    y: int
    spawned: bool = False
    hidden: bool = True
    dark: int = 0
    pos: int = 0


def new_flash_rand() -> MsvcRand:
    return MsvcRand(FLASH_SEED)


def new_flashes(level: Level) -> list[Flash]:
    """One :class:`Flash` per placement whose ``STAR`` clip resolves, in placement order."""
    return [
        Flash(index, entry.x, entry.y)
        for index, entry in enumerate(level.gnmy)
        if placement_role(entry.name) == "flash" and index in level.flash_art
    ]


def init_flash(flash: Flash, rand: Callable[[], int]) -> None:
    """``0x4280E0``: hidden, a new dark time, the clip from its start."""
    flash.spawned = flash.hidden = True
    flash.dark = DARK_BASE + (rand() & DARK_MASK)
    flash.pos = 0


def update_flash(flash: Flash, poses: int, rate: int, rand: Callable[[], int]) -> None:
    """``0x428130``: count the dark time down, else advance; a wrap hides it again."""
    if flash.hidden:
        flash.dark -= 1
        if flash.dark <= 0:
            flash.hidden = False
        return
    flash.pos += rate
    if flash.pos >= poses << 8:
        flash.pos -= poses << 8
        flash.hidden = True
        flash.dark = DARK_BASE + (rand() & DARK_MASK)


def _inside_window(state: GameState, flash: Flash) -> bool:
    cam = state.camera
    return (
        cam.cam_x - MARGIN <= flash.x <= cam.cam_x + state.view_w + MARGIN
        and cam.cam_y - MARGIN <= flash.y <= cam.cam_y + VIEW_H + MARGIN
    )


def step_flashes(state: GameState) -> None:
    """Window spawn, update, window release.  The spawn tick is the init, not an update."""
    flashes = state.entities.flashes
    if not flashes or state.camera is None:
        return
    spawn_phase = state.tick_count % SPAWN_PERIOD == 0
    despawn_phase = state.tick_count % DESPAWN_PERIOD == 0
    for flash in flashes:
        if not flash.spawned:
            if spawn_phase and _inside_window(state, flash):
                init_flash(flash, state.flash_rand)
            continue
        clip = state.level.flash_art[flash.index]
        update_flash(flash, len(clip.poses), clip.rate, state.flash_rand)
        if despawn_phase and not _inside_window(state, flash):
            flash.spawned = False


def draw_flashes(fb: Framebuffer, state: GameState, palettes, cam_x: int, cam_y: int) -> None:
    """Depth 147: at the placement, scale 1000, no blend."""
    for flash in state.entities.flashes:
        if not flash.spawned or flash.hidden:
            continue
        clip = state.level.flash_art[flash.index]
        for layer in clip.poses[flash.pos >> 8]:
            slot = layer.palette_slot if layer.palette_slot is not None else clip.palette_slot
            fb.blit_sprite(
                layer.indices,
                layer.width,
                layer.height,
                palettes(slot),
                flash.x + layer.dx - cam_x,
                flash.y + layer.dy - cam_y,
            )
