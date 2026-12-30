"""Game state, the 60 Hz tick, and the save-state design.

The tick is a pure function of the current state and one :class:`Input`, so it
is deterministic and unit-testable.  Save states are *designed in* here as a
JSON-serialisable :class:`Snapshot`; persistence to disk belongs to the input
card, which owns the save/load UX.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field, fields, replace
from random import Random

from .attack import track_spin_chain
from .backdrop_geom import backdrop_plane_origin
from .ballon import (
    BALLON_SEED,
    DEBRIS_SEED,
    capture_ballons,
    new_ballons,
    restore_ballons,
    step_ballons,
    step_explosion_contact,
)
from .blowfish import (
    capture_blowfish,
    new_blowfish,
    restore_blowfish,
    step_blowfish,
    step_blowfish_contact,
)
from .boom import (
    BOOM_SEED,
    BoomBurst,
    capture_booms,
    restore_booms,
    step_booms,
)
from .bubble import (
    Bubble,
    capture_bubbles,
    restore_bubbles,
    spawn_bubble,
)
from .bubble import register as register_bubble_family
from .bui1 import (
    BUI1_HOP_VY,
    BUI1_SELECTION,
    SND_BUI1,
)
from .bui1 import head_advance as bui1_head_advance
from .bui1 import idle_tick as bui1_idle_tick
from .bui1 import select_row as bui1_select_row
from .hook import (
    SELECTION as HOOK_SELECTION,
)
from .hook import (
    after_hero as hook_after_hero,
)
from .hook import capture_hook, restore_hook, step_hook
from .hook import head_advance as hook_head_advance
from .hook import idle_tick as hook_idle_tick
from .hook import pose_of as hook_pose_of
from .hook import press_gate as hook_press_gate
from .hook import select_row as hook_select_row
from .hook import start as hook_start
from .confetti import (  # hotspot: FL35 death burst
    CONFETTI_SEED,
    DeathBurst,
    MsvcRand,
    capture_burst,
    restore_burst,
    step_burst,
)
from .contact import (
    DEATH_HURT_TIMER,
    DEATH_TIMER,
    HURT_CLIP_DEATH,
    PIT_BELOW_VIEW,
    PIT_VY,
    WATER_PIT_BELOW_VIEW,
    end_hurt_tick,
    step_contact,
    step_dying,
    step_hurt,
    touch_down_hurt,
)
from .critters import (
    Critters,
    capture_critters,
    new_critters,
    restore_critters,
    step_critters,
)
from .debug import NO_DEBUG, DebugOptions, apply_debug_start
from .enemies import apply_tuple, enemy_to_tuple, new_enemies, step_enemies
from .entities import (
    AIR_POSE2_MAX_VY_MOVING,
    AIR_POSE2_MAX_VY_STRAIGHT,
    AIR_POSE4_MIN_VY,
    AIR_POSE5_MIN_VY,
    AIR_POSE6_MIN_VY,
    BREATH_MAX,
    COINS_PER_LIFE,
    DIZZ_LOOPS,
    DIZZ_POSES,
    DIZZ_RATE,
    DIZZ_SOUND_POSE,
    DIZZ_TICKS,
    DUCK_POSES,
    DUCK_RATE,
    EDGE_POSES,
    EDGE_RATE,
    EXIT_Y_TOLERANCE_PX,
    EXIT_ZONE_PX,
    FASTFALL_MIN_VY,
    FLO1_RATE,
    FLO2_RATE,
    GRAVITY,
    GROUND_FOLLOW_TOLERANCE_PX,
    IDLE_MIN_THRESHOLD,
    IDLE_REFREEZE_THRESHOLD,
    IDLE_START_THRESHOLD,
    IDLE_THRESHOLD_MASK,
    JPAD_RATE,
    JUMP_HOLD_RELEASED,
    JUMP_HOLD_SCALE,
    JUMP_HOLD_START,
    JUMP_HOLD_STEP,
    JUMP_LOCKOUT_MOVING,
    JUMP_LOCKOUT_RATE,
    JUMP_LOCKOUT_STRAIGHT,
    JUMP_SPEED,
    JUMP_STRAIGHT_AT_LEVEL_START,
    LANDING_TICKS,
    LEDGE_DROP_PX,
    LEDGE_PLATFORM_INSET,
    LEDGE_PROBE_DX,
    MAX_FALL,
    MAX_LIVES,
    PUSH_POSES,
    PUSH_RATE,
    REVIVE_SLACK_BELOW_PX,
    ROPE_HOP_VY,
    ROPE_RELEASE_VX,
    RU45_RATE_DIVISOR,
    SPIN_COOLDOWN_TICKS,
    SPIN_GROUND_TICKS,
    SPIN_JUMP_HOLD_LIMIT,
    SPIN_LOOP,
    SPIN_RATE,
    STA1_POSES,
    STA1_RATE,
    STA2_POSES,
    STA2_RATE,
    START_FEET_OFFSET_Y,
    STARTING_LIVES,
    TUMB_POSES,
    TUMB_RATE,
    Entities,
    Exit,
    Input,
    Player,
    Revive,
    approach,
    select_move_row,
)
from .entry import (
    EntryState,
    capture_entry,
    init_entry,
    respawn_standing,
    restore_entry,
    step_entry,
)
from .finish import (
    capture_finishes,
    finish_dissolving,
    finish_launched,
    forced_rise_step,
    new_finishes,
    restore_finishes,
    step_finish,
    step_finish_end,
)
from .helmet import (
    THROW_HOP_VY,
    THROW_POSES,
    THROW_RATES,
    THROW_RELEASE_POSE,
    Projectile,
    spawn_projectile,
    step_projectile,
)
from .hits import (
    capture_hits,
    new_generators,
    new_pots,
    pot_withheld,
    restore_hits,
    step_attack_hits,
    step_generators,
    step_pots,
)
from .jumppad import (
    capture_jumppads,
    finish_jumppads,
    new_jumppads,
    on_platform,
    restore_jumppads,
    step_jumppads,
)
from .barrel import capture_barrels, new_barrels, restore_barrels, step_barrels
from .boulders import capture_boulders, new_boulders, restore_boulders, step_boulders
from .boot import capture_boots, new_boots, restore_boots
from . import zoomplane
from .bridge import (
    Crossing,
    capture_crossing,
    new_bridges,
    restore_crossing,
    step_bridges,
    step_hero_crossing,
)
from .spikes import new_spikes
from .airship import (
    airship_dissolving,
    capture_airship,
    new_airship,
    restore_airship,
    step_airship,
    step_airship_end,
)
from .finale import (
    CRUSH_VY,
    apply_lock,
    capture_finale,
    new_finale,
    restore_finale,
    step_finale,
)
from .flower import capture_flowers, new_flowers, restore_flowers
from .swing import capture_swings, new_swings, restore_swings
from .tonnetje import capture_tonnetjes, new_tonnetjes, restore_tonnetjes
from .magicbox import (
    capture_magic_boxes,
    magic_box_bias,
    new_magic_boxes,
    restore_magic_boxes,
    step_hero_in_box,
    step_magic_boxes,
)
from .risingbubble import (
    capture_rising_bubbles,
    new_bubble_spawners,
    restore_rising_bubbles,
    step_rising_bubbles,
)
from .kippfelsen import capture_kippfelsen, new_kippfelsen, restore_kippfelsen
from .lemming import FreedLemming, LemmingFx, capture_freed, restore_freed, step_freed
from .level import (
    CELL_PX,
    GENERATOR_SPAWNED_FLAG,
    PLAYER_BUI1_ANIM,
    PLAYER_DIZZY_ANIM,
    PLAYER_DUCK_ANIM,
    PLAYER_EDGE_ANIM,
    PLAYER_FASTFALL_ANIM,
    PLAYER_FASTFALL_MOVING_ANIM,
    PLAYER_IDLE_ANIM,
    PLAYER_JUMP_ANIM,
    PLAYER_JUMP_MOVING_ANIM,
    PLAYER_LAND_ANIM,
    PLAYER_PAD_RISE_ANIM,
    PLAYER_PUSH_ANIM,
    PLAYER_RUN_ANIM,
    PLAYER_SPIN_ANIM,
    PLAYER_STAND_ANIM,
    PLAYER_STEEP_RUN_ANIM,
    PLAYER_THROW_ANIM,
    PLAYER_THROW_DUCK_ANIM,
    PLAYER_TUMB_ANIM,
    PLAYER_WALK_ANIM,
    PLAYER_WHEEL_ANIM,
    Level,
)
from .lorock import (
    capture_lorocks,
    new_lorocks,
    restore_lorocks,
    step_lorocks,
)
from .megaplatform import capture_megas, new_megas, restore_megas
from .moneybag import (
    capture_moneybags,
    new_moneybags,
    restore_moneybags,
    step_moneybags,
)
from .planelife import sight_of, step_other_planes
from .platforms import (
    ObjectSupport,
    capture_support,
    resolve_hero_floor,
    resolve_pushed,
    restore_support,
    step_object_support,
)
from .pot_hop import (  # hotspot: FL38 pots in play
    capture_pot_hops,
    restore_pot_hops,
    step_pots_in_play,
)
from .pot_items import capture_pot_items, drop_spare, restore_pot_items, step_pot_items
from .rock import ROCK_SEED, RockBurst, capture_rocks, restore_rocks, step_rocks
from .rope import (
    capture_ropes,
    new_ropes,
    restore_ropes,
    step_hero_on_rope,
    step_ropes,
)
from .seesaw import capture_seesaws, new_seesaws, restore_seesaws
from .sequence import (
    TRANSITION_TICKS,
    ExitRun,
    forced_run_step,
    start_exit_run,
    step_exit_run,
)
from .sound import (
    HERO_SOUND_IDS,
    LOCK_DIZZY,
    LOCK_SPIN,
    LOCK_TUMBLE,
    LOCK_WOOAAH,
    LOOP_HELMET,
    PLAY,
    SND_DIZZY,
    SND_DUCK1,
    SND_FALL1,
    SND_HELMSPN2,
    SND_HUP,
    SND_JINGLE_GAMEOVER,
    SND_OHNO,
    SND_OK,
    SND_PUSH,
    SND_SPIN02,
    SND_TUMBLE,
    SND_WOOAAH,
    STOP_LOOP,
    SoundEvent,
)
from .thief import (
    capture_thieves,
    follow_hero,
    new_thieves,
    restore_thieves,
    step_thieves,
)
from .clock import capture_clocks, new_clocks, restore_clocks
from .bonus_end import bonus_fading, step_bonus_end
from .timer import capture_timers, new_timers, restore_timers, step_timers, timers_held
from .flash import new_flash_rand, new_flashes, step_flashes
from .landingcoins import LandingCoins, after_hero, step_coins
from .tower import capture_towers, new_tumbles, new_turms, restore_towers
from .trees import (
    FALL_VEL,
    FallingTree,
    capture_trees,
    new_falling_trees,
    new_loose_trees,
    restore_trees,
)
from .vissekop import capture_vissekops, new_vissekops, restore_vissekops
from .water import capture_water, new_water, restore_water, step_water
from .wheel import (
    HERO_CLIP_POSES,
    HERO_CLIP_RATE,
    SND_OPEN,
    Wheel,
    extend_sine,
)

register_bubble_family()  # S0-20: after every other platform family (§2.45.g, the second bank)

#: ``emit(id, lock)``: how ``step_player`` requests a hero sound (``GameState.emit_sound``).
EmitSound = Callable[[int, int], None]
#: SPIN requests ``0x2B`` every tick its pose position is above this (§2.21.e, ``0x411FFC``).
SPIN_SOUND_POSITION = 0x200

# Ground clip choice and pose rate come from the original (docs/file-formats.md
# §2.6.2 a rows 34-35, [V]).  Rates are in 1/256 pose per tick: ``WALK`` =
# |vx| / 0x700, ``RUN`` = |vx| >> 11, with a strict ``>`` at 2.0 (``cmp esi,
# 0x20000`` / ``jg`` at VA 0x411F79), so exactly 2.0 is ``WALK``.  The engine's
# only ground speed (2.0) is therefore ``WALK`` at 73/256 pose per tick.

#: Bit 0 of the value is the idle cycle's decision bit.
RandomBits = Callable[[], int]
IDLE_DEFAULT_SEED = 0


def default_random_bits(seed: int = IDLE_DEFAULT_SEED) -> RandomBits:
    """A deterministic source for the idle cycle's bits (``random.Random(seed)``)."""
    generator = Random(seed)
    return lambda: generator.getrandbits(32)


#: Rates are in 1/256 poses per tick (file-formats §2.6.2 a).
POSE_PHASE = 256
#: 2.0 px/tick in 16.16 fixed point; the ``cmp esi, 0x20000`` at 0x411F79.
WALK_MAX_SPEED_PX16 = 0x20000


@dataclass(frozen=True)
class GroundClipRule:
    """One row of the original's ground-moving clip selector (§2.6.2 a rows 34-35)."""

    tag: str
    max_speed_px16: int | None  # inclusive upper bound on |vx|; None = no upper bound
    rate_divisor: int  # poses/tick in 1/256 units = |vx|(16.16) // rate_divisor


GROUND_CLIP_RULES: tuple[GroundClipRule, ...] = (
    GroundClipRule(PLAYER_WALK_ANIM, WALK_MAX_SPEED_PX16, 0x700),  # row 34, |vx|/0x700
    GroundClipRule(PLAYER_RUN_ANIM, None, 0x800),  # row 35, |vx| >> 11
)


def speed_px16(vx: float) -> int:
    """``|vx|`` in 16.16 fixed point.

    Truncating to an integer is exact here: the engine's speeds are binary
    fractions (2.0 -> 0x20000, 2.5 -> 0x28000), and the original stores ``vx`` in
    16.16 too.
    """
    return int(abs(vx) * (1 << 16))


def ground_clip_rule(vx: float) -> GroundClipRule | None:
    """The rule for a grounded player at ``vx``; ``None`` when standing.

    The first row whose bound is ``None`` or ``>= |vx|``: inclusive on the walk
    row, so exactly 2.0 is ``WALK`` (the original's strict ``jg``).
    """
    if abs(vx) == 0:
        return None
    speed = speed_px16(vx)
    for rule in GROUND_CLIP_RULES:
        if rule.max_speed_px16 is None or rule.max_speed_px16 >= speed:
            return rule
    return None


def pose_rate_px256(vx: float, *, steep: bool = False) -> int:
    """Pose advance per tick in 1/256 poses: 0 standing, 73 at 2.0, 80 at 2.5.

    ``steep`` (``RU45`` on a steep cell, §2.26.c): ``|vx|`` (16.16) // 0x900, 113 at 4.0.
    """
    if steep:
        return speed_px16(vx) // RU45_RATE_DIVISOR
    rule = ground_clip_rule(vx)
    if rule is None:
        return 0
    return speed_px16(vx) // rule.rate_divisor


def _advance(phase: int, frame: int, rate_px256: int) -> tuple[int, int]:
    """Add ``rate_px256`` to a 1/256-pose position; return ``(frame, phase)``."""
    phase += rate_px256
    steps, phase = divmod(phase, POSE_PHASE)
    return frame + steps, phase


def advance_pose(player: Player, rate_px256: int) -> None:
    """Add ``rate_px256`` to the phase and carry whole poses into ``anim_frame``.

    Integer only, so rate 73 holds 3, 4, 3, 4... ticks and never drifts.
    """
    player.anim_frame, player.anim_phase = _advance(
        player.anim_phase, player.anim_frame, rate_px256
    )


def air_pose_from_vy(vy: float, *, straight: bool) -> int:
    """The post-lockout jump pose, taken from ``vy`` (down positive) [V].

    ``docs/file-formats.md`` §2.6.2 d "Air poses follow ``vy``, not time"
    (``0x411A68``-``0x411AB5`` for ``JMP1``, ``0x411BEB``-``0x411C38`` for
    ``JMP2``).  Order matters: the near-apex pose 2 is tested first, because
    every other gate is a ``>`` on a larger ``vy``.
    """
    if straight and vy <= AIR_POSE2_MAX_VY_STRAIGHT:
        return 2
    if not straight and vy <= AIR_POSE2_MAX_VY_MOVING:
        return 2
    if vy > AIR_POSE6_MIN_VY:
        return 6
    if vy > AIR_POSE5_MIN_VY:
        return 5
    if vy > AIR_POSE4_MIN_VY:
        return 4
    return 3


def air_clip_tags(player: Player) -> tuple[str, str]:
    """``(jump tag, fast-fall tag)`` for the player's jump kind (rows 14/18/20/21)."""
    if player.jump_straight:
        return PLAYER_JUMP_ANIM, PLAYER_FASTFALL_ANIM
    return PLAYER_JUMP_MOVING_ANIM, PLAYER_FASTFALL_MOVING_ANIM


def _pad_rising(player: Player) -> bool:
    """Selector row 15 (``0x411983``): air, straight jump, pad flag, rising (§2.15.g)."""
    return player.on_pad and player.jump_straight and player.vy < 0


def select_air_clip(player: Player) -> tuple[str, int]:
    """The airborne clip: the jump clip, or the fast-fall clip in a fast fall [V]."""
    jump_tag, fall_tag = air_clip_tags(player)
    if player.jump_lockout > 0:
        return jump_tag, player.air_frame
    if _pad_rising(player):  # row 15 (§2.15.g): JPAD while rising off a Jumppad
        return PLAYER_PAD_RISE_ANIM, player.air_frame
    if player.vy >= FASTFALL_MIN_VY:
        return fall_tag, player.air_frame
    return jump_tag, air_pose_from_vy(player.vy, straight=player.jump_straight)


def air_clip_rate_px256(player: Player) -> int:
    """The air clip's pose advance this tick, in 1/256 poses.

    64 while the jump lockout runs (time-driven, rows 14/20), 64/68 for
    ``FLO1``/``FLO2`` (their own rates, rows 18/21), and **0** once the lockout
    has ended and the pose is forced from ``vy`` (row 19, ``0x411975``).
    """
    if player.jump_lockout > 0:
        return JUMP_LOCKOUT_RATE
    if _pad_rising(player):
        return JPAD_RATE
    if player.vy >= FASTFALL_MIN_VY:
        return FLO1_RATE if player.jump_straight else FLO2_RATE
    return 0


def ledge_probe(
    floor_at_px: Callable[[int], tuple[int, int] | None], feet_x: int, feet_y: int
) -> tuple[bool, bool | None]:
    """The ground branch of ``0x413940`` (§2.33.c [V]): ``(is_edge, face_left)``.

    ``floor_at_px(px)`` is ``(surface_y, kind)`` or ``None``; the kind is that of the probe
    just made (``0x52C4C8``).  The left side is tested first, so it wins when both are
    edges.  ``face_left`` is ``None`` without an edge (the facing is left unchanged).
    """
    for dx, face_left in ((-LEDGE_PROBE_DX, True), (LEDGE_PROBE_DX, False)):
        found = floor_at_px(feet_x + dx)
        if found is None:
            return True, face_left
        floor, kind = found
        steep_below = kind == TUMB_FLOOR_KIND and floor > feet_y
        if steep_below or abs(floor - feet_y) > LEDGE_DROP_PX:
            return True, face_left
    return False, None


def platform_ledge_probe(
    si: int, box_left: int, box_right: int
) -> tuple[bool, bool | None]:
    """The object-platform branch of ``0x413940`` (§2.33.c [V]); ``si = x - obj.x``.

    Not wired: the engine has no standing-on object with these box words
    ([H]: ``0x59C744`` is the standing-on object; a ``Jumppad`` only gives a surface y).
    """
    if si < 0:
        return (True, True) if box_left + LEDGE_PLATFORM_INSET > si else (False, None)
    return (True, False) if si > box_right - LEDGE_PLATFORM_INSET else (False, None)


def ledge_floor(level: Level, px: int, feet_y: int) -> tuple[int, int] | None:
    """:meth:`Level.floor_at` for the ledge probe.

    [H] a conservative-solid cell at the feet row (off-map included) is support at
    ``feet_y``: the engine stands the hero on such cells, which ``floor_at`` does not see.
    """
    if level.solid_px(px, feet_y):
        return feet_y, 0
    return level.floor_at(px, feet_y)


def select_clip(player: Player) -> tuple[str, int]:
    """The clip the player draws now: ``(clip tag, pose index)``.

    **Pure**: a function of the player's own state — no I/O, no module-level
    mutable state, no level.  The pair is the key into the level's clip table
    (``Level.clip_pose``), so the render path names no sprite id and needs no
    branch per clip; a later slice changes *this* function (idle in AN6)
    instead of the renderer.

    Rules (``docs/file-formats.md`` §2.6.2 a; Q38 is answered [V]):

    * the weapon wheel open (:attr:`Player.wheel_shown`) → ``WAHL`` (S0-18, §2.43.b row 2);
    * selection 0's ``HEL*`` (:attr:`Player.hook_tag`, LV-21, §2.60.c row 3) → above ``BUI1``
      and the throw;
    * selection 4's ``BUI1`` (:attr:`Player.bui1_tag`, S0-20, §2.45.d row 5) → ``BUI1``, above the
      hurt clip and everything below the throw / ``JPAD`` rows;
    * throw active (:attr:`Player.throw_active`) → ``THR1``/``THR2``/``THR3`` (FL15c);
    * held by a rope (:attr:`Player.on_rope`) → ``CLIM``/``CLI2``/``CLI3``/``CLI4``
      chosen by :func:`lomax_modern.engine.rope.step_hero_on_rope` (FL17; a throw on a
      rope is ``THR3`` above);
    * spin active (:attr:`Player.spin_active`) → ``SPIN`` at ``spin_phase >> 8``;
    * airborne (``not on_ground``) → :func:`select_air_clip`: ``JMP1``/``JMP2``
      by jump kind, ``FLO1``/``FLO2`` in a fast fall; never a ground clip;
    * grounded with the tumble state (:attr:`Player.tumb_active`) → ``TUMB`` (§2.26.c);
    * grounded with the duck flag set by :func:`step_player` →
      :data:`PLAYER_DUCK_ANIM` (``DUCK``) at :attr:`Player.duck_frame` (row 23,
      one-shot, holds its last pose; the setter is [H]).  Row 23 precedes rows
      24-26 in the original's priority chain, so a duck outranks ``LND1``;
    * grounded with the landing flag set by :func:`step_player` →
      :data:`PLAYER_LAND_ANIM` (``LND1``), pose 0 (the clip is one pose);
    * pushing a tree (:attr:`Player.push_shown`, set by :meth:`GameState._step_push`) →
      :data:`PLAYER_PUSH_ANIM` (``PUSH``) at ``push_phase >> 8`` (FL97);
    * standing with the teeter flag set by :func:`step_player` →
      :data:`PLAYER_EDGE_ANIM` (``EDGE``) at :attr:`Player.edge_frame` (row 27, §2.33);
    * standing (``|vx| == 0``) → :data:`PLAYER_STAND_ANIM` (``STA1``), pose 0, or
      the idle clip :func:`_update_idle` is playing once (rows 30-31);
    * moving on a steep cell (latched ``floor_kind`` 2) → ``RU45``; standing after a roll while
      its counters run → ``DIZZ``;
    * ``0 < |vx| <= 2.0`` → ``WALK``; ``|vx| > 2.0`` → ``RUN``; the pose index is
      :attr:`Player.anim_frame`.

    Facing is not part of the choice (the sign of ``vx`` only sets
    ``player.facing``).
    """
    if player.away:  # the stand-in other planes' objects see (planelife)
        return player.away_clip
    if player.wheel_shown:  # WAHL while the weapon wheel is open (S0-18, §2.43.b row 2)
        return PLAYER_WHEEL_ANIM, (player.wheel_phase >> 8) % HERO_CLIP_POSES
    if player.door_clip:  # IN / OUT while crossing a Bridge (LV-13, §2.57.d; poses looped [H])
        return player.door_clip, player.door_phase >> 8
    if player.hook_tag and not _pad_rising(player):
        # The hook's HEL* (LV-21, §2.60.c): selector row 3, above the throw and BUI1.
        return player.hook_tag, hook_pose_of(player)
    if player.bui1_tag and not player.throw_active and not _pad_rising(player):
        # BUI1 (S0-20, §2.45.d row 5): above the hurt clip, SPIN, air and ground; the throw and
        # JPAD rows are above it.  One-shot, 6 poses, holds the last.
        return PLAYER_BUI1_ANIM, min(player.bui1_pos >> 8, 5)
    if player.hurt_clip:  # OUCH / OHNO (FL15, §2.13.g): the hurt clip outranks the rest
        if player.hurt_clip == "OUCH":  # one-shot (§2.27.a): holds the last of 3 poses
            return player.hurt_clip, min(player.hurt_phase >> 8, 2)
        return player.hurt_clip, player.hurt_phase >> 8
    if player.throw_active:  # THR1/THR2/THR3 (FL15c, §2.14.d): row 4 outranks SPIN (row 7)
        last = THROW_POSES[player.throw_clip] - 1
        return player.throw_clip, min(player.throw_phase >> 8, last)  # one-shot: holds
    if player.on_rope and player.rope_clip:  # CLIM/CLI2/CLI3/CLI4 (FL17, §2.15.c row 13)
        return player.rope_clip, player.rope_frame
    if player.spin_active:  # SPIN (FL15b, §2.14.c): outranks air and ground clips
        return PLAYER_SPIN_ANIM, player.spin_phase >> 8
    if not player.on_ground:
        return select_air_clip(player)
    if player.tumb_active:  # TUMB (§2.26.c, state 0x8) outranks the duck and the walk
        return PLAYER_TUMB_ANIM, player.tumb_phase >> 8
    if player.duck_shown:
        return PLAYER_DUCK_ANIM, player.duck_frame
    if player.lnd1_shown:
        return PLAYER_LAND_ANIM, 0
    if player.push_shown:  # PUSH (row 25, §2.46.d): looping, 14 poses at 4 ticks each
        return PLAYER_PUSH_ANIM, (player.push_phase >> 8) % PUSH_POSES
    rule = ground_clip_rule(player.vx)
    if rule is None:
        if player.edge_shown:  # EDGE (row 27, §2.33.b) outranks DIZZ and the idle rows
            return PLAYER_EDGE_ANIM, player.edge_frame
        if player.dizzy_shown:  # DIZZ: standing still after a roll (§2.26.c)
            return PLAYER_DIZZY_ANIM, player.dizzy_phase >> 8
        if player.idle_clip_tag:
            return player.idle_clip_tag, player.idle_frame
        return PLAYER_STAND_ANIM, 0
    if player.floor_kind == TUMB_FLOOR_KIND:  # RU45 on a steep cell (§2.26.c)
        return PLAYER_STEEP_RUN_ANIM, player.anim_frame
    return rule.tag, player.anim_frame


def _overlaps_cell(player: Player, cell_x: int, cell_y: int) -> bool:
    """Whether the player's box overlaps a 16x16 map cell."""
    px0 = cell_x * CELL_PX
    py0 = cell_y * CELL_PX
    return (
        player.x < px0 + CELL_PX
        and player.x + player.width > px0
        and player.y < py0 + CELL_PX
        and player.y + player.height > py0
    )


def _resolve_x(level: Level, player: Player) -> None:
    """Resolve horizontal penetration against solid cells, along ``vx``.

    The leading edge is tested with the *edge* coordinate (one past the last
    pixel) so a player exactly flush with a wall is recognised as resting, not
    as penetrating — which keeps a grounded player from jittering 1 px/tick.
    """
    if player.vx > 0:
        cell_x = int((player.x + player.width) // CELL_PX)
        cy0 = int(player.y // CELL_PX)
        cy1 = int((player.y + player.height - 1) // CELL_PX)
        for cell_y in range(cy0, cy1 + 1):
            if level.solid_at(cell_x, cell_y):
                player.x = cell_x * CELL_PX - player.width
                player.vx = 0.0
                break
    elif player.vx < 0:
        cell_x = int(player.x // CELL_PX)
        cy0 = int(player.y // CELL_PX)
        cy1 = int((player.y + player.height - 1) // CELL_PX)
        for cell_y in range(cy0, cy1 + 1):
            if level.solid_at(cell_x, cell_y):
                player.x = (cell_x + 1) * CELL_PX
                player.vx = 0.0
                break


def _resolve_y(level: Level, player: Player) -> None:
    """Resolve vertical penetration; landing sets ``on_ground``.

    Uses the bottom edge (one past the last pixel) so resting on a floor is a
    no-op rather than a 1-px penetration each tick.
    """
    if player.vy > 0:
        cell_y = int((player.y + player.height) // CELL_PX)
        if cell_y >= level.plane.height_cells:
            return  # FIX-T2 (§2.22.d): below the plane the probe finds no floor; the fall is free
        cx0 = int(player.x // CELL_PX)
        cx1 = int((player.x + player.width - 1) // CELL_PX)
        for cell_x in range(cx0, cx1 + 1):
            if level.solid_at(cell_x, cell_y):
                player.y = cell_y * CELL_PX - player.height
                player.vy = 0.0
                player.on_ground = True
                break
    elif player.vy < 0:
        cell_y = int(player.y // CELL_PX)
        cx0 = int(player.x // CELL_PX)
        cx1 = int((player.x + player.width - 1) // CELL_PX)
        for cell_x in range(cx0, cx1 + 1):
            if level.solid_at(cell_x, cell_y):
                player.y = (cell_y + 1) * CELL_PX
                player.vy = 0.0
                break


#: Floor kind of a steep (``0xF0``) cell (§2.9, §2.14.g).
TUMB_FLOOR_KIND = 2

#: Landing vy gate by floor kind (flat, shallow, steep): land only when
#: ``vy`` exceeds it (§2.9.d [V]).
_LANDING_MIN_VY = (0.0, -1.5, -3.25)


def _feet(player: Player) -> tuple[int, int]:
    """The floor probe's feet origin: bottom centre of the box, floored to ints."""
    return int(player.x + player.width / 2), int(player.y + player.height)


#: One pixel in the original's 16.16 coordinates.
_FP_ONE = 0x10000


def _refuse_steep_entry(
    level: Level, player: Player, start_floor: tuple[int, int] | None
) -> None:
    """The uphill steep-entry refusal (``0x410F63``-``0x411139``, §2.46.c) [V by reading].

    A grounded hero (not launching, no rider platform) whose step took him from a non-steep
    cell (``player.floor_kind``, still last tick's latch) onto a steep one whose floor is
    **higher** than last tick's is put back on the foot side: x is snapped to the nearest 16-px
    boundary (mirrored cell: the last 1/65536 left of it) and ``vx`` := 0.  No key, speed or run
    test.  Downhill entry (floor not higher) is free.
    """
    if player.floor_kind == TUMB_FLOOR_KIND or start_floor is None:
        return
    start_y = int(player.y + player.height)  # the probe's old y: _resolve_y has not run yet
    feet_x = _feet(player)[0]
    probe = level.floor_probe(feet_x, start_y)
    if probe is None or probe[1] != TUMB_FLOOR_KIND or probe[0] >= start_floor[0]:
        return
    x16 = round((player.x + player.width / 2) * _FP_ONE)
    if probe[2]:  # mirrored: the cell rises to the right
        x16 = (x16 - 0x80000) | 0xFFFFF
    else:
        x16 = (x16 + 0x80000) & ~0xFFFFF
    player.x = x16 / _FP_ONE - player.width / 2
    player.vx = 0.0


def _resolve_floor(
    level: Level,
    player: Player,
    start_feet: tuple[int, int],
    start_floor: tuple[int, int] | None,
    *,
    grounded: bool,
) -> None:
    """One-way floor landing (airborne) or ground-follow (grounded at tick start)."""
    feet_x, feet_y = _feet(player)
    bottom = player.y + player.height
    probe = level.floor_probe(feet_x, feet_y)
    if probe is None:
        return
    floor1, kind, rising_right = probe
    if grounded:
        if abs(bottom - floor1) > GROUND_FOLLOW_TOLERANCE_PX:
            return
    else:
        floor0 = start_floor[0] if start_floor is not None else floor1
        if not (
            player.vy > _LANDING_MIN_VY[kind]
            and floor0 >= start_feet[1]
            and floor1 <= bottom
        ):
            return
    player.y = floor1 - player.height
    player.vy = 0.0
    player.on_ground = True
    if not grounded and kind == TUMB_FLOOR_KIND:
        _nudge_steep_touchdown(player, rising_right)


def _nudge_steep_touchdown(player: Player, rising_right: bool) -> None:
    """The steep touchdown of ``0x410E53``-``0x410E94`` (§2.51.b step 4) [V by reading].

    Landing on a steep cell while moving uphill or standing still, ``vx`` becomes 1/65536
    downhill (rising right: downhill is left); landing while moving downhill keeps ``vx``.
    No key, speed, spin or facing test.
    """
    if rising_right:
        if player.vx >= 0.0:
            player.vx = -1 / _FP_ONE
    elif player.vx <= 0.0:
        player.vx = 1 / _FP_ONE


def _follow_lockout_floor(
    level: Level, player: Player, start_floor: tuple[int, int] | None, start_y: int
) -> None:
    """One jump-lockout tick of the grounded branch ``0x410F09`` (§2.47.c) [V by reading].

    After the x step: the steep-entry refusal (§2.46.c), then the floor follow -- the probe at
    the new x and the tick's start y; a floor within 18 px snaps ``y`` onto it (``vy`` kept).
    With no floor that close the original ends the lockout (``0x410F2F``-``0x410F5E``); the
    engine keeps its old freeze there instead (y unchanged), so a jump off a ledge or a platform
    is unchanged [H, not observed].
    """
    _refuse_steep_entry(level, player, start_floor)
    found = level.floor_at(_feet(player)[0], start_y)
    if found is not None and abs(start_y - found[0]) <= GROUND_FOLLOW_TOLERANCE_PX:
        player.y = found[0] - player.height


def _update_air_and_landing(
    player: Player,
    inp: Input,
    *,
    was_grounded: bool,
    launched: bool,
    launch_vx: float | None = None,
) -> None:
    """The touchdown, landing-counter and air-clip bookkeeping of one tick.

    Mirrors the original's order: the physics (jump kind, landing counter at
    ``0x410E96``-``0x410EBF``) runs first, then the selector's own state
    (``0x411D2D``-``0x411D5D`` for ``LND1``, rows 14-21 for the air clips).
    ``select_clip`` reads what this leaves, so it stays pure and a caller may
    call it more than once per tick (the slice books the clip it drew, the
    renderer draws one).
    """
    if launched:
        # 0x4106DE-0x41070B: the kind comes from the *resolved* vx -- the value
        # _resolve_x leaves, so a jump launched pressed against a wall (vx
        # zeroed by the wall) is the straight kind.
        player.jump_straight = (player.vx if launch_vx is None else launch_vx) == 0.0
        player.jump_lockout = (
            JUMP_LOCKOUT_STRAIGHT if player.jump_straight else JUMP_LOCKOUT_MOVING
        )
        player.air_clip_tag = ""  # the clip is set afresh: pose 0, position 0
    elif player.jump_lockout > 0:
        # The decrement's own VA is not in §2.6.2 [H]: modelled as one per tick,
        # ground or air, so a lockout cannot survive a landing.
        player.jump_lockout -= 1

    player.lnd1_shown = False
    if player.on_ground:
        if not was_grounded:
            # Touchdown: 10 only after the straight kind (bit 0x2), else 0.
            player.landing_counter = LANDING_TICKS if player.jump_straight else 0
        if player.landing_counter > 0:
            player.landing_counter -= 1
            player.lnd1_shown = True
            if inp.left or inp.right:
                # 0x411D50 (`test BYTE PTR ds:0x464435, 0xa0`) runs *after* this
                # tick's LND1 was selected, so held left/right still draws 1 tick.
                player.landing_counter = 0
        return

    tag, _pose = select_air_clip(player)
    if tag != player.air_clip_tag:
        # 0x416110: set-if-different resets the clip position; the same clip
        # keeps advancing, which is why a switch lands on pose 0.
        player.air_clip_tag = tag
        player.air_frame = 0
        player.air_phase = 0
    else:
        player.air_frame, player.air_phase = _advance(
            player.air_phase, player.air_frame, air_clip_rate_px256(player)
        )


def _update_spin(player: Player, *, was_active: bool, landed: bool) -> None:
    """One tick of the SPIN bookkeeping, after the landing bookkeeping.

    Air phase: the loop advances at ``SPIN_RATE``.  Touchdown (``landed``: airborne at the
    start of the tick, grounded after physics) [V 0x410ED8-0x410F04]: with ``spin_air``
    it becomes ``spin_air`` := 0, ``spin_ground`` := 15, no ``LND1``; without it the
    ground counter is zeroed and the spin ends (§2.35.b item 2).
    Ground phase [V 0x412004-0x41202D]: each tick the counter drops by one; once it
    is 0 or less it is held at 1 until the 16-tick loop wraps, which ends the spin.
    [H] convention: the touchdown tick is the first ground-phase tick drawn as SPIN and
    the wrap tick ends the spin (it is not drawn), so SPIN is drawn for 16 / 15 /
    17 ticks counted from the touchdown tick for a touchdown at loop tick 0 / 1 / 15
    (the §2.14.c derived figures); the loop does not advance on the trigger tick, so
    the first drawn pose is 0.  A jump launch clears only ``spin_air`` [V 0x410710], and
    a grounded hero has none, so the ground counter and the clip survive the launch and
    keep running in the air (§2.35.b item 3, FL60).
    """
    if not (was_active or player.spin_air):
        return
    wrapped = False
    if was_active:
        player.spin_phase += SPIN_RATE
        if player.spin_phase >= SPIN_LOOP:
            player.spin_phase -= SPIN_LOOP
            wrapped = True
    if landed and player.spin_air:
        player.spin_air = False
        player.spin_ground = SPIN_GROUND_TICKS
        player.landing_counter = 0  # touchdown arms no LND1
        player.lnd1_shown = False
    elif landed:
        player.spin_ground = 0  # a touchdown without an air spin ends the ground phase
    elif player.spin_ground > 0 and was_active:
        player.spin_ground -= 1
        if player.spin_ground <= 0:
            player.spin_ground = 0 if wrapped else 1
    if not player.spin_active:
        player.spin_phase = 0


def _update_throw(player: Player) -> None:
    """Advance the one-shot THR clip; fire the event keyframe once; clear at the wrap.

    [H] convention (as for SPIN): the press tick draws pose 0, each later tick adds the
    clip rate, the wrap tick ends the throw and is not drawn as THR; the event fires on
    the tick the pose position reaches the release pose (tick-time, not draw-time).
    """
    clip = player.throw_clip
    player.throw_phase += THROW_RATES[clip]
    if player.throw_phase >= THROW_POSES[clip] * POSE_PHASE:
        player.cancel_throw()
    elif not player.throw_released and player.throw_phase >> 8 >= THROW_RELEASE_POSE[clip]:
        player.throw_released = player.throw_release_now = True


def _update_tumb(player: Player, inp: Input) -> None:
    """TUMB (§2.14.g, §2.26.c, state 0x8): Down on the ground on a steep cell (latched kind 2).

    Entry restarts the clip at pose 0; while Down and kind 2 hold, the state is re-armed (the
    clip loops) and the dizzy counters are set to 180 ticks / 3 loops.  Once either ends,
    the state stays until the clip wraps or the hero is airborne [V 0x4107AD-0x4107C9].  It
    has no motion of its own: the slide is the steep movement row.
    """
    holding = inp.down and player.on_ground and player.floor_kind == TUMB_FLOOR_KIND
    if holding:
        player.dizzy_ticks, player.dizzy_loops = DIZZ_TICKS, DIZZ_LOOPS
        if not player.tumb_active:
            player.tumb_active = True
            player.tumb_phase = 0  # [H] convention as SPIN: the entry tick draws pose 0
            return
    elif not player.tumb_active:
        return
    elif not player.on_ground:
        player.tumb_active = False
        return
    player.tumb_phase += TUMB_RATE
    if player.tumb_phase >= TUMB_POSES * POSE_PHASE:
        player.tumb_phase -= TUMB_POSES * POSE_PHASE
        if not holding:
            player.tumb_active = False  # wrapped with Down released
            player.tumb_phase = 0


def _update_dizzy(player: Player, emit: EmitSound) -> None:
    """DIZZ after a roll (§2.26.c): standing still, 3 loops of 8 poses at rate 76, while the
    180-tick counter (counted down from the last roll tick) runs; sound 0x07 at pose 3."""
    was_shown = player.dizzy_shown
    player.dizzy_shown = False
    if player.tumb_active:
        return
    if player.dizzy_ticks > 0:
        player.dizzy_ticks -= 1
        if player.dizzy_ticks == 0:
            player.dizzy_loops = 0
    if (
        player.dizzy_loops <= 0
        or not player.on_ground
        or player.vx != 0.0
        or player.duck_shown
        or player.lnd1_shown
        or player.edge_shown
    ):
        player.dizzy_phase = 0
        return
    player.dizzy_shown = True
    if not was_shown:
        player.dizzy_phase = 0
        return
    before = player.dizzy_phase >> 8
    player.dizzy_phase += DIZZ_RATE
    if player.dizzy_phase >= DIZZ_POSES * POSE_PHASE:
        player.dizzy_phase -= DIZZ_POSES * POSE_PHASE
        player.dizzy_loops -= 1  # 0x411DF4: one loop used
        if player.dizzy_loops <= 0:
            player.dizzy_shown = False
            player.dizzy_phase = 0
            return
    if player.dizzy_phase >> 8 == DIZZ_SOUND_POSE and before != DIZZ_SOUND_POSE:
        emit(SND_DIZZY, LOCK_DIZZY)


def _update_duck(player: Player, inp: Input) -> None:
    """The one-shot DUCK clip's one tick of bookkeeping.

    State bit 0x4 in the original (docs/file-formats.md §2.6.2 a row 23, §2.26.c): set while
    Down is held on the ground and the floor is not steep (kind 2) and the hero is not
    tumbling [V 0x410A47-0x410AC1].  Setting the clip restarts it unless it is already
    playing (0x416110), and the advance routine (0x4161B0) holds the last pose because bit 0
    of actor+0x58 is set for a one-shot clip.
    """
    was_shown = player.duck_shown
    player.duck_shown = bool(
        player.on_ground
        and inp.down
        and player.floor_kind != TUMB_FLOOR_KIND
        and not player.tumb_active
    )
    if not player.duck_shown:
        return
    if not was_shown:
        # 0x416140 (via 0x416110): a freshly set clip starts at pose 0.
        player.duck_frame = 0
        player.duck_phase = 0
    position = player.duck_frame * POSE_PHASE + player.duck_phase + DUCK_RATE
    # Hold the last pose: the position never reaches the pose count.
    position = min(position, DUCK_POSES * POSE_PHASE - 1)
    player.duck_frame, player.duck_phase = divmod(position, POSE_PHASE)


def _update_edge(
    level: Level, player: Player, emit: EmitSound, *, wall_hit: bool, on_object: bool
) -> bool:
    """The ledge teeter's one tick (§2.33.b); ``True`` if this tick took the ``EDGE`` row.

    One pass of ``EDGE`` per standing episode.  [H] Q81: the recording shows about two
    passes' worth of ticks; only the one pass of the code reading is modelled.  [H] the
    wrap tick is not drawn as ``EDGE`` (the convention of the throw).  ``on_object`` (a
    jumppad) suppresses the ground probe: the object branch is not wired [H].
    """
    was_shown = player.edge_shown
    player.edge_shown = False
    if player.vx != 0.0 or not player.on_ground or player.duck_shown:
        player.edge_spent = False  # 0x411476
        return False
    if (
        wall_hit
        or on_object
        or player.edge_spent
        or player.hurt_clip
        or player.throw_active
        or player.spin_active
        or player.tumb_active
        or player.lnd1_shown
    ):
        return False
    feet_x, feet_y = _feet(player)
    is_edge, face_left = ledge_probe(
        lambda px: ledge_floor(level, px, feet_y), feet_x, feet_y
    )
    if not is_edge:
        return False
    player.facing = -1 if face_left else 1
    if not was_shown:
        player.edge_frame = player.edge_phase = 0
        player.edge_shown = player.edge_started = True
        emit(SND_WOOAAH, LOCK_WOOAAH)  # 0x411DCB: on the changing tick only
        return True
    frame, phase = _advance(player.edge_phase, player.edge_frame, EDGE_RATE)
    if frame >= EDGE_POSES:  # wrapped: spent
        player.edge_spent = True
        player.edge_frame = player.edge_phase = 0
        return True
    player.edge_frame, player.edge_phase = frame, phase
    player.edge_shown = True
    return True


def _update_idle(player: Player, rand: RandomBits, *, teetering: bool = False) -> None:
    """The idle cycle's one tick (§2.6.2 a rows 30-31, d "Idle").

    The numbers are [V]/[M]; the counter's increment site, the reset on leaving
    the idle branch, row 30's reset firing on (re-)entry of the frozen state and
    "bit 0 set means ``STA2``" are this engine's [H] choices.
    """
    in_idle = (
        player.on_ground
        and player.vx == 0.0
        and not player.duck_shown
        and not player.lnd1_shown
        and not player.tumb_active
        and not player.dizzy_shown
        and not teetering
    )
    if not in_idle:
        # [H] leaving the idle branch resets the cycle: counter to 0, a playing
        # clip abandoned; rows 30-31 do not pin this.  The threshold is kept.
        player.idle_counter = 0
        player.idle_clip_tag = ""
        player.idle_frame = 0
        player.idle_phase = 0
        return
    if player.idle_clip_tag:  # row 31: the played clip runs at its own rate
        tag = player.idle_clip_tag
        rate = STA2_RATE if tag == PLAYER_IDLE_ANIM else STA1_RATE
        poses = STA2_POSES if tag == PLAYER_IDLE_ANIM else STA1_POSES
        frame, phase = _advance(player.idle_phase, player.idle_frame, rate)
        if frame >= poses:  # wrapped: it has played once
            player.idle_clip_tag = ""
            player.idle_frame = 0
            player.idle_phase = 0
            player.idle_counter = 0
            player.idle_threshold = IDLE_REFREEZE_THRESHOLD  # 10,000 [V]
            return
        player.idle_frame, player.idle_phase = frame, phase
        return
    if player.idle_counter < player.idle_threshold:  # row 30
        if player.idle_threshold == IDLE_REFREEZE_THRESHOLD:
            # [H] row 30's "reset the counter, new threshold 30 + (rand & 63)"
            # fires when the frozen state is (re-)entered, not on every tick
            # (otherwise the counter could never reach the threshold).
            player.idle_threshold = IDLE_MIN_THRESHOLD + (rand() & IDLE_THRESHOLD_MASK)
        player.idle_counter += 1
        return
    # row 31: play exactly one clip, chosen by bit 0 of the source
    # [H] mapping: bit 0 set -> STA2
    player.idle_clip_tag = PLAYER_IDLE_ANIM if (rand() & 1) else PLAYER_STAND_ANIM
    player.idle_frame = 0
    player.idle_phase = 0


def _no_sound(_sound_id: int, _lock: int) -> None:
    pass


def step_player(
    level: Level,
    player: Player,
    inp: Input,
    *,
    rand: RandomBits | None = None,
    can_throw: bool = False,
    rope_hop: bool = False,
    pad_surface: int | None = None,
    pad_standing: bool = False,
    support: ObjectSupport | None = None,
    emit: EmitSound | None = None,
    bui1_press: bool = False,
    hook_press: bool = False,
) -> None:
    """Advance the player one tick: input, gravity, then axis-separated moves.

    ``rand`` is the idle cycle's random source; ``None`` uses a fresh
    ``default_random_bits()`` for this call, so a caller driving ``step_player``
    directly still gets a reproducible fixed-seed stream.

    Movement is axis-separated (X then Y) so a landing and a wall-hit in the
    same tick resolve independently.  ``on_ground`` is recomputed each tick.

    ``can_throw`` is "the helmet is worn" (``GameState.helmet``): a throw edge starts the
    THR clip and, grounded and not ducking, the throw hop (§2.14.d).

    ``rope_hop`` is "a jump released a rope this tick" (FL17, §2.15.d): the hero is not
    airborne (the rope cleared bit ``0x1``), vx is ±2.0 by facing whatever the keys say, and
    the launch is the −2.0 hop instead of −4.0 (``0x41067B``).

    ``pad_surface`` is the Jumppad surface y the hero may stand on this tick (FL18, §2.15.f; the
    pad's update has already run) and ``pad_standing`` says the hero stands on / lands on a pad
    (the jump key does nothing there, §2.15.g).

    ``support`` is the object pass' result (S0-05, :mod:`platforms`): the best platform surface
    of this tick and the rider; the floor choice of §2.39.e follows the tile code.

    ``emit`` receives the hero's sound requests ``(id, lock)`` (§2.21.e: launch ``0x16``,
    touchdown ``0x0C``, duck ``0x09``, teeter ``0x35``/40, tumble ``0x33``/30, SPIN ``0x2B``/30); ``None`` = silent.

    ``bui1_press`` is "the weapon key was newly pressed, the selection is 4 and its count is not
    0" (S0-20, §2.45.b rows 1-3; :meth:`GameState.tick` evaluates them against the raw key
    state).  Row 4 (no throw / ``BUI1`` state) is tested here; a use sets
    :attr:`Player.bui1_started` and the caller spends the charge.

    ``hook_press`` is the same for selection 0 (§2.60.b rows 1-4, the helmet included); the use
    costs nothing, the count falls at the latch (:mod:`lomax_modern.engine.hook`).
    """
    if emit is None:
        emit = _no_sound
    if rope_hop:
        player.on_ground = True  # [V] the rope's release cleared state bit 0x1
        can_throw = False  # the release returns before the rope's own throw test
    grounded_at_start = player.on_ground  # the movement-table row (§2.17.d)
    spin_was_active = player.spin_active
    throw_was_active = player.throw_active
    player.throw_started = player.throw_release_now = False
    player.spin_started = player.spin_pressed = False
    hook_head_advance(player)  # the same head, for the HEL* clips (§2.60.c)
    bui1_head_advance(player)  # the head of the hero's tick (0x40FC91): before the weapon block
    player.bui1_started = False
    # SPIN trigger [V] 0x410726-0x41074D: a newly pressed jump while airborne at the
    # start of the tick, hold counter below 0x9000, not hurt.  The launch press is on
    # the ground and a held jump gives no edge, so neither can spin.
    if (
        inp.jump
        and not player.prev_jump
        and not player.on_ground
        and player.jump_hold < SPIN_JUMP_HOLD_LIMIT
        and not player.hurt_clip
    ):
        player.spin_started = not spin_was_active
        player.spin_air = True
        player.spin_pressed = True
    # Throw start [V] 0x4107ED-0x410817: throw newly pressed, helmet worn, not already
    # throwing.  A throw during SPIN is allowed [H] (SPIN is not in the 0x188100 gate).
    if inp.throw and not player.prev_throw and can_throw and not player.throw_active:
        ducking = player.on_ground and inp.down
        player.throw_active, player.throw_started = True, True
        player.throw_clip = PLAYER_THROW_DUCK_ANIM if ducking else PLAYER_THROW_ANIM
        player.throw_phase, player.throw_released = 0, False
        if player.on_ground and not ducking:  # the hop [V] 0x41081D-0x410849
            player.on_ground = False
            player.vy = THROW_HOP_VY
            player.jump_hold = 0
            player.jump_lockout = 0
            player.jump_straight = False
    # Selection 4, BUI1 [V] 0x4108CA-0x410936 (§2.45.c): no helmet test, no SPIN / duck / water
    # test; not throwing (0x100) and not already BUI1 (0x80000).  The press is lost on a rope hop
    # (the rope update consumed the keys).  Sound, then the charge (the caller), then the state,
    # then — only when grounded, ducking included — the plain hop.
    if hook_press and hook_press_gate(player, rope_hop=rope_hop):
        hook_start(player, inp.up)  # §2.60.b: no sound, no count, no hop
    if (
        bui1_press
        and not rope_hop
        and not player.throw_active
        and not player.bui1_active
        and not player.hook_active  # the busy mask 0x188100 (§2.60.b row 5)
    ):
        emit(SND_BUI1, 0)
        player.bui1_started = True
        player.bui1_active = True
        if player.on_ground:
            player.on_ground = False
            player.vy = BUI1_HOP_VY
            player.jump_hold = 0
            player.jump_lockout = 0
            player.jump_straight = False
    key_dir = 0
    # DUCK (state 0x4, §2.26.c): Down on the ground, floor not steep, not tumbling; a throw in
    # progress only keeps a duck that is already set.  The left/right keys are then ignored, so
    # vx takes the no-key path (it decays, it is not zeroed).
    ducking = (
        inp.down
        and grounded_at_start
        and player.floor_kind != TUMB_FLOOR_KIND
        and not player.tumb_active
        and (not throw_was_active or player.duck_shown)
    )
    # §2.17.d / §2.26.b: the row comes from the grounded state at the start of the tick
    # (``grounded_at_start``, before any throw hop) and the floor kind latched last tick.
    row = select_move_row(
        not grounded_at_start, player.floor_kind, player.floor_mirror, inp.run
    )
    vx = player.vx
    if inp.left and not inp.right and not ducking:
        key_dir = -1
        if vx < row.max_left:
            vx = approach(vx, row.rest, row.over_speed_decay)
        else:
            vx = max(vx - row.accel, row.max_left)
    elif inp.right and not inp.left and not ducking:
        key_dir = 1
        if vx > row.max_right:
            vx = approach(vx, row.rest, row.over_speed_decay)
        else:
            vx = min(vx + row.accel, row.max_right)
    else:
        vx = approach(vx, row.rest, row.no_key_decay)
    player.vx = vx
    if rope_hop:
        player.vx = ROPE_RELEASE_VX * player.facing  # [V] 0x42A06E-0x42A0C9
        key_dir = 0

    # Moving-animation bookkeeping: the pose advances at the original's rate
    # (``pose_rate_px256``).  The facing follows the held direction key, else the
    # sign of the current velocity, and is kept when the player stops, so a standing
    # player still faces where they were going; the pose resets when they stop.
    if (player.vx != 0.0 or key_dir) and not player.spin_active and not player.hurt_clip:
        # facing is frozen while spinning [V] §2.14.c and while hurt (0x4104B0, §2.27.a)
        player.facing = key_dir or (1 if player.vx > 0 else -1)
    if player.vx != 0.0:
        steep = grounded_at_start and player.floor_kind == TUMB_FLOOR_KIND
        advance_pose(player, pose_rate_px256(player.vx, steep=steep))
    else:
        player.anim_phase = 0
        player.anim_frame = 0

    if player.knockback_vx != 0.0 and not player.on_ground:
        # FL15 hurt knockback: overrides the (cleared) input vx while airborne [H];
        # applied after the facing update so the hero keeps facing the enemy.
        player.vx = player.knockback_vx

    was_grounded = player.on_ground  # capture first, before the jump
    # Level launch [V] §2.17.e: the held button, counter released (< 0), not on a pad.
    launched = bool(
        inp.jump and player.on_ground and player.jump_hold < 0 and not pad_standing
    )
    start_bottom = player.y + player.height
    on_platform_now = False
    # Physics gate (0x410B19, 0x410BED, 0x410D4A): while the original's lockout
    # 0x59E764 != 0 there is no gravity and no vertical integration; the ground probe
    # DOES run (FL99 §2.47.c): the first N - 1 lockout ticks go through the grounded
    # branch 0x410F09 (floor follow + steep-entry refusal, ``_follow_lockout_floor``) and
    # only the last runs the airborne landing test.  It is set on the launch tick and
    # decremented at the end of that same
    # tick, while this engine's ``jump_lockout`` is the clip counter and is not
    # decremented on the launch tick.  So the original's value at physics time on
    # tick k after launch is (engine value at the start of tick k) - 1: frozen iff
    # launched now, or the engine value read *before* this tick's update is > 1.
    frozen = launched or (not was_grounded and player.jump_lockout > 1)
    if launched:
        player.vy = ROPE_HOP_VY if rope_hop else JUMP_SPEED
        player.jump_hold = JUMP_HOLD_START
        player.on_ground = False
        emit(SND_HUP, 0)  # 0x41071E, ground jump and rope hop alike
    elif not was_grounded and not frozen:
        # Hold-to-rise (0x4105A0-0x4105ED), before this tick's gravity add.
        if not inp.jump and not player.on_pad:  # "held OR state 0x400" (§2.15.g)
            player.jump_hold = JUMP_HOLD_RELEASED
        elif player.jump_hold > 0:
            player.jump_hold -= JUMP_HOLD_STEP
            player.vy -= player.jump_hold * JUMP_HOLD_SCALE
    elif not inp.jump and not player.on_pad:  # row 1, grounded ticks included
        player.jump_hold = JUMP_HOLD_RELEASED
    if not frozen:
        player.vy = min(player.vy + GRAVITY, MAX_FALL)

    start_feet = _feet(player)
    start_floor = level.floor_at(*start_feet)
    player.x += player.vx
    moving = player.vx != 0.0
    _resolve_x(level, player)
    # [H] the engine's stand-in for the wall probe 0x59E950: this tick's move was blocked.
    wall_hit = moving and player.vx == 0.0
    if support is not None and support.pushed is not None:
        resolve_pushed(support, player)  # S0-07: a solid box / side zone armed it (§2.40.c)
    if (
        was_grounded
        and not launched
        and not frozen
        and (support is None or support.rider is None)
    ):
        _refuse_steep_entry(level, player, start_floor)
    launch_vx = player.vx  # the jump kind is read before the lockout's refusal can zero vx
    if frozen:
        player.on_ground = False
        # FL101 (§2.47.c): the launch tick and every frozen tick but the last (engine value
        # before this tick > 2) follow the floor and run the steep-entry refusal.
        if (launched or player.jump_lockout > 2) and (support is None or support.rider is None):
            _follow_lockout_floor(level, player, start_floor, start_feet[1])
    else:
        player.y += player.vy
        player.on_ground = False
        _resolve_y(level, player)
        if not player.on_ground:
            _resolve_floor(
                level, player, start_feet, start_floor,
                grounded=was_grounded and not launched,
            )
        if pad_surface is not None and on_platform(
            player, pad_surface, start_bottom, grounded=was_grounded and not launched
        ):
            player.y = pad_surface - player.height
            player.vy = 0.0
            player.on_ground = True
        if support is not None:
            tile_floor = int(player.y + player.height) if player.on_ground else None
            on_platform_now = resolve_hero_floor(
                support, player, tile_floor, start_feet[1], airborne=not was_grounded
            )
        if player.on_ground:
            # [V] no touchdown reset of the counter: the original has none (§2.17.e).
            player.knockback_vx = 0.0
            player.on_pad = False  # a touchdown clears 0x400 (§2.15.g)
            if not was_grounded:
                emit(SND_FALL1, 0)  # 0x410DE6: every touchdown, a pad landing too
                player.breath = BREATH_MAX  # 0x410DF3 (§2.41.f): every landing
    _update_air_and_landing(
        player, inp, was_grounded=was_grounded, launched=launched, launch_vx=launch_vx
    )
    _update_spin(
        player,
        was_active=spin_was_active,
        landed=not was_grounded and player.on_ground,
    )
    player.spin_launch_bridged = launched and spin_was_active
    if player.spin_active and player.spin_phase > SPIN_SOUND_POSITION:
        emit(SND_SPIN02, LOCK_SPIN)  # 0x411FFC
    player.prev_jump = inp.jump
    player.prev_throw = inp.throw
    if throw_was_active and player.throw_active:  # the press tick itself does not advance
        _update_throw(player)
    duck_was_shown, tumb_was_active = player.duck_shown, player.tumb_active
    # The floor latch (0x410C6B-0x410C87): the probe at the new x and the OLD y.
    probe = level.floor_probe(_feet(player)[0], start_feet[1])
    player.floor_kind, player.floor_mirror = (0, False) if probe is None else (probe[1], probe[2])
    if on_platform_now:
        player.floor_kind, player.floor_mirror = 0, False  # flat row on a platform (§2.39.e)
    _update_tumb(player, inp)
    if player.tumb_active and not tumb_was_active:
        emit(SND_TUMBLE, LOCK_TUMBLE)  # 0x410782: tumble start
    _update_duck(player, inp)
    if player.duck_shown and not duck_was_shown:
        emit(SND_DUCK1, 0)  # 0x410A73: duck start
    teetering = _update_edge(
        level, player, emit, wall_hit=wall_hit, on_object=pad_standing or on_platform_now
    )
    _update_dizzy(player, emit)
    _update_idle(
        player, rand if rand is not None else default_random_bits(), teetering=teetering
    )
    hook_select_row(player, outranked=_pad_rising(player))  # row 3: above the throw and BUI1
    bui1_select_row(player, outranked=player.throw_active or _pad_rising(player))


#: Camera rule (§2.11.f [V]): easing step per tick, and the step while reversing,
#: in 1/65536 px/tick; 1/16 of the error is the target speed; y floor is 16.
CAM_ACCEL_FP = 0x4000
CAM_REVERSE_ACCEL_FP = 0xC000
CAM_EASE_DIVISOR = 16
CAM_MIN_Y = 16


@dataclass
class CameraRig:
    """The camera's mutable state: x in px, y and the vertical speed in 16.16.

    Implements the original's per-tick rule (``docs/file-formats.md`` §2.11.f,
    ``0x4120B2``-``0x4122B7`` [V]): x = feet - vw/2 clamped, no smoothing; y
    eased toward keeping the feet at 2/3 of the view height.  Not implemented:
    the Page Up/Down look bias (pad bits unbound in :class:`Input`; bias is 0)
    [H] and ``ForceScrolling`` (L1 has none).  The landing shake (``0x59E93C``, FL97) is
    **not** in the rig: it is a draw-time offset (:attr:`GameState.shake_y`, applied by
    :func:`lomax_modern.engine.render.shaken_camera`), so ``cam_y_fp``/``speed_fp`` never
    contain it — as the original restores the unshaken y at the next pass (§2.46.d).
    """

    cam_y_fp: int = 0
    speed_fp: int = 0
    cam_x: int = 0

    @property
    def cam_y(self) -> int:
        return self.cam_y_fp >> 16

    @classmethod
    def snap(
        cls, level: Level, player: Player, vw: int = 320, vh: int = 240
    ) -> CameraRig:
        """x by the rule, y = feet - anchor (the original's start, §2.11.f; its
        provisional start value is unmeasured [H]); speed 0."""
        feet_x, feet_y = _feet(player)
        anchor_y = (2 * vh) // 3
        rig = cls(cam_y_fp=(feet_y - anchor_y) << 16, speed_fp=0)
        rig.cam_x = _clamp_cam_x(level, feet_x, vw)
        rig._clamp_y(level, vh)  # the tick's clamp, so a pre-tick frame is in bounds
        return rig

    def _clamp_y(self, level: Level, vh: int) -> None:
        # Step 8: floor 16, then the plane's max; a short level clamps at 0.
        y = clamp_cam_y(level, self.cam_y, vh)
        if y != self.cam_y:
            self.cam_y_fp = y << 16

    def update(
        self,
        level: Level,
        player: Player,
        vw: int = 320,
        vh: int = 240,
        *,
        freeze_y: bool = False,
        bias: int = 0,
        lock_y: int | None = None,
        force_x: bool = False,
    ) -> None:
        """One camera pass.  ``freeze_y`` is hero state bit ``0x40`` (the ``Finish`` lift's launch,
        ``0x42B082``): step 6 is skipped (``0x4121C6``) but the speed still integrates and x
        follows (§2.50.c)."""
        feet_x, feet_y = _feet(player)
        if not force_x:  # LV-30: hero state 0x20 -- a ForceScrolling is cam.x's only writer
            self.cam_x = _clamp_cam_x(level, feet_x, vw)
        anchor_y = (2 * vh) // 3
        # Step 4: target speed (positive = cam_y decreases); bias 0 or -40 (LV-23, ``0x52C590``).
        target = ((self.cam_y - bias - feet_y + anchor_y) << 16) // CAM_EASE_DIVISOR
        # Step 5: approach the target, faster when reversing, never passing it.
        speed = self.speed_fp
        if speed < target:
            step = CAM_REVERSE_ACCEL_FP if speed < 0 else CAM_ACCEL_FP
            speed = min(speed + step, target)
        elif speed > target:
            step = CAM_REVERSE_ACCEL_FP if speed > 0 else CAM_ACCEL_FP
            speed = max(speed - step, target)
        self.speed_fp = speed
        if not freeze_y:
            self.cam_y_fp -= speed  # step 6
        if lock_y is not None:  # LV-30: the Lock's write, then the clamp (§2.62.b)
            self.cam_y_fp = lock_y << 16
        self._clamp_y(level, vh)


def clamp_cam_y(level: Level, y: int, vh: int) -> int:
    """Step 8 of the camera pass: floor :data:`CAM_MIN_Y`, then the plane's max (0 if short)."""
    if getattr(level, "zoom_planes", ()):  # [V] 0x41228D, 0x40ECF9: one range for all planes
        return min(max(y, zoomplane.CAM_MIN_Y), max(0, level.camera_max_y + 240 - vh))
    return min(max(y, CAM_MIN_Y), max(0, level.height_px - vh))


def _clamp_cam_x(level: Level, feet_x: int, vw: int) -> int:
    return max(0, min(feet_x - vw // 2, max(0, level.width_px - vw)))


@dataclass
class PlaneState:
    """What one plane holds while the hero is in another; it never references a ``Level``."""

    entities: Entities = field(default_factory=Entities)
    critters: Critters | None = None
    freed: list[FreedLemming] = field(default_factory=list)
    lemming_fx: LemmingFx = field(default_factory=LemmingFx)
    rock_bursts: list[RockBurst] = field(default_factory=list)
    boom_bursts: list[BoomBurst] = field(default_factory=list)
    bubbles: list[Bubble] = field(default_factory=list)
    bubble_bursts: list[list[list[int]]] = field(default_factory=list)


#: The :class:`GameState` attributes a plane owns: swapped as one set when the hero changes plane.
PLANE_FIELDS = tuple(f.name for f in fields(PlaneState))


#: [H] FL102: the sticky push pointer also ends when the hero's vx points away from the tree
#: (a hero turning back); the original's clearing rule alone (§2.47.d) does not say.
PUSH_TURN_AWAY = True
#: [H] FL102: the engine's own first-contact tick (state ``0x200000``, ``vx := 0``) recurs about
#: every 10 ticks while pushing; a pointer that was showing ``PUSH`` keeps showing it through
#: that tick instead of the row's ``LND1`` branch (the original's tick-level length is not
#: measured).  A fresh contact on a ``0x200000`` tick still does not show ``PUSH``.
PUSH_HOLD_THROUGH_FLAG_TICK = True


@dataclass
class GameState:
    """Everything mutable in one play session, advanced by :meth:`tick`.

    The counter field is ``tick_count`` (not ``tick``) so it cannot shadow the
    :meth:`tick` method on the class.
    """

    level: Level
    player: Player
    entities: Entities = field(default_factory=Entities)
    tick_count: int = 0
    complete: bool = False
    lives: int = STARTING_LIVES
    coins: int = 0
    game_over: bool = False
    #: Human-readable rule events (lives lost, game over), in tick order.
    events: list[str] = field(default_factory=list)
    #: Box top-left, and jump kind, the state was created with; the respawn for a
    #: level without a ``Start`` placement.
    initial_spawn: tuple[float, float] | None = None
    initial_jump_straight: bool = False
    #: The idle cycle's random source, bit 0 of ``0x43AAD0()`` in the original
    #: (that it is a random-number routine is [H]).
    rand: RandomBits = field(default_factory=default_random_bits)
    #: The scrolling camera; ``None`` until first needed (snapped then).
    camera: CameraRig | None = None
    #: FL15 contact state (``engine/contact.py``): ``helmet`` is ``0x52C570``; the timers count ticks; ``hurt_by`` is the enemy index
    #: that dealt the fatal hit (-1 = none); ``contacts`` is the report log.
    helmet: bool = False
    #: FL15c (§2.14.f): helmet in flight ``0x59E944``, spare ``0x59F1E4``, weapon
    #: selection ``0x52C58C`` (reset 1), six weapon counts (reset 0), the projectile.
    helmet_flying: bool = False
    spare_helmet: bool = False
    weapon_select: int = 1
    weapon_counts: list[int] = field(default_factory=lambda: [0] * 6)
    projectile: Projectile | None = None
    #: FL95: a helmet-source overlap marked a target this tick (``0x414130``'s return, §2.46.b);
    #: set by the hit passes, consumed and cleared by ``step_projectile`` in the same tick.
    helmet_marked: bool = False
    hurt_timer: int = 0
    death_timer: int = 0
    hurt_by: int = -1
    contacts: list[str] = field(default_factory=list)
    #: FL43 (§2.27): per-hurt ``[contact tick, landing tick, invulnerable-until tick]`` and the
    #: render-frame counter of the post-landing blink (0 outside the window).
    hurt_log: list[list[int | None]] = field(default_factory=list)
    blink_frames: int = 0
    #: FL15b: ``attack at tick N: spin`` log, and whether the hero's clip at the start
    #: of this tick was SPIN (targets and the contact loop see the previous clip).
    attacks: list[str] = field(default_factory=list)
    #: FL81: one ``touched at tick N, respawn at (x, y)`` line per checkpoint touch.
    checkpoint_log: list[str] = field(default_factory=list)
    # hotspot: engine/state.py — chain tracker (FL60, engine/attack.py ``track_spin_chain``)
    spin_chains: list[list[int]] = field(default_factory=list)  # [A, B, N, K]
    spin_seen_by_targets: bool = False
    tumb_seen_by_targets: bool = False
    #: FL15d (§2.14.h): freed-lemming counter ``0x52C5A8`` (50 -> bonus flag ``0x59C718``,
    #: counter 0), HUD flash timer ``0x52C700``, and the ``kill``/``opened`` event log.
    freed_lemmings: int = 0
    bonus_flag: bool = False
    bonus_cursor: int = 0  # 0x59F178: the next bonus sub-level (engine/bonus.py)
    flash_timer: int = 0
    hit_log: list[str] = field(default_factory=list)
    #: FL17: ``rope: grabbed/released`` event log (§2.15).
    rope_log: list[str] = field(default_factory=list)
    #: FL50 (§2.30): the ``thief:`` event lines.
    thief_log: list[str] = field(default_factory=list)
    #: FL19: where the coin counter's coins came from (``bags``/``pots``/``enemies``).
    coin_sources: dict[str, int] = field(
        default_factory=lambda: {"bags": 0, "pots": 0, "enemies": 0}
    )
    #: FL55 (§2.32): sparkle particles spawned in the run and the tick of the first.
    trail_spawns: int = 0
    trail_first_tick: int = -1
    #: FL83 (§2.37.d): sparkles spawned by pot items (HELM / UP).
    item_trail_spawns: int = 0
    #: FL30 (§2.20): the level-entry state; ``None`` = no entry (legacy behaviour).
    entry: EntryState | None = None

    #: FL29: ambient critters (own object, own random stream); built from the level when ``None``.
    critters: Critters | None = None
    #: FL36 (§2.23): the freed lemmings (``0x42CE30``), and their stream, corpses and sparkles.
    freed: list[FreedLemming] = field(default_factory=list)
    lemming_fx: LemmingFx = field(default_factory=LemmingFx)
    # hotspot: FL35 (§2.22): the death burst, its own MSVC rand() stream (never ``rand``)
    # and the ticks of the last burst / hiding (-1 = none) for the slice report.
    death_burst: DeathBurst | None = None
    confetti_rand: MsvcRand = field(default_factory=MsvcRand)
    #: FL40 (§2.25.e): the pots' ROCK bursts, their own stream (never ``rand``) and the tick
    #: of the first burst (-1 = none) for the slice report.
    rock_bursts: list[RockBurst] = field(default_factory=list)
    rock_rand: MsvcRand = field(default_factory=lambda: MsvcRand(ROCK_SEED))
    rock_tick: int = -1
    #: FL47 (§2.29): the shatter debris, its own stream, and the tick / coin of the first
    #: shatter (-1 = none) for the slice report.
    boom_bursts: list[BoomBurst] = field(default_factory=list)
    boom_rand: MsvcRand = field(default_factory=lambda: MsvcRand(BOOM_SEED))
    #: S0-20 (§2.45): the bubbles (platform family) and the pieces of their pops.
    bubbles: list[Bubble] = field(default_factory=list)
    bubble_bursts: list[list[list[int]]] = field(default_factory=list)
    #: S0-13 (§2.42): the balloon's own stream (the leaving target's ``rand & 63``) and its
    #: bomb's debris stream; never ``rand``, so a balloon cannot move the hero's idle choices [H].
    ballon_rand: MsvcRand = field(default_factory=lambda: MsvcRand(BALLON_SEED))
    ballon_debris_rand: MsvcRand = field(default_factory=lambda: MsvcRand(DEBRIS_SEED))
    boom_tick: int = -1
    boom_coined: bool = False
    burst_tick: int = -1
    hidden_tick: int = -1
    #: FL31 (§2.21.g.3): the sound requests, logged unfiltered.  Output like a log: the
    #: caller clears it; not in :class:`Snapshot` or the solver's dedupe key.
    sounds: list[SoundEvent] = field(default_factory=list)
    #: FL49 (§2.31): one ``(tick, entities re-created, children cleared, coins kept)`` per
    #: level rebuild.  A log like ``events``: not in :class:`Snapshot` or the solver key.
    rebuilds: list[tuple[int, int, int, int]] = field(default_factory=list)
    #: The per-id retrigger lock of ``0x40D570`` (id -> ticks left, absent = 0).  State: it
    #: decides which later requests are emitted, so it is in :class:`Snapshot`.
    sound_locks: dict[int, int] = field(default_factory=dict)
    #: S0-05: the object pass' globals (§2.39.c); in :class:`Snapshot` as ``support``.
    support: ObjectSupport = field(default_factory=ObjectSupport)
    #: S0-07: the camera shake counter ``0x59E93C`` (§2.40.e): the Falling tree sets it to 10 at
    #: its first landing; :meth:`_step_shake` (FL97, §2.46.d) counts it down, one step per four
    #: ticks.
    shake: int = 0
    #: FL97: the stored vertical shake offset ``0x59E798`` in px, added to the drawn camera y
    #: only (:func:`lomax_modern.engine.render.shaken_camera`); never part of the easing state.
    shake_y: int = 0
    #: FL68 (B1): the logic view's width in px.  320 is the original's; a wider value is a
    #: modern, opt-in option (docs/roadmap/51 §2.2, option L: the camera follows the view).
    #: Not in :class:`Snapshot`: it is a session setting, not game state.
    view_w: int = 320
    #: FL75 (B4): the width the session asked for; ``view_w`` is this fitted to the level
    #: (:func:`fit_view_w`).  0 = same as ``view_w``.  Not in :class:`Snapshot`.
    requested_view_w: int = 0
    #: DBG-1: the QA options this session was started with (``engine/debug.py``).  Set once, not
    #: in :class:`Snapshot`: a restored snapshot keeps the session's options.
    debug: DebugOptions = NO_DEBUG
    #: S0-02 (§2.38): a following sub-level exists (the session has a ``LevelCursor``); an
    #: ``Exit`` then starts the 94-tick exit run instead of ending the run.  Session setting,
    #: not in :class:`Snapshot`, like the rest of this block.
    has_next: bool = False
    #: LV-02: a following *section* exists within the session's cap; the ``Finish`` lift's
    #: ``section_end`` then hands over to it instead of ending the run.  Session setting, not in
    #: :class:`Snapshot`.
    has_next_section: bool = False
    #: The exit run (``engine/sequence.py``) from the tick the ``Exit`` fired; ``None`` before.
    exit_run: ExitRun | None = None
    #: ``0x52C5F4`` after this tick's evaluation (-64 set in tick F+30, 0 at the end of F+93) and
    #: the value evaluated *this* tick (what the fade picture and the music read); 0 = none.
    transition: int = 0
    fade_eval: int = 0
    #: FL107: the running black-out is a drowning's (§2.50.a): no death timer, the hero stays live.
    drowned: bool = False
    #: Set at the end of tick F+93: the caller swaps in the next sub-level's state.
    advance_due: bool = False
    #: S0-10: the ``Finish`` lift's section end (§2.38.e): ``complete`` with no sub-level swap,
    #: even when the table has a next sub-level.
    section_end: bool = False
    #: BON-B3a (§2.67.c): the tick the ``Timer`` reached 0 with a life left; -1 = it has not.
    timed_out_tick: int = -1
    #: BON-B4: this is a bonus level (session setting, like ``has_next``), how it ended
    #: (``BonusEnd`` value, "" = running) and the tick of the pit that ends it (-1 = none).
    in_bonus: bool = False
    bonus_end: str = ""
    bonus_pit_tick: int = -1
    #: BON-B3c: look only, their own random streams, not in :class:`Snapshot`.
    flash_rand: MsvcRand = field(default_factory=new_flash_rand)
    landing_coins: LandingCoins = field(default_factory=LandingCoins)
    #: LV-32 (§2.64): the Airship's counted hits (the node's ``+0x14``: kept by a plain death,
    #: zero in a fresh level state) and its defeat (the level-end words: the hero is immune, the
    #: scroll stops).  In the ``airship`` entry of :class:`Snapshot`.
    airship_hits: int = 0
    airship_defeated: bool = False
    #: S0-18 (§2.43): the weapon wheel while it exists (``None`` = closed) and the **true**
    #: previous raw ``Select`` level, so a held key never re-triggers (§2.43.f).  In
    #: :class:`Snapshot` (an open wheel is game state).
    wheel: Wheel | None = None
    prev_select_raw: bool = False
    #: S0-20 (§2.45.b row 1): the true previous raw weapon key, for its new-press edge.  In
    #: :class:`Snapshot`.
    prev_weapon_raw: bool = False
    #: LV-13 (§2.57.d): the running ``Bridge`` crossing (``None`` = none) and the true previous
    #: raw Up / Down, for the bridge's fresh-press edge.  In :class:`Snapshot`.
    crossing: Crossing | None = None
    prev_up_raw: bool = False
    prev_down_raw: bool = False
    #: LV-06: this tick's input after the locks (what the object pass reads: ``Tonnetje``).
    #: Set by :meth:`tick` before the object pass; not in :class:`Snapshot`.
    pad: Input = field(default_factory=Input)
    #: The original's application pause ``0x52C5F8`` (§2.43.d 2).  The engine has no pause of
    #: its own (a paused caller just stops ticking); this lets a caller or test freeze the
    #: wheel's radius, angle and animation and refuse an opening.  Session setting, not in
    #: :class:`Snapshot`.
    paused: bool = False
    #: ``0x52C5C4`` (:mod:`zoomplane`): the viewer's place among the zoom planes.  Always 0 in a
    #: level without them.  In :class:`Snapshot` when it is not the hero's plane's rest value.
    zoom_offset: int = 0
    #: Every hero plane but the hero's current one (frozen: only the hero's plane ticks).
    dormant: dict[int, PlaneState] = field(default_factory=dict)
    #: Which spawn windows the plane being stepped has (:mod:`planelife`); set at every step, so
    #: not in :class:`Snapshot`.
    sight: int = 0
    #: The plane a respawn puts the hero in: where a ``Revive`` was last touched, else the home plane.
    respawn_plane: int | None = None

    def __post_init__(self) -> None:
        if self.requested_view_w == 0:
            self.requested_view_w = self.view_w
        if self.camera is None:
            self.camera = CameraRig.snap(self.level, self.player, self.view_w)
            apply_lock(self)  # LV-30: the Lock is created at the level build (§2.62.b)
        if self.critters is None:
            self.critters = new_critters(self.level)
        if self.player.plane is None:
            self.player.plane = getattr(self.level, "playfield", None)
        if self.respawn_plane is None:
            self.respawn_plane = self.player.plane
        for n in getattr(self.level, "hero_planes", ()):
            if n != self.player.plane and n not in self.dormant:
                view = self.level.on_plane(n)
                self.dormant[n] = PlaneState(
                    entities=_plane_entities(view), critters=new_critters(view)
                )

    def rest_zoom_offset(self, plane: int | None = None) -> int:
        """The ``zoom_offset`` that shows ``plane`` (default: the hero's) 1 : 1."""
        plane = self.player.plane if plane is None else plane
        planes = getattr(self.level, "zoom_planes", ())
        return zoomplane.rest_offset(planes.index(plane)) if plane in planes else 0

    def hero_plane_zoom(self) -> int:
        """The scale (per mille) the hero's plane is shown at (its record's ``+0x42``)."""
        planes = getattr(self.level, "zoom_planes", ())
        if self.player.plane not in planes:
            return zoomplane.ZOOM_1
        distance = zoomplane.plane_distance(planes.index(self.player.plane))
        return zoomplane.zoom_word(distance + self.zoom_offset)

    def plane_state(self, plane: int) -> PlaneState:
        """The live objects of the hero's plane (same references), or that plane's dormant set."""
        if plane is None or plane == self.player.plane:
            return PlaneState(**{name: getattr(self, name) for name in PLANE_FIELDS})
        if plane not in self.dormant:
            raise ValueError(f"plane {plane} is not a hero plane")
        return self.dormant[plane]

    def plane_camera(self, plane: int) -> tuple[int, int]:
        """The camera origin of ``plane``: the rig for the hero's plane, else its ``ScrollMap``'s."""
        if plane == self.player.plane:
            return self.camera.cam_x, self.camera.cam_y
        return backdrop_plane_origin(
            self.level.on_plane(plane), self.camera.cam_x, self.camera.cam_y, self.tick_count
        )

    def _exchange(self, plane: int) -> None:
        """Swap the hero's plane's objects and level view with ``plane``'s; nothing else changes."""
        here = self.player.plane
        incoming = self.dormant.pop(plane)
        self.dormant[here] = self.plane_state(here)
        for name in PLANE_FIELDS:
            setattr(self, name, getattr(incoming, name))
        self.level = self.level.on_plane(plane)
        self.player.plane = plane

    @contextmanager
    def _in_plane(self, plane: int) -> Iterator[None]:
        """Run with ``plane``'s objects live (capture, restore, rebuild); the hero's plane after."""
        here = self.player.plane
        if plane == here:
            yield
            return
        self._exchange(plane)
        try:
            yield
        finally:
            self._exchange(here)

    def enter_plane(self, plane: int, *, keep_zoom: bool = False) -> None:
        """Put the hero in ``plane``: the only way he changes plane.

        The view is moved so that ``plane`` is shown 1 : 1, unless ``keep_zoom`` (a ``Bridge``
        crossing, which slides :attr:`zoom_offset` itself or leaves it alone).

        Position, velocity, timers, helmet and projectile stay; whatever indexed into the old
        plane's entities is cleared.  The camera's integer y is the arrival plane's own scroll (its
        ``ScrollMap`` of the camera now; the pass reloads it from the hero's current plane record,
        0x4121CF-0x4121EA); only the 16-bit fraction and the speed are globals and stay.  x follows
        the hero; the result is re-clamped to the new plane.
        """
        if plane == self.player.plane:
            return
        if plane not in self.dormant:
            raise ValueError(f"plane {plane} is not a hero plane of this level")
        y = self.plane_camera(plane)[1]  # before the exchange: the arrival plane's scroll
        self._exchange(plane)
        player = self.player
        self.support = ObjectSupport()
        player.rope = player.pad_platform = player.push_tree = -1
        player.push_shown, player.push_phase = False, 0
        player.in_box = player.in_bubble = False
        player.cancel_hook()
        self.view_w = fit_view_w(self.level, self.requested_view_w)
        self.camera.cam_x = _clamp_cam_x(self.level, _feet(player)[0], self.view_w)
        self.camera.cam_y_fp = (y << 16) | (self.camera.cam_y_fp & 0xFFFF)
        self.camera._clamp_y(self.level, 240)
        if not keep_zoom:
            self.zoom_offset = self.rest_zoom_offset()
        self.sight = sight_of(self, plane)  # a Bridge calls this in the middle of a tick

    def tick(self, inp: Input) -> None:
        """Advance exactly one 60 Hz logic tick."""
        raw = inp  # the wheel reads the raw words; the hero never sees them while it is open
        select_new = raw.select and not self.prev_select_raw  # §2.43.f: from the TRUE previous
        self.prev_select_raw = raw.select
        weapon_new = raw.weapon and not self.prev_weapon_raw  # §2.45.b: the TRUE previous raw tick
        self.prev_weapon_raw = raw.weapon
        up_new = raw.up and not self.prev_up_raw  # §2.57.d: the fresh press 0x464439
        down_new = raw.down and not self.prev_down_raw
        self.prev_up_raw, self.prev_down_raw = raw.up, raw.down
        if not self.game_over:
            if self.wheel is not None:
                self._update_wheel(raw, select_new)  # entity phase: before the hero (§2.43.d)
                if self.wheel is not None:
                    self._frozen_tick()  # §2.43.g: only the wheel, the HUD and the hero's clip
                    return
            self.spin_seen_by_targets = self.player.spin_active
            self.tumb_seen_by_targets = self.player.tumb_active
            self.player.edge_started = False
            if self.flash_timer > 0:
                self.flash_timer -= 1
            self.sight = sight_of(self, self.player.plane)  # which windows its objects have
            step_enemies(self)  # original order: spawn -> entity updates -> hero
            step_rocks(self)  # FL40: a burst made on tick K first updates on K + 1
            step_booms(self)  # FL47: likewise
            step_pots(self)
            step_pots_in_play(self)  # hotspot: FL38 lids, then the hop (stops once hit)
            step_pot_items(self)  # FL40: the released HELM / UP
            step_freed(self)  # before the hits: a lemming made on tick K first updates on K + 1
            step_attack_hits(self)  # attack boxes of the previous tick's hero state
            step_barrels(self)  # LV-14a: hit test first, then the survivors move (§2.57.c)
            step_boulders(self)  # LV-14b: the showers, then the objects (§2.57.e), before the hero
            step_moneybags(self)  # bags and coins update before the hero (FL19)
            step_thieves(self)  # FL50: after the coins; a flung coin moves next tick
            step_ballons(self)  # S0-13: spawner, balloon, bomb, explosion (§2.42), before the hero
            step_blowfish(self)  # LV-06: the follower, an entity update before the hero (§2.55.f)
            step_critters(self)  # ambient birds/bugs/beestjes: read-only on gameplay (FL29)
            step_flashes(self)  # BON-B3c: the bonus twinkles
            step_coins(self)  # BON-B3c: a coin thrown on tick K first updates on K + 1
            step_lorocks(self)  # so does the wizard's hat (FL28)
            clock_held = timers_held(self)  # BON-B3a: the entry lock as the tick starts
            inp = step_entry(self, inp)  # and the Start trapdoor (FL30); empty while locked
            if self.time_locked:
                inp = Input()  # BON-B3a: the lock of a time-out (§2.67.c)
            if self.has_next and not self.complete and self._exit_zone_hit():
                start_exit_run(self)  # S0-02: the Exit's entity update, before the hero's
            inp = step_finish(self, inp)  # S0-10: the Finish lift's entity update (§2.38.e)
            step_timers(self, clock_held)  # BON-B3a: after the lifts, a launch wins (§2.67.c)
            if self.exit_run is not None:
                inp = Input()  # the lock 0x52C52C (§2.38.b)
            inp = step_water(self, inp)  # S0-10b: the Water's update, after the entities (§2.41)
            inp = step_hook(self, inp)  # LV-21: the hook's update and its input locks (§2.60)
            inp = step_bridges(self, inp, up_new, down_new)  # LV-13: the portal's update (§2.57.d)
            rope_hop = step_ropes(self, inp)  # the ropes update before the hero (§2.13.f)
            pad_surface, pad_index = step_jumppads(self)  # so do the pads (FL18)
            step_finale(self)  # LV-30: the Lock's write, ForceScrolling's spawn and update (§2.62)
            step_airship(self)  # LV-31: the Airship, after the camera moved (§2.63)
            step_magic_boxes(self, inp)  # LV-23: the cannon, before the hero (§2.61.b)
            step_rising_bubbles(self, inp)  # LV-24: the Bubble spawners and their bubbles (§2.61.e)
            self.pad = inp  # LV-06: the barrel reads the held keys (the input after the locks)
            step_object_support(self)  # S0-05: the platforms, before the hero (§2.39.c)
            step_other_planes(self)  # 0x40EE50 updates the objects of every plane (§2.69.f)
            step_burst(self)  # hotspot: FL35 PLOP + confetti, before the hero update
            if self._wheel_opens(inp, select_new):
                self._open_wheel()  # §2.43.b: the hero's tick creates it and ends at the tail
                self._finish_frozen_tick()
                return
            was_hurt = self.hurt_timer != 0 and self.death_timer == 0
            self.player.bui1_spawn_tick = False  # re-armed by the head's advance (§2.45.d)
            pre_feet = _feet(self.player)  # 0x428550 reads the position the last tick left
            free = False  # set by the branch that runs step_player (not rope/hurt/dying)
            was_grounded = self.player.on_ground  # BON-B3c: for the landing below
            walked = False  # BON-B3c: step_player ran (free or hurt), so he can land
            if self.entry is not None and self.entry.frozen:
                pass  # the hero is held inside the trapdoor (§2.20.c)
            elif self.forced_run:
                forced_run_step(self.player)  # S0-02: exit run / walk-in, no collision
            elif finish_launched(self):
                forced_rise_step(self.player)  # S0-10: the lift's rise, no collision
            elif self.crossing is not None:
                step_hero_crossing(self)  # LV-13: state 0x10, frozen for the crossing
            elif self.death_timer > 0:
                step_dying(self)
            elif self.hurt_timer > 0:
                walked = True
                step_hurt(self)  # input zeroed (no use); its step_player keeps the BUI1 clip running
                if self.player.on_ground:
                    touch_down_hurt(self)  # §2.27.a: input back from the next tick
            elif self.player.on_rope:
                hook_idle_tick(self.player)
                bui1_idle_tick(self.player)
                step_hero_on_rope(self, inp)
            elif self.player.in_box:
                bui1_idle_tick(self.player)
                step_hero_in_box(self, inp)  # LV-23: state 0x10, the box wrote his position
            elif self.player.in_bubble:
                bui1_idle_tick(self.player)
                step_hero_in_box(self, inp)  # LV-24: state 0x10, the bubble wrote his position
            else:
                free = walked = True
                # §2.45.b rows 1-3; ``inp.weapon`` is False wherever the hero's input was zeroed
                # (entry lock, exit run, lift, water lock), so such a press is lost, not buffered.
                bui1_press = (
                    weapon_new
                    and inp.weapon
                    and self.weapon_select == BUI1_SELECTION
                    and self.weapon_counts[BUI1_SELECTION] != 0
                )
                step_player(
                    self.level,
                    self.player,
                    inp,
                    rand=self.rand,
                    can_throw=self.helmet,
                    rope_hop=rope_hop,
                    pad_surface=pad_surface,
                    pad_standing=pad_surface is not None,
                    support=self.support,
                    emit=self._hero_sound,
                    bui1_press=bui1_press,
                    hook_press=(
                        weapon_new
                        and inp.weapon
                        and self.helmet
                        and self.weapon_select == HOOK_SELECTION
                        and self.weapon_counts[HOOK_SELECTION] != 0
                    ),
                )
                if self.player.bui1_started:
                    self.weapon_counts[BUI1_SELECTION] -= 1  # 0x4108F7: spent at once, no refund
                if self.player.spin_started:
                    self.attacks.append(f"attack at tick {self.tick_count}: spin")
            if self.player.bui1_spawn_tick:  # §2.45.e: the hero's BUI1 position word is 0x480
                spawn_bubble(self, pre_feet[0], pre_feet[1], self.player.facing < 0)
            hook_after_hero(self)  # the hero's draw: event keyframe, the hook's draw (§2.60.c)
            self._step_push(free)
            if walked:  # BON-B3c: 0x410E01, not on an object (0x59C744 != 0)
                p = self.player
                on_object = self.support.rider is not None or (
                    p.on_ground and pad_surface is not None and int(p.y + p.height) == pad_surface
                )
                after_hero(
                    self,
                    _feet(p),
                    pre_feet[1],
                    landed=p.on_ground and not was_grounded,
                    on_object=on_object,
                )
            finish_jumppads(self, pad_index, pad_surface)
            step_projectile(self)  # after the hero update; a new helmet first moves next tick
            if self.player.throw_release_now:
                self.player.throw_release_now = False
                if self.helmet:
                    spawn_projectile(self, inp)
            if inp.spare and not (self.entry is not None and self.entry.frozen):
                drop_spare(self)
            step_contact(self)
            step_explosion_contact(self)  # S0-13: the bomb's explosion hurts even a SPINning hero
            step_blowfish_contact(self)  # LV-06: hurts, no stomp, SPIN/TUMB pass (§2.55.e)
            step_generators(self)
            self._collect_and_exit()
            self._touch_revives()
            self._check_fail()
            if was_hurt and self.hurt_timer:  # 0: a pit rebuild ended the window
                end_hurt_tick(self)
            self.blink_frames = self.blink_frames + 1 if self.hurt_timer < 0 else 0
            follow_hero(self)  # FL50: a clinging Thief sits on the hero
            if not self.game_over:
                # The entry holds hero state 0x40 from init to landing: the pass runs (x, and the
                # speed integrates) but the vertical step is skipped (§2.20.c, 0x4121C6).
                entry_holds_y = self.entry is not None and self.entry.holding
                self.camera.update(
                    self.level,
                    self.player,
                    self.view_w,
                    freeze_y=entry_holds_y or finish_launched(self) or self._lock_y() is not None,
                    bias=magic_box_bias(self),  # LV-23: -40 while seated (§2.11.f)
                    lock_y=self._lock_y(),
                    force_x=self._forced_scroll(),
                )
                self._step_shake()
        step_exit_run(self)
        step_finish_end(self)  # S0-10: after the Exit's counter; the Finish has its own
        step_airship_end(self)  # LV-32: the Airship's dissolve and the end of 5.1 (§2.64.d)
        step_bonus_end(self)  # BON-B4: a pit's or a time-out's dissolve (§2.67.c)
        self._tick_sound_locks()
        track_spin_chain(self)
        self.tick_count += 1

    # -- the weapon wheel (S0-18, §2.43) ----------------------------------------------

    def _wheel_sine(self):
        return self.level.wheel_sine or self.level.sine_table

    def _wheel_locked(self) -> bool:
        """``0x52C52C`` (§2.43.d): the exit run, the walk-in, the entry freeze, the lift."""
        entry = self.entry
        return (
            self.exit_run is not None
            or finish_launched(self)
            or self.time_locked
            or (entry is not None and (entry.frozen or entry.walk_in or entry.holding))
        )

    def _wheel_opens(self, inp: Input, select_new: bool) -> bool:
        """§2.43.b / B2: ``Select`` newly pressed on the ground, no run / look key, not locked."""
        player = self.player
        return (
            select_new
            and self.wheel is None
            and self._wheel_sine() is not None  # the table comes from LOMAX.EXE; none = no wheel
            and not self.paused
            and not self._wheel_locked()
            and player.on_ground  # state bit 0x1 clear
            and not player.on_rope  # [H] rope states carry bit 0x1 (Q96 b)
            and not player.in_water
            and self.death_timer == 0
            and self.hurt_timer == 0
            and not (inp.run or inp.up or inp.down)  # held mask 0x000F
        )

    def _open_wheel(self) -> None:
        """``0x430BA0``: sound ``ICONIN``, the ring at the hero's centre, hero clip ``WAHL``."""
        x, y = _feet(self.player)
        sine = self._wheel_sine()
        assert sine is not None
        self.wheel = Wheel.create(x, y, self.weapon_select, sine)
        self.player.wheel_shown = True
        self.player.wheel_phase = 0
        self.player.bui1_tag = False  # WAHL replaced the clip; row 5 restarts it at pose 0
        self.emit_sound(SND_OPEN, 0)
        # [H] §2.43.i: the original also pauses the CD music in a world-kind-5 section; none of the
        # Section 0 levels is kind 5, so nothing is done here.

    def _update_wheel(self, raw: Input, select_new: bool) -> None:
        wheel = self.wheel
        assert wheel is not None
        for kind, value in wheel.update(
            raw.left,
            raw.right,
            select_new,
            self._wheel_locked(),
            self.paused,
            self.weapon_select,
        ):
            if kind == "sound":
                self.emit_sound(value, 0)
            elif kind == "select":
                self.weapon_select = value  # immediately; the counts are never consulted
            else:  # release: the hero's tick of this same tick runs normally
                self.wheel = None
                self.player.wheel_shown = False

    def _frozen_tick(self) -> None:
        """§2.43.g: the hero's clip advances (``WAHL``); everything else waits."""
        player = self.player
        player.wheel_phase = (player.wheel_phase + HERO_CLIP_RATE) % (HERO_CLIP_POSES << 8)
        self._finish_frozen_tick()

    def _finish_frozen_tick(self) -> None:
        self._tick_sound_locks()
        self.tick_count += 1

    def _step_shake(self) -> None:
        """FL97 (§2.46.d ``0x4121B1``-``0x41226B``): the landing shake's stored offset.

        While ``shake`` (counter ``c``) is non-zero, a tick with ``tick_count`` even draws
        ``r = (rand & 15) + 15`` and stores ``off = (r * c) >> 6``, negated and with ``c``
        decremented when ``tick_count & 2``; an odd tick keeps the stored offset.  Over four
        ticks: +A, +A, -B, -B.  At ``c == 0`` the offset is 0 and no random number is drawn.
        The stream is the engine's ``rand``; the original's ``0x43AAD0`` is untraced [H].
        """
        if self.shake == 0:
            self.shake_y = 0
            return
        if self.tick_count & 1:
            return
        off = (((self.rand() & 15) + 15) * self.shake) >> 6
        if self.tick_count & 2:
            off = -off
            self.shake -= 1
        self.shake_y = off

    def _step_push(self, free: bool) -> None:
        """FL97/FL102 (§2.46.d row 25 ``0x411CFD``, §2.47.d): the push pose and sound ``0x25``.

        The contact routine sets a sticky pointer (:attr:`Player.push_tree`, the original's
        ``0x59F1FC``) when the free, grounded hero's ``support.pushed`` is a falling tree.
        ``PUSH`` is shown while the pointer is set and state ``0x200000``
        (``support.push_flag``) is clear: the first shown tick is pose 0, each later one
        advances the clip by ``PUSH_RATE`` (the phase persists across a pointer tick that is
        not shown, the clip is not restarted; with [H] ``PUSH_HOLD_THROUGH_FLAG_TICK`` a
        pointer already showing ``PUSH`` keeps it on a ``0x200000`` tick); sound ``0x25`` on
        ``tick_count & 0x1F == 0`` (lock 0).  Leaving the ground or losing control drops the
        pointer, as does a tree that
        despawned or left its solid stage (``vel >= FALL_VEL``) [H].

        After this tick's pose the pointer is cleared when ``vx == 0`` and the tree's
        ``speed`` (the unmeasured ``+0x4C``, [H]) is 0 (``0x411374``-``0x41138A``), or, [H]
        ``PUSH_TURN_AWAY``, when ``vx`` points away from the tree.  The clearing tick still
        shows ``PUSH``; the next tick shows the ordinary pose.
        """
        player, support = self.player, self.support
        trees = self.entities.falling_trees
        was_set = player.push_tree >= 0
        if free and player.on_ground and isinstance(support.pushed, FallingTree):
            for i, tree in enumerate(trees):
                if tree is support.pushed:
                    player.push_tree = i
                    break
        elif not (free and player.on_ground):
            player.push_tree, player.push_shown, player.push_phase = -1, False, 0
            return
        tree = trees[player.push_tree] if 0 <= player.push_tree < len(trees) else None
        if tree is None or not tree.spawned or tree.vel >= FALL_VEL:
            player.push_tree, player.push_shown, player.push_phase = -1, False, 0
            return
        if support.push_flag and not (PUSH_HOLD_THROUGH_FLAG_TICK and player.push_shown):
            player.push_shown = False
        else:
            if player.push_shown or was_set:
                player.push_phase = (player.push_phase + PUSH_RATE) % (PUSH_POSES << 8)
            player.push_shown = True
            if self.tick_count & 0x1F == 0:
                self.emit_sound(SND_PUSH, 0)
        toward_right = _feet(player)[0] < tree.x
        away = PUSH_TURN_AWAY and (player.vx < 0.0 if toward_right else player.vx > 0.0)
        if (player.vx == 0.0 and tree.speed == 0) or away:
            player.push_tree = -1  # the phase is kept: this tick still draws PUSH

    @property
    def forced_run(self) -> bool:
        """The hero runs right on its own, keys ignored (§2.38.b exit run, §2.38.c walk-in)."""
        return self.exit_run is not None or (self.entry is not None and self.entry.walk_in)

    @property
    def hurt_immune(self) -> bool:
        """``0x59F174`` (§2.38.b/c): every hero hurt is ignored during the exit run and walk-in."""
        return (
            self.forced_run
            or finish_launched(self)
            or self.airship_defeated
            or self.time_locked
        )

    @property
    def timed_out(self) -> bool:
        """BON-B3a: the clock of a bonus level ran out; the level end reads this (BON-B4)."""
        return self.timed_out_tick >= 0

    @property
    def time_locked(self) -> bool:
        """The lock of a time-out, from the tick after it (§2.67.c)."""
        return self.timed_out and self.tick_count > self.timed_out_tick

    @property
    def level_over(self) -> bool:
        """The run is over: the last level's ``Exit``, or a ``Finish`` (S0-10, no sub-level swap)
        unless a next section follows within the cap (LV-02: then the hand-over, not the end)."""
        return (
            self.complete
            and (not self.has_next or self.section_end)
            and not (self.section_end and self.has_next_section)
        )

    @property
    def ending(self) -> bool:
        """The music's fade trigger: the original's -64 start (``F + 30``) with a next sub-level,
        else the level-complete flag (a single-level run)."""
        # S0-10: the Finish dissolve is not the Exit fade (the jingle ran, §2.38.g); the CD is
        # stopped by ``section_end`` (music.py), so neither of its triggers applies to it.
        if finish_dissolving(self) or airship_dissolving(self) or self.section_end:
            return False
        if bonus_fading(self):
            return True
        if self.exit_run is None and not self.complete:
            # FIX-X: a pit death's black-out (§2.22.b) reuses the counter, but a lost life neither
            # stops nor fades the music (§2.34.i, Q79 b: the fade flag is set by the last life only).
            return False
        return self.fade_eval != 0 or (self.complete and not self.has_next)

    def emit_sound(
        self,
        sound_id: int,
        entity: int | tuple[float, float] | None = 0,
        lock: int = 0,
        *,
        key: str | None = None,
        action: str = PLAY,
        own: bool = False,
    ) -> bool:
        """Log one sound request (§2.21.c); ``False`` when the retrigger lock refused it.

        ``entity`` ``0`` = the hero (feet origin), an ``(x, y)`` pair = the object's
        position, ``None`` = unpositioned (entity -1).  ``lock`` > 0 is ``0x40D570``: refused
        while the id's counter is non-zero, else emitted and the counter set to ``lock``.
        [H] the original arms the lock only when the request was not gated (plane depth,
        v < 10); the engine logs unfiltered and always arms it.

        The event is the hero's own (§2.21.h) for ``entity`` 0, the ids of
        :data:`~lomax_modern.engine.sound.HERO_SOUND_IDS`, or ``own=True``.
        """
        own = own or sound_id in HERO_SOUND_IDS
        if lock > 0:
            if self.sound_locks.get(sound_id, 0) != 0:
                return False
            self.sound_locks[sound_id] = lock
        if entity is None:
            x = y = plane = None
        else:
            if isinstance(entity, tuple):
                x, y = int(entity[0]), int(entity[1])
            else:
                x, y = _feet(self.player)
                own = True
            plane = self.level.playfield
        event = SoundEvent(self.tick_count, sound_id, x, y, plane, key, action, own)
        self.sounds.append(event)
        return True

    def _hero_sound(self, sound_id: int, lock: int) -> None:
        self.emit_sound(sound_id, 0, lock)

    def _tick_sound_locks(self) -> None:
        """``0x40EE50``: once per tick every armed lock counts down; 0 clears it."""
        for sound_id in list(self.sound_locks):
            left = self.sound_locks[sound_id] - 1
            if left <= 0:
                del self.sound_locks[sound_id]
            else:
                self.sound_locks[sound_id] = left

    def pick_up_helmet(self) -> None:
        """An ``Items`` ``HELM`` touched [V] 0x42C8E8-0x42C90B (FL15d's Pots call this)."""
        if self.helmet or self.helmet_flying:
            self.spare_helmet = True
        else:
            self.helmet = True

    def _return_helmet(self) -> None:
        """A helmet in flight is given back on (re)entry [V] 0x40F741-0x40F753."""
        if self.helmet_flying:
            self.helmet, self.helmet_flying, self.projectile = True, False, None
            # [H] the hum's stop on this path is not in §2.21; without it the loop dangles.
            self.emit_sound(SND_HELMSPN2, 0, key=LOOP_HELMET, action=STOP_LOOP)

    def _exit_zone_hit(self) -> bool:
        # Exit [V] 0x427701-0x42772B: grounded, in the last EXIT_ZONE_PX of the
        # plane, feet within EXIT_Y_TOLERANCE_PX of the Exit's y; its x is unread.
        player = self.player
        if not player.on_ground or player.centre_x <= self.level.width_px - EXIT_ZONE_PX:
            return False
        feet_y = player.y + player.height
        return any(
            abs(feet_y - exit_.y_px) < EXIT_Y_TOLERANCE_PX for exit_ in self.entities.exits
        )

    def _collect_and_exit(self) -> None:
        # With a next sub-level the Exit fires in the entity phase (tick), as the original's.
        if self.complete or self.has_next:
            return
        if self._exit_zone_hit():
            # No jingle: the Exit requests no sound (§2.38.g, builder list 7; corrected by S0-02,
            # LEVELEND is the Finish lift's banner kind 4 only).
            self.complete = True

    def _add_coins(self, amount: int, source: str | None = None) -> None:
        self.coins += amount
        if source is not None:
            self.coin_sources[source] = self.coin_sources.get(source, 0) + amount
        if self.coins >= COINS_PER_LIFE:
            self.coins -= COINS_PER_LIFE
            self.lives = min(self.lives + 1, MAX_LIVES)

    def _touch_revives(self) -> None:
        if self.death_timer > 0:  # 0x59C708: no touch while a death is in progress
            return
        player = self.player
        for i, revive in enumerate(self.entities.revives):
            if i == self.entities.touched_revive or i in self.entities.touched_revives:
                continue
            if (
                player.x <= revive.x < player.x + player.width
                and player.y <= revive.y < player.y + player.height + REVIVE_SLACK_BELOW_PX
            ):
                self.entities.touched_revives.add(i)
                self.entities.touched_revive = i
                self.respawn_plane = self.player.plane
                self.zoom_offset = self.rest_zoom_offset()  # [V] 0x427869-0x42787D
                self.checkpoint_log.append(
                    f"touched at tick {self.tick_count}, respawn at ({revive.x}, {revive.y})"
                )
                self.emit_sound(SND_OK, (revive.x, revive.y))  # 0x4278AF

    def _respawn_player(self) -> tuple[Player, tuple[int, int]]:
        """A fresh player at the respawn point, and its integer feet origin."""
        respawn_ents = self.plane_state(self.respawn_plane).entities
        idx = respawn_ents.touched_revive
        if idx is None and self.entry is not None and self.entry.respawn_point is not None:
            # §2.20.e: no drop; standing on the floor under the open trapdoor.
            rx, ry = self.entry.respawn_point
            return Player(x=rx - Player.width / 2, y=float(ry - Player.height)), (rx, ry)
        if idx is not None:
            revive = respawn_ents.revives[idx]
            player = Player(x=revive.x - Player.width / 2, y=float(revive.y - Player.height))
            # jump_straight stays False: state 0 [V] 0x42AAB9-0x42AB51
            return player, (int(revive.x), int(revive.y))
        spawn = getattr(self.level, "home", self.level).spawn
        if spawn is not None:
            sx, sy = spawn
            player = Player(
                x=sx - Player.width / 2, y=sy - START_FEET_OFFSET_Y - Player.height
            )
            player.jump_straight = JUMP_STRAIGHT_AT_LEVEL_START
            return player, (int(sx), int(sy - START_FEET_OFFSET_Y))
        ix, iy = self.initial_spawn if self.initial_spawn is not None else (0.0, 0.0)
        player = Player(x=ix, y=iy)
        player.jump_straight = self.initial_jump_straight
        return player, (int(ix + Player.width / 2), int(iy + Player.height))

    def _take_life(self, note: str = "") -> Player:
        """Lose one life, log it, and return the respawn body (not yet applied)."""
        before = self.lives
        if not self.debug.lives:  # DBG-1: infinite lives, the death still plays
            self.lives -= 1
        player, (fx, fy) = self._respawn_player()
        kept = " (debug: lives kept)" if self.debug.lives else ""
        self.events.append(
            f"life lost at tick {self.tick_count}: lives {before} -> {self.lives}, "
            f"respawn ({fx}, {fy}){note}{kept}"
        )
        return player

    def respawn(self) -> None:
        """Put a fresh hero at the respawn point, clear hurt/death state, rebuild."""
        here = self.player.plane
        self.player, _feet_origin = self._respawn_player()
        self.player.plane = here
        if self.respawn_plane is not None:
            self.enter_plane(self.respawn_plane)
            self.zoom_offset = self.rest_zoom_offset()  # [V] 0x42AB15: the saved value
        if self.entry is not None:
            respawn_standing(self, self.player)
        self.rebuild_level()
        self.camera = CameraRig.snap(self.level, self.player, self.view_w)
        apply_lock(self)
        self.hurt_timer = self.death_timer = 0
        self.crossing = None  # LV-13: a respawn ends a crossing
        self.player.door_clip = ""
        self.drowned = False
        self.blink_frames = 0
        self.hurt_by = -1
        self.player.hidden = False  # hotspot: FL35 the rebuild shows the hero again

    def rebuild_level(self) -> None:
        """The level rebuild after a lost life (``0x40F670`` / ``0x4123A0``, §2.31).

        Every placement-derived object is created again and every child of a placement is
        dropped; hero counters, ``revives``/``touched_revive``, ``exits`` and the random
        streams stay.  Called by :meth:`respawn` and the pit path only.

        The logged "re-created" count is enemies and pots that exist now, plus all moneybags,
        thieves, generators, ropes, jumppads, lorocks, birds, ``Ufos`` spawners and beestjes.
        "Cleared" is coins, lids, pot items, freed lemmings, corpses, sparkle particles,
        ``ROCK`` and ``BOOM`` pieces and the projectile.

        Not modelled [H]: the pending 100-coin life ``0x59E770`` (:meth:`_add_coins` grants
        at once), the 5-tick spawn-window exclusion, and the restart of the spawn phases.
        """
        ents = self.entities
        water_children = (
            len(ents.water.splashes) + len(ents.water.bubbles) if ents.water is not None else 0
        )
        cleared = (
            water_children
            + len(ents.coins)
            + len(ents.lids)
            + len(ents.pot_items)
            + len(self.freed)
            + len(self.lemming_fx.corpses)
            + sum(len(block.parts) for block in self.lemming_fx.blocks)
            + sum(len(burst.particles) for burst in self.rock_bursts)
            + sum(len(burst.pieces) for burst in self.boom_bursts)
            + sum(len(b.pieces) for b in ents.barrels)
            + (self.projectile is not None)
        )
        self._return_helmet()  # 0x40F741: before the spawn pass, the pots read the helmet
        self.projectile = None
        for plane in tuple(self.dormant):
            with self._in_plane(plane):
                self._rebuild_plane()
        self._rebuild_plane()
        self.player.breath, self.player.in_water = BREATH_MAX, False  # 0x40FA23, 0x40E418
        self.player.water_lock, self.player.water_age = False, 0  # 0x59F174 (§2.41.f)
        self.player.cancel_bui1()  # the state word is rebuilt as 0 (§2.45.d)
        self.player.in_box = False  # LV-23: the boxes are re-created empty
        self.player.in_bubble, self.player.bubble_age = False, 0  # LV-24: so are the bubbles
        self.player.cancel_hook()  # likewise, and the hook entity is freed (§2.60.i)
        self.support = ObjectSupport()
        self.death_burst = None
        self.timed_out_tick = -1  # BON-B3a: the rebuilt clock starts at full
        recreated = sum(not e.static_fallback for e in ents.enemies)
        recreated += sum(p.exists for p in ents.pots)
        recreated += sum(
            len(objects)
            for objects in (
                ents.moneybags,
                ents.thieves,
                ents.generators,
                ents.ropes,
                ents.jumppads,
                ents.megas,
                ents.vissekops,
                ents.ballons,
                ents.loose_trees,
                ents.falling_trees,
                ents.seesaws,
                ents.kippfelsen,
                ents.turms,
                ents.tumbles,
                ents.blowfish,
                ents.boots,
                ents.tonnetjes,
                ents.magic_boxes,
                ents.bubble_spawners,
                ents.swings,
                ents.spikes,
                ents.flowers,
                [b for b in ents.barrels if not b.flags & GENERATOR_SPAWNED_FLAG],
                ents.lorocks,
                self.critters.birds,
                self.critters.spawners,
                self.critters.beestjes,
            )
        )
        self.rebuilds.append((self.tick_count, recreated, cleared, self.coins))
        self.apply_debug_start()  # DBG-1: a rebuild is a level start

    def _rebuild_plane(self) -> None:
        """:meth:`rebuild_level` for the plane that is live now (its streams and persist bits stay)."""
        ents = self.entities
        water_rng = ents.water.rng.state if ents.water is not None else None
        created = {p.gnmy_index for p in ents.pots if p.persist_bit or p.exists}
        fallen = {t.gnmy_index for t in ents.falling_trees if t.fallen}  # §2.40.e: survives
        for name, objects in _placement_entities(self.level).items():
            setattr(ents, name, objects)
        for tree in ents.falling_trees:
            tree.fallen = tree.gnmy_index in fallen
        if ents.water is not None and water_rng is not None:
            ents.water.rng.state = water_rng  # the stream is not restarted by a rebuild [H]
        for pot in ents.pots:
            pot.persist_bit = pot.gnmy_index in created
            if pot_withheld(self, pot):
                pot.exists = False
        ents.generated = set()
        ents.coins, ents.lids, ents.pot_items = [], [], []
        ents.fading_trails = []  # not part of the logged "cleared" count
        self.landing_coins.coins = []  # BON-B3c: likewise; the stream stays
        self.freed = []
        self.lemming_fx = LemmingFx(rng=self.lemming_fx.rng)
        self.rock_bursts, self.boom_bursts = [], []
        self.bubbles, self.bubble_bursts = [], []  # §2.45.d: every slot is freed
        critter_rng = self.critters.rng.state
        self.critters = new_critters(self.level)
        self.critters.rng.state = critter_rng

    def apply_debug_start(self) -> None:
        """DBG-1: apply the session's QA options (a no-op when none is on)."""
        apply_debug_start(self)

    def _check_fail(self) -> None:
        """The pit (FIX-T2, §2.10.d, ``0x410103``-``0x4101CD`` [V]).

        Fires when ``floor(feet_y) - camera top > 240 + 60`` and ``vy >= 0``.  This runs before
        ``camera.update`` in the tick, so the camera is the one the previous tick left, as in
        the original.  The clamp pins the camera on ``height_px - 240`` in a fall, so this is
        "feet 61 px or more below the plane's bottom" [derived, no recording of a pit].
        """
        if self.player.in_water:
            self._check_drown()
            return
        if (
            self.complete
            or self.hurt_immune
            or self.death_timer > 0
            or self.player.vy < 0
            or _feet(self.player)[1] - self.camera.cam_y <= PIT_BELOW_VIEW
        ):
            return
        if self.in_bonus:  # §2.67.c: a pit in the BONUS world ends the level, no life is taken
            if self.bonus_pit_tick < 0:
                self.bonus_pit_tick = self.tick_count
            return
        # FIX-T: the pit starts the same death sequence as a contact death (§2.22.b/d:
        # timer 300, vy -6.0, vx kept, sound 0x20 at 0x410238); ``step_dying`` plays the
        # hop, the burst and the life loss; ``step_exit_run`` then dissolves the view and
        # calls ``respawn`` (FIX-T2: a pit death only; ``hurt_by`` -1 marks it).
        self._begin_plain_death(PIT_VY)

    def _begin_plain_death(self, vy: float) -> None:
        """The shared death start of the pit and of the crush (keeps vx, sound OHNO)."""
        self.emit_sound(SND_OHNO, 0)  # pit death, 0x410238
        player = self.player
        player.cancel_spin()
        player.cancel_throw()
        self.death_timer = DEATH_TIMER
        self.hurt_timer = DEATH_HURT_TIMER
        self.hurt_by = -1  # not a Henchlemming: the life-lost event carries no contact note
        player.vy = vy
        player.on_ground = False
        player.in_water = False  # a death clears state 0x200 (0x412E9F, §2.41.f)
        player.hurt_clip, player.hurt_phase = HURT_CLIP_DEATH, 0
        player.knockback_vx = player.vx  # Q128: not written there; ``step_dying`` slows it down

    def _lock_y(self) -> int | None:
        """LV-30: the ``Lock``'s camera y (hero state ``0x40``), or ``None``."""
        fin = self.entities.finale
        return None if fin is None else fin.lock_y

    def _forced_scroll(self) -> bool:
        """LV-30: a running ``ForceScrolling`` owns cam.x (hero state ``0x20``)."""
        fin = self.entities.finale
        return fin is not None and fin.scrolling

    def start_crush_death(self) -> None:
        """``ForceScrolling``'s crush (``0x41C3xx``, §2.62.c): the pit's death with vy -5.0."""
        self._begin_plain_death(CRUSH_VY)

    def _check_drown(self) -> None:
        """FL107 (§2.50.a, ``0x41011A``-``0x4101AF`` [V]): the water state's own death branch.

        With the water state set the test is ``floor(feet) - camera top > 240 + 30`` and has no
        ``vy`` condition.  Skipped unless the transition counter is 0 and a life is left; then the
        helmet is gone (none is thrown), a life is lost (the last one ends in game over) and the
        counter is set to -64 at once.  No death timer, hurt timer, hop, ``OHNO``, burst or hidden
        flag: the hero stays in ``DROW`` and keeps sinking while ``step_exit_run`` runs the 64-tick
        dissolve and the rebuild; the water state is only cleared by that rebuild.
        """
        if (
            self.complete
            or self.hurt_immune
            or self.game_over
            or self.transition != 0
            or self.lives <= 0
            or _feet(self.player)[1] - self.camera.cam_y <= WATER_PIT_BELOW_VIEW
        ):
            return
        self.helmet = False  # 0x52C570 := 0; no 0x42E850, no helmet flies off
        self._take_life(" (drowned)")
        self.drowned = True  # the black-out is this branch's, not a pit death's
        if self.lives <= 0:
            self.game_over = True
            self.events.append(f"game over at tick {self.tick_count}")
            self.emit_sound(SND_JINGLE_GAMEOVER, None)  # 0x427940(2), §2.34.f
        else:
            self.transition = -TRANSITION_TICKS  # 0x4101A5


def _placement_entities(level: Level) -> dict[str, list]:
    """The :class:`Entities` lists created from placements: level start and rebuild."""
    return {
        "enemies": new_enemies(level),
        "pots": new_pots(level),
        "generators": new_generators(level),
        "ropes": new_ropes(level),
        "jumppads": new_jumppads(level),
        "megas": new_megas(level),
        "vissekops": new_vissekops(level),
        "ballons": new_ballons(level),
        "loose_trees": new_loose_trees(level),
        "falling_trees": new_falling_trees(level),
        "seesaws": new_seesaws(level),
        "kippfelsen": new_kippfelsen(level),
        "turms": new_turms(level),
        "clocks": new_clocks(level),
        "timers": new_timers(level),
        "flashes": new_flashes(level),
        "tumbles": new_tumbles(level),
        "blowfish": new_blowfish(level),
        "boots": new_boots(level),
        "tonnetjes": new_tonnetjes(level),
        "magic_boxes": new_magic_boxes(level),
        "bubble_spawners": new_bubble_spawners(level),
        "rising_bubbles": [],
        "bubble_puffs": [],
        "swings": new_swings(level),
        "spikes": new_spikes(level),
        "bridges": new_bridges(level),
        "flowers": new_flowers(level),
        "finale": new_finale(level),  # LV-30: Lock + ForceScrolling (§2.62)
        "airship": new_airship(level),  # LV-31: the Airship (§2.63)
        "barrels": new_barrels(level),
        "boulders": new_boulders(level),
        "finishes": new_finishes(level),
        "water": new_water(level),
        "moneybags": new_moneybags(level),
        "thieves": new_thieves(level),  # FL50
        "lorocks": new_lorocks(level),
    }


def _plane_entities(
    level: Level, exits: list[Exit] | None = None, revives: list[Revive] | None = None
) -> Entities:
    """The entities a level start creates for the plane ``level`` is the playfield of."""
    if exits is None:
        exits = [Exit(px_x // CELL_PX, px_y // CELL_PX, px_y=px_y) for px_x, px_y in level.exits]
    if revives is None:
        revives = [Revive(px_x, px_y) for px_x, px_y in level.revives]
    return Entities(exits=list(exits), revives=list(revives), **_placement_entities(level))


def rebuild_report(state: GameState) -> str:
    """One ``respawn: rebuild`` line per level rebuild; empty without one."""
    return "\n".join(
        f"respawn: rebuild at tick {tick}, {recreated} entities re-created, "
        f"{cleared} children cleared, coins {coins} kept"
        for tick, recreated, cleared, coins in state.rebuilds
    )


def fit_view_w(level: Level, requested: int) -> int:
    """FL75 (B4): a widened view never exceeds the plane, so a narrow level shows no overhang.

    The original 320 is never narrowed (a plane under 320 px keeps the 320 view, as before), so
    this is ``min(requested, plane width)`` for every request above 320 on a plane of 320+.
    """
    return min(requested, max(level.width_px, 320))


def new_game_state(
    level: Level,
    *,
    spawn_x: float | None = None,
    spawn_y: float | None = None,
    exits: list[Exit] | None = None,
    revives: list[Revive] | None = None,
    seed: int = IDLE_DEFAULT_SEED,
    entry: bool = False,
    view_w: int = 320,
) -> GameState:
    """Build a fresh state from the level's ``GNMY`` placements (Q32 **[V]**).

    The defaults come from the playfield plane's placements, each resolved on
    the ``NMY`` record's four-byte name prefix (``docs/file-formats.md`` §2.5):
    the spawn is the ``Start`` placement's pixel position, the ``Moneybag`` placements become
    :class:`~lomax_modern.engine.moneybag.Moneybag` entities and the exits are the ``Exit`` placements, each
    converted to its ``CELL_PX`` map cell.  A level without a ``Start``
    placement falls back to the first passable cell, and one without
    ``Moneybag``/``Exit`` placements yields empty entity lists, so a synthetic
    level with no ``NMY``/``GNMY`` data still runs.  Any of the four may be
    overridden explicitly by the caller.

    ``entry`` builds the FL30 level-entry state (§2.20) when the level has a ``Start``: the hero
    is frozen in the trapdoor and drops after 240 ticks.  The default keeps the legacy start.

    ``view_w`` is the *requested* logic view width; the state's ``view_w`` is that capped at the
    plane width (:func:`fit_view_w`).  320 reproduces the original.
    """
    fresh_entry = False
    if spawn_x is None or spawn_y is None:
        fresh_entry = True
        spawn = level.spawn
        if spawn is not None:
            sx, sy = spawn
            if spawn_x is None and spawn_y is None:
                # §2.10.c [V] 0x42AC22-0x42AC3E: the placement is 40 px below the
                # feet origin (bottom centre); the box is centred on the feet [H].
                spawn_x = sx - Player.width / 2
                spawn_y = sy - START_FEET_OFFSET_Y - Player.height
            else:
                spawn_x = spawn_x if spawn_x is not None else float(sx)
                spawn_y = spawn_y if spawn_y is not None else float(sy)
        else:
            sx, sy = first_passable_cell(level)
            spawn_x = spawn_x if spawn_x is not None else sx * CELL_PX
            spawn_y = spawn_y if spawn_y is not None else sy * CELL_PX
    player = Player(x=float(spawn_x), y=float(spawn_y))
    if fresh_entry:
        player.jump_straight = JUMP_STRAIGHT_AT_LEVEL_START  # 0x42AC3B, [V]
    state = GameState(
        level=level,
        player=player,
        entities=_plane_entities(level, exits, revives),
        initial_spawn=(player.x, player.y),
        initial_jump_straight=player.jump_straight,
        rand=default_random_bits(seed),
        view_w=fit_view_w(level, view_w),
        requested_view_w=view_w,
    )
    if entry and fresh_entry and level.spawn is not None:
        init_entry(state)
    return state


def first_passable_cell(level: Level) -> tuple[int, int]:
    """The first cell (row-major) whose collision byte is zero."""
    for cell_y in range(level.plane.height_cells):
        for cell_x in range(level.plane.width_cells):
            if level.passable(cell_x, cell_y):
                return cell_x, cell_y
    raise ValueError("level has no passable cell")


def _listed(value):
    """The nested tuples of a :class:`Snapshot` as the JSON lists :func:`_tupled` reads back."""
    if isinstance(value, (list, tuple)):
        return [_listed(v) for v in value]
    return value


def _tupled(value):
    """A JSON list of lists back to the nested tuples a :class:`Snapshot` holds."""
    if isinstance(value, (list, tuple)):
        return tuple(_tupled(v) for v in value)
    return value


@dataclass(frozen=True)
class Snapshot:
    """A serialisable save state.

    Captures the level identity (name + playfield plane) and the mutable
    simulation state.  :meth:`to_dict` / :meth:`from_dict` round-trip to plain
    JSON types so persistence can land in the input card without re-designing
    the state model.  The idle cycle's counter, threshold and played clip are
    captured; the random *stream* is not (the original's RNG is not per-player
    either) [H].
    """

    world: str
    playfield: int
    tick: int
    complete: bool
    x: float
    y: float
    vx: float
    vy: float
    on_ground: bool
    idle_counter: int = 0
    idle_threshold: int = IDLE_START_THRESHOLD
    idle_clip_tag: str = ""
    idle_frame: int = 0
    idle_phase: int = 0
    jump_hold: int = JUMP_HOLD_RELEASED
    lives: int = STARTING_LIVES
    coins: int = 0
    game_over: bool = False
    touched_revive: int | None = None
    #: FL81: every touched Revive index (sorted); ``()`` in old saves.
    touched_revives: tuple[int, ...] = ()
    #: Camera 16.16 y and speed; ``None`` (old saves) snaps on restore.
    cam_y_fp: int | None = None
    cam_speed_fp: int = 0
    #: One flat int tuple per Henchlemming (``enemies.ENEMY_TUPLE_FIELDS`` order,
    #: bools as 0/1); ``()`` = the initial, all-unspawned enemies (old saves).  The
    #: living enemy draws no random number (§2.13.h), so no random state is saved.
    enemies: tuple[tuple[int, ...], ...] = ()
    #: FL15 contact state; defaults let old saves load.
    helmet: bool = False
    hurt_timer: int = 0
    death_timer: int = 0
    hurt_clip: str = ""
    hurt_phase: int = 0
    knockback_vx: float = 0.0
    hurt_by: int = -1
    blink_frames: int = 0
    #: FL15b SPIN: ``"spin"`` while active, else ``""``; air flag, ground counter,
    #: loop position (1/256 pose); ``attack_cooldown`` is always 0 [V] (no timer);
    #: ``prev_jump`` is the jump-edge memory.  Defaults let old saves load.
    attack: str = ""
    attack_air: bool = False
    attack_ground: int = 0
    attack_phase: int = 0
    attack_cooldown: int = 0
    prev_jump: bool = False
    #: FL15c: helmet flags/counters, the throw state and the projectile (a dict, see
    #: ``Projectile.to_dict``); defaults let old saves load.
    helmet_flying: bool = False
    spare_helmet: bool = False
    weapon_select: int = 1
    weapon_counts: tuple[int, ...] = (0, 0, 0, 0, 0, 0)
    throw_active: bool = False
    throw_clip: str = ""
    throw_phase: int = 0
    throw_released: bool = False
    prev_throw: bool = False
    #: FL41 (§2.26): the floor latch, the TUMB clip position and the post-roll DIZZ counters.
    floor_kind: int = 0
    floor_mirror: bool = False
    tumb_phase: int = 0
    edge_spent: bool = False  # FL56
    edge_shown: bool = False
    edge_frame: int = 0
    edge_phase: int = 0
    push_shown: bool = False  # FL97
    push_phase: int = 0
    push_tree: int = -1  # FL102
    dizzy_ticks: int = 0
    dizzy_loops: int = 0
    dizzy_phase: int = 0
    projectile: dict | None = None
    #: FL15d: killed Henchlemming indices, Generator-spawned placement indices, fired
    #: Generators (placement indices), per-pot ``(exists, state, timer)``, freed-lemming
    #: counter, bonus flag, flash timer.
    killed: tuple[int, ...] = ()
    generated: tuple[int, ...] = ()
    generators_fired: tuple[int, ...] = ()
    pots: tuple[tuple[int, ...], ...] = ()
    freed_lemmings: int = 0
    bonus_flag: bool = False
    flash_timer: int = 0
    #: FL17 rope: facing (+1/-1), held rope index (-1 none), per-rope re-grab delays, the
    #: rope clip and its pose index, 1/256-pose position and signed rate.  Defaults let old
    #: saves load.
    facing: int = 1
    rope: int = -1
    rope_delays: tuple[int, ...] = ()
    rope_clip: str = ""
    rope_frame: int = 0
    rope_phase: int = 0
    rope_rate: int = 0
    #: FL18 jumppad: the pad flag (state 0x400), the pad the hero rode last tick (-1 none) and
    #: per pad ``(pos, animating, armed, touch tick, launch tick, apex y, tracking, touches,
    #: launches)``.  Defaults let old saves load.
    on_pad: bool = False
    pad_platform: int = -1
    jumppads: tuple[tuple[int, ...], ...] = ()
    #: S0-05: per ``Mega`` platform ``(spawned, released, x16, y16, vx16, vy16, phase x, phase y,
    #: running, wobble counter, ride ticks)`` and the object pass' ``(rider index, previous
    #: surface, best surface)``.  Defaults let old saves load.
    megas: tuple[tuple[int, ...], ...] = ()
    #: S0-11: per ``Vissekop`` its fields and children (:func:`vissekop.capture_vissekops`).
    vissekops: tuple[tuple, ...] = ()
    #: S0-13: per ``Ball`` spawner its fields and entities (:func:`ballon.capture_ballons`) and the
    #: two random streams; defaults let old saves load.
    ballons: tuple[tuple, ...] = ()
    ballon_rngs: tuple[int, ...] = ()
    support: tuple[int, ...] = ()
    #: S0-07: per ``Loose tree`` ``(spawned, s, t8c, ride ticks)``, per ``Falling tree``
    #: ``(spawned, angle, vel, done, t94, fallen, clip, ride ticks)`` and the shake counter.
    #: Defaults let old saves load.
    loose_trees: tuple[tuple[int, ...], ...] = ()
    falling_trees: tuple[tuple[int, ...], ...] = ()
    shake: int = 0
    shake_y: int = 0  # FL97: the stored vertical offset 0x59E798 (default: old saves load)
    #: S0-08: per ``Seesaw tree`` ``(spawned, s, vel, tgt, t8c, t90, ride ticks)``.  Default lets
    #: old saves load.
    seesaws: tuple[tuple[int, ...], ...] = ()
    #: LV-04: per ``Kippfelsen`` its fields and droplets (:func:`kippfelsen.capture_kippfelsen`),
    #: per ``Turm`` ``(spawned, y)``, per ``Tumble`` ``(spawned, triggered, spent, y, window,
    #: rates x3, rotation words x3)``.  Defaults let old saves load.
    kippfelsen: tuple[tuple, ...] = ()
    turms: tuple[tuple[int, ...], ...] = ()
    tumbles: tuple[tuple[int, ...], ...] = ()
    #: LV-16: per ``Clock`` ``(spawned,)``.  The default lets old saves load.
    clocks: tuple[tuple[int, ...], ...] = ()
    #: BON-B3a: per ``Timer`` its ticks left, and the time-out tick.  Defaults let old saves load.
    timers: tuple[tuple[int, ...], ...] = ()
    timed_out_tick: int = -1
    bonus_pit_tick: int = -1
    #: LV-06: per ``Blowfish`` its fields (:func:`blowfish.capture_blowfish`), per ``Boot`` its
    #: fields and children (:func:`boot.capture_boots`).  Defaults let old saves load.
    blowfish: tuple[tuple[int, ...], ...] = ()
    boots: tuple[tuple, ...] = ()
    #: LV-06: per ``Tonnetje`` its fields and droplets (:func:`tonnetje.capture_tonnetjes`).
    tonnetjes: tuple[tuple, ...] = ()
    #: LV-23: per ``Magic box`` its fields (:func:`magicbox.capture_magic_boxes`); additive.
    magic_boxes: tuple[tuple[int, ...], ...] = ()
    #: LV-24: per ``Bubble`` spawner its fields and the bubbles it made
    #: (:func:`risingbubble.capture_rising_bubbles`); additive.
    bubble_spawners: tuple[tuple[int, ...], ...] = ()
    rising_bubbles: tuple[tuple[int, ...], ...] = ()
    #: LV-08: per ``Swing`` its fields (:func:`swing.capture_swings`); a ``Spikes`` strip has no
    #: state.  Defaults let old saves load.
    swings: tuple[tuple[int, ...], ...] = ()
    #: LV-13: the running ``Bridge`` crossing ``(plane, c, d, tween, base, cam_offset, phase)``
    #: (``()`` = none) and the previous raw Up / Down.  Defaults let old saves load.
    crossing: tuple[int, ...] = ()
    #: :attr:`GameState.zoom_offset`; ``None`` = the rest value of the hero's plane.
    zoom_offset: int | None = None
    prev_up_raw: bool = False
    prev_down_raw: bool = False
    #: LV-09: per ``Flower`` its fields (:func:`flower.capture_flowers`).  Defaults let old saves load.
    flowers: tuple[tuple[int, ...], ...] = ()
    #: LV-30: per ``ForceScrolling`` (spawned, speed, accumulator, ticks); ``()`` = none.
    finale: tuple[tuple[int, ...], ...] = ()
    #: LV-31: the Airship (:func:`airship.capture_airship`); ``()`` = none.  Defaults let old saves load.
    airship: tuple = ()
    #: LV-14a: per ``Barrel`` :func:`barrel.barrel_to_tuple`.  Defaults let old saves load.
    barrels: tuple[tuple, ...] = ()
    #: LV-14b: per ``Boulders`` :func:`boulders.boulders_to_tuple`.  Defaults let old saves load.
    boulders: tuple[tuple, ...] = ()
    #: S0-10: per ``Finish`` lift ``(launched, launch tick, banner tick, banner ttl, dissolving,
    #: end tick, bob, transition)`` and the section-end flag.  Defaults let old saves load.
    finishes: tuple[tuple[int, ...], ...] = ()
    section_end: bool = False
    #: S0-18: the open wheel ``(cx, cy, radius, angle, turn, saved_pos)`` (``()`` = closed), the
    #: hero's ``WAHL`` position and the previous raw ``Select``.  Defaults let old saves load.
    wheel: tuple[int, ...] = ()
    wheel_phase: int = 0
    prev_select_raw: bool = False
    #: S0-20 (§2.45): ``BUI1``'s state bit, clip flag, position word and last "finished"; the
    #: previous raw weapon key.  Defaults let old saves load.
    bui1_active: bool = False
    bui1_tag: bool = False
    bui1_pos: int = 0
    bui1_fin: bool = False
    prev_weapon_raw: bool = False
    #: LV-21 (§2.60): the hook's state (:func:`hook.capture_hook`).  Default lets old saves load.
    hook: dict = field(default_factory=dict)
    #: S0-10b: the ``Water`` entity and the hero's breath / lock (:func:`water.capture_water`).
    #: Default lets old saves load.
    water: dict = field(default_factory=dict)
    #: FL19: per bag ``(state, x16, y16, vx16, vy16, angle, velocity, target, anim, bursts,
    #: released, rng, hit tick, landing ticks)``, per live coin ``(x16, y16, vx16, vy16, delay)``
    #: and the coin counter's sources.  Defaults let old saves load.
    moneybags: tuple[tuple, ...] = ()
    coins_live: tuple[tuple[int, ...], ...] = ()
    coin_sources: dict = field(default_factory=dict)
    #: FL50: per Thief its ``thief.STATE_FIELDS``, and the event lines.
    thieves: tuple[tuple, ...] = ()
    thief_log: tuple[str, ...] = ()
    #: FL55 (§2.32): per live coin and per fading trail ``(x, y, ((x16, y16, age), ...))``,
    #: and the report counters.  Defaults let old saves load (fresh trails).
    coin_trails: tuple[tuple, ...] = ()
    fading_trails: tuple[tuple, ...] = ()
    trail_spawns: int = 0
    trail_first_tick: int = -1
    item_trail_spawns: int = 0
    #: FL29: the ambient critters (:func:`critters.capture_critters`); empty loads as fresh.
    critters: dict = field(default_factory=dict)
    #: FL36: the freed lemmings (:func:`lemming.capture_freed`) and their stream/corpses/sparkles.
    freed: tuple[tuple, ...] = ()
    lemming_fx: dict = field(default_factory=dict)
    #: FL28: per Lorock the flat tuple of :func:`lorock.capture_lorocks`.  Defaults let old saves load.
    lorocks: tuple[tuple, ...] = ()
    #: FL30: the :class:`~lomax_modern.engine.entry.EntryState` fields (``None`` = no entry).
    entry: dict | None = None
    #: FL35 (§2.22): the burst (:func:`confetti.capture_burst`), the confetti stream state,
    #: the hero's hidden flag and the report ticks.  Defaults let old saves load.
    death_burst: dict | None = None
    confetti_rng: int = CONFETTI_SEED
    hidden: bool = False
    burst_tick: int = -1
    hidden_tick: int = -1
    #: FL31: the armed sound retrigger locks, sorted ``(id, ticks left)`` pairs.
    sound_locks: tuple[tuple[int, int], ...] = ()
    #: FL38 (§2.24): per pot the hop tuple and the live lids (:func:`pot_hop.capture_pot_hops`).
    pot_hops: tuple[tuple[int, ...], ...] = ()
    lids: tuple[tuple[int, ...], ...] = ()
    #: FL40 (§2.25): the ROCK bursts, their stream and tick, and the flying pot items.
    rock_bursts: tuple = ()
    rock_rng: int = ROCK_SEED
    rock_tick: int = -1
    pot_items: tuple[tuple[int, ...], ...] = ()
    #: FL47 (§2.29): the shatter debris, its stream, tick, coin flag and the pots' hit vx.
    boom_bursts: tuple = ()
    #: S0-20 (§2.45): the bubbles and the pieces of their pops.
    bubbles: tuple = ()
    bubble_bursts: tuple = ()
    boom_rng: int = BOOM_SEED
    boom_tick: int = -1
    boom_coined: bool = False
    pot_hit_vx: tuple[int, ...] = ()
    #: FL49 (§2.31.c): ``gnmy`` indices of the pots whose persistent bit is set.
    pot_persist: tuple[int, ...] = ()
    #: LV-13a: the hero's plane and the respawn plane (``None`` in a one-plane level), and
    #: ``(plane, sub-snapshot dict)`` per dormant plane; ``playfield`` stays the home plane.
    plane: int | None = None
    respawn_plane: int | None = None
    planes: tuple[tuple[int, dict], ...] = ()

    def to_dict(self) -> dict:
        data = {
            "world": self.world,
            "playfield": self.playfield,
            "tick": self.tick,
            "complete": self.complete,
            "x": self.x,
            "y": self.y,
            "vx": self.vx,
            "vy": self.vy,
            "on_ground": self.on_ground,
            "idle_counter": self.idle_counter,
            "idle_threshold": self.idle_threshold,
            "idle_clip_tag": self.idle_clip_tag,
            "idle_frame": self.idle_frame,
            "idle_phase": self.idle_phase,
            "jump_hold": self.jump_hold,
            "lives": self.lives,
            "coins": self.coins,
            "game_over": self.game_over,
            "touched_revive": self.touched_revive,
            "touched_revives": list(self.touched_revives),
            "cam_y_fp": self.cam_y_fp,
            "cam_speed_fp": self.cam_speed_fp,
            "enemies": [list(e) for e in self.enemies],
            "helmet": self.helmet,
            "hurt_timer": self.hurt_timer,
            "death_timer": self.death_timer,
            "hurt_clip": self.hurt_clip,
            "hurt_phase": self.hurt_phase,
            "knockback_vx": self.knockback_vx,
            "hurt_by": self.hurt_by,
            "blink_frames": self.blink_frames,
            "attack": self.attack,
            "attack_air": self.attack_air,
            "attack_ground": self.attack_ground,
            "attack_phase": self.attack_phase,
            "attack_cooldown": self.attack_cooldown,
            "prev_jump": self.prev_jump,
            "helmet_flying": self.helmet_flying,
            "spare_helmet": self.spare_helmet,
            "weapon_select": self.weapon_select,
            "weapon_counts": list(self.weapon_counts),
            "throw_active": self.throw_active,
            "throw_clip": self.throw_clip,
            "throw_phase": self.throw_phase,
            "throw_released": self.throw_released,
            "prev_throw": self.prev_throw,
            "floor_kind": self.floor_kind,
            "floor_mirror": self.floor_mirror,
            "tumb_phase": self.tumb_phase,
            "edge_spent": self.edge_spent,
            "edge_shown": self.edge_shown,
            "edge_frame": self.edge_frame,
            "edge_phase": self.edge_phase,
            "push_shown": self.push_shown,
            "push_phase": self.push_phase,
            "push_tree": self.push_tree,
            "dizzy_ticks": self.dizzy_ticks,
            "dizzy_loops": self.dizzy_loops,
            "dizzy_phase": self.dizzy_phase,
            "projectile": self.projectile,
            "killed": list(self.killed),
            "generated": list(self.generated),
            "generators_fired": list(self.generators_fired),
            "pots": [list(p) for p in self.pots],
            "freed_lemmings": self.freed_lemmings,
            "bonus_flag": self.bonus_flag,
            "flash_timer": self.flash_timer,
            "facing": self.facing,
            "rope": self.rope,
            "rope_delays": list(self.rope_delays),
            "rope_clip": self.rope_clip,
            "rope_frame": self.rope_frame,
            "rope_phase": self.rope_phase,
            "rope_rate": self.rope_rate,
            "on_pad": self.on_pad,
            "pad_platform": self.pad_platform,
            "jumppads": [list(p) for p in self.jumppads],
            "megas": [list(m) for m in self.megas],
            "vissekops": [list(v) for v in self.vissekops],
            "ballons": [list(v) for v in self.ballons],
            "ballon_rngs": list(self.ballon_rngs),
            "support": list(self.support),
            "loose_trees": [list(t) for t in self.loose_trees],
            "falling_trees": [list(t) for t in self.falling_trees],
            "shake": self.shake,
            "shake_y": self.shake_y,
            "seesaws": [list(t) for t in self.seesaws],
            "kippfelsen": [[*k[:14], [list(c) for c in k[14]]] for k in self.kippfelsen],
            "turms": [list(t) for t in self.turms],
            "tumbles": [list(t) for t in self.tumbles],
            "clocks": [list(t) for t in self.clocks],
            **({"timers": [list(t) for t in self.timers]} if self.timers else {}),
            **({"timed_out_tick": self.timed_out_tick} if self.timed_out_tick >= 0 else {}),
            **({"bonus_pit_tick": self.bonus_pit_tick} if self.bonus_pit_tick >= 0 else {}),
            "blowfish": [list(t) for t in self.blowfish],
            "boots": [
                [*b[:12], [list(c) for c in b[12]], [list(c) for c in b[13]]]
                for b in self.boots
            ],
            "tonnetjes": [[*b[:14], [list(c) for c in b[14]]] for b in self.tonnetjes],
            **({"magic_boxes": [list(b) for b in self.magic_boxes]} if self.magic_boxes else {}),
            **(
                {"bubble_spawners": [list(b) for b in self.bubble_spawners]}
                if self.bubble_spawners
                else {}
            ),
            **(
                {"rising_bubbles": [list(b) for b in self.rising_bubbles]}
                if self.rising_bubbles
                else {}
            ),
            "swings": [list(t) for t in self.swings],
            **({"crossing": list(self.crossing)} if self.crossing else {}),
            **({"zoom_offset": self.zoom_offset} if self.zoom_offset is not None else {}),
            **({"prev_up_raw": True} if self.prev_up_raw else {}),
            **({"prev_down_raw": True} if self.prev_down_raw else {}),
            "flowers": [list(t) for t in self.flowers],
            **({"finale": [list(t) for t in self.finale]} if self.finale else {}),
            **({"airship": _listed(self.airship)} if self.airship else {}),
            **({"barrels": [list(t) for t in self.barrels]} if self.barrels else {}),
            **({"boulders": [list(t) for t in self.boulders]} if self.boulders else {}),
            "finishes": [list(t) for t in self.finishes],
            "section_end": self.section_end,
            "wheel": list(self.wheel),
            "wheel_phase": self.wheel_phase,
            "prev_select_raw": self.prev_select_raw,
            "bui1_active": self.bui1_active,
            "bui1_tag": self.bui1_tag,
            "bui1_pos": self.bui1_pos,
            "bui1_fin": self.bui1_fin,
            "hook": self.hook,
            "prev_weapon_raw": self.prev_weapon_raw,
            "water": self.water,
            "moneybags": [[*b[:13], list(b[13])] for b in self.moneybags],
            "critters": self.critters,
            "freed": [list(f) for f in self.freed],
            "lemming_fx": self.lemming_fx,
            "coins_live": [list(c) for c in self.coins_live],
            "coin_sources": dict(self.coin_sources),
            "thieves": [list(t) for t in self.thieves],
            "thief_log": list(self.thief_log),
            "coin_trails": [[x, y, [list(p) for p in ps]] for x, y, ps in self.coin_trails],
            "fading_trails": [
                [x, y, [list(p) for p in ps]] for x, y, ps in self.fading_trails
            ],
            "trail_spawns": self.trail_spawns,
            "trail_first_tick": self.trail_first_tick,
            "item_trail_spawns": self.item_trail_spawns,
            "lorocks": [list(lorock) for lorock in self.lorocks],
            "entry": self.entry,
            "death_burst": self.death_burst,
            "confetti_rng": self.confetti_rng,
            "hidden": self.hidden,
            "burst_tick": self.burst_tick,
            "hidden_tick": self.hidden_tick,
            "sound_locks": [list(pair) for pair in self.sound_locks],
            "pot_hops": [list(h) for h in self.pot_hops],
            "lids": [list(lid) for lid in self.lids],
            "rock_bursts": [
                [line, age, [list(p) for p in parts]] for line, age, parts in self.rock_bursts
            ],
            "rock_rng": self.rock_rng,
            "rock_tick": self.rock_tick,
            "pot_items": [list(i) for i in self.pot_items],
            "boom_bursts": [[list(p) for p in pieces] for pieces in self.boom_bursts],
            "bubbles": [list(b) for b in self.bubbles],
            "bubble_bursts": [[list(p) for p in pieces] for pieces in self.bubble_bursts],
            "boom_rng": self.boom_rng,
            "boom_tick": self.boom_tick,
            "boom_coined": self.boom_coined,
            "pot_hit_vx": list(self.pot_hit_vx),
            "pot_persist": list(self.pot_persist),
        }
        if self.plane is not None:
            data["plane"] = self.plane
            data["respawn_plane"] = self.respawn_plane
            data["planes"] = [[n, sub] for n, sub in self.planes]
        return data

    @classmethod
    def from_dict(cls, data: dict) -> Snapshot:
        return cls(
            world=data["world"],
            playfield=data["playfield"],
            tick=data["tick"],
            complete=data["complete"],
            x=data["x"],
            y=data["y"],
            vx=data["vx"],
            vy=data["vy"],
            on_ground=data["on_ground"],
            # Defaults so a snapshot written before AN6 still loads.
            idle_counter=data.get("idle_counter", 0),
            idle_threshold=data.get("idle_threshold", IDLE_START_THRESHOLD),
            idle_clip_tag=data.get("idle_clip_tag", ""),
            idle_frame=data.get("idle_frame", 0),
            idle_phase=data.get("idle_phase", 0),
            jump_hold=data.get("jump_hold", JUMP_HOLD_RELEASED),
            lives=data.get("lives", STARTING_LIVES),
            coins=data.get("coins", 0),
            game_over=data.get("game_over", False),
            touched_revive=data.get("touched_revive"),
            touched_revives=tuple(data.get("touched_revives", ())),
            cam_y_fp=data.get("cam_y_fp"),
            cam_speed_fp=data.get("cam_speed_fp", 0),
            enemies=tuple(tuple(e) for e in data.get("enemies", ())),
            helmet=data.get("helmet", False),
            hurt_timer=data.get("hurt_timer", 0),
            death_timer=data.get("death_timer", 0),
            hurt_clip=data.get("hurt_clip", ""),
            hurt_phase=data.get("hurt_phase", 0),
            knockback_vx=data.get("knockback_vx", 0.0),
            hurt_by=data.get("hurt_by", -1),
            blink_frames=data.get("blink_frames", 0),
            attack=data.get("attack", ""),
            attack_air=data.get("attack_air", False),
            attack_ground=data.get("attack_ground", 0),
            attack_phase=data.get("attack_phase", 0),
            attack_cooldown=data.get("attack_cooldown", 0),
            prev_jump=data.get("prev_jump", False),
            helmet_flying=data.get("helmet_flying", False),
            spare_helmet=data.get("spare_helmet", False),
            weapon_select=data.get("weapon_select", 1),
            weapon_counts=tuple(data.get("weapon_counts", (0,) * 6)),
            throw_active=data.get("throw_active", False),
            throw_clip=data.get("throw_clip", ""),
            throw_phase=data.get("throw_phase", 0),
            throw_released=data.get("throw_released", False),
            prev_throw=data.get("prev_throw", False),
            floor_kind=data.get("floor_kind", 0),
            floor_mirror=data.get("floor_mirror", False),
            tumb_phase=data.get("tumb_phase", 0),
            edge_spent=data.get("edge_spent", False),
            edge_shown=data.get("edge_shown", False),
            edge_frame=data.get("edge_frame", 0),
            edge_phase=data.get("edge_phase", 0),
            push_shown=data.get("push_shown", False),
            push_phase=data.get("push_phase", 0),
            push_tree=data.get("push_tree", -1),
            dizzy_ticks=data.get("dizzy_ticks", 0),
            dizzy_loops=data.get("dizzy_loops", 0),
            dizzy_phase=data.get("dizzy_phase", 0),
            projectile=data.get("projectile"),
            killed=tuple(data.get("killed", ())),
            generated=tuple(data.get("generated", ())),
            generators_fired=tuple(data.get("generators_fired", ())),
            pots=tuple(tuple(p) for p in data.get("pots", ())),
            freed_lemmings=data.get("freed_lemmings", 0),
            bonus_flag=data.get("bonus_flag", False),
            flash_timer=data.get("flash_timer", 0),
            facing=data.get("facing", 1),
            rope=data.get("rope", -1),
            rope_delays=tuple(data.get("rope_delays", ())),
            rope_clip=data.get("rope_clip", ""),
            rope_frame=data.get("rope_frame", 0),
            rope_phase=data.get("rope_phase", 0),
            rope_rate=data.get("rope_rate", 0),
            on_pad=data.get("on_pad", False),
            pad_platform=data.get("pad_platform", -1),
            jumppads=tuple(tuple(p) for p in data.get("jumppads", ())),
            megas=tuple(tuple(m) for m in data.get("megas", ())),
            vissekops=tuple(tuple(v) for v in data.get("vissekops", ())),
            ballons=_tupled(data.get("ballons", ())),
            ballon_rngs=tuple(data.get("ballon_rngs", ())),
            support=tuple(data.get("support", ())),
            loose_trees=tuple(tuple(t) for t in data.get("loose_trees", ())),
            falling_trees=tuple(tuple(t) for t in data.get("falling_trees", ())),
            shake=data.get("shake", 0),
            shake_y=data.get("shake_y", 0),
            seesaws=tuple(tuple(t) for t in data.get("seesaws", ())),
            kippfelsen=tuple(
                (*k[:14], tuple(tuple(c) for c in k[14])) for k in data.get("kippfelsen", ())
            ),
            turms=tuple(tuple(t) for t in data.get("turms", ())),
            tumbles=tuple(tuple(t) for t in data.get("tumbles", ())),
            clocks=tuple(tuple(t) for t in data.get("clocks", ())),
            timers=tuple(tuple(t) for t in data.get("timers", ())),
            timed_out_tick=data.get("timed_out_tick", -1),
            bonus_pit_tick=data.get("bonus_pit_tick", -1),
            blowfish=tuple(tuple(t) for t in data.get("blowfish", ())),
            boots=tuple(
                (
                    *b[:12],
                    tuple(tuple(c) for c in b[12]),
                    tuple(tuple(c) for c in b[13]),
                )
                for b in data.get("boots", ())
            ),
            tonnetjes=tuple(
                (*b[:14], tuple(tuple(c) for c in b[14])) for b in data.get("tonnetjes", ())
            ),
            magic_boxes=tuple(tuple(b) for b in data.get("magic_boxes", ())),
            bubble_spawners=tuple(tuple(b) for b in data.get("bubble_spawners", ())),
            rising_bubbles=tuple(tuple(b) for b in data.get("rising_bubbles", ())),
            swings=tuple(tuple(t) for t in data.get("swings", ())),
            crossing=tuple(data.get("crossing", ())),
            zoom_offset=data.get("zoom_offset"),
            prev_up_raw=data.get("prev_up_raw", False),
            prev_down_raw=data.get("prev_down_raw", False),
            flowers=tuple(tuple(t) for t in data.get("flowers", ())),
            finale=_tupled(data.get("finale", ())),
            airship=_tupled(data.get("airship", ())),
            barrels=_tupled(data.get("barrels", ())),
            boulders=_tupled(data.get("boulders", ())),
            finishes=tuple(tuple(t) for t in data.get("finishes", ())),
            section_end=data.get("section_end", False),
            wheel=tuple(data.get("wheel", ())),
            wheel_phase=data.get("wheel_phase", 0),
            prev_select_raw=data.get("prev_select_raw", False),
            bui1_active=data.get("bui1_active", False),
            bui1_tag=data.get("bui1_tag", False),
            bui1_pos=data.get("bui1_pos", 0),
            bui1_fin=data.get("bui1_fin", False),
            hook=dict(data.get("hook", {})),
            prev_weapon_raw=data.get("prev_weapon_raw", False),
            water=data.get("water", {}),
            moneybags=tuple((*b[:13], tuple(b[13])) for b in data.get("moneybags", ())),
            critters=data.get("critters", {}),
            freed=tuple(tuple(f) for f in data.get("freed", ())),
            lemming_fx=data.get("lemming_fx", {}),
            coins_live=tuple(tuple(c) for c in data.get("coins_live", ())),
            coin_sources=dict(data.get("coin_sources", {})),
            thieves=tuple(tuple(t) for t in data.get("thieves", ())),
            thief_log=tuple(data.get("thief_log", ())),
            coin_trails=_freeze_tuple(data.get("coin_trails", ())),
            fading_trails=_freeze_tuple(data.get("fading_trails", ())),
            trail_spawns=data.get("trail_spawns", 0),
            trail_first_tick=data.get("trail_first_tick", -1),
            item_trail_spawns=data.get("item_trail_spawns", 0),
            lorocks=_freeze_tuple(data.get("lorocks", ())),
            entry=data.get("entry"),
            death_burst=data.get("death_burst"),
            confetti_rng=data.get("confetti_rng", CONFETTI_SEED),
            hidden=data.get("hidden", False),
            burst_tick=data.get("burst_tick", -1),
            hidden_tick=data.get("hidden_tick", -1),
            sound_locks=tuple((int(i), int(n)) for i, n in data.get("sound_locks", ())),
            pot_hops=tuple(tuple(h) for h in data.get("pot_hops", ())),
            lids=tuple(tuple(lid) for lid in data.get("lids", ())),
            rock_bursts=tuple(
                (line, age, tuple(tuple(p) for p in parts))
                for line, age, parts in data.get("rock_bursts", ())
            ),
            rock_rng=data.get("rock_rng", ROCK_SEED),
            rock_tick=data.get("rock_tick", -1),
            pot_items=_freeze_tuple(data.get("pot_items", ())),
            boom_bursts=tuple(
                tuple(tuple(p) for p in pieces)
                for pieces in data.get("boom_bursts", ())
            ),
            bubbles=tuple(tuple(b) for b in data.get("bubbles", ())),
            bubble_bursts=tuple(
                tuple(tuple(p) for p in pieces) for pieces in data.get("bubble_bursts", ())
            ),
            boom_rng=data.get("boom_rng", BOOM_SEED),
            boom_tick=data.get("boom_tick", -1),
            boom_coined=data.get("boom_coined", False),
            pot_hit_vx=tuple(data.get("pot_hit_vx", ())),
            pot_persist=tuple(data.get("pot_persist", ())),
            plane=data.get("plane"),
            respawn_plane=data.get("respawn_plane"),
            planes=tuple((int(n), sub) for n, sub in data.get("planes", ())),
        )


def _freeze_tuple(value):
    """JSON lists back to nested tuples (snapshots of nested fields)."""
    if isinstance(value, (list, tuple)):
        return tuple(_freeze_tuple(v) for v in value)
    return value


def capture(state: GameState) -> Snapshot:
    """Snapshot the mutable parts of ``state``; a multi-plane level adds every dormant plane."""
    snapshot = _capture_plane(state)
    level = state.level
    if len(getattr(level, "hero_planes", ())) <= 1:
        return snapshot
    planes = []
    for plane in sorted(state.dormant):
        with state._in_plane(plane):
            planes.append((plane, _capture_plane(state).to_dict()))
    return replace(
        snapshot,
        playfield=level.home.playfield,
        plane=state.player.plane,
        respawn_plane=state.respawn_plane,
        planes=tuple(planes),
    )


def _capture_plane(state: GameState) -> Snapshot:
    return Snapshot(
        world=state.level.name,
        playfield=state.level.playfield,
        tick=state.tick_count,
        complete=state.complete,
        x=state.player.x,
        y=state.player.y,
        vx=state.player.vx,
        vy=state.player.vy,
        on_ground=state.player.on_ground,
        idle_counter=state.player.idle_counter,
        idle_threshold=state.player.idle_threshold,
        idle_clip_tag=state.player.idle_clip_tag,
        idle_frame=state.player.idle_frame,
        idle_phase=state.player.idle_phase,
        jump_hold=state.player.jump_hold,
        lives=state.lives,
        coins=state.coins,
        game_over=state.game_over,
        touched_revive=state.entities.touched_revive,
        touched_revives=tuple(sorted(state.entities.touched_revives)),
        cam_y_fp=state.camera.cam_y_fp,
        cam_speed_fp=state.camera.speed_fp,
        enemies=tuple(enemy_to_tuple(e) for e in state.entities.enemies),
        helmet=state.helmet,
        hurt_timer=state.hurt_timer,
        death_timer=state.death_timer,
        hurt_clip=state.player.hurt_clip,
        hurt_phase=state.player.hurt_phase,
        knockback_vx=state.player.knockback_vx,
        hurt_by=state.hurt_by,
        blink_frames=state.blink_frames,
        attack="spin"
        if state.player.spin_active
        else ("tumb" if state.player.tumb_active else ""),
        attack_air=state.player.spin_air,
        attack_ground=state.player.spin_ground,
        attack_phase=state.player.spin_phase,
        attack_cooldown=SPIN_COOLDOWN_TICKS,
        prev_jump=state.player.prev_jump,
        helmet_flying=state.helmet_flying,
        spare_helmet=state.spare_helmet,
        weapon_select=state.weapon_select,
        weapon_counts=tuple(state.weapon_counts),
        throw_active=state.player.throw_active,
        throw_clip=state.player.throw_clip,
        throw_phase=state.player.throw_phase,
        throw_released=state.player.throw_released,
        prev_throw=state.player.prev_throw,
        floor_kind=state.player.floor_kind,
        floor_mirror=state.player.floor_mirror,
        tumb_phase=state.player.tumb_phase,
        edge_spent=state.player.edge_spent,
        edge_shown=state.player.edge_shown,
        edge_frame=state.player.edge_frame,
        edge_phase=state.player.edge_phase,
        push_shown=state.player.push_shown,
        push_phase=state.player.push_phase,
        push_tree=state.player.push_tree,
        dizzy_ticks=state.player.dizzy_ticks,
        dizzy_loops=state.player.dizzy_loops,
        dizzy_phase=state.player.dizzy_phase,
        projectile=state.projectile.to_dict() if state.projectile else None,
        **capture_hits(state),
        **capture_ropes(state),
        **capture_jumppads(state),
        **capture_megas(state),
        **capture_vissekops(state),
        **capture_ballons(state),
        **capture_support(state),
        **capture_trees(state),
        **capture_seesaws(state),
        **capture_kippfelsen(state),
        **capture_towers(state),
        **capture_clocks(state),
        **capture_timers(state),
        bonus_pit_tick=state.bonus_pit_tick,
        **capture_blowfish(state),
        **capture_boots(state),
        **capture_tonnetjes(state),
        **capture_magic_boxes(state),
        **capture_rising_bubbles(state),
        **capture_swings(state),
        **capture_crossing(state),
        zoom_offset=None
        if state.zoom_offset == state.rest_zoom_offset()
        else state.zoom_offset,
        prev_up_raw=state.prev_up_raw,
        prev_down_raw=state.prev_down_raw,
        **capture_flowers(state),
        **capture_finale(state),
        **capture_airship(state),
        **capture_barrels(state),
        **capture_boulders(state),
        **capture_finishes(state),
        **capture_water(state),
        **capture_moneybags(state),
        **capture_critters(state),
        **capture_freed(state),
        **capture_lorocks(state),
        **capture_entry(state),
        **capture_burst(state),  # hotspot: FL35
        **capture_pot_hops(state),  # hotspot: FL38
        **capture_rocks(state),  # FL40
        **capture_booms(state),  # FL47
        **capture_bubbles(state),  # S0-20
        **capture_pot_items(state),
        **capture_thieves(state),  # FL50
        sound_locks=tuple(sorted(state.sound_locks.items())),
        wheel=()
        if state.wheel is None
        else (
            state.wheel.cx,
            state.wheel.cy,
            state.wheel.radius,
            state.wheel.angle,
            state.wheel.turn,
            state.wheel.saved_pos,
        ),
        wheel_phase=state.player.wheel_phase,
        prev_select_raw=state.prev_select_raw,
        bui1_active=state.player.bui1_active,
        bui1_tag=state.player.bui1_tag,
        bui1_pos=state.player.bui1_pos,
        bui1_fin=state.player.bui1_fin,
        hook=capture_hook(state.player),
        prev_weapon_raw=state.prev_weapon_raw,
    )


def restore(state: GameState, snapshot: Snapshot) -> None:
    """Overwrite ``state``'s mutable parts from a snapshot.

    ``snapshot.world``/``snapshot.playfield`` must match the loaded level; the
    caller is responsible for loading the right world before restoring.
    """
    level = state.level
    home = getattr(level, "home", level)
    if snapshot.world != level.name:
        raise ValueError(f"snapshot is for world {snapshot.world!r}, state is {level.name!r}")
    if snapshot.playfield != home.playfield:
        raise ValueError(f"snapshot is for plane {snapshot.playfield}, state is {home.playfield}")
    if len(getattr(level, "hero_planes", ())) > 1:
        target = snapshot.plane if snapshot.plane is not None else home.playfield
        saved = {plane for plane, _sub in snapshot.planes} | {target}
        for plane in (state.player.plane, *state.dormant):
            if plane not in saved:  # an old or partial save: that plane is as at a level start
                _reset_plane(state, plane)
        for plane, sub in snapshot.planes:
            with state._in_plane(plane):
                _restore_plane(state, Snapshot.from_dict(sub))
        state.enter_plane(target)
        state.respawn_plane = (
            snapshot.respawn_plane if snapshot.respawn_plane is not None else home.playfield
        )
    _restore_plane(state, snapshot)


def _reset_plane(state: GameState, plane: int) -> None:
    """Give ``plane`` the objects a level start creates for it, wherever they are held."""
    view = state.level.on_plane(plane)
    fresh = PlaneState(entities=_plane_entities(view), critters=new_critters(view))
    if plane == state.player.plane:
        for name in PLANE_FIELDS:
            setattr(state, name, getattr(fresh, name))
    else:
        state.dormant[plane] = fresh


def _restore_plane(state: GameState, snapshot: Snapshot) -> None:
    state.tick_count = snapshot.tick
    state.complete = snapshot.complete
    state.player.x = snapshot.x
    state.player.y = snapshot.y
    state.player.vx = snapshot.vx
    state.player.vy = snapshot.vy
    state.player.on_ground = snapshot.on_ground
    state.player.idle_counter = snapshot.idle_counter
    state.player.idle_threshold = snapshot.idle_threshold
    state.player.idle_clip_tag = snapshot.idle_clip_tag
    state.player.idle_frame = snapshot.idle_frame
    state.player.idle_phase = snapshot.idle_phase
    state.player.jump_hold = snapshot.jump_hold
    state.lives = snapshot.lives
    state.coins = snapshot.coins
    state.game_over = snapshot.game_over
    state.entities.touched_revive = snapshot.touched_revive
    state.entities.touched_revives = set(snapshot.touched_revives)
    if snapshot.touched_revive is not None:
        state.entities.touched_revives.add(snapshot.touched_revive)
    state.helmet = snapshot.helmet
    state.hurt_timer = snapshot.hurt_timer
    state.death_timer = snapshot.death_timer
    state.hurt_by = snapshot.hurt_by
    state.blink_frames = snapshot.blink_frames
    state.player.hurt_clip = snapshot.hurt_clip
    state.player.hurt_phase = snapshot.hurt_phase
    state.player.knockback_vx = snapshot.knockback_vx
    state.player.prev_jump = snapshot.prev_jump
    state.helmet_flying = snapshot.helmet_flying
    state.spare_helmet = snapshot.spare_helmet
    state.weapon_select = snapshot.weapon_select
    state.weapon_counts = list(snapshot.weapon_counts)
    state.projectile = (
        Projectile.from_dict(snapshot.projectile) if snapshot.projectile else None
    )
    state.player.prev_throw = snapshot.prev_throw
    state.player.cancel_throw()
    if snapshot.throw_active:
        state.player.throw_active = True
        state.player.throw_clip = snapshot.throw_clip
        state.player.throw_phase = snapshot.throw_phase
        state.player.throw_released = snapshot.throw_released
    state.player.cancel_spin()
    state.player.tumb_active = snapshot.attack == "tumb"
    state.player.floor_kind = snapshot.floor_kind
    state.player.floor_mirror = snapshot.floor_mirror
    state.player.tumb_phase = snapshot.tumb_phase
    state.player.edge_spent = snapshot.edge_spent
    state.player.edge_shown = snapshot.edge_shown
    state.player.edge_frame = snapshot.edge_frame
    state.player.edge_phase = snapshot.edge_phase
    state.player.push_shown = snapshot.push_shown
    state.player.push_phase = snapshot.push_phase
    state.player.push_tree = snapshot.push_tree
    state.player.dizzy_ticks = snapshot.dizzy_ticks
    state.player.dizzy_loops = snapshot.dizzy_loops
    state.player.dizzy_phase = snapshot.dizzy_phase
    if snapshot.attack == "spin":
        state.player.spin_air = snapshot.attack_air
        state.player.spin_ground = snapshot.attack_ground
        state.player.spin_phase = snapshot.attack_phase
    state.camera = CameraRig.snap(state.level, state.player, state.view_w)
    if snapshot.cam_y_fp is not None:
        state.camera.cam_y_fp = snapshot.cam_y_fp
        state.camera.speed_fp = snapshot.cam_speed_fp
    fresh = new_enemies(state.level)
    if len(snapshot.enemies) == len(fresh):
        for enemy, data in zip(fresh, snapshot.enemies):
            apply_tuple(enemy, data)
    state.entities.enemies = fresh
    restore_hits(state, snapshot)
    restore_ropes(state, snapshot)
    restore_jumppads(state, snapshot)
    restore_megas(state, snapshot)
    restore_bubbles(state, snapshot)  # before restore_support: the rider index counts them
    restore_vissekops(state, snapshot)
    restore_ballons(state, snapshot)
    restore_trees(state, snapshot)
    restore_seesaws(state, snapshot)
    restore_kippfelsen(state, snapshot)
    restore_towers(state, snapshot)
    restore_clocks(state, snapshot)
    restore_timers(state, snapshot)
    state.bonus_pit_tick = snapshot.bonus_pit_tick
    state.landing_coins.coins = []  # BON-B3c: not saved; a restored run has none in flight
    state.entities.flashes = new_flashes(state.level)  # likewise: made again by the window
    restore_blowfish(state, snapshot)
    restore_boots(state, snapshot)
    restore_tonnetjes(state, snapshot)
    restore_magic_boxes(state, snapshot)
    restore_rising_bubbles(state, snapshot)
    restore_swings(state, snapshot)
    restore_flowers(state, snapshot)
    restore_finale(state, snapshot)
    restore_airship(state, snapshot)
    restore_barrels(state, snapshot)
    restore_boulders(state, snapshot)
    restore_finishes(state, snapshot)
    restore_water(state, snapshot)
    restore_support(state, snapshot.support)
    restore_moneybags(state, snapshot)
    restore_critters(state, snapshot)
    restore_freed(state, snapshot)
    restore_lorocks(state, snapshot)
    restore_entry(state, snapshot)
    restore_burst(state, snapshot)  # hotspot: FL35
    restore_pot_hops(state, snapshot)  # hotspot: FL38
    restore_rocks(state, snapshot)  # FL40
    restore_booms(state, snapshot)  # FL47: after restore_hits (pots)
    restore_pot_items(state, snapshot)
    restore_thieves(state, snapshot)  # FL50
    state.sound_locks = dict(snapshot.sound_locks)
    state.prev_select_raw = snapshot.prev_select_raw
    state.prev_weapon_raw = snapshot.prev_weapon_raw
    state.prev_up_raw = snapshot.prev_up_raw
    state.prev_down_raw = snapshot.prev_down_raw
    restore_crossing(state, snapshot)
    state.zoom_offset = (
        state.rest_zoom_offset() if snapshot.zoom_offset is None else snapshot.zoom_offset
    )
    state.player.bui1_active = snapshot.bui1_active
    state.player.bui1_tag = snapshot.bui1_tag
    state.player.bui1_pos = snapshot.bui1_pos
    state.player.bui1_fin = snapshot.bui1_fin
    restore_hook(state, snapshot.hook)  # after the megas: the target is one of them
    state.player.wheel_phase = snapshot.wheel_phase
    state.player.wheel_shown = bool(snapshot.wheel)
    if snapshot.wheel and state._wheel_sine() is not None:
        cx, cy, radius, angle, turn, saved_pos = snapshot.wheel
        state.wheel = Wheel(
            cx, cy, extend_sine(state._wheel_sine()), radius, angle, turn, saved_pos
        )
    else:
        state.wheel = None
        state.player.wheel_shown = False
