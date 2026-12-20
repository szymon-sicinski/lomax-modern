"""The ``Finish`` lift of 0.2 and the section end (§2.38.e, S0-10 part 1).

A ``Finish`` placement whose flag bit ``0x4000`` is clear is the open trapdoor as a lift: a hero
standing on the floor under it with Up held is launched (vy -4.0), rises into it with the keys
locked and his rows above the lift line cut, raises banner kind 4 (``FUNF`` of ``Inserts``, the
``LEVELEND`` jingle) once his feet are more than 50 px above the lift's y, and 120 + 64 ticks
later the section ends (the stand-in of the selector call ``0x404AD6``).

Grades: [V] = an instruction carries it (§2.38.e), [H] = a guess, named in :data:`RULES_LINE`.
Not modelled: the sparkle column, the bonus look and ``BONUS``.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from ..anim_nmy import placement_role
from .entities import GRAVITY, Input
from .entry import EINS_FALLBACK_RATE, POSE_UNIT
from .sound import SND_JINGLE_LEVELEND

if TYPE_CHECKING:
    from .level import Level, SpriteClip
    from .state import GameState, Snapshot

LIFT_START_ROLE_FLAG = 0x4000  # [V] set = the Start role, ignored by this object
LAUNCH_HALF_WIDTH = 32  # [V] |hero x - lift x| < 0x20
LAUNCH_DEPTH = 120  # [V] lift y < hero y < lift y + 0x78
LAUNCH_VY = -4.0  # [V] 0xFFFC0000
RISE_ACCEL = 0.4375  # [V] vy -= 0x7000 in the entity phase
PULL_DIVISOR = 32  # [V] vx = (lift x - hero x) * 2048 (16.16) = dx / 32
CLIP_ABOVE_LIFT = 8  # [V] hero top clip = lift y - 8
BANNER_RISE = 50  # [V] banner when lift y - 50 > hero y
BANNER_TICKS = 120  # [V] +0x88
BANNER_Y = 120  # [V] view height / 2; x = view_w // 2
DISSOLVE_TICKS = 64  # [V] counter -64 .. -1

RULES_LINE = (
    "finish rules [V §2.38.e]: launch (grounded, keys free, |dx| < 32, lift y < feet < lift y + "
    "120, Up held) vy -4.0; rise vy -0.4375 and vx = dx / 32 per tick before the hero update "
    "(+0.375 gravity, no collision); hero rows above lift y - 8 cut; banner kind 4 at feet < "
    "lift y - 50, LEVELEND, 120 ticks, then the 64-tick dissolve and the section end; "
    "[H]: the wake window (active from the level build), the lift clip's pose phase (pose 0), "
    "the bob (§2.20.c 5), x velocity of the launch tick (kept), banner animation unscaled and "
    "unwobbled as kind 1, the first banner update in the tick after its creation (+-2), the "
    "black fill colour after the dissolve (the fill colour 0x469FB8 was not read, Q91 (c)); "
    "it is held until the run is closed; not modelled: sparkle column, bonus look, BONUS"
)


@dataclass
class FinishLift:
    """One lift (``+0x9C`` launched, ``+0xA4`` banner raised, ``+0x88`` banner lifetime)."""

    index: int = 0
    x: int = 0
    y: int = 0
    flags: int = 0
    bob: int = 0
    launched: bool = False
    launch_tick: int = -1
    banner_tick: int = -1
    banner_ttl: int = 0
    dissolving: bool = False
    end_tick: int = -1

    @property
    def done(self) -> bool:
        return self.end_tick >= 0


def new_finishes(level: Level) -> list[FinishLift]:
    """One lift per ``Finish`` placement with the ``0x4000`` bit clear."""
    out: list[FinishLift] = []
    for entry in level.gnmy:
        if placement_role(entry.name) != "finish" or entry.flags & LIFT_START_ROLE_FLAG:
            continue
        out.append(FinishLift(index=len(out), x=entry.x, y=entry.y, flags=entry.flags))
    return out


def finish_launched(state: GameState) -> bool:
    return any(lift.launched for lift in state.entities.finishes)


def _keys_locked(state: GameState) -> bool:
    entry = state.entry
    return (
        state.exit_run is not None
        or state.hurt_timer != 0
        or state.death_timer > 0
        or finish_launched(state)
        or (
            entry is not None
            and (entry.holding or entry.frozen or entry.lock > 0 or entry.walk_in)
        )
    )


def _in_launch_zone(state: GameState, lift: FinishLift) -> bool:
    player = state.player
    feet = player.y + player.height
    return (
        abs(player.centre_x - lift.x) < LAUNCH_HALF_WIDTH
        and lift.y < feet < lift.y + LAUNCH_DEPTH
    )


def step_finish(state: GameState, inp: Input) -> Input:
    """The lift's entity update (§2.38.e), before the hero update; returns the tick's input."""
    lifts = state.entities.finishes
    if not lifts:
        return inp
    tick = state.tick_count
    player = state.player
    for lift in lifts:
        lift.bob += 1
        if lift.launched:
            if lift.launch_tick != tick:  # rise: from the tick after the launch
                player.vy -= RISE_ACCEL
                player.vx = (lift.x - player.centre_x) / PULL_DIVISOR
            if lift.banner_ttl > 0 and lift.banner_tick != tick:
                lift.banner_ttl -= 1
                if lift.banner_ttl == 0 and state.transition == 0:
                    state.transition = -DISSOLVE_TICKS  # the same counter as the Exit's
                    lift.dissolving = True
            feet = player.y + player.height
            if lift.banner_tick < 0 and lift.y - BANNER_RISE > feet:
                lift.banner_tick = tick
                lift.banner_ttl = BANNER_TICKS
                state.emit_sound(SND_JINGLE_LEVELEND, None)  # 0x427B68
        elif (
            inp.up
            and player.on_ground
            and not _keys_locked(state)
            and _in_launch_zone(state, lift)
        ):
            lift.launched = True
            lift.launch_tick = tick
            player.on_ground = False
            player.jump_straight = True
            player.vy = LAUNCH_VY  # no sound is requested here
    return Input() if finish_launched(state) else inp


def forced_rise_step(player) -> None:
    """The hero's tick while launched: gravity, then ``y += vy``, ``x += vx``, no collision."""
    player.vy += GRAVITY
    player.y += player.vy
    player.x += player.vx


def step_finish_end(state: GameState) -> None:
    """End of tick (after :func:`step_exit_run`): the 64-tick dissolve and the section end.

    The counter is evaluated before it is incremented (-64 ... -1); at 0 the run is over:
    ``complete`` and ``section_end``, never ``advance_due`` (§2.38.b: no check against the
    sub-level count).
    """
    for lift in state.entities.finishes:
        if not lift.dissolving:
            continue
        state.fade_eval = state.transition
        state.transition += 1
        if state.transition == 0:
            lift.dissolving = False
            lift.end_tick = state.tick_count
            state.complete = True
            state.section_end = True


def finish_dissolving(state: GameState) -> bool:
    return any(lift.dissolving for lift in state.entities.finishes)


def hero_clip_top(state: GameState, entry_clip: int | None) -> int | None:
    """The world y line above which the hero is not drawn (``+0x7E`` = lift y - 8)."""
    for lift in state.entities.finishes:
        if lift.launched:
            return lift.y - CLIP_ABOVE_LIFT
    return entry_clip


# --- draw ------------------------------------------------------------------------------------


def _blit_pose(fb, clip: SpriteClip, pose: int, palette, x: int, y: int) -> None:
    """Every layer of the pose through its own slot (§2.11.e), else the clip's."""
    for layer in clip.poses[pose]:
        slot = (
            layer.palette_slot if layer.palette_slot is not None else clip.palette_slot
        )
        pal = palette(slot) if callable(palette) else palette
        fb.blit_sprite(
            layer.indices, layer.width, layer.height, pal, x + layer.dx, y + layer.dy
        )


def bob_y(lift: FinishLift) -> int:
    """§2.20.c 5 [H as for the lift]: y + t // 8 - 4 with t the folded 6-bit counter."""
    t = lift.bob & 63
    if t >= 32:
        t = 63 - t
    return lift.y + t // 8 - 4


def draw_finish_lifts(fb, state: GameState, palette, cam_x: int, cam_y: int) -> None:
    """The open trapdoor at the lift, behind the hero; pose 0 [H], absent clip = not drawn."""
    clips = state.level.entry_clips
    clip = clips.get("ZWEI") if clips else None
    if clip is None or not clip.poses:
        return
    for lift in state.entities.finishes:
        _blit_pose(fb, clip, 0, palette, lift.x - cam_x, bob_y(lift) - cam_y)


def draw_finish_banner(fb, state: GameState, palette) -> None:
    """Banner kind 4 (``FUNF``), screen space at (view_w // 2, 120); drawn while locked."""
    clips = state.level.entry_clips
    clip = clips.get("FUNF") if clips else None
    if clip is None or not clip.poses:
        return
    rate = clip.rate if clip.rate > 0 else EINS_FALLBACK_RATE
    for lift in state.entities.finishes:
        if lift.banner_ttl <= 0:
            continue
        pose = ((BANNER_TICKS - lift.banner_ttl) * rate // POSE_UNIT) % len(clip.poses)
        _blit_pose(fb, clip, pose, palette, state.view_w // 2, BANNER_Y)


# --- report and snapshot ---------------------------------------------------------------------


def finish_report(state: GameState) -> str:
    """The ``finish:`` block of the slice report; empty without a lift."""
    lifts = state.entities.finishes
    if not lifts:
        return ""
    lines = []
    for lift in lifts:
        launched = lift.launch_tick if lift.launched else "never"
        banner = lift.banner_tick if lift.banner_tick >= 0 else "never"
        end = lift.end_tick if lift.done else "never"
        bonus = ", bonus flag set (BONUS not built)" if state.bonus_flag else ""
        lines.append(
            f"finish {lift.index}: lift at ({lift.x}, {lift.y}), launched tick {launched}, "
            f"banner tick {banner}, section end tick {end}{bonus}"
        )
    lines.append(f"  {RULES_LINE}")
    return "\n".join(lines)


def capture_finishes(state: GameState) -> dict:
    return {
        "finishes": tuple(
            (
                int(lift.launched),
                lift.launch_tick,
                lift.banner_tick,
                lift.banner_ttl,
                int(lift.dissolving),
                lift.end_tick,
                lift.bob,
                state.transition if lift.dissolving else 0,
            )
            for lift in state.entities.finishes
        ),
        "section_end": state.section_end,
    }


def restore_finishes(state: GameState, snapshot: Snapshot) -> None:
    ents = state.entities
    ents.finishes = new_finishes(state.level)
    state.section_end = snapshot.section_end
    if len(snapshot.finishes) == len(ents.finishes):
        for lift, d in zip(ents.finishes, snapshot.finishes):
            lift.launched = bool(d[0])
            lift.launch_tick, lift.banner_tick, lift.banner_ttl = d[1:4]
            lift.dissolving = bool(d[4])
            lift.end_tick, lift.bob = d[5:7]
            if lift.dissolving:
                state.transition = d[7]


__all__ = [
    "FinishLift",
    "capture_finishes",
    "draw_finish_banner",
    "draw_finish_lifts",
    "finish_launched",
    "finish_report",
    "forced_rise_step",
    "new_finishes",
    "restore_finishes",
    "step_finish",
    "step_finish_end",
]
