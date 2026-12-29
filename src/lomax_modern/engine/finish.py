"""The ``Finish`` lift of 0.2 and the section end (§2.38.e, S0-10 part 1).

A ``Finish`` placement whose flag bit ``0x4000`` is clear is the open trapdoor as a lift: a hero
standing on the floor under it with Up held is launched (vy -4.0), rises into it with the keys
locked and his rows above the lift line cut, raises banner kind 4 (``FUNF`` of ``Inserts``, the
``LEVELEND`` jingle) once his feet are more than 50 px above the lift's y, and 120 + 64 ticks
later the section ends (the stand-in of the selector call ``0x404AD6``).

Grades: [V] = an instruction carries it (§2.38.e), [H] = a guess, named in :data:`RULES_LINE`.
The sparkle column is FL108 (§2.50.c).

BON-B5b (§2.67.h): while a bonus is waiting, a hero nearer than 100 px in x (feet between the
lift's y and 120 px below) turns the trapdoor into ``Bonus`` ``TRAP`` with a puff and sound
``0x2F``.  The four star bursts that come with the puff are not drawn (their motion is not
recovered).  A lift that leaves the despawn window comes back plain [derived, not run].
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from ..anim_nmy import placement_role
from .confetti import MsvcRand
from .entities import GRAVITY, Input
from .entry import EINS_FALLBACK_RATE, POSE_UNIT, PUFF_FALLBACK_TICKS, clip_palette
from .sound import SND_JINGLE_LEVELEND, SND_TDOREXPL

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

SPARK_PERIOD = 4  # [V] +0x98 & 3 == 0
SPARK_X_MASK, SPARK_X0 = 0x7F, -64  # [V] 0x42AE5C-0x42AE6C
SPARK_Y_MASK, SPARK_Y0 = 0x1F, 64  # [V] 0x42AE6F-0x42AE7F
SPARK_VY0 = -0x4000  # [V] -0.25 px/tick (16.16)
SPARK_VY_SHIFT = 10  # [V] minus (rand & 0x1F) << 10: up to -0.7344
SPARK_DECEL = 0x1000  # [V] vy -= 1/16 each update
SPARK_HOME = 2048  # [V] vx = (lift x - x) * 2048 (16.16)
SPARK_RELEASE_ABOVE = (
    16  # [V] +0x84 = lift y - 16: released once the integer y is above it
)
SPARK_CUT_ABOVE = CLIP_ABOVE_LIFT  # [V] +0x7E = lift y - 8, like the hero
SPARK_CLIPS = ("STE1", "STE2", "STE3", "STE4")  # [V] rand & 3
SPARK_RATE_FALLBACK = 64  # [H] 1/256 pose per tick when a clip carries no rate
SPARK_SEED = 1  # [H] the original's seed is unknown (Q66)

BONUS_HALF_WIDTH = 100  # [V; M] |hero x - lift x| < 100: 99 changes, 101 does not (§2.67.h)
BONUS_CLIP = "TRAP"  # MAIN ``Bonus``
BONUS_RATE_FALLBACK = 64  # [M] TRAP's rate, used when the clip carries none
BONUS_DESPAWN_MARGIN = (160, 110)  # [derived] despawn class 1 after the change (§2.67.h)
VIEW_H = 240

RULES_LINE = (
    "finish rules [V §2.38.e]: launch (grounded, keys free, |dx| < 32, lift y < feet < lift y + "
    "120, Up held) vy -4.0; rise vy -0.4375 and vx = dx / 32 per tick before the hero update "
    "(+0.375 gravity, no collision); hero rows above lift y - 8 cut; banner kind 4 at feet < "
    "lift y - 50, LEVELEND, 120 ticks, then the 64-tick dissolve and the section end; "
    "[H]: the wake window (active from the level build), the lift clip's pose phase (pose 0), "
    "the bob (§2.20.c 5), x velocity of the launch tick (kept), banner animation unscaled and "
    "unwobbled as kind 1, the first banner update in the tick after its creation (+-2), the "
    "black fill colour after the dissolve (the fill colour 0x469FB8 was not read, Q91 (c)); "
    "it is held until the run is closed; FL108 sparkle column [V §2.50.c], [H] its rand seed, the "
    "first update one tick after the birth, the draw just after the lift and the pose rate "
    "fallback; bonus look [V §2.67.h] (waiting bonus, |dx| < 100: puff, sound 0x2F, Bonus TRAP), "
    "plain again outside the despawn window [derived]; not modelled: its four star bursts"
)


@dataclass
class Spark:
    """One ``STE1``-``STE4`` child of the lift (``0x4129B0``, update ``0x42ACF0``)."""

    x16: int
    y16: int
    vy16: int
    clip: int  # index into SPARK_CLIPS
    vx16: int = 0
    pos: int = 0  # 8.8 pose position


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
    ticks: int = 0  # +0x98, the sparkle counter
    rand: MsvcRand = field(default_factory=lambda: MsvcRand(SPARK_SEED))
    sparks: list[Spark] = field(default_factory=list)
    bonus_look: bool = False  # +0xA0: the trapdoor is the ``Bonus`` TRAP clip
    bonus_pos: int = 0  # 8.8 pose position of TRAP
    puff_age: int = -1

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


def spawn_spark(lift: FinishLift, rand) -> None:
    """``0x4129B0``: one child, four draws in the order clip, x, y, vy (§2.50.c)."""
    clip = rand() & 3
    x = lift.x + (rand() & SPARK_X_MASK) + SPARK_X0
    y = lift.y + (rand() & SPARK_Y_MASK) + SPARK_Y0
    vy = SPARK_VY0 - ((rand() & SPARK_Y_MASK) << SPARK_VY_SHIFT)
    lift.sparks.append(Spark(x << 16, y << 16, vy, clip))


def step_sparks(
    lift: FinishLift, rates: tuple[int, ...] = (SPARK_RATE_FALLBACK,) * 4
) -> None:
    """``0x42ACF0`` for every child: release above the line, else home, decelerate, integrate."""
    line = lift.y - SPARK_RELEASE_ABOVE
    alive = []
    for s in lift.sparks:
        if (s.y16 >> 16) < line:
            continue
        s.vx16 = (lift.x - (s.x16 >> 16)) * SPARK_HOME
        s.vy16 -= SPARK_DECEL
        s.x16 += s.vx16
        s.y16 += s.vy16
        s.pos += rates[s.clip]
        alive.append(s)
    lift.sparks = alive


def _spark_rates(state: GameState) -> tuple[int, ...]:
    clips = state.level.entry_clips or {}
    return tuple(
        clip.rate
        if (clip := clips.get(name)) is not None and clip.rate > 0
        else SPARK_RATE_FALLBACK
        for name in SPARK_CLIPS
    )


def _in_despawn_window(state: GameState, lift: FinishLift) -> bool:
    camera = state.camera
    if camera is None:
        return True
    mx, my = BONUS_DESPAWN_MARGIN
    return (
        camera.cam_x - mx <= lift.x <= camera.cam_x + state.view_w + mx
        and camera.cam_y - my <= lift.y <= camera.cam_y + VIEW_H + my
    )


def _puff_done(state: GameState, age: int) -> bool:
    clip = state.level.puff_clip
    if clip is None:
        return age >= PUFF_FALLBACK_TICKS
    rate = clip.rate if clip.rate > 0 else EINS_FALLBACK_RATE
    return age * rate >= len(clip.poses) * POSE_UNIT


def _step_bonus_look(state: GameState, lift: FinishLift) -> None:
    """§2.67.h: a one-time change while a bonus waits; it launches and ends like any lift."""
    if lift.puff_age >= 0:
        lift.puff_age += 1
        if _puff_done(state, lift.puff_age):
            lift.puff_age = -1
    if lift.bonus_look:
        if not _in_despawn_window(state, lift):
            lift.bonus_look, lift.bonus_pos, lift.puff_age = False, 0, -1
            return
        clip = (state.level.entry_clips or {}).get(BONUS_CLIP)
        lift.bonus_pos += (
            clip.rate if clip is not None and clip.rate > 0 else BONUS_RATE_FALLBACK
        )
        return
    player = state.player
    if (
        state.bonus_flag
        and abs(player.centre_x - lift.x) < BONUS_HALF_WIDTH
        and lift.y < player.y + player.height < lift.y + LAUNCH_DEPTH
    ):
        # The plain lift is drawn at pose 0, so TRAP starts there: the flaps do not jump.
        lift.bonus_look, lift.bonus_pos, lift.puff_age = True, 0, 0
        state.emit_sound(SND_TDOREXPL, (lift.x, lift.y))


def step_finish(state: GameState, inp: Input) -> Input:
    """The lift's entity update (§2.38.e), before the hero update; returns the tick's input."""
    lifts = state.entities.finishes
    if not lifts:
        return inp
    tick = state.tick_count
    player = state.player
    rates = _spark_rates(state)
    for lift in lifts:
        lift.bob += 1
        step_sparks(
            lift, rates
        )  # a child first updates on the tick after its birth [H]
        lift.ticks += 1
        if lift.ticks % SPARK_PERIOD == 0:
            spawn_spark(lift, lift.rand)
        _step_bonus_look(state, lift)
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
                # BON-B4: inside a bonus the banner is updated in the tick that makes it, so
                # the fill is at B + 182 [M §2.67.c].  Story levels keep B + 183.
                lift.banner_ttl = BANNER_TICKS - state.in_bonus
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
    """The open trapdoor at the lift, behind the hero; pose 0 [H], absent clip = not drawn.

    A lift with the bonus look draws ``TRAP`` instead, at its own pose position.
    """
    clips = state.level.entry_clips
    if not clips:
        return
    plain = clips.get("ZWEI")
    for lift in state.entities.finishes:
        clip, pose = plain, 0
        bonus = clips.get(BONUS_CLIP) if lift.bonus_look else None
        if bonus is not None and bonus.poses:
            clip, pose = bonus, (lift.bonus_pos // POSE_UNIT) % len(bonus.poses)
        if clip is not None and clip.poses:
            _blit_pose(fb, clip, pose, palette, lift.x - cam_x, bob_y(lift) - cam_y)


def draw_finish_puffs(fb, state: GameState, palette, cam_x: int, cam_y: int) -> None:
    """The puff of the bonus change, in front of the hero (depth 154)."""
    clip = state.level.puff_clip
    if clip is None:
        return
    rate = clip.rate if clip.rate > 0 else EINS_FALLBACK_RATE
    for lift in state.entities.finishes:
        if lift.puff_age < 0:
            continue
        pose = min(lift.puff_age * rate // POSE_UNIT, len(clip.poses) - 1)
        _blit_pose(
            fb,
            clip,
            pose,
            clip_palette(palette, clip),
            lift.x - cam_x,
            lift.y - cam_y,
        )


def draw_finish_sparkles(fb, state: GameState, palette, cam_x: int, cam_y: int) -> None:
    """The sparkle column: each layer through its own slot, rows above lift y - 8 cut."""
    clips = state.level.entry_clips
    if not clips:
        return
    for lift in state.entities.finishes:
        cut_line = lift.y - SPARK_CUT_ABOVE - cam_y
        for s in lift.sparks:
            clip = clips.get(SPARK_CLIPS[s.clip])
            if clip is None or not clip.poses:
                continue
            pose = (s.pos >> 8) % len(clip.poses)
            ox, oy = (s.x16 >> 16) - cam_x, (s.y16 >> 16) - cam_y
            for layer in clip.poses[pose]:
                slot = (
                    layer.palette_slot
                    if layer.palette_slot is not None
                    else clip.palette_slot
                )
                pal = palette(slot) if callable(palette) else palette
                x, y = ox + layer.dx, oy + layer.dy
                indices, height = layer.indices, layer.height
                if y < cut_line:
                    cut = min(cut_line - y, height)
                    if cut >= height:
                        continue
                    indices, height, y = (
                        indices[cut * layer.width :],
                        height - cut,
                        y + cut,
                    )
                fb.blit_sprite(indices, layer.width, height, pal, x, y)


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
        lines.append(
            f"finish {lift.index}: lift at ({lift.x}, {lift.y}), launched tick {launched}, "
            f"banner tick {banner}, section end tick {end}"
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
                (
                    lift.rand.state,
                    lift.ticks,
                    tuple(
                        (k.x16, k.y16, k.vy16, k.clip, k.vx16, k.pos)
                        for k in lift.sparks
                    ),
                ),
                # BON-B5b: only while there is something to keep
                *(
                    ((int(lift.bonus_look), lift.bonus_pos, lift.puff_age),)
                    if lift.bonus_look or lift.puff_age >= 0
                    else ()
                ),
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
            if len(d) > 8:
                lift.rand.state, lift.ticks = d[8][0], d[8][1]
                lift.sparks = [
                    Spark(x, y, vy, c, vx, p) for x, y, vy, c, vx, p in d[8][2]
                ]
            if len(d) > 9:
                lift.bonus_look = bool(d[9][0])
                lift.bonus_pos, lift.puff_age = d[9][1:3]


__all__ = [
    "FinishLift",
    "capture_finishes",
    "draw_finish_banner",
    "draw_finish_lifts",
    "draw_finish_puffs",
    "draw_finish_sparkles",
    "finish_launched",
    "finish_report",
    "forced_rise_step",
    "new_finishes",
    "restore_finishes",
    "step_finish",
    "step_finish_end",
]
