"""Drawing the weapon wheel (S0-18, §2.43.e): six ``Icons`` blits around the hero.

World space, through the camera, after everything including the HUD (depth 249, §2.43.c): the
ring has no screen anchor, so the frame at any view width differs only by its clip window.
"""

from __future__ import annotations

from .hud import FADE_ALPHA, ICONS_RECORD
from .wheel import ICON_CLIPS


def draw_wheel(
    fb, level, state, palettes, sprite_palette, cam_x: int, cam_y: int
) -> None:
    """Nothing when the wheel is closed (frames stay byte-identical).

    The front icon (radius 60 and in the front window) is opaque at its animated pose; the other
    five, and all six while the radius is below 60, are at pose 0 through the ``0xA0`` blend, a
    real alpha of 160/255 over what is already drawn (FL105; was the stipple).  Every layer goes
    through its own palette slot, at the entity origin + the layer's own ``(dx, dy)``.
    """
    wheel = state.wheel
    hud = level.hud
    if wheel is None or hud is None:
        return
    for icon in wheel.ring_positions():
        clip = hud.clips.get(f"{ICONS_RECORD}.{ICON_CLIPS[icon.index]}")
        if clip is None or not clip.poses:
            continue
        pose = clip.poses[(wheel.front_pose() if icon.front else 0) % len(clip.poses)]
        for layer in pose:
            palette = (
                sprite_palette
                if layer.palette_slot is None
                else palettes(layer.palette_slot)
            )
            x, y = icon.x + layer.dx - cam_x, icon.y + layer.dy - cam_y
            if icon.front:
                fb.blit_sprite(layer.indices, layer.width, layer.height, palette, x, y)
            else:
                fb.blit_sprite_alpha(
                    layer.indices, layer.width, layer.height, palette, x, y, FADE_ALPHA
                )
