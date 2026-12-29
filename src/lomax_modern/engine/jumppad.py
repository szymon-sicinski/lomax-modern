"""Jumppad (FL18): the platform, the animation, the launch and the report.

Implements ``docs/file-formats.md`` §2.15.f, §2.15.g and §2.15.i (FL18).  Tags: [V] verified in
the exe, [M] measured, [H] hypothesis, [derived] computed.  Each ``[H]`` below is named in
:data:`RULES_LINE`, which the slice report prints.

Order, as in the original: the pads update (the object pass) *before* the hero, so
:func:`step_jumppads` runs first in :meth:`GameState.tick`; it returns the surface the hero may
stand on, which :func:`~lomax_modern.engine.state.step_player` then resolves against.  The hold
rise of the launch reuses ``step_player``'s own hold-to-rise code, gated on ``Player.on_pad``.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from ..anim_nmy import placement_role
from .entities import (
    GROUND_FOLLOW_TOLERANCE_PX,
    JUMPPAD_HOLD_START,
    JUMPPAD_REST_RISE_LIMIT,
    JUMPPAD_VY,
    JUMPPAD_X_LEFT,
    JUMPPAD_X_RIGHT,
    Jumppad,
    PadClip,
    Player,
)
from .sound import LOCK_PAD_LAUNCH, SND_POTBNCE1, SND_WOOAAH

if TYPE_CHECKING:
    from .level import Level
    from .state import GameState, Snapshot

#: Pose position unit: 256 per pose (8.8, ``state.POSE_PHASE``).
_POSE = 256

RULES_LINE = (
    "jumppad rules [V §2.15]: surface = pad y - 16 + (0, 2, -15, -17, -17, 0, 1, 2, 0)[pose], "
    "x window pad x - 16 < feet x < pad x + 15, landing from above only (feet y at tick start <= "
    "last tick's surface, predicted feet y >= surface, not rising faster than 1.0); a grounded "
    "hero follows the surface (<= 18 px); a standing tick sets the hold counter to 0 so the jump "
    "key does nothing; the first touch starts PAD (rate 103, pose 0 on the touch tick); launch "
    "at the first standing tick of pose 4 (touch + 10) with vy -6.0, hold counter 0xA000, state "
    "0x403, hold-rise forced while the pad flag is set; the animation wraps at touch + 23; "
    "[H]: predicted feet y = int(box bottom + vy) of the engine's box; 'last tick's surface' is "
    "the pad's own previous surface (the original reads the claimed platform 0x59C750); the "
    "platform-riding flag is set only when the hero ends the tick grounded on the pad; a hurt "
    "or dying hero or one on a rope does not touch a pad; sounds 0x3F/0x35 are logged as events; the "
    "SPIN gate is the engine's (it reads the hold counter before the tick's rise, so the first "
    "spin tick after the launch is 4, not 3); PAD is drawn per pose when its nine poses "
    "resolve, else pose 0 stays"
)


def new_jumppads(level: Level) -> list[Jumppad]:
    """One :class:`Jumppad` per ``Jumppad`` placement (§2.12.b)."""
    out: list[Jumppad] = []
    for gnmy_index, entry in enumerate(level.gnmy):
        if placement_role(entry.name) == "jumppad":
            clip = level.pad_clips.get(gnmy_index, PadClip())
            out.append(Jumppad(len(out), gnmy_index, entry.x, entry.y, clip=clip))
    return out


def _holds(state: GameState, pad: Jumppad, surface_prev: int, surface: int) -> bool:
    """The platform test of ``0x413510`` for one pad (§2.15.f)."""
    from .state import _feet

    player = state.player
    feet_x, feet_y = _feet(player)
    if not pad.x - JUMPPAD_X_LEFT < feet_x < pad.x + JUMPPAD_X_RIGHT:
        return False
    if player.pad_platform == pad.index:  # riding: predicted y is forced to s
        return True
    vy = 0.0 if (not player.on_ground and player.jump_lockout > 0) else player.vy
    predicted = int(player.y + player.height + vy)  # [H]
    return (
        feet_y <= surface_prev
        and predicted >= surface
        and vy >= -JUMPPAD_REST_RISE_LIMIT
    )


def _launch(state: GameState, pad: Jumppad) -> None:
    """``0x433FB5``-``0x433FDE``: airborne, straight jump, pad flag, vy -6.0, hold 0xA000."""
    player = state.player
    player.on_ground = False
    player.jump_straight = True
    player.on_pad = True
    player.vy = JUMPPAD_VY
    player.jump_hold = JUMPPAD_HOLD_START
    player.pad_platform = -1
    pad.launch_tick = state.tick_count
    pad.launches += 1
    pad.tracking = True
    pad.apex_y = 1 << 30  # lowered by finish_jumppads
    state.emit_sound(SND_WOOAAH, 0, LOCK_PAD_LAUNCH)  # 0x433FDE


def step_jumppads(state: GameState) -> tuple[int | None, int]:
    """The pads' update, before the hero.

    Returns ``(surface, pad index)`` of the claimed platform (best = smallest y) or
    ``(None, -1)``.  The caller passes the surface to ``step_player`` and the index to
    :func:`finish_jumppads`.
    """
    pads = state.entities.jumppads
    if not pads:
        return None, -1
    player = state.player
    # FIX-W: only the knockback phase (hurt_timer > 0, no control) is held off [H]; the blinking
    # phase (< 0, invulnerable, input live, §2.27.a) uses pads as usual (§2.15.f lists no gate).
    live = state.death_timer == 0 and state.hurt_timer <= 0 and not player.on_rope
    live = live and not player.away  # [V] 0x413510 tests the plane
    best: tuple[int, int] | None = None
    for pad in pads:
        surface_prev = pad.surface()
        if pad.animating:  # [V] the pose advances at the start of each later tick
            pad.pos += pad.clip.rate
            if pad.pos >= pad.clip.poses * _POSE:  # wrap: forced to pose 0, stops
                pad.pos = 0
                pad.animating = False
        surface = pad.surface()
        if not (live and _holds(state, pad, surface_prev, surface)):
            pad.armed = True  # [V] +0x84 re-arms when the test fails
            continue
        player.jump_hold = 0  # [V] 0x59E94C := 0 every standing tick
        if pad.armed:
            pad.armed = False
            state.emit_sound(SND_POTBNCE1, (pad.x, pad.y))  # 0x433F7A: first touch tick
        if not pad.animating:
            pad.animating = True
            pad.pos = 0
            pad.touch_tick = state.tick_count
            pad.launch_tick = -1
            pad.touches += 1
        if best is None or surface < best[0]:
            best = (surface, pad.index)
    if best is None:
        return None, -1
    pad = pads[best[1]]
    if (
        pad.animating
        and pad.pose == pad.clip.launch_pose
        and pad.launch_tick < pad.touch_tick
    ):
        _launch(state, pad)
        return None, -1  # airborne: the hero has no platform this tick
    return best


def finish_jumppads(state: GameState, claimed: int, surface: int | None) -> None:
    """After the hero: the riding flag, and the apex of a launched hero."""
    from .state import _feet

    player = state.player
    feet_y = _feet(player)[1]
    if claimed >= 0 and surface is not None and player.on_ground and feet_y == surface:
        player.pad_platform = claimed
    else:
        player.pad_platform = -1
    for pad in state.entities.jumppads:
        if pad.tracking:
            if player.on_pad:
                pad.apex_y = min(pad.apex_y, feet_y)
            else:
                pad.tracking = False


def on_platform(
    player: Player, surface: int, start_bottom: float, *, grounded: bool
) -> bool:
    """Whether the hero ends the tick on the pad surface (``step_player`` snaps it there).

    Grounded at the tick start: within the ground-follow tolerance of the old resting place
    [V 0x410F1B]; airborne: the bottom has reached the surface (a landing from above).
    """
    bottom = player.y + player.height
    if player.on_ground and bottom <= surface:
        return False  # the tile floor is already the higher one
    if grounded:
        return abs(start_bottom - surface) <= GROUND_FOLLOW_TOLERANCE_PX
    return bottom >= surface


def pad_draw_sprites(level: Level, state: GameState):
    """The placed sprites to draw: static ones, with each animating pad's pose layers."""
    pads = [
        p
        for p in state.entities.jumppads
        if p.animating and level.pad_poses.get(p.gnmy_index)
    ]
    if not pads:
        return level.placed_sprites
    hidden = {id(level.gnmy[p.gnmy_index]) for p in pads}
    out = [sp for sp in level.placed_sprites if id(sp.entry) not in hidden]
    for p in pads:
        out.extend(level.pad_poses[p.gnmy_index][p.pose])
    return out


def jumppads_report(state: GameState) -> str:
    """The ``jumppads:`` block of the slice report."""
    pads = state.entities.jumppads
    touches = sum(p.touches for p in pads)
    launches = sum(p.launches for p in pads)
    lines = [
        f"jumppads: {len(pads)} placements, {touches} touches, {launches} launches"
    ]
    for p in pads:
        if not p.touches:
            continue
        launched = str(p.launch_tick) if p.launch_tick >= 0 else "-"
        apex = str(p.apex_y) if p.launch_tick >= 0 else "-"
        lines.append(
            f"jumppad {p.index}: touched at tick {p.touch_tick}, "
            f"launched at tick {launched}, apex y {apex}"
        )
    rules = RULES_LINE
    for clip in sorted({p.clip for p in pads} - {PadClip()}, key=repr):
        rules += (
            f"; this level's PAD clip replaces those numbers [M §2.68.e]: {clip.poses} poses, "
            f"rate {clip.rate}, box top {clip.box_top}, launch pose {clip.launch_pose}"
        )
    if pads and any(not state.level.pad_poses.get(p.gnmy_index) for p in pads):
        rules += "; PAD poses did not resolve for this level, pose 0 drawn [H]"
    lines.append(f"  {rules}")
    return "\n".join(lines)


def capture_jumppads(state: GameState) -> dict:
    """The FL18 fields of a :class:`Snapshot`."""
    return {
        "on_pad": state.player.on_pad,
        "pad_platform": state.player.pad_platform,
        "jumppads": tuple(
            (
                p.pos,
                int(p.animating),
                int(p.armed),
                p.touch_tick,
                p.launch_tick,
                p.apex_y,
                int(p.tracking),
                p.touches,
                p.launches,
            )
            for p in state.entities.jumppads
        ),
    }


def restore_jumppads(state: GameState, snapshot: Snapshot) -> None:
    """Rebuild the pads from the level, then apply the snapshot's FL18 fields."""
    ents = state.entities
    ents.jumppads = new_jumppads(state.level)
    if len(snapshot.jumppads) == len(ents.jumppads):
        for pad, data in zip(ents.jumppads, snapshot.jumppads):
            pad.pos, animating, armed = data[0], data[1], data[2]
            pad.touch_tick, pad.launch_tick, pad.apex_y = data[3], data[4], data[5]
            tracking = data[6]
            pad.touches, pad.launches = data[7], data[8]
            pad.animating, pad.armed, pad.tracking = (
                bool(animating),
                bool(armed),
                bool(tracking),
            )
    state.player.on_pad = snapshot.on_pad
    state.player.pad_platform = (
        snapshot.pad_platform if snapshot.pad_platform < len(ents.jumppads) else -1
    )
