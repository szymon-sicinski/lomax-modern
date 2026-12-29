"""The ``Airship`` of level 5.1, part 1 (``docs/file-formats.md`` §2.63, LV-31; ``0x41A450``-``0x41B374``
and the forms).

One never-despawning sequencer entity that changes its own form each time a phase ends:

* ``BOSS`` (update ``0x41AFE0``): a bomber.  It flies in from beyond the right edge, hovers 160 px
  into the view for 780 ticks, drops five bombs while it is near the view's centre, then leaves to the
  left.  959 ticks in all.
* ``BIG`` (form 0, ``0x41BAA0``): a hull that comes down from the top, waits, slams onto the floor and
  rises again; it crushes or pins a hero who is under it.

5.1's step table is ``BOSS, BIG, BOSS, BIG, ...`` (variant 0, §2.63.d).  It makes by name, from camera
tests on ``cam.x mod W + 350`` only: the ``Obstacle`` (a bomb's target that explodes when hit), the
``EndSpikes`` (floor spikes), the ordinary ``Krug`` pot holding a helmet, the bombs and their smoke, and
16 pieces of debris at the slam.  ``Pinball``, ``Zombie``, ``Coffin``, ``Cowboy`` and ``Spitze`` belong to
the other worlds and are not built (§2.63.i).

**Part 2 (LV-32, §2.64):** a bomb that strikes an ``Obstacle`` and flies back sets
:attr:`Airship.hit_pending` (the original's ``+0x58 |= 0x20000``); the ``BOSS`` update counts it
(:func:`hit_counts`), keeps a 120-tick window with smoke and explosions, and the second counted hit
defeats the Airship (:func:`count_hit`): it falls away, the banner of kind 6 and the ``WORLDEND`` jingle
come 60 ticks later, the dissolve follows and the level ends about 304 ticks after the hit
(:func:`step_airship_end`).

**The damage picture (§2.63.q):** the ``BOSS`` clip holds three hole layers and three vents, slots
1-3.  :attr:`Airship.vent_mask` (the original's ``+0x70``) hides them; 60 ticks after the first counted
hit slot 1 opens: a torn hole with a stream of smoke, for the rest of the fight.

**The turned pictures and the broken rock (§2.63.r):** the balloon is drawn tilted by
:attr:`Airship.angle`, a struck bomb by :attr:`Bomb.angle` (:mod:`turnsprite`); a struck ``Obstacle``
falls apart into its own six stones (:class:`Rubble`, the law of :mod:`boom`).

Grades as §2.10: [V] an instruction carries it, [M] also run, [H] a guess, named in :data:`RULES_LINE`.
All motion is 16.16 integers; nothing here reads the game.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from ..anim_nmy import placement_role
from .ballon import (
    Debris,
    Explosion,
    advance_debris,
    advance_explosion,
    chase,
    make_debris,
    scaled_layer,
)
from .boom import spawn_pieces, trunc_div, update_pieces
from .confetti import MsvcRand
from .contact import (
    HURT_BY_AIRSHIP_BLAST,
    HURT_BY_AIRSHIP_BOMB,
    HURT_BY_AIRSHIP_SPIKES,
    HurtSource,
    boxes_overlap,
    hero_box,
)
from .entities import Pot
from .finale import (
    CHILD_SPAWN_DX,
    CHILD_SPAWN_Y,
    END_SPIKES_TEST_5_1,
    OBSTACLE_TEST_ROWS,
    camera_test_x,
    in_spawn_window,
)
from .hits import apply_attack_sources
from .megaplatform import DESPAWN_PERIOD, MEGA_MARGINS, SPAWN_PERIOD, _inside
from .sound import (
    SND_AIRSHIP_BLAST,
    SND_AIRSHIP_BOMB,
    SND_EXPLOS1,
    SND_JINGLE_WORLDEND,
    SND_TREEFALL,
)
from .turnsprite import TILTED, draw_turned, turn

if TYPE_CHECKING:
    from .level import AirshipArt, Level
    from .state import GameState, Snapshot

# --- the form and the step table (§2.63.d) --------------------------------------------------------

BOSS, BIG = 0, 1  # the form; ``BIG`` is the form-0 hull (word 0 of the table)
#: ``0x466758 + 2 * (variant * 10 + n)``: 2 = ``BOSS``, 0 = ``BIG``(0), 1 = ``BIG``(1) [M, read from the
#: EXE]; only variant 0 (5.1, the world kind 0, §2.63.c) is data here: HAUNTED and WEST are not scoped.
STEP_TABLE_5_1 = (2, 0, 2, 0, 2, 0, 2, 0, 2, 0)
STEP_COUNT = 10
WORD_BIG0 = 0
WORD_BIG1 = 1
#: ``cam.x >= 30 * W`` re-bases the camera (``0x41A750``, §2.63.d (1)).
REBASE_PLANES = 30

# --- the BOSS form (§2.63.d (3), §2.63.e) ---------------------------------------------------------

BOSS_START_DX, BOSS_START_Y = 450, -100  # [V] x := cam.x + 450, y := -100
HOVER_TIMER = 780  # [V] +0x88
LEAVE_TIMER = 180  # [V] state 1 lasts 180 updates
HOVER_DX, HOVER_Y = 220, 100  # [V] chase target (cam.x + 220, 100)
HOVER_VMAX, LEAVE_VMAX, CHASE_ACC = 0x18000, 0x20000, 0x1000  # [V]
LEAVE_DX, LEAVE_Y = -100, -100  # [V] chase target (cam.x - 100, -100)
START_DISTANCE = 1000  # [V] +0x98 at the set-up
BOMBS_PER_BOSS = 5  # [V] +0xA4
SWAY_START, SWAY_TARGET = 8, 10  # [V] +0xAC, +0xB0
SWAY_LIMIT = 100  # [V] +0xA8 reverses the target at +-100
CENTRE_DX = 160  # [V] the distance word measures |x - cam.x - 160|
CENTRED_BELOW = 1020  # [V] +0x98 < 1020 sets the "centred" marker +0xF4
NEAR_BELOW = 1100  # [V] +0x98 < 1100: the near counter runs
BOMB_PERIOD_MASK = 0x3F  # [V] a bomb every 64 near ticks
POT_TIMER_START = 300  # [V] +0x94 at the init

# --- the bomb (§2.63.g) ---------------------------------------------------------------------------

BOMB_FLIGHT = 150  # [V] +0x80 := 150
BOMB_DY = 100  # [V] y += 100
BOMB_NUMERATOR = 60000  # [V] size := 60000 / (c + 30)
BOMB_C_OFFSET = 30
BOMB_SIZE_BASE, BOMB_SIZE_SPAN = 333, 667  # [V] x := anchor + aim * (size - 333) / 667
BOMB_HURT_BAND = 50  # [V] |size - 1000| < 50: ``+0x58 |= 0x20``
BOMB_MIN_SIZE, BOMB_MAX_SIZE = 200, 2000  # [V] removed at size < 200 or >= 2000
STRUCK_FLAG_BELOW = 380  # [V] a struck bomb flags the Airship once the previous size is < 380
STRUCK_ANGLE_STEP = 16  # [V] +0x94 += 16: a turn in 64 ticks, counter-clockwise
PUFF_PERIOD_MASK = 7  # [V] a struck bomb leaves a smoke puff on every 8th tick
BOMB_FRONT, BOMB_BACK = 0, 1  # [V, M] pose 0 until an Obstacle is struck, then +0x6A := 0x100
PUFF_EXTRA = 50  # [V] +0x84 := the bomb's size + 50
SMOKE_SIZE = 600  # [V] +0x84 of the release smoke (per mille)
SMOKE_VX16 = 0x10000  # [V] vx = +1.0
BOMB_LAYER_BASE, BOMB_LAYER_FRONT = 28, 2  # [V] layer 28 + trunc(size / -50) below 1000, else 2

# --- the hit, the defeat and the end (§2.64) -----------------------------------------------------

HIT_WINDOW = 120  # [V] +0xA0 := 0x78 after a counted hit
HIT_MIN_TIMER = 30  # [V] the hover/leave timer +0x88 must be > 30 (``cmp 0x1E; jle``)
#: [V] the hits that defeat it, by the section's world-kind byte (``0x46645A + 24 * section``); only
#: kind 0 (5.1) is played, 2 and 3 are data for HAUNTED and WEST.
DEFEAT_HITS = {0: 2, 2: 3, 3: 4}
AIRSHIP_WORLD_KIND = 0  # [V] 5.1 is section 5, kind 0
HIT_BITS = 7  # [V] the count is the low three bits of the record's +0x14
DEFEAT_WINDOW = 600  # [V] +0xA0 := 0x258 at the defeat
DEFEAT_FALL_DX, DEFEAT_FALL_DY = -100, 50  # [V] chase target: 100 px left, 50 px below, every tick
DEFEAT_FALL_VMAX, DEFEAT_FALL_ACC = 0x10000, 0x800  # [V]
DEFEATED_DISTANCE = 1000  # [V] +0x98 := 1000 (step 9)
VENT_AT = 60  # [V] the vent mask is rebuilt where +0xA0 reads 60
VENT_TICK_MASK, VENT_TICK = 7, 3  # [V] a puff on the ticks with (0x52C564 & 7) == 3
#: [V] (vx, vy) of a vent's smoke in 16.16, by callback slot (``0x41A510``, ``0x41A5D0``, ``0x41A690``).
VENT_VELOCITY = {1: (0, 0x10000), 2: (0x18000, -0x10000), 3: (0x20000, 0x8000)}
BANNER_AT = 0x21C  # [V] 540: the banner of kind 6 where +0xA0 reads it (60 ticks after a 600)
BANNER_LIFETIME = 180  # [V] +0x88
BANNER_Y_DIVISOR = 3  # [V] view height / 3 = 80 (kind 4 uses / 2)
DISSOLVE_TICKS = 64  # [V] counter -64 .. -1
FX_JITTER, FX_JITTER_BIAS = 0x3F, 0x20  # [V] a child's position: (rnd & 0x3F) - 0x20 per axis
FX_SIZE_BASE, FX_SIZE_STEP, FX_SIZE_MASK = 350, 5, 0x1F  # [V] size 2 * (350 + 5 * (rnd & 0x1F))
BLAST_RATE_BASE, BLAST_RATE_MASK = 164, 0x1F  # [V] sound 0x4D's rate 164 + (rnd & 0x1F)
PIECES_PER_BLAST = 4  # [V]
PIECE_JITTER, PIECE_JITTER_BIAS = 0x1F, 0xF  # [V] (rnd & 0x1F) - 0xF
PIECE_VX_MASK, PIECE_VX_SHIFT, PIECE_VX_BIAS = 0x3F, 13, 0x40000  # [V]
PIECE_VY_BASE, PIECE_VY_MASK, PIECE_VY_UNIT = -4, 0x1F, 5 * 2048  # [V] (-4 - r) * 5 * 2048
PIECE_GRAVITY16 = 0x1800  # [V] 0.09375 px/tick^2
PIECE_LIFE = 60  # [H] the helper 0x42B9B0 is unread: released after 60 ticks as the other debris
PIECE_RATES = (47, 50)  # [H] DEB1 / DEB2 clip rates, as ``ballon.DEBRIS_RATES``
FX_DRIFT16 = 0x10000  # [V] x += 1 per tick (the camera's speed)

# --- the BIG form (§2.63.h) -----------------------------------------------------------------------

BIG_START_Y = -60  # [V] y := -60
BIG_WAIT = 120  # [V] +0x88
BIG_TEXTURE_STEP = 0x18000  # [V] +0x80 += 1.5 px per tick
BIG_PHASE_STEP = 8  # [V] +0x8C += 8 (period 128 ticks)
BIG_BOB_AMPLITUDE = 10  # [V] bob = S[(+0x8C) & 0x3FF] * 10 / 16384
BIG_DECK_DY = 50  # [V] deck = y + bob + 50
BIG_HOLD_Y = 60  # [V] S1 ends at y = 60
BIG_SLAM_DECK = 230  # [V] S3 ends when deck >= 230
BIG_RISE_END = -60  # [V] S4 ends at y = -60
SLAM_SHAKE = 10  # [V] 0x59E93C := 10
SLAM_DEBRIS = 16  # [V] 16 pieces
SLAM_DEBRIS_DY = -10  # [V] y = deck - 10; x = cam.x + (rnd & 0xFF) * 4 / 3 - 10
SLAM_DEBRIS_DX = -10
SLAM_SOUND_LOCK = 10  # [V] 0x40D570(-1, 0x4B, 10)
SPIKES_HOLD_WINDOWS = (490, 780)  # [V] S2 waits for X in (w + 40, w + 100)
SPIKES_HOLD_LO, SPIKES_HOLD_HI = 40, 100
HOLD_DRAW_MASK = 0xF  # [V] ``(rnd & 0xF) == 0``
PUSH_VY16 = 0x8000  # [V] an airborne hero under the hull: vy := max(vy, 0.5)
PINNED_VY = -3.0  # [V] the death's hop 0xFFFD0000
TILE_STEP = 144  # [V] the hull's five tiles are 144 px apart
TILE_DY = -20  # [V] drawn at y + bob - 20

S_WAIT, S_DESCEND, S_HOLD, S_SLAM, S_RISE = 0, 1, 2, 3, 4

# --- what the Airship makes -----------------------------------------------------------------------

POT_TEST_5_1 = (910, 1160, 680)  # [M] ``0x4666F8``, variant 0
POT_Y = 224  # [V] y := 224
POT_TIMER_BASE, POT_TIMER_MASK = 1200, 0xFF  # [V] +0x94 := 1200 + (rnd & 0xFF)
OBSTACLE, ENDSPIKES = "Obstacle", "EndSpikes"
OBSTACLE_DEPTH, SPIKES_DEPTH = 7, 0  # [V] layers 7 and 0
CLASS_0_PHASE = 0  # [H] the despawn phase of a tag-0 entity
STONE_MARGIN = 32  # [V] 0x40AD53: a stone is off the frame beyond 32 px (the top-left corner)

AIRSHIP_SEED = 0x3B71  # [H] any deterministic seed; ``0x43AAD0`` is not ported (§2.63.o f)

#: Draw buckets: below the playfield tiles (layer >= 8), behind the hero (layers 7, 0, 1), in front.
BELOW, BEHIND, FRONT = 0, 1, 2

RULES_LINE = (
    "airship rules [V §2.63, M]: one sequencer, 5.1's table BOSS, BIG, BOSS, BIG ... (variant 0); "
    "BOSS: x = cam.x + 450, y = -100, chase to (cam.x + 220, 100) for 780 ticks (vmax 1.5, acc 1/16), "
    "then to (cam.x - 100, -100) for 180 (vmax 2.0): 959 ticks; sway +-100 (period 80), five bombs, "
    "one per 64 ticks spent within 20 px of the view's centre, aimed at the hero's x at the release; "
    "bomb: 150 ticks, size 60000 / (c + 30) per mille, hurts for the 6 ticks with |size - 1000| < 50, "
    "flags an Obstacle it overlaps and flies back, flags the Airship at size < 380 while it is centred; "
    "BIG: 120 wait, y -60 -> 60, hold in X windows (530-590, 820-880) with a 1/16 draw, slam until the "
    "deck reaches 230 (shake 10, 16 debris), rise to -60; the hull kills a grounded hero under it "
    "(helmet or not) and pushes an airborne one down; Obstacle at X 960 / 1200 / 590 / 700 in BOSS, "
    "EndSpikes at X 960 / 1120 / 370 / 640 in BIG, the helmet pot at X 910 / 1160 / 680 every "
    "1200 + (rnd & 255) ticks while the hero has no helmet; "
    "a bomb rider faces the player, and away once his bomb struck an Obstacle; 60 ticks after the "
    "first counted hit the hole layer of slot 1 shows and smokes; "
    "[H]: the spawn phase, the order of children against the Airship, the random streams (own), the "
    "debris order and delay, whether the hull's clip advances, the draw buckets, wide-view offsets; "
    "[V, M §2.63.r]: a struck Obstacle breaks on the tick after the strike into its six stones (vx "
    "-2 ... 1.875, vy -3.9 ... -6.3, gravity 0.1875) with the blast EINS; the BOSS is drawn tilted by "
    "its sway, a struck bomb turned by 16/1024 of a turn per tick, both counter-clockwise if > 0; "
    "hit (§2.64, code read, not run): only a returning bomb marks it, counted when no window runs, "
    "the timer is > 30 and the hero is not dying; window 120; the 2nd counted hit defeats (kind 0): "
    "it falls (chase 100 px left, 50 below), the bombs go on, smoke (even ticks, tick & 15 != 0) "
    "and explosions (tick & 15 == 0, 4 pieces, sound 0x4D), the banner of kind 6 + WORLDEND 60 "
    "ticks after the hit, 180 ticks of banner, a 64-tick dissolve, the end at hit + 303; the hero is "
    "immune from the defeat; [H]: the pieces' life and clips, the order "
    "of the random draws, the banner's order against the Airship and its sway, the pit after the "
    "defeat (here: no death)"
)


def _s16(value: int) -> int:
    value &= 0xFFFF
    return value - 0x10000 if value & 0x8000 else value


# --- pure laws ------------------------------------------------------------------------------------


def step_word(counter: int) -> tuple[int, int]:
    """``0x41A7DF``: ``(table word, new counter)``; the counter wraps to 0 when it reaches 10."""
    n = counter + 1
    word = STEP_TABLE_5_1[n - 1]
    return word, (0 if n >= STEP_COUNT else n)


def rebase_shift(cam_x: int, plane_w: int) -> int:
    """``0x41A750`` (1): the amount ``s`` taken off every x once ``cam.x >= 30 * W`` (else 0)."""
    if cam_x < REBASE_PLANES * plane_w:
        return 0
    return cam_x - (cam_x % plane_w) - plane_w


def sway_step(a8: int, ac: int, b0: int) -> tuple[int, int, int, int]:
    """One sway step (``0x41B1B7``-``0x41B21F``): ``(+0xA8, +0xAC, +0xB0, +0x9C)``."""
    a8 += ac
    if a8 >= SWAY_LIMIT:
        b0 = -abs(b0)
    if a8 <= -SWAY_LIMIT:
        b0 = abs(b0)
    if ac < b0:
        ac += 1
    elif ac > b0:
        ac -= 1
    return a8, ac, b0, trunc_div(a8, 10)


def distance_word(x: int, cam_x: int, centre: int = CENTRE_DX) -> int:
    """``+0x98``: 1000 at the view's centre, +5 per px away; the BOSS is drawn at this per mille."""
    return START_DISTANCE + 5 * abs(x - cam_x - centre)


def bomb_size(c: int) -> int:
    """The bomb's size in per mille: ``trunc(60000 / (c + 30))``."""
    return trunc_div(BOMB_NUMERATOR, c + BOMB_C_OFFSET)


def bomb_x(anchor: int, aim: int, size: int) -> int:
    """The bomb's x: the screen-fixed anchor plus the aim scaled by how far it has come."""
    return anchor + trunc_div(aim * (size - BOMB_SIZE_BASE), BOMB_SIZE_SPAN)


def bomb_hurts(size: int) -> bool:
    return abs(size - 1000) < BOMB_HURT_BAND


def bomb_layer(size: int) -> int:
    """The draw layer ``+0x60``: ``28 + trunc(size / -50)`` below 1000, 2 from 1000 up."""
    return BOMB_LAYER_FRONT if size >= 1000 else BOMB_LAYER_BASE + trunc_div(size, -50)


def bob(sine, phase: int) -> int:
    """The hull's bob: ``trunc(S[phase & 0x3FF] * 10 / 16384)``; 0 without the EXE's table."""
    if sine is None:
        return 0
    return trunc_div(sine[phase & 0x3FF] * BIG_BOB_AMPLITUDE, 16384)


def deck_y(y: int, bob_px: int) -> int:
    return y + bob_px + BIG_DECK_DY


def hold_window(x_test: int) -> bool:
    """S2: ``X`` inside ``(w + 40, w + 100)`` (exclusive) for one of the two ``w``."""
    return any(w + SPIKES_HOLD_LO < x_test < w + SPIKES_HOLD_HI for w in SPIKES_HOLD_WINDOWS)


def crush_action(
    *, top: int, deck: int, dying: bool, hurt_timer: int, airborne: bool, rising: bool
) -> str:
    """``0x41BE2C``-``0x41BEE3``: ``"none"``, ``"push"`` (an airborne hero's vy := max(vy, 0.5)) or
    ``"death"`` (a grounded hero while the hull is not rising).  ``hurt_timer`` is ``0x59E938``."""
    if top > deck or dying or hurt_timer > 0:
        return "none"
    if airborne:
        return "push"
    return "none" if rising else "death"


def tile_origin_x(texture16: int, cam_x: int, i: int) -> int:
    """The x of hull tile ``i`` (0...4): ``cam.x + r - 144 + 144 * i``, ``r`` the truncated remainder of
    ``(+0x80 >> 16) - cam.x`` by 144."""
    d = (texture16 >> 16) - cam_x
    r = d - TILE_STEP * trunc_div(d, TILE_STEP)
    return cam_x + r - TILE_STEP + TILE_STEP * i


def tile_count(view_w: int) -> int:
    """5 at the original's 320 px; more for a wide view so the hull still spans it [H]."""
    return 1 + -(-(view_w + 215) // TILE_STEP)


def hit_counts(*, pending: bool, window: int, timer: int, death_timer: int) -> bool:
    """§2.64.b item 2: a flagged hit is counted only with no window running, the hover/leave timer
    above 30 and the hero not dying.  (The flag is cleared by the caller whether or not it counts.)"""
    return pending and window == 0 and timer > HIT_MIN_TIMER and death_timer == 0


def defeat_threshold(kind: int = AIRSHIP_WORLD_KIND) -> int | None:
    """§2.64.b item 4: the counted hits that defeat the Airship; ``None`` for a kind with no rule."""
    return DEFEAT_HITS.get(kind)


def vent_mask(hits: int) -> int:
    """§2.63.c item 4: the callback mask from the hit count; a vent is shut where its bit is set:
    0 hits ``0x0E``, 1 hit ``0x0C``, 2 hits ``0x08``, 3 or more 0."""
    h = hits & HIT_BITS
    mask = 0
    if h < 3:
        mask |= 8
    if h < 2:
        mask |= 4
    if h < 1:
        mask |= 2
    return mask


def fx_size(rnd: int) -> int:
    """A puff's or an explosion's size in per mille: ``2 * (350 + 5 * (rnd & 0x1F))``: 700 ... 1,010."""
    return 2 * (FX_SIZE_BASE + FX_SIZE_STEP * (rnd & FX_SIZE_MASK))


def fx_jitter(rnd: int) -> int:
    """A hit child's offset from the Airship on one axis: ``(rnd & 0x3F) - 0x20``: -32 ... 31."""
    return (rnd & FX_JITTER) - FX_JITTER_BIAS


def blast_rate(rnd: int) -> int:
    """The rate word written for sound ``0x4D``: ``164 + (rnd & 0x1F)``: 164 ... 195."""
    return BLAST_RATE_BASE + (rnd & BLAST_RATE_MASK)


def piece_vx16(rnd: int) -> int:
    """A debris piece's vx in 16.16: ``((rnd & 0x3F) << 13) - 0x40000``: -4.0 ... +3.875."""
    return ((rnd & PIECE_VX_MASK) << PIECE_VX_SHIFT) - PIECE_VX_BIAS


def piece_vy16(rnd: int) -> int:
    """A debris piece's vy in 16.16: ``(-4 - (rnd & 0x1F)) * 5 * 2048``: -0.625 ... -5.469."""
    return (PIECE_VY_BASE - (rnd & PIECE_VY_MASK)) * PIECE_VY_UNIT


def piece_jitter(rnd: int) -> int:
    """A debris piece's offset on one axis: ``(rnd & 0x1F) - 0xF``: -15 ... +16."""
    return (rnd & PIECE_JITTER) - PIECE_JITTER_BIAS


def feedback_kind(tick: int) -> str:
    """§2.64.b: on an even global tick a child is made: ``"puff"`` unless ``tick & 0xF`` is 0
    (``"blast"``); odd ticks make nothing (``""``)."""
    if tick & 1:
        return ""
    return "puff" if tick & 0xF else "blast"


def banner_anchor(view_w: int, view_h: int = 240) -> tuple[int, int]:
    """Banner kind 6's anchor: the view's centre x and ``view height / 3`` (kind 4 uses ``/ 2``)."""
    return view_w // 2, view_h // BANNER_Y_DIVISOR


# --- entities -------------------------------------------------------------------------------------


@dataclass
class Bomb:
    """One ``BOMB`` child (``0x41B8A0``).  ``c`` counts the flight down (+0x80), ``anchor`` is the
    screen-fixed x (+0x88), ``aim`` the hero's offset at the release (+0x8C), ``branch`` is 1 once an
    ``Obstacle`` was struck (+0x90)."""

    x: int
    y: int
    anchor: int
    aim: int
    c: int = BOMB_FLIGHT
    size: int = 0
    branch: int = 0
    angle: int = 0
    hurting: bool = False
    age: int = 0

    @property
    def pose(self) -> int:
        """The lemming on the bomb faces the player; once it struck a rock he shows his back."""
        return BOMB_BACK if self.branch else BOMB_FRONT


@dataclass
class Smoke:
    """A ``TAIL`` puff (``0x41B830``): drifts at +1.0, advances its clip, gone when the clip ends."""

    x16: int
    y16: int
    size: int
    pos: int = 0
    vx16: int = SMOKE_VX16
    bomb_layer: bool = False  # a struck bomb's puffs use the bomb's draw (layer by size)
    vy16: int = 0  # only a vent's smoke has one

    @property
    def x(self) -> int:
        return self.x16 >> 16

    @property
    def y(self) -> int:
        return self.y16 >> 16


@dataclass
class Child:
    """An ``Obstacle`` (tag 0, layer 7, ``+0x58 & 0x800000``) or an ``EndSpikes`` (layer 0)."""

    kind: str
    x: int
    y: int
    hit: bool = False  # the bomb's ``+0x58 |= 0x20000``, seen by the Obstacle's own update
    pos: int = 0


@dataclass
class Rubble:
    """A broken ``Obstacle`` (``0x430690``): one ``[x, y, vx, vy]`` in 16.16 per stone, in keyframe
    order; ``x``, ``y`` is the rock's own place, which the despawn window tests."""

    x: int
    y: int
    stones: list[list[int]] = field(default_factory=list)


@dataclass
class Slam:
    """One of the 16 debris of the slam (``0x41C150``): hidden for ``delay`` ticks, then moves."""

    x16: int
    y16: int
    vx16: int
    vy16: int
    delay: int
    pos: int = 0


@dataclass
class Blast:
    """A hit explosion (``Explosions`` ``EINS``, update ``0x41B740``): drifts +1 px per tick."""

    x16: int
    y16: int
    size: int  # per mille
    pos: int = 0


@dataclass
class Piece:
    """One debris piece of a hit explosion (``0x41B790``): drift +1, gravity 0x1800."""

    kind: int  # 0: DEB1, 1: DEB2
    x16: int
    y16: int
    vx16: int
    vy16: int
    pos: int = 0
    age: int = 0


@dataclass
class Airship:
    """The ``Airship`` placement and its state."""

    gnmy_index: int
    place_x: int
    place_y: int
    flags: int = 0
    window: int = 0
    spawned: bool = False
    form: int = BOSS
    counter: int = 0  # +0x11C
    x16: int = 0
    y16: int = 0
    vx16: int = 0
    vy16: int = 0
    state: int = 0  # +0x84: BOSS 0 hover / 1 leave; BIG S0...S4
    timer: int = 0  # +0x88
    near: int = 0  # +0x90
    pot_timer: int = POT_TIMER_START  # +0x94
    distance: int = START_DISTANCE  # +0x98
    angle: int = 0  # +0x9C: the BOSS tilt, -14 ... 15 of 1024
    hit_countdown: int = 0  # +0xA0 (§2.64): the window, 120 after a hit, 600 after the defeat
    bombs_left: int = BOMBS_PER_BOSS  # +0xA4
    sway: int = 0  # +0xA8
    sway_v: int = SWAY_START  # +0xAC
    sway_t: int = SWAY_TARGET  # +0xB0
    centred: bool = False  # +0xF4 == 12,345,678
    texture16: int = 0  # +0x80 (BIG)
    phase: int = 0  # +0x8C (BIG)
    bob_px: int = 0
    deck: int = 0
    #: the bomb's ``+0x58 |= 0x20000``; the ``BOSS`` update reads and clears it (:func:`hit_step`).
    hit_pending: bool = False
    hits_flagged: int = 0
    defeated: bool = False  # +0xCC
    vent_mask: int = 0x0E  # +0x70 (§2.63.c item 4): a vent is open where its bit is clear
    defeat_tick: int = -1
    banner_tick: int = -1
    banner_ttl: int = 0  # the banner's +0x88
    dissolving: bool = False
    end_tick: int = -1
    blast_rate: int = 0  # the last rate word written for sound 0x4D (the event does not carry it)
    hits_counted: int = 0
    puffs_made: int = 0
    blasts_made: int = 0
    blasts: list[Blast] = field(default_factory=list)
    pieces: list[Piece] = field(default_factory=list)
    bombs: list[Bomb] = field(default_factory=list)
    smoke: list[Smoke] = field(default_factory=list)
    children: list[Child] = field(default_factory=list)
    rubble: list[Rubble] = field(default_factory=list)
    explosions: list[Explosion] = field(default_factory=list)
    blast_debris: list[Debris] = field(default_factory=list)
    slam: list[Slam] = field(default_factory=list)
    # report counters
    forms: int = 0
    bombs_made: int = 0
    obstacles_made: int = 0
    spikes_made: int = 0
    pots_made: int = 0
    slams: int = 0
    crushes: int = 0
    pushes: int = 0
    hurts: int = 0
    first_form_tick: int = -1
    log: list[str] = field(default_factory=list)
    rng: MsvcRand = field(default_factory=lambda: MsvcRand(AIRSHIP_SEED))

    @property
    def x(self) -> int:
        return self.x16 >> 16

    @property
    def y(self) -> int:
        return self.y16 >> 16

    @property
    def phase_name(self) -> str:
        return "BOSS" if self.form == BOSS else "BIG"


def new_airship(level: Level) -> Airship | None:
    """One :class:`Airship` for the level's ``Airship`` placement when its clips resolved."""
    if level.airship_art is None:
        return None
    for gnmy_index, entry in enumerate(level.gnmy):
        if placement_role(entry.name) == "airship":
            return Airship(
                gnmy_index,
                entry.x,
                entry.y,
                entry.flags,
                window=(entry.flags >> 8) & 3,
            )
    return None


def _wide(state: GameState) -> int:
    """How much wider than the original's 320 px the view is (0 in the default and ``--authentic``)."""
    return max(0, state.view_w - 320)


# --- the form set-up (§2.63.d) --------------------------------------------------------------------


def rebase(state: GameState, a: Airship) -> int:
    """``0x41A750`` (1): at a phase boundary with ``cam.x >= 30 W`` take ``s`` off the camera, the hero
    and every x the Airship owns.  The pool's other entities are not shifted (the placed objects of
    5.1 are behind the camera by then) [H].  Returns ``s``."""
    s = rebase_shift(state.camera.cam_x, state.level.width_px)
    if not s:
        return 0
    state.camera.cam_x -= s
    state.player.x -= s
    a.x16 -= s << 16
    a.texture16 -= s << 16
    for b in a.bombs:
        b.x -= s
        b.anchor -= s
    for sm in a.smoke:
        sm.x16 -= s << 16
    for ch in a.children:
        ch.x -= s
    for rb in a.rubble:
        rb.x -= s
        for stone in rb.stones:
            stone[0] -= s << 16
    for ex in a.explosions:
        ex.x -= s
    for d in a.blast_debris:
        d.x16 -= s << 16
    for sl in a.slam:
        sl.x16 -= s << 16
    for pot in state.entities.pots:
        if pot.gnmy_index < 0:
            pot.x -= s
    a.log.append(f"re-base by {s} at tick {state.tick_count}")
    return s


def start_form(state: GameState, a: Airship) -> None:
    """``0x41A750``: re-base, take the next word of the step table and set the form up."""
    rebase(state, a)
    word, a.counter = step_word(a.counter)
    cam_x = state.camera.cam_x
    a.forms += 1
    if a.first_form_tick < 0:
        a.first_form_tick = state.tick_count
    if word == WORD_BIG1:  # not in 5.1's row: HAUNTED / WEST only (§2.63.i)
        raise ValueError("BIG(1) is not in the step table of 5.1 (HAUNTED/WEST only)")
    if word == WORD_BIG0:
        a.form = BIG
        a.timer, a.near = BIG_WAIT, BIG_WAIT
        a.y16 = BIG_START_Y << 16
        a.state = S_WAIT  # x and the hull texture's x are not touched
        return
    a.form = BOSS
    a.x16 = (cam_x + BOSS_START_DX + _wide(state)) << 16
    a.y16 = BOSS_START_Y << 16
    a.vx16 = a.vy16 = 0
    a.state = 0
    a.near = 0
    a.angle = 0
    a.hit_countdown = 0
    a.sway = 0
    a.timer = HOVER_TIMER
    a.distance = START_DISTANCE
    a.bombs_left = BOMBS_PER_BOSS
    a.sway_v, a.sway_t = SWAY_START, SWAY_TARGET


def _hero_feet(state: GameState) -> tuple[int, int]:
    from .state import _feet

    return _feet(state.player)


def init_airship(state: GameState, a: Airship) -> None:
    """``0x41A450``: the init, then the first form (always ``BOSS``)."""
    a.spawned = True
    a.counter = 0
    a.pot_timer = POT_TIMER_START
    a.texture16 = 0
    a.vent_mask = vent_mask(state.airship_hits)  # a respawned Airship reads the kept count (§2.64.b)
    start_form(state, a)


# --- the shared spawner (§2.63.f) -----------------------------------------------------------------


def child_dx(state: GameState) -> int:
    """x offset of a by-name child from cam.x: 350 (30 px beyond the original's right edge); a wide
    view keeps the 30 px beyond its own edge so nothing pops in on screen [H]."""
    return CHILD_SPAWN_DX + _wide(state)


def spawn_test_x(state: GameState) -> int:
    """The camera-test value of the by-name children: the original's ``X`` taken at the edge they are
    made at.  At 320 px it is ``cam.x mod W + 350``.  A wide view makes them earlier by its extra
    width, so they stand on the same spots of the plane; with the original's ``X`` they would stand
    that much further right, over the pits (x 448-543 and 736-831 of 5.1)."""
    return camera_test_x(state.camera.cam_x + _wide(state), state.level.width_px)


def make_child(state: GameState, a: Airship, kind: str) -> Child:
    x = state.camera.cam_x + child_dx(state)
    child = Child(kind, x, CHILD_SPAWN_Y[kind])
    a.children.append(child)
    if kind == OBSTACLE:
        a.obstacles_made += 1
    else:
        a.spikes_made += 1
    return child


def _spawner(state: GameState, a: Airship, x_test: int) -> None:
    """``0x41AC20``-``0x41AFDB``: the helmet pot (every tick, both forms)."""
    if a.pot_timer > 0:
        a.pot_timer -= 1
    if a.pot_timer != 0:
        return
    if x_test not in POT_TEST_5_1:
        return
    a.pot_timer = POT_TIMER_BASE + (a.rng() & POT_TIMER_MASK)  # before the next two tests
    if state.helmet or state.helmet_flying:  # 0x52C570, 0x59E944
        return
    ents = state.entities
    pot = Pot(
        index=len(ents.pots),
        gnmy_index=-1,  # not a placement: it dies with the rebuild
        x=state.camera.cam_x + child_dx(state),
        y=POT_Y,
        p1=0,  # the helmet (§2.25.d)
    )
    ents.pots.append(pot)
    a.pots_made += 1


# --- the BOSS update (§2.63.e) --------------------------------------------------------------------


def _release_bomb(state: GameState, a: Airship) -> None:
    """``0x41B258``-``0x41B374``: a bomb and its smoke at (x, y + 100); the aim is the hero's x."""
    x, y = a.x, a.y + BOMB_DY
    hero_x = _hero_feet(state)[0]
    a.bombs.append(Bomb(x, y, anchor=x, aim=hero_x - x))
    a.smoke.append(Smoke(x << 16, y << 16, SMOKE_SIZE))
    a.bombs_left -= 1
    a.bombs_made += 1
    state.emit_sound(SND_AIRSHIP_BOMB, (x, y))


def update_boss(state: GameState, a: Airship, x_test: int) -> None:
    """One ``BOSS`` update after the spawner, steps 2-11 of §2.63.e (step 11 is :func:`hit_step`);
    ``x_test`` is :func:`spawn_test_x`."""
    cam_x = state.camera.cam_x
    wide = _wide(state)
    if a.hit_countdown != 0:  # 2: pinned while the countdown runs
        a.timer = 20
    a.centred = a.distance < CENTRED_BELOW  # 3: the draw clears the marker (0x41B71C)
    if x_test in OBSTACLE_TEST_ROWS[0]:  # 4
        make_child(state, a, OBSTACLE)
    if a.defeated:  # 5: the defeated fall, then the hover and leave states are skipped (§2.64.c)
        chase(
            a, a.x + DEFEAT_FALL_DX, a.y + DEFEAT_FALL_DY, DEFEAT_FALL_VMAX, DEFEAT_FALL_ACC
        )
    if a.state == 0 and not a.defeated:  # 6: hover
        chase(a, cam_x + HOVER_DX + wide // 2, HOVER_Y, HOVER_VMAX, CHASE_ACC)
        if a.timer > 0:
            a.timer -= 1
        if a.timer == 0:
            a.state, a.timer = 1, LEAVE_TIMER
    if a.state == 1 and not a.defeated:  # 7: leave, on the tick of the switch too
        chase(a, cam_x + LEAVE_DX, LEAVE_Y, LEAVE_VMAX, CHASE_ACC)
        a.timer -= 1
        if a.timer == 0:
            start_form(state, a)
            return
    a.sway, a.sway_v, a.sway_t, a.angle = sway_step(a.sway, a.sway_v, a.sway_t)  # 8
    if a.defeated:  # 9
        a.distance = DEFEATED_DISTANCE
    else:
        a.distance = distance_word(a.x, cam_x, CENTRE_DX + wide // 2)
    if a.distance < NEAR_BELOW:  # 10
        a.near += 1
        if a.near & BOMB_PERIOD_MASK == 0 and a.bombs_left != 0:
            _release_bomb(state, a)
    hit_step(state, a)  # 11
    _vent_smoke(state, a)


def _vent_smoke(state: GameState, a: Airship) -> None:
    """``0x41A510`` / ``5D0`` / ``690``, called by the ``BOSS`` draw at its three event keyframes: each
    open vent makes a puff of the BOSS's own size every 8th tick.  The offset is scaled and turned
    with the picture (``0x40CD79``)."""
    if state.tick_count & VENT_TICK_MASK != VENT_TICK or state.transition != 0:
        return
    for slot, dx, dy in state.level.airship_art.vents:
        if a.vent_mask >> slot & 1 or slot not in VENT_VELOCITY:
            continue
        dx, dy = turn(
            trunc_div(dx * a.distance, 1000), trunc_div(dy * a.distance, 1000), a.angle, _sine(state)
        )
        x, y = a.x + dx, a.y + dy
        vx, vy = VENT_VELOCITY[slot]
        a.smoke.append(Smoke(x << 16, y << 16, a.distance, vx16=vx, vy16=vy))
        a.puffs_made += 1


# --- the hit, the defeat and the end (§2.64) ------------------------------------------------------


def _fx_origin(state: GameState, a: Airship) -> tuple[int, int]:
    rnd = a.rng
    return a.x + fx_jitter(rnd()), a.y + fx_jitter(rnd())


def _make_puff(state: GameState, a: Airship) -> None:
    x, y = _fx_origin(state, a)
    a.smoke.append(Smoke(x << 16, y << 16, fx_size(a.rng())))
    a.puffs_made += 1


def _make_blast(state: GameState, a: Airship) -> None:
    """An explosion with sound ``0x4D`` at a random rate and four debris pieces (§2.64.b)."""
    x, y = _fx_origin(state, a)
    a.blasts.append(Blast(x << 16, y << 16, fx_size(a.rng())))
    a.blasts_made += 1
    a.blast_rate = blast_rate(a.rng())  # written into the sound table's rate word [V]
    state.emit_sound(SND_AIRSHIP_BLAST, (x, y))
    for i in range(PIECES_PER_BLAST):  # [H] the order of the draws
        px = x + piece_jitter(a.rng())
        py = y + piece_jitter(a.rng())
        # i odd: TAI1 then DEB1 (kind 0); even: TAI2 then DEB2 (kind 1) [V]
        a.pieces.append(
            Piece(0 if i & 1 else 1, px << 16, py << 16, piece_vx16(a.rng()), piece_vy16(a.rng()))
        )


def count_hit(state: GameState, a: Airship) -> None:
    """``0x41B3A0``-``0x41B447``: a counted hit: the count in the node, the window, and the defeat
    when the count reaches the section's threshold."""
    state.airship_hits = min(state.airship_hits + 1, HIT_BITS)
    a.hits_counted += 1
    a.hit_countdown = HIT_WINDOW
    threshold = defeat_threshold()
    if threshold is not None and state.airship_hits >= threshold:
        defeat(state, a)


def defeat(state: GameState, a: Airship) -> None:
    """§2.64.c, tick T: the defeat flag, the 600 window, the hero immune, the level-end words (the
    camera stops, ``ForceScrolling`` reads :attr:`GameState.airship_defeated`)."""
    a.defeated = True
    a.hit_countdown = DEFEAT_WINDOW
    a.defeat_tick = state.tick_count
    state.airship_defeated = True
    a.log.append(f"defeated at tick {state.tick_count} (hit {state.airship_hits})")


def raise_banner(state: GameState, a: Airship) -> None:
    """``0x427940(6)`` (§2.64.d): banner kind 6 (``SECH``), 180 ticks, and the ``WORLDEND`` jingle."""
    a.banner_tick = state.tick_count
    a.banner_ttl = BANNER_LIFETIME
    state.emit_sound(SND_JINGLE_WORLDEND, None)
    a.log.append(f"banner kind 6 at tick {state.tick_count}")


def hit_step(state: GameState, a: Airship) -> None:
    """Step 11 of the ``BOSS`` update (``0x41B375``-``0x41B6B9``): the flag, the count, the window."""
    pending, a.hit_pending = a.hit_pending, False  # cleared at once, counted or not
    if hit_counts(
        pending=pending, window=a.hit_countdown, timer=a.timer, death_timer=state.death_timer
    ):
        count_hit(state, a)
    window = a.hit_countdown
    if window == 0:
        return
    if window == BANNER_AT:  # the defeat's 600 passes 540 at +60 (a 120 never does)
        raise_banner(state, a)
    if window == VENT_AT:
        a.vent_mask = vent_mask(state.airship_hits)
    a.hit_countdown = window - 1
    if window - 1 < 1:
        return
    kind = feedback_kind(state.tick_count)
    if kind == "puff":
        _make_puff(state, a)
    elif kind == "blast":
        _make_blast(state, a)


def step_banner(state: GameState, a: Airship) -> None:
    """The banner's own update: its life counts down (from the tick after it was made) and, at 0,
    the dissolve counter is set to -64 (``0x427C5B``-``0x427C7D``)."""
    if a.banner_ttl > 0 and a.banner_tick != state.tick_count:
        a.banner_ttl -= 1
        if a.banner_ttl == 0 and state.transition == 0:
            state.transition = -DISSOLVE_TICKS
            a.dissolving = True


def step_airship_end(state: GameState) -> None:
    """End of tick (after ``step_finish_end``): the 64-tick dissolve, then the end of 5.1: ``complete``
    and ``section_end`` (the stand-in of the selector call, §2.64.g item 6)."""
    a = state.entities.airship
    if a is None or not a.dissolving:
        return
    state.fade_eval = state.transition
    state.transition += 1
    if state.transition == 0:
        a.dissolving = False
        a.end_tick = state.tick_count
        state.complete = True
        state.section_end = True


def airship_dissolving(state: GameState) -> bool:
    a = state.entities.airship
    return a is not None and a.dissolving


# --- the BIG update (§2.63.h) ----------------------------------------------------------------------


def _hero_top(state: GameState) -> int:
    """``top``: the hero's feet y plus the y0 of his current clip box."""
    from .state import select_clip

    feet_y = _hero_feet(state)[1]
    return feet_y + hero_box(select_clip(state.player)[0], state.player.facing)[1]


def _slam(state: GameState, a: Airship) -> None:
    """S3 -> S4: shake 10, the sound and 16 debris (``0x41BD1B``-``0x41BE0B``)."""
    state.shake = SLAM_SHAKE
    state.emit_sound(SND_TREEFALL, None, SLAM_SOUND_LOCK)  # 0x40D570(-1, 0x4B, 10)
    cam_x = state.camera.cam_x
    span = state.view_w + 20  # 340 at 320: ``* 4 / 3`` of a byte
    for _ in range(SLAM_DEBRIS):  # [H] the draw order
        delay = a.rng() & 15
        x = cam_x + (a.rng() & 0xFF) * span // 255 + SLAM_DEBRIS_DX
        vx = -(a.rng() & 15) * 4096
        vy = -(a.rng() & 15) * 2048
        a.slam.append(Slam(x << 16, (a.deck + SLAM_DEBRIS_DY) << 16, vx, vy, delay))
    a.slams += 1


def _crush(state: GameState, a: Airship) -> None:
    """Step 9: the hull on the hero (``0x41BE2C``-``0x41BEE3``)."""
    if state.game_over or state.complete or state.hurt_immune:
        return
    action = crush_action(
        top=_hero_top(state),
        deck=a.deck,
        dying=state.death_timer > 0,
        hurt_timer=state.hurt_timer,
        airborne=not state.player.on_ground,
        rising=a.state == S_RISE,
    )
    if action == "push":
        a.pushes += 1
        state.player.vy = max(state.player.vy, PUSH_VY16 / 0x10000)
    elif action == "death":
        a.crushes += 1
        state.helmet = state.helmet_flying = False  # the power-up is dropped (0x42E850)
        state.projectile = None
        state._begin_plain_death(PINNED_VY)
        state.contacts.append(f"contact at tick {state.tick_count}: airship hull, effect death")


def update_big(
    state: GameState, a: Airship, x_test: int, sine, spawn_x: int | None = None
) -> None:
    """One ``BIG`` (form 0) update: steps 1-9 of §2.63.h.  ``x_test`` is the original's ``X`` (the
    hold window), ``spawn_x`` :func:`spawn_test_x`, the same value at 320 px."""
    a.texture16 += BIG_TEXTURE_STEP  # 2
    a.phase += BIG_PHASE_STEP
    a.bob_px = bob(sine, a.phase)
    a.deck = deck_y(a.y, a.bob_px)
    if (x_test if spawn_x is None else spawn_x) in END_SPIKES_TEST_5_1:  # 3: in any state of this form
        make_child(state, a, ENDSPIKES)
    if a.state == S_WAIT:  # 4
        a.timer -= 1
        if a.timer == 0:
            a.state = S_DESCEND
    if a.state == S_DESCEND:  # 5
        a.y16 += 1 << 16
        if a.y == BIG_HOLD_Y:
            a.state = S_HOLD
    if a.state == S_HOLD:  # 6
        if hold_window(x_test) and (a.rng() & HOLD_DRAW_MASK) == 0:
            a.state = S_SLAM
    if a.state == S_SLAM:  # 7: the deck of this tick is the one computed before the increment
        a.y16 += 1 << 16
        if a.deck >= BIG_SLAM_DECK:
            a.state = S_RISE
            _slam(state, a)
    if a.state == S_RISE:  # 8
        a.y16 -= 1 << 16
        if a.y == BIG_RISE_END:
            start_form(state, a)
    _crush(state, a)  # 9, every tick in every state


# --- the children (bomb, smoke, obstacle, explosion, debris) ---------------------------------------


def _bomb_hits_obstacle(a: Airship, art: AirshipArt, b: Bomb) -> Child | None:
    """``0x414280(self, 0x800000)``: an ``Obstacle`` that is not yet flagged and whose box overlaps."""
    for ch in a.children:
        if ch.kind == OBSTACLE and not ch.hit:
            if boxes_overlap(art.bomb_box, (b.x, b.y), art.obstacle_box, (ch.x, ch.y)):
                return ch
    return None


def update_bomb(state: GameState, a: Airship, b: Bomb) -> bool:
    """``0x41B8A0``: one tick of a bomb; ``False`` = removed (flew out, or struck and flagged)."""
    art = state.level.airship_art
    b.age += 1
    if b.branch:  # struck an Obstacle: it flies back up and away
        b.c += 1
        b.anchor += 1
        b.y -= 1
        b.angle += STRUCK_ANGLE_STEP
        if state.tick_count & PUFF_PERIOD_MASK == 0:
            a.smoke.append(Smoke(b.x << 16, b.y << 16, b.size + PUFF_EXTRA, bomb_layer=True))
        if b.size < STRUCK_FLAG_BELOW and a.centred:  # the previous tick's size
            a.hit_pending = True  # §2.64 consumes it; here it is only a flag
            a.hits_flagged += 1
            return False
    else:
        b.c -= 1
        b.anchor += 1
    size = bomb_size(b.c)
    b.x = bomb_x(b.anchor, b.aim, size)
    b.hurting = bomb_hurts(size)
    if b.hurting and not b.branch and art is not None:
        hit = _bomb_hits_obstacle(a, art, b)
        if hit is not None:
            hit.hit = True
            b.branch = 1
    b.size = size
    return not (size >= BOMB_MAX_SIZE or size < BOMB_MIN_SIZE)


def _advance_clip(pos: int, clip) -> tuple[int, bool]:
    """``0x4161B0``: one clip step; ``(new position, still playing)``."""
    pos += clip.rate
    return pos, pos < len(clip.poses) * 256


def _sine(state: GameState):
    """The EXE's sine table, or ``None`` when it was not read."""
    return state.level.wheel_sine or state.level.sine_table


def _blow_up(state: GameState, a: Airship, art: AirshipArt, ch: Child) -> None:
    """``0x41ABD0``: a flagged ``Obstacle`` turns into its stones (``0x430690(self, 0x1400)``) and its
    child explodes (``0x42FD40(child, 0)``: ``EINS``, sound ``0x0A``, hurts for 10 hero ticks, marks the
    ``0x10000`` entities in its box once, eight debris).  The stones touch nothing.  They draw from the
    debris stream ``boom_rand``, so the Airship's own draws do not move."""
    if art.obstacle is not None:
        kept = [(sp.dx, sp.dy) for sp in reversed(art.obstacle.poses[0])]  # as stored
        # +0x54 of a rock is 0: nothing but a hero's attack writes it
        a.rubble.append(Rubble(ch.x, ch.y, spawn_pieces(ch.x, ch.y, 0, state.boom_rand, tuple(kept))))
    ex = Explosion(ch.x, ch.y)
    a.explosions.append(ex)
    state.emit_sound(SND_EXPLOS1, (ch.x, ch.y))
    left, top, right, bottom = art.eins_box
    apply_attack_sources(
        state, [("bomb", (ch.x + left, ch.y + top, ch.x + right, ch.y + bottom), 0.0)]
    )
    a.blast_debris.extend(make_debris(state, ch.x, ch.y))


def _update_rubble(state: GameState, rb: Rubble) -> bool:
    """``0x430840`` / ``0x4308F0``: one tick; ``False`` once no stone is on the frame (the wide view's
    own right edge) or the rock's place left the class-0 window."""
    update_pieces(rb.stones)
    cam, m = state.camera, STONE_MARGIN
    seen = any(
        -m <= (x >> 16) - cam.cam_x <= state.view_w + m and -m <= (y >> 16) - cam.cam_y <= 240 + m
        for x, y, _vx, _vy in rb.stones
    )
    return seen and not (
        state.tick_count % DESPAWN_PERIOD == CLASS_0_PHASE
        and not _inside(state, rb.x, rb.y, MEGA_MARGINS[0])
    )


def update_children(state: GameState, a: Airship) -> None:
    """Everything the Airship made, after the Airship's own update [H order]."""
    art = state.level.airship_art
    tick = state.tick_count
    # a blast made this tick first advances on the next one (its 10 hurt ticks start now)
    a.explosions = [ex for ex in a.explosions if advance_explosion(ex, art.eins)]
    a.blast_debris = [d for d in a.blast_debris if advance_debris(d)]
    a.rubble = [rb for rb in a.rubble if _update_rubble(state, rb)]
    # Before the bombs: a rock is older than the bomb that strikes it, so it has the lower pool slot
    # and sees the mark on the next tick [M, §2.63.r].
    for ch in [ch for ch in a.children if ch.hit and ch.kind == OBSTACLE]:
        a.children.remove(ch)
        _blow_up(state, a, art, ch)
    a.bombs = [b for b in a.bombs if update_bomb(state, a, b)]
    keep_smoke: list[Smoke] = []
    for sm in a.smoke:
        sm.x16 += sm.vx16
        sm.y16 += sm.vy16
        sm.pos += art.tail.rate
        if sm.pos < len(art.tail.poses) * 256:
            keep_smoke.append(sm)
    a.smoke = keep_smoke
    keep: list[Child] = []
    for ch in a.children:
        if ch.kind == ENDSPIKES and art.spikes is not None:
            ch.pos = _advance_clip(ch.pos, art.spikes)[0] % (len(art.spikes.poses) * 256)
        gone = tick % DESPAWN_PERIOD == CLASS_0_PHASE and not _inside(
            state, ch.x, ch.y, MEGA_MARGINS[0]
        )
        if not gone:
            keep.append(ch)
    a.children = keep
    keep_slam: list[Slam] = []
    tail = art.tail
    for sl in a.slam:
        if sl.delay > 0:  # hidden: it waits [H: its clip waits too]
            sl.delay -= 1
            keep_slam.append(sl)
            continue
        sl.x16 += sl.vx16
        sl.y16 += sl.vy16
        sl.pos += tail.rate
        if sl.pos < len(tail.poses) * 256:
            keep_slam.append(sl)
    a.slam = keep_slam
    _advance_hit_fx(a, art)
    _prune_pots(state)


def _advance_hit_fx(a: Airship, art: AirshipArt) -> None:
    """The explosions and pieces of a hit (``0x41B740``, ``0x41B790``): both drift +1 px per tick."""
    keep_blasts: list[Blast] = []
    for bl in a.blasts:
        bl.x16 += FX_DRIFT16
        bl.pos += art.eins.rate if art.eins is not None else 0
        if art.eins is not None and bl.pos < len(art.eins.poses) * 256:
            keep_blasts.append(bl)
    a.blasts = keep_blasts
    keep_pieces: list[Piece] = []
    for pc in a.pieces:
        pc.vy16 += PIECE_GRAVITY16
        pc.x16 += pc.vx16 + FX_DRIFT16
        pc.y16 += pc.vy16
        pc.pos += PIECE_RATES[pc.kind]
        pc.age += 1
        if pc.age < PIECE_LIFE:
            keep_pieces.append(pc)
    a.pieces = keep_pieces


def _prune_pots(state: GameState) -> int:
    """The made ``Krug`` is a class-1 entity: gone once outside margins (160, 110) [H phase]."""
    pots = state.entities.pots
    if state.tick_count % DESPAWN_PERIOD != 1:
        return 0
    gone = [
        p for p in pots if p.gnmy_index < 0 and not _inside(state, p.x, p.y, MEGA_MARGINS[1])
    ]
    for p in gone:
        pots.remove(p)
    return len(gone)


# --- the per-tick step ----------------------------------------------------------------------------


def step_airship(state: GameState) -> None:
    """The entity pass: the spawn, the update, then the children.  Called after ``step_finale`` so that
    ``cam.x`` has already moved this tick (§2.63.l)."""
    a = state.entities.airship
    if a is None or state.level.airship_art is None:
        return
    if not a.spawned:
        cam = state.camera
        if (
            state.tick_count % SPAWN_PERIOD == a.window  # [H] phase, as ForceScrolling's
            and in_spawn_window(a.place_x, a.place_y, cam.cam_x, cam.cam_y, MEGA_MARGINS[a.window])
        ):
            init_airship(state, a)
        return
    spawn_x = spawn_test_x(state)
    _spawner(state, a, spawn_x)
    if a.form == BOSS:
        update_boss(state, a, spawn_x)
    else:
        x_test = camera_test_x(state.camera.cam_x, state.level.width_px)
        sine = state.level.wheel_sine or state.level.sine_table
        update_big(state, a, x_test, sine, spawn_x)
    update_children(state, a)
    step_banner(state, a)  # the banner entity, after the Airship that made it [H order]


# --- hero contact ---------------------------------------------------------------------------------


def airship_hurt_sources(state: GameState):
    """The Airship's hurting boxes for the hero's contact loop: a bomb for its six ticks (``0x20``: a
    spin protects), the floor spikes (``0x200020``: it does not) and the blast of an ``Obstacle``
    (``0x200020``).  All closed boxes, none can be landed on [V rule §2.13.g, H: closed]."""
    a = state.entities.airship
    art = state.level.airship_art
    if a is None or art is None:
        return
    for b in a.bombs:
        if b.hurting:
            yield HurtSource(
                art.bomb_box, (b.x, b.y), False, True, False, "airship bomb",
                HURT_BY_AIRSHIP_BOMB, b,
            )  # fmt: skip
    for ch in a.children:
        if ch.kind == ENDSPIKES:
            yield HurtSource(
                art.spikes_box, (ch.x, ch.y), True, True, False, "airship spikes",
                HURT_BY_AIRSHIP_SPIKES, ch,
            )  # fmt: skip
    for ex in a.explosions:
        if ex.hurting:
            yield HurtSource(
                art.eins_box, (ex.x, ex.y), True, True, False, "airship blast",
                HURT_BY_AIRSHIP_BLAST, ex,
            )  # fmt: skip


# --- draw -----------------------------------------------------------------------------------------


def _screen(x: int, y: int, cam_x: int, cam_y: int) -> tuple[int, int]:
    return x - cam_x, y - cam_y


def _blit_scaled(
    fb, clip, pose: int, palettes, x: int, y: int, per_mille: int, hidden: int = 0
) -> None:
    """:func:`ballon._blit_scaled` for the Airship, minus every layer that lies wholly off the frame:
    a ``BOSS`` at 2.4 times its size (and a bomb at 2.0) is expensive to scale and is off screen
    for its first 30 ticks.  The geometry is :func:`ballon.scaled_layer`'s, so what is drawn is the
    same pixels; only the work that no pixel can show is skipped.  A layer whose slot (``flags & 7``)
    has its bit in ``hidden`` is not drawn (``0x40C72A``: the actor's ``+0x70``)."""
    if clip is None or not clip.poses or per_mille <= 0:
        return
    width, height = fb.width, fb.height
    for layer in clip.poses[min(max(pose, 0), len(clip.poses) - 1)]:
        if hidden >> (layer.flags & 7) & 1:
            continue
        w = max(1, layer.width * per_mille // 1000) if per_mille != 1000 else layer.width
        h = max(1, layer.height * per_mille // 1000) if per_mille != 1000 else layer.height
        lx = x + (layer.dx * per_mille // 1000 if per_mille != 1000 else layer.dx)
        ly = y + (layer.dy * per_mille // 1000 if per_mille != 1000 else layer.dy)
        if lx >= width or ly >= height or lx + w <= 0 or ly + h <= 0:
            continue
        slot = clip.palette_slot if layer.palette_slot is None else layer.palette_slot
        indices, w, h, dx, dy = scaled_layer(layer, per_mille)
        fb.blit_sprite(indices, w, h, palettes(slot), x + dx, y + dy)


def _blit_turned(
    fb, clip, pose: int, palettes, x: int, y: int, size: int, angle: int, sine,
    hidden: int = 0, **how,
) -> None:  # fmt: skip
    """:func:`_blit_scaled` with the angle word: :func:`turnsprite.draw_turned` per layer."""
    for layer in clip.poses[min(max(pose, 0), len(clip.poses) - 1)]:
        if hidden >> (layer.flags & 7) & 1:
            continue
        slot = clip.palette_slot if layer.palette_slot is None else layer.palette_slot
        draw_turned(fb, palettes(slot), layer, x, y, size, angle, sine, **how)


def _draw_puff(fb, art: AirshipArt, sm: Smoke, palettes, cam_x: int, cam_y: int) -> None:
    at = _screen(sm.x, sm.y, cam_x, cam_y)
    _blit_scaled(fb, art.tail, sm.pos >> 8, palettes, *at, sm.size)


def _draw_bombs(fb, state: GameState, a: Airship, palettes, cam_x: int, cam_y: int, *, front) -> None:
    """The bombs and a struck bomb's puffs on this side of the tiles, far ones first.  A turned sprite
    goes one bucket below its layer (``0x40CD27``), so a struck bomb is behind its own puffs."""
    art = state.level.airship_art
    queue = [(-2 * bomb_layer(b.size) - (b.angle & 1023 != 0), b) for b in a.bombs]
    queue += [(-2 * bomb_layer(sm.size), sm) for sm in a.smoke if sm.bomb_layer]
    for _depth, e in sorted(queue, key=lambda item: item[0]):
        if (bomb_layer(e.size) < 8) != front:
            continue
        if isinstance(e, Smoke):
            _draw_puff(fb, art, e, palettes, cam_x, cam_y)
        else:
            at = _screen(e.x, e.y, cam_x, cam_y)
            _blit_turned(fb, art.bomb, e.pose, palettes, *at, e.size, e.angle, _sine(state))


def draw_airship(fb, state: GameState, palettes, cam_x: int, cam_y: int, bucket: int) -> None:
    """One depth bucket: ``BELOW`` the tiles (BOSS 28, smoke 27, bombs below size 1000: layers 22...9),
    ``BEHIND`` the hero (Obstacle 7, EndSpikes 0, the hull 1), ``FRONT`` (bombs from size 1000: layer 2,
    the stones, the debris, the blast).  The BOSS is scaled by ``+0x98`` per mille and turned by
    ``+0x9C`` about its origin, a bomb by its size and ``+0x94`` (§2.63.r)."""
    a = state.entities.airship
    art = state.level.airship_art
    if a is None or art is None or not a.spawned:
        return
    if bucket == BELOW:
        if a.form == BOSS:
            _blit_turned(
                fb, art.boss, 0, palettes, *_screen(a.x, a.y, cam_x, cam_y), a.distance, a.angle,
                _sine(state), hidden=a.vent_mask, cache=TILTED, crop=True,
            )  # fmt: skip
        for sm in a.smoke:
            if not sm.bomb_layer:
                _draw_puff(fb, art, sm, palettes, cam_x, cam_y)
        if art.eins is not None:  # the hit's explosions (layer 27), then its pieces (layer 8)
            for bl in a.blasts:
                _blit_scaled(
                    fb, art.eins, bl.pos >> 8, palettes,
                    (bl.x16 >> 16) - cam_x, (bl.y16 >> 16) - cam_y, bl.size,
                )  # fmt: skip
        for pc in a.pieces:
            clip = art.deb[pc.kind]
            if clip is not None and clip.poses:
                _blit_scaled(
                    fb, clip, (pc.pos >> 8) % len(clip.poses), palettes,
                    (pc.x16 >> 16) - cam_x, (pc.y16 >> 16) - cam_y, 1000,
                )  # fmt: skip
        _draw_bombs(fb, state, a, palettes, cam_x, cam_y, front=False)
        return
    if bucket == BEHIND:
        for ch in a.children:
            if ch.kind == OBSTACLE and art.obstacle is not None:
                _blit_scaled(
                    fb, art.obstacle, 0, palettes, *_screen(ch.x, ch.y, cam_x, cam_y), 1000
                )
        for ch in a.children:
            if ch.kind == ENDSPIKES and art.spikes is not None:
                _blit_scaled(
                    fb, art.spikes, ch.pos >> 8, palettes,
                    *_screen(ch.x, ch.y, cam_x, cam_y), 1000,
                )  # fmt: skip
        if a.form == BIG:
            y = a.y + a.bob_px + TILE_DY - cam_y
            for i in range(tile_count(state.view_w)):
                _blit_scaled(
                    fb, art.big, 0, palettes, tile_origin_x(a.texture16, cam_x, i) - cam_x, y, 1000
                )
        return
    _draw_bombs(fb, state, a, palettes, cam_x, cam_y, front=True)
    if art.eins is not None:
        for ex in a.explosions:
            if ex.age:  # an entity made in a tick is first drawn in the next [M]
                _blit_scaled(
                    fb, art.eins, ex.pos >> 8, palettes, *_screen(ex.x, ex.y, cam_x, cam_y), 1000
                )
    for rb in a.rubble:  # layer 2, over the blast; the first stone on top (the queue is LIFO)
        for sp, (x, y, _vx, _vy) in zip(art.obstacle.poses[0], reversed(rb.stones)):
            slot = art.obstacle.palette_slot if sp.palette_slot is None else sp.palette_slot
            fb.blit_sprite(
                sp.indices, sp.width, sp.height, palettes(slot), (x >> 16) - cam_x, (y >> 16) - cam_y
            )
    for d in a.blast_debris:
        if not d.age:
            continue
        clip = art.deb[d.kind]
        if clip is not None and clip.poses:
            _blit_scaled(
                fb, clip, (d.pos >> 8) % len(clip.poses), palettes,
                (d.x16 >> 16) - cam_x, (d.y16 >> 16) - cam_y, 1000,
            )  # fmt: skip
    for sl in a.slam:
        if sl.delay <= 0:
            _blit_scaled(
                fb, art.tail, sl.pos >> 8, palettes,
                (sl.x16 >> 16) - cam_x, (sl.y16 >> 16) - cam_y, 1000,
            )  # fmt: skip


def draw_airship_banner(fb, state: GameState, palettes) -> None:
    """Banner kind 6 (``SECH`` of ``Inserts``), screen space at (view_w // 2, view height / 3), drawn
    for its 180 ticks.  Unscaled and unwobbled as kind 4 [H]: the sway of ``0x427C50`` is unread."""
    a = state.entities.airship
    clips = state.level.entry_clips
    clip = clips.get("SECH") if clips else None
    if a is None or a.banner_ttl <= 0 or clip is None or not clip.poses:
        return
    rate = clip.rate if clip.rate > 0 else 64
    pose = ((BANNER_LIFETIME - a.banner_ttl) * rate // 256) % len(clip.poses)
    x, y = banner_anchor(state.view_w)
    for layer in clip.poses[pose]:
        slot = clip.palette_slot if layer.palette_slot is None else layer.palette_slot
        pal = palettes(slot) if callable(palettes) else palettes
        fb.blit_sprite(layer.indices, layer.width, layer.height, pal, x + layer.dx, y + layer.dy)


# --- report and snapshot --------------------------------------------------------------------------


def airship_report(state: GameState) -> str:
    """The ``airship:`` block of the slice report; empty without an Airship."""
    a = state.entities.airship
    if a is None:
        return ""
    if not a.spawned:
        return "airship: not yet spawned\n  " + RULES_LINE
    head = (
        f"airship: form {a.phase_name} (step {a.counter}), state {a.state}, at ({a.x}, {a.y}), "
        f"{a.forms} forms, {a.bombs_made} bombs, {a.obstacles_made} obstacles, {a.spikes_made} spikes, "
        f"{a.pots_made} pots, {a.slams} slams, {a.crushes} crushes, {a.hits_flagged} hit flags, "
        f"{a.hits_counted} hits counted (total {state.airship_hits}), vent mask {a.vent_mask:#04x}, "
        f"{a.puffs_made} puffs, {a.blasts_made} explosions"
    )
    if a.defeated:
        end = a.end_tick if a.end_tick >= 0 else "not yet"
        head += f"; DEFEATED at tick {a.defeat_tick}, banner tick {a.banner_tick}, end tick {end}"
    return "\n".join([head, *a.log, f"  {RULES_LINE}"])


_SCALARS = (
    "spawned form counter x16 y16 vx16 vy16 state timer near pot_timer distance angle hit_countdown "
    "bombs_left sway sway_v sway_t centred texture16 phase bob_px deck hit_pending hits_flagged forms "
    "bombs_made obstacles_made spikes_made pots_made slams crushes pushes hurts first_form_tick "
    "defeated vent_mask defeat_tick banner_tick banner_ttl dissolving end_tick blast_rate "
    "hits_counted puffs_made blasts_made"
).split()


def capture_airship(state: GameState) -> dict:
    a = state.entities.airship
    if a is None:
        return {"airship": ()}
    return {
        "airship": (
            tuple(int(getattr(a, f)) for f in _SCALARS),
            a.rng.state,
            tuple((b.x, b.y, b.anchor, b.aim, b.c, b.size, b.branch, b.angle, int(b.hurting), b.age) for b in a.bombs),
            tuple((s.x16, s.y16, s.size, s.pos, s.vx16, int(s.bomb_layer), s.vy16) for s in a.smoke),
            tuple((c.kind == OBSTACLE, c.x, c.y, int(c.hit), c.pos) for c in a.children),
            tuple((e.x, e.y, e.vx16, e.age, e.pos) for e in a.explosions),
            tuple((d.kind, d.x16, d.y16, d.vx16, d.vy16, d.pos, d.age) for d in a.blast_debris),
            tuple((s.x16, s.y16, s.vx16, s.vy16, s.delay, s.pos) for s in a.slam),
            # LV-32: the hit's blasts and pieces, the kept hit count and the session's defeat flag
            tuple((b.x16, b.y16, b.size, b.pos) for b in a.blasts),
            tuple((p.kind, p.x16, p.y16, p.vx16, p.vy16, p.pos, p.age) for p in a.pieces),
            state.airship_hits,
            int(state.airship_defeated),
            tuple((r.x, r.y, tuple(tuple(p) for p in r.stones)) for r in a.rubble),  # §2.63.r
        )
    }


def restore_airship(state: GameState, snapshot: Snapshot) -> None:
    ents = state.entities
    ents.airship = new_airship(state.level)
    a = ents.airship
    data = snapshot.airship
    if a is None or not data:
        return
    scalars, rng, bombs, smoke, children, explosions, debris, slam, *more = data
    if more:  # saves of LV-31 carry no part-2 state
        blasts, pieces, hits, defeated, *rubble = more
        for x, y, stones in rubble[0] if rubble else ():  # older saves have none
            a.rubble.append(Rubble(x, y, [[int(v) for v in stone] for stone in stones]))
        a.blasts = [Blast(*c) for c in blasts]
        a.pieces = [Piece(*c) for c in pieces]
        state.airship_hits, state.airship_defeated = hits, bool(defeated)
    for name, value in zip(_SCALARS, scalars):
        current = getattr(a, name)
        setattr(a, name, bool(value) if isinstance(current, bool) else value)
    a.rng = MsvcRand(rng)
    a.bombs = [Bomb(*c[:8], hurting=bool(c[8]), age=c[9]) for c in bombs]
    a.smoke = [Smoke(*c[:5], bool(c[5]), *c[6:7]) for c in smoke]  # older saves have no vy16
    a.children = [Child(OBSTACLE if c[0] else ENDSPIKES, c[1], c[2], bool(c[3]), c[4]) for c in children]
    a.explosions = [Explosion(*c) for c in explosions]
    a.blast_debris = [Debris(*c) for c in debris]
    a.slam = [Slam(*c) for c in slam]
