"""``Magic box`` (LV-23): a barrel-cannon the hero drops into and is fired from.

Implements ``docs/file-formats.md`` §2.61.a-d, f, g (record 45, ``0x4221C0``-``0x42273B``).  Tags:
[V] verified in the exe, [M] measured / emulated, [H] hypothesis, [derived] computed.  Each ``[H]``
below is named in :data:`RULES_LINE`, which the slice report prints.

Order, as in the original: the box updates (the object pass) *before* the hero, so
:func:`step_magic_boxes` runs in :meth:`GameState.tick` next to the ropes and pads.  A hero inside
is held like a rope hero (state ``0x10``: :attr:`Player.in_box`, no input of his own, no motion
of his own); the box writes his position.  The launch writes the hero's globals the way a
Jumppad launch does; the flight is the engine's own jump-pad / hold-rise path.

The box never leads to the bonus section and holds, gives and triggers nothing else (§2.61.a).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from ..anim_nmy import placement_role
from .confetti import MsvcRand
from .entities import JUMPPAD_VY, VIEW_H, Input, MagicBox
from .finish import SPARK_CLIPS, SPARK_RATE_FALLBACK
from .megaplatform import DESPAWN_PERIOD, MEGA_MARGINS, SPAWN_PERIOD
from .sound import SND_TDOREXPL, SND_WOOAAH

if TYPE_CHECKING:
    from .level import Level
    from .state import GameState, Snapshot

REST_DY = 0x35  # [V] 0x4221E3: the rest line = the placement's y + 53
CAPTURE_ABOVE = 16  # [V] hero y < box y - 16 ...
CAPTURE_BELOW = 100  # [V] ... and > box y - 100
CAPTURE_DX = 20  # [V] |hero x - box x| < 20
BOB16 = 0x4000  # [V] the bob: +-0.25 px per tick, sign by age & 0x10
GRAVITY16 = 0x4000  # [V] the hero inside: vy += 0.25
PULL16 = 0x4000  # [V] approach(+0x88, (x - hero x) << 11, 0x4000)
ANGLE_LIMIT = 128  # [V] +-128 in 1/1024 turn (+-45 degrees)
STEP = 4  # [V] the angle step of a flag-1/2/4 box
LAUNCH_VX_PER_ANGLE = 3072  # [V] vx = -(angle << 10) * 3, 16.16
LAUNCH_HOLD = 0xC800  # [V] 0x59E94C := 0xC800 (the jump-pad's is 0xA000)
SOUND_LOCK_WOOAAH = 40  # [V] 0x40D570(0, 0x35, 0x28)
SOUND_LOCK_TDOREXPL = 10  # [V] 0x40D570(0, 0x2F, 0x0A)
TUNNEL_EXIT_DY = 20  # [V] the tunnel ends when box y - 20 > hero y
CLIP_LINE_DY = 13  # [V] hero clip line := box y - 13
CAMERA_BIAS = -40  # [V] §2.11.f: bias -40 while hero bit 0x2000000
FIELD = 1  # [V] +0x62 := 1: spawn class 1, margins 160 x 110 (MEGA_MARGINS[1])
SPARK_DX = 0x40  # [V] sparkle x = box x + (r2 & 0x7F) - 0x40
SPARK_DY = 0x40  # [V] sparkle y = box y - ((r3 & 0x1F) + 0x40)
SPARK_LIMIT_DY = 16  # [V] released once its y exceeds box y + 16 (fixed at the spawn)
SPARK_PERIOD = 4  # [V] one sparkle per 4th global tick while nobody is inside
SPARK_GRAVITY16 = 0x1000  # [V] vy += 1/16

RULES_LINE = (
    "magic box rules [V §2.61.b, M]: bob (age & 0x10 ? +0.25 : -0.25 per tick), capture when the "
    "hero is airborne, falling (vy > 0), 16 < box y - hero y < 100 and |dx| < 20 (a hurt timer "
    "does not stop it), then step 4/4/-4 by the flag bits, rotation to +-128 (flag 1 swings, "
    "flags 2/4 hold), the hero pulled to the box's x (0.25 px/tick^2), gravity 0.25, rest line "
    "y + 53, launch on a NEW jump press at rest with vy -6.0 and vx -angle * 3072 (16.16), hold "
    "0xC800, pad bit, sounds 0x35 (lock 40) then 0x2F (lock 10), the tunnel (hurt timer -1 until "
    "the hero is 20 px above the box), class-1 window 160 x 110; "
    "[H, Q114]: the draw's rotation sign (positive = counter-clockwise on screen, as Tonnetje) "
    "and pivot (the box origin); the hero does not blink inside (the engine counts a -1 timer "
    "back to 0 each tick); a hero hit by death is released without a launch (the original "
    "does not test it); capture needs no hero plane test and refuses a hero on a rope or in a "
    "forced run; SPIN is cancelled at the capture; the 4 star bursts at the launch are not "
    "drawn; the sparkles (STE1-4, one per 4 ticks while empty, drawn above box y - 13, their "
    "depth that of the Finish column [H], their random stream the engine's own, not kept in "
    "snapshots); the camera look (-40 at rest) and the hero "
    "clip line (his sprite is cut below box y - 13) are drawn; a box that holds or releases the "
    "hero is not despawned; spawn / despawn phases as the Mega platform's (tick % 4 == 1 / "
    "tick % 3 == 1)"
)


def new_magic_boxes(level: Level) -> list[MagicBox]:
    """One :class:`MagicBox` per ``Magic box`` placement (§2.61.d, flags word bits 0-2)."""
    out: list[MagicBox] = []
    for gnmy_index, entry in enumerate(level.gnmy):
        if placement_role(entry.name) == "magicbox":
            out.append(
                MagicBox(
                    len(out),
                    gnmy_index,
                    entry.x,
                    entry.y,
                    entry.flags & 7,
                    entry.y + REST_DY,
                    y16=entry.y << 16,
                    rng_state=len(out) + 1,
                )
            )
    return out


def init_magic_box(box: MagicBox) -> None:
    """``0x4221C0``: (re-)created at the placement; angle, occupancy and step reset."""
    box.y16 = box.y << 16
    box.age = 0
    box.occupied = box.resting = box.tunnel = False
    box.angle = box.step = 0
    box.hx16 = box.hy16 = box.hvx16 = box.hvy16 = 0
    box.sparks = []


def _approach(value: int, target: int, step: int) -> int:
    """``0x413A80``: move ``value`` toward ``target`` by at most ``step``."""
    if value < target:
        return min(value + step, target)
    return max(value - step, target)


def _feet_int(state: GameState) -> tuple[int, int]:
    p = state.player
    return int(p.x + p.width / 2.0), int(p.y + p.height)


def _flag_step(flags: int) -> int:
    """§2.61.b step 2: flag 1 -> 4, then flag 2 -> 4 (stop) else flag 4 -> -4."""
    step = 0
    if flags & 1:
        step = STEP
    if flags & 2:
        step = STEP
    elif flags & 4:
        step = -STEP
    return step


def _can_capture(state: GameState, box: MagicBox, fx: int, fy: int) -> bool:
    p = state.player
    return (
        box.cy - CAPTURE_BELOW < fy < box.cy - CAPTURE_ABOVE
        and abs(fx - box.x) < CAPTURE_DX
        and not p.on_ground
        and not p.on_rope
        and p.vy > 0
        and state.death_timer == 0
        and not state.forced_run
    )


def _capture(state: GameState, box: MagicBox) -> None:
    p = state.player
    box.occupied = True
    box.captures += 1
    box.hx16 = round((p.x + p.width / 2.0) * 65536)
    box.hy16 = round((p.y + p.height) * 65536)
    box.hvx16 = round(p.vx * 65536)
    box.hvy16 = round(p.vy * 65536)
    p.in_box = True
    p.cancel_spin()  # [H] the original cancels at rest only
    p.hurt_clip, p.hurt_phase, p.knockback_vx = "", 0, 0.0
    box.step = _flag_step(box.flags)


def _rotate(box: MagicBox, hero_y: int) -> None:
    """§2.61.b step 3: runs while seated or while the angle is not 0."""
    if not ((box.occupied and hero_y >= box.rest) or box.angle != 0):
        return
    hold = False
    held_flags = bool(box.flags & 6) and box.occupied
    if box.angle >= ANGLE_LIMIT:
        if held_flags:
            hold = True
        else:
            box.step = -abs(box.step)
    if box.angle <= -ANGLE_LIMIT:
        if held_flags:
            hold = True
        else:
            box.step = abs(box.step)
    if not hold:
        box.angle += box.step


def _write_hero(state: GameState, box: MagicBox) -> None:
    p = state.player
    p.x = (box.hx16 >> 16) - p.width / 2.0
    p.y = float((box.hy16 >> 16) - p.height)


def _release_hero(state: GameState, box: MagicBox) -> None:
    box.occupied = box.resting = False
    state.player.in_box = False


def _inside_hero(state: GameState, box: MagicBox, inp: Input) -> None:
    """§2.61.b steps 4 and 5: the hero held, then the launch."""
    p = state.player
    if state.death_timer > 0:  # [H] not in the original (Q114 f): release, no launch
        _release_hero(state, box)
        return
    state.hurt_timer = -1
    target = (box.x - (box.hx16 >> 16)) << 11
    box.hvx16 = _approach(box.hvx16, target, PULL16)
    box.hvy16 += GRAVITY16
    box.hx16 += box.hvx16
    box.hy16 += box.hvy16
    if (box.hy16 >> 16) >= box.rest:
        box.resting = True
        box.hvy16 = 0
        box.hy16 = box.rest << 16
        p.cancel_spin()
    _write_hero(state, box)
    p.vx = p.vy = 0.0
    locked = state.exit_run is not None or state.forced_run
    if (box.hy16 >> 16) >= box.rest and not locked and inp.jump and not p.prev_jump:
        _launch(state, box)


def _launch(state: GameState, box: MagicBox) -> None:
    """``0x42254C``-``0x422616``: the writes of a Jumppad launch with the box's numbers."""
    p = state.player
    box.tunnel = True
    box.launches += 1
    _release_hero(state, box)
    p.on_ground = False
    p.jump_straight = True
    p.on_pad = True
    p.pad_platform = -1
    p.vy = JUMPPAD_VY
    p.vx = -box.angle * LAUNCH_VX_PER_ANGLE / 65536
    p.jump_hold = LAUNCH_HOLD
    state.emit_sound(SND_WOOAAH, 0, SOUND_LOCK_WOOAAH)  # 0x40D570(0, 0x35, 40)
    state.emit_sound(SND_TDOREXPL, 0, SOUND_LOCK_TDOREXPL)  # 0x40D570(0, 0x2F, 10)
    if box.angle > 0:
        box.step = -abs(box.step)
    elif box.angle < 0:
        box.step = abs(box.step)
    # The four star bursts (0x42B330, §2.18.c) are decor and are not drawn [H].


def _tunnel(state: GameState, box: MagicBox) -> None:
    """§2.61.b step 6: invulnerable until the hero is 20 px above the box."""
    if state.death_timer > 0:
        box.tunnel = False
        return
    state.hurt_timer = -1
    if box.cy - TUNNEL_EXIT_DY > _feet_int(state)[1]:
        state.hurt_timer = 0
        box.tunnel = False


def _update_sparks(box: MagicBox) -> None:
    """The sparkle children of §2.61.c: pulled into the mouth, released below it (decor)."""
    kept = []
    for spark in box.sparks:
        x16, y16, vy16, limit, clip, age = spark
        if limit < (y16 >> 16):
            continue
        vx16 = (box.x - (x16 >> 16)) << 11
        vy16 += SPARK_GRAVITY16
        kept.append((x16 + vx16, y16 + vy16, vy16, limit, clip, age + 1))
    box.sparks = kept


def spawn_spark(box: MagicBox, r1: int, r2: int, r3: int, r4: int) -> None:
    """``0x422230`` with its four random values in the original's order."""
    x = box.x + (r2 & 0x7F) - SPARK_DX
    y = box.cy - ((r3 & 0x1F) + SPARK_DY)
    vy16 = ((r4 & 0x1F) << 10) + 0x4000
    box.sparks.append((x << 16, y << 16, vy16, box.cy + SPARK_LIMIT_DY, r1 & 3, 0))


def draw_magic_box_sparks(
    fb, state: GameState, palette, cam_x: int, cam_y: int
) -> None:
    """The sparkles of every spawned box, cut from box y - 13 down (they vanish in its mouth).

    ``age`` counts the child's updates, so the pose is the clip advanced once per update."""
    clips = state.level.entry_clips
    if not clips:
        return
    for box in state.entities.magic_boxes:
        if not box.spawned:
            continue
        cut_line = box.cy - CLIP_LINE_DY - cam_y
        for x16, y16, _, _, index, age in box.sparks:
            clip = clips.get(SPARK_CLIPS[index])
            if clip is None or not clip.poses:
                continue
            rate = clip.rate if clip.rate > 0 else SPARK_RATE_FALLBACK
            ox, oy = (x16 >> 16) - cam_x, (y16 >> 16) - cam_y
            for layer in clip.poses[((age * rate) >> 8) % len(clip.poses)]:
                slot = (
                    layer.palette_slot
                    if layer.palette_slot is not None
                    else clip.palette_slot
                )
                pal = palette(slot) if callable(palette) else palette
                x, y = ox + layer.dx, oy + layer.dy
                height = min(layer.height, cut_line - y)
                if height > 0:
                    fb.blit_sprite(
                        layer.indices[: height * layer.width],
                        layer.width,
                        height,
                        pal,
                        x,
                        y,
                    )


def _update(state: GameState, box: MagicBox, inp: Input) -> None:
    box.age += 1
    vy16 = BOB16 if box.age & 0x10 else -BOB16
    box.y16 += vy16
    fx, fy = _feet_int(state)
    if not box.occupied and _can_capture(state, box, fx, fy):
        _capture(state, box)
    _rotate(box, box.hy16 >> 16)
    if box.occupied:
        _inside_hero(state, box, inp)
    if box.tunnel:
        _tunnel(state, box)
    _update_sparks(box)
    if not box.occupied and state.tick_count % SPARK_PERIOD == 0:
        rng = MsvcRand(box.rng_state)
        spawn_spark(box, rng(), rng(), rng(), rng())
        box.rng_state = rng.state


def _inside_window(state: GameState, x: int, y: int) -> bool:
    cam = state.camera
    mx, my = MEGA_MARGINS[FIELD]
    return (
        cam.cam_x - mx <= x <= cam.cam_x + state.view_w + mx
        and cam.cam_y - my <= y <= cam.cam_y + VIEW_H + my
    )


def step_magic_boxes(state: GameState, inp: Input) -> None:
    """The boxes' update, before the hero: spawn (window), update, despawn (window)."""
    boxes = state.entities.magic_boxes
    if not boxes or state.camera is None:
        return
    tick = state.tick_count
    for box in boxes:
        if (
            tick % SPAWN_PERIOD == FIELD  # [H] phase, as the Mega platform
            and not box.spawned
            and _inside_window(state, box.x, box.y)
        ):
            init_magic_box(box)
            box.spawned = True
    for box in boxes:
        if box.spawned:
            _update(state, box, inp)
    for box in boxes:
        if (
            box.spawned
            and not box.occupied
            and not box.tunnel
            and tick % DESPAWN_PERIOD == FIELD  # [H] phase
            and not _inside_window(state, box.x, box.cy)
        ):
            box.spawned = False
            box.angle = box.step = 0


def step_hero_in_box(state: GameState, inp: Input) -> None:
    """The hero's tick while held (§2.61.b): no input of his own, no motion of his own."""
    p = state.player
    p.vx = p.vy = 0.0
    p.on_ground = False
    p.knockback_vx = 0.0
    if p.jump_lockout > 0:
        p.jump_lockout -= 1
    p.prev_jump = inp.jump
    p.prev_throw = inp.throw
    p.duck_shown = p.tumb_active = p.lnd1_shown = False
    p.edge_shown = p.edge_spent = False


def magic_box_bias(state: GameState) -> int:
    """The camera's vertical bias (§2.11.f): -40 while a hero is seated at rest, else 0."""
    for box in state.entities.magic_boxes:
        if box.resting:
            return CAMERA_BIAS
    return 0


def magic_box_clip_line(state: GameState) -> int | None:
    """The world y below which the hero's sprite is cut (``0x59F27C``), or ``None``."""
    for box in state.entities.magic_boxes:
        if box.occupied or box.tunnel:
            return box.cy - CLIP_LINE_DY
    return None


def magicbox_draw_sprites(level: Level, state: GameState, sprites, cam_y: int):
    """The placed sprites plus every spawned box: the ``BOX `` layers turned by the angle about
    the box origin (positive = counter-clockwise on screen [H], Q114 a).  ``cam_y`` is unused."""
    boxes = state.entities.magic_boxes
    if not boxes:
        return sprites
    from .level import PlacedSprite

    out = list(sprites)
    for box in boxes:
        art = level.magic_art.get(box.gnmy_index) if box.spawned else None
        if art is None:
            continue
        entry = level.gnmy[box.gnmy_index]
        rot, pivot = box.angle & 0x3FF, (box.x, box.cy)
        for lay in art.layers:
            out.append(
                PlacedSprite(
                    entry,
                    box.x + lay.dx,
                    box.cy + lay.dy,
                    lay.width,
                    lay.height,
                    lay.indices,
                    lay.palette_slot,
                    rot,
                    pivot,
                )
            )
    return out


def magic_boxes_report(state: GameState) -> str:
    """The ``magic boxes:`` block of the slice report; empty without a box."""
    boxes = state.entities.magic_boxes
    if not boxes:
        return ""
    head = (
        f"magic boxes: {len(boxes)} placements, {sum(b.spawned for b in boxes)} spawned, "
        f"{sum(b.captures for b in boxes)} captures, {sum(b.launches for b in boxes)} launches"
    )
    return f"{head}\n  {RULES_LINE}"


def capture_magic_boxes(state: GameState) -> dict:
    """The LV-23 fields of a :class:`Snapshot` (sparkles are decor and are not kept)."""
    return {
        "magic_boxes": tuple(
            (
                int(b.spawned),
                b.age,
                b.y16,
                int(b.occupied),
                int(b.resting),
                int(b.tunnel),
                b.angle,
                b.step,
                b.hx16,
                b.hy16,
                b.hvx16,
                b.hvy16,
                b.captures,
                b.launches,
                b.rng_state,
            )
            for b in state.entities.magic_boxes
        ),
    }


def restore_magic_boxes(state: GameState, snapshot: Snapshot) -> None:
    """Rebuild the boxes from the level, then apply the snapshot's fields (none: all fresh)."""
    boxes = state.entities.magic_boxes = new_magic_boxes(state.level)
    state.player.in_box = False
    if len(snapshot.magic_boxes) != len(boxes):
        return
    for box, data in zip(boxes, snapshot.magic_boxes):
        (spawned, box.age, box.y16, occupied, resting, tunnel, box.angle, box.step) = (
            data[:8]
        )
        box.hx16, box.hy16, box.hvx16, box.hvy16 = data[8:12]
        box.captures, box.launches, box.rng_state = data[12:15]
        box.spawned, box.occupied = bool(spawned), bool(occupied)
        box.resting, box.tunnel = bool(resting), bool(tunnel)
        if box.occupied:
            state.player.in_box = True
