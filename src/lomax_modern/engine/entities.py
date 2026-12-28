"""Player, input and entity records for the engine core.

The four physics constants below are measured from the retail ``LOMAX.EXE``
player-movement code (a read-only ``objdump`` pass, 2026-11-19), recorded in
``docs/file-formats.md`` §2.9.  The original stores position and velocity as
16.16 fixed point; the values here are the same rates in float pixels per
60 Hz tick.  They are stated so a test can assert on them rather than on magic
numbers, and each carries its measured virtual address next to the value.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, ClassVar

#: Simulation rate: the original runs a 60 Hz logic tick (``WINMM.timeSetEvent``,
#: ``docs/roadmap/15-strategy-report.md`` §6).
TICK_RATE = 60

#: One tick in seconds.
TICK_SECONDS = 1.0 / float(TICK_RATE)

#: The ``Tonn`` barrel's flat-floor speed, pixels per tick (120 px/s at 60 Hz).
#: Measured: ``mov ebp, 0x20000`` (2.0 in 16.16 fixed point) at VA ``0x426E28``,
#: the terrain-0 max speed stored to the max-speed global ``0x49C4B4``
#: (``docs/file-formats.md`` §2.9). Terrain type 1 (cell bits 0x30 >> 4 == 1)
#: swaps it for a directional 1.5/2.5 instead.  It is **not** the hero's speed
#: (FL27): the hero uses ``MOVE_ROWS`` below.  Kept for the Tonn override, the
#: pose-rate display and the solver's cost estimate.
WALK_SPEED = 2.0


@dataclass(frozen=True)
class MoveRow:
    """One row of the hero's horizontal-movement table (16.16 values as px/tick)."""

    max_left: float  # table field 0 (negative on flat rows)
    max_right: float  # table field 8
    accel: float  # +0xC
    over_speed_decay: float  # +0x10: |vx| beyond the maximum approaches the rest target
    no_key_decay: float  # +0x14: neither direction held
    rest: float = 0.0  # table field +4: the speed the decays approach


#: The hero's movement table at VA ``0x464450`` (10 rows of six ``s32``, stride 24,
#: ``docs/file-formats.md`` §2.17.d, §2.26.b).  Row index: dying 9 (death timer
#: ``0x59C708`` != 0); airborne 0; else floor kind + 1 (flat 1, shallow 2, steep 3); plus 4
#: when the run button (held mask ``0x000A``, ``0x40FC65``) is down.  Rows 2, 3, 7 are for
#: a cell that falls to the right; :func:`mirror_row` gives the mirrored cell.  NOT
#: modelled: row 8 (pushing an object; no push state) and, in ``step_player``, row 9
#: (the dying hero runs ``step_dying``, not ``step_player``).
MOVE_ROW_AIR = MoveRow(-3.0, 3.0, 0.125, 0.03125, 0.03125)  # row 0
MOVE_ROW_FLAT = MoveRow(-3.0, 3.0, 0.125, 0.0078125, 0.09375)  # row 1
MOVE_ROW_SHALLOW = MoveRow(-2.0, 3.5, 0.125, 0.0078125, 0.09375)  # row 2
MOVE_ROW_STEEP = MoveRow(4.0, 4.0, 0.125, 0.0625, 0.09375, rest=4.0)  # row 3
MOVE_ROW_AIR_RUN = MoveRow(-3.0, 3.0, 0.125, 0.0625, 0.0625)  # row 4
MOVE_ROW_FLAT_RUN = MoveRow(-4.0, 4.0, 0.125, 0.0078125, 0.125)  # row 5
MOVE_ROW_SHALLOW_RUN = MOVE_ROW_FLAT_RUN  # row 6: the same values as row 5
MOVE_ROW_STEEP_RUN = MoveRow(5.0, 5.0, 0.125, 0.0625, 0.125, rest=5.0)  # row 7
MOVE_ROW_DYING = MoveRow(-1.0, 1.0, 0.125, 0.0078125, 0.09375)  # row 9


def mirror_row(row: MoveRow) -> MoveRow:
    """The row for a cell that rises to the right: fields 0 and 8 swapped and negated,
    the rest target negated (``0x410392``-``0x4103B0``, §2.26.b)."""
    return MoveRow(
        -row.max_right,
        -row.max_left,
        row.accel,
        row.over_speed_decay,
        row.no_key_decay,
        -row.rest if row.rest else 0.0,
    )


def select_move_row(
    airborne: bool,
    floor_kind: int,
    mirror: bool,
    run: bool,
    dying: bool = False,
) -> MoveRow:
    """The movement-table row (``0x40FC2D``-``0x40FC8D``, §2.26.b); pushing (row 8) is absent.

    ``floor_kind`` is the kind latched at the end of the previous tick (0 flat, 1
    shallow, 2 steep) and ``mirror`` the cell's rises-to-the-right bit.
    """
    if dying:
        return MOVE_ROW_DYING
    if airborne:
        return MOVE_ROW_AIR_RUN if run else MOVE_ROW_AIR
    rows = (
        (MOVE_ROW_FLAT, MOVE_ROW_SHALLOW, MOVE_ROW_STEEP),
        (MOVE_ROW_FLAT_RUN, MOVE_ROW_SHALLOW_RUN, MOVE_ROW_STEEP_RUN),
    )[1 if run else 0]
    if floor_kind not in (1, 2):
        return rows[0]
    return mirror_row(rows[floor_kind]) if mirror else rows[floor_kind]


def approach(a: float, b: float, c: float) -> float:
    """Move ``a`` toward ``b`` by ``c`` without overshooting (``0x413A80``)."""
    if a < b:
        return min(a + c, b)
    return max(a - c, b)

#: Gravity, pixels per tick squared (1350 px/s^2 at 60 Hz).
#: Measured: ``add eax, 0x6000`` (0.375 in 16.16 fixed point) added to ``vy``
#: each airborne tick at VA ``0x410BB8`` (``docs/file-formats.md`` §2.9); a held
#: slide/down input uses 0.125 (``0x2000``) instead.
GRAVITY = 0.375

#: Jump impulse, pixels per tick (an upward velocity of 240 px/s at 60 Hz).
#: Measured: ``mov ds:0x59F250, 0xFFFC0000`` (−4.0 in 16.16 fixed point) at VA
#: ``0x41083C`` (also ``0x4108B7``/``0x410929``/``0x4109D1``/``0x412DAB``/
#: ``0x412EC2``) (``docs/file-formats.md`` §2.9). Stomps/springs use −5.0/−6.0.
JUMP_SPEED = -4.0

#: Ground-follow tolerance in px: a grounded player is snapped onto the floor
#: surface when ``|feet - floor|`` is within it.  [V] comparison at
#: 0x410F09-0x410F5E (18 px with 0x52C704 != 0, 3 px when 0); which one applies
#: in play is [H].
GROUND_FOLLOW_TOLERANCE_PX = 18

#: Terminal fall speed, pixels per tick (360 px/s at 60 Hz).
#: Measured: ``vy`` is clamped to ``0x60000`` (6.0 in 16.16 fixed point) at VA
#: ``0x410BC2`` (``docs/file-formats.md`` §2.9).
MAX_FALL = 6.0

#: Ticks of ``LND1`` after a straight-jump touchdown: the landing counter
#: ``0x59F1CC`` is written with 10 there (``0x410E96``-``0x410EBF``;
#: ``docs/file-formats.md`` §2.6.2 b).
LANDING_TICKS = 10

#: The jump lockout ``0x59E764`` in ticks: a launch at ``vx == 0`` — the
#: straight kind, state bit ``0x2`` — sets 10, a launch at ``vx != 0`` sets 5
#: (``0x4106DE``-``0x41070B``, §2.6.2 b).
JUMP_LOCKOUT_STRAIGHT = 10
JUMP_LOCKOUT_MOVING = 5

#: The jump clip's rate **while the lockout runs**, in 1/256 poses per tick:
#: 64, one pose every 4 ticks (§2.6.2 a rows 14/20).  Once it reaches 0 the
#: pose is forced from ``vy`` at rate 0 (row 19, ``0x411975``).
JUMP_LOCKOUT_RATE = 64

#: ``FLO1`` and ``FLO2``'s own clip rate, in 1/256 poses per tick — the fast-fall
#: clips, not a slow float (§2.6.2 a rows 18/21).
FLO1_RATE = 64
FLO2_RATE = 68

#: The fast-fall clips take over at ``vy`` >= 2.5 px/tick downward
#: (``cmp vy, 0x28000`` / ``jl`` at ``0x411A33``; §2.6.2 a rows 18/21).
FASTFALL_MIN_VY = 2.5

#: ``vy`` gates for the post-lockout jump pose, ``vy`` positive downward
#: (§2.6.2 d "Air poses follow ``vy``, not time", ``0x411A68``-``0x411AB5`` and
#: ``0x411BEB``-``0x411C38``): above 1.0 pose 6, above -0.5 pose 5, above -2.0
#: pose 4, otherwise 3 — plus pose 2 while ``vy`` is still at or above -3.5
#: (``JMP1``) / -3.875 (``JMP2``).
AIR_POSE6_MIN_VY = 1.0
AIR_POSE5_MIN_VY = -0.5
AIR_POSE4_MIN_VY = -2.0
AIR_POSE2_MAX_VY_STRAIGHT = -3.5
AIR_POSE2_MAX_VY_MOVING = -3.875

#: The jump kind at a fresh level entry: state bit 0x2 is *set* (``0x42AC3B``),
#: i.e. the straight kind (``JMP1``/``FLO1``).  **[V]** (Q40a, §2.10.c).  Applied
#: by ``new_game_state``; a bare ``Player(...)`` keeps ``False`` (the build's
#: state-0 / respawn kind) so direct fixtures are unchanged.
JUMP_STRAIGHT_AT_LEVEL_START = True

#: A Start placement ``(sx, sy)`` puts the hero's feet origin (bottom centre) at
#: ``(sx, sy - 40)`` (``0x42AC22``-``0x42AC3E``, §2.10.c, [V]).
START_FEET_OFFSET_Y = 40

#: Hold-to-rise counter ``0x59E94C`` (16.16).  Jump held in the air with the
#: lockout clear: ``new = counter - 0x800``; ``vy -= new``; ``counter = new``
#: (``0x4105D4``-``0x4105E7``).  Not held -> counter := -1 (``0x4105AD``).
#: The normal launch (``0x410667``) sets 0x9800; the other launch kinds
#: (0xA800 at ``0x41065B``, 0xB000 at ``0x4106A5``) are NOT modelled.
JUMP_HOLD_START = 0x9800
JUMP_HOLD_STEP = 0x800
JUMP_HOLD_RELEASED = -1
#: 16.16 fixed point -> pixels per tick.
JUMP_HOLD_SCALE = 1.0 / 65536
BREATH_MAX = 120  # [V] §2.41.f: 0x410DF3 (landing) and 0x40FA23 (level build)

#: ``DUCK``'s own clip rate in 1/256 poses per tick: 65, one pose every ~3.94
#: ticks (§2.6.2 a row 23, [V]).  *When* the clip is selected is [H]: this
#: engine ducks while grounded and Down is held.
DUCK_RATE = 65

#: ``DUCK``'s pose count (§2.6.2 a row 23 / Appendix A row 7, [M]).  The clip is
#: one-shot: it holds the last pose (``0x4161B0``) instead of wrapping.
DUCK_POSES = 6

#: The idle cycle (§2.6.2 a rows 30-31, d "Idle").  The idle counter ``0x46ABBC``
#: is compared with the threshold ``0x52C584``, which is 100 at level start
#: (``0x40F986``, [V]); row 30 draws ``STA1`` pose 0 (rate 0) while the counter
#: is below it, and sets a new threshold of ``30 + (rand & 63)`` ticks [V].
IDLE_START_THRESHOLD = 100  # [V] 0x40F986
IDLE_MIN_THRESHOLD = 30  # [V] row 30: 30 + (rand & 63)
IDLE_THRESHOLD_MASK = 63
#: Row 31: when the played clip wraps the threshold becomes 10,000 so row 30
#: re-freezes ``STA1`` next tick [V].
IDLE_REFREEZE_THRESHOLD = 10_000  # [V] row 31: the post-wrap sentinel
#: Row 31's played clips: their own rates in 1/256 poses per tick and pose counts
#: [M] (Appendix A / §2.6.2 d).
STA1_RATE = 64  # [M] row 31 (the clip's own rate)
STA2_RATE = 68  # [M] row 31
STA1_POSES = 7  # [M] Appendix A / §2.6.2 d
STA2_POSES = 10  # [M]

#: Lives and coins (docs/file-formats.md §2.12.c, §2.10.b/d).
STARTING_LIVES = 3  # [V] 0x40EE06
MAX_LIVES = 30  # [V] 0x42CA37, the cap on lives
COIN_VALUE = 1  # [V] one coin is worth 1
COINS_PER_LIFE = 100  # [V] 0x42C81D area: 100 coins = +1 life
MONEYBAG_BURST_COINS = 3  # [V] 0x428323-0x428373: a Moneybag bursts into 3 coins
#: Exit trigger: the hero's x must be past the last 50 px of the plane and the feet
#: within 48 px of the Exit's y; the Exit's own x is not read [V] 0x427701-0x42772B.
EXIT_ZONE_PX = 50  # [V] 0x427701-0x42772B
EXIT_Y_TOLERANCE_PX = 48  # [V] 0x427701-0x42772B
#: A Revive is touched when its point is inside the hero box extended this far
#: below [V] 0x4277F0-0x427831.
REVIVE_SLACK_BELOW_PX = 20  # [V] 0x4277F0-0x427831
#: Ticks between a hit and the respawn in the original; documented, NOT modelled
#: (the engine respawns immediately) [derived].
DEATH_TICKS_HIT_TO_RESPAWN = 214  # [derived] §2.10.d
#: The engine's fail rule: the hero's box bottom (y + height) reaches
#: ``level.height_px`` [H].  The original's pit is 60 px below the view bottom
#: (0x4101B4-0x41025A) but the camera is FL12 and the off-map border is solid, so
#: the hero never gets further than the plane's bottom edge.
FAIL_AT_PLANE_BOTTOM = True  # [H]

#: Henchlemming constants (docs/file-formats.md §2.13.j).  16.16 values are raw
#: fixed-point ints.  Grades: [V] verified in the exe, [M] measured, [H] hypothesis.
HENCH_TAKEOFF_VX = 0x10000  # [V] ±1.0, 0x42DEFE/0x42DF0C
HENCH_TAKEOFF_VY = -0x40000  # [V] -4.0, 0x42DF13
HENCH_GRAVITY = 0x4000  # [V] 0.25 added to vy per airborne tick, 0x42DF36
HENCH_GROUND_TICKS = 10  # [V] 0x42DDB3 / 0x42DEAB / 0x42DF78
HENCH_SHORT_REST = 20  # [V] 0x42DE89
HENCH_LONG_REST_BASE = 60  # [V] 60 + (x & mask), 0x42DE9F-0x42DEA2
HENCH_LONG_REST_MASK = 0x7F  # [V] 0x42DE9F-0x42DEA2
HENCH_REST_MATCH_MASK = 7  # [V] (x ^ hero x) & 7, 0x42DE84
HENCH_FIRST_REST_MASK = 0x1F  # [V] first rest = x & 31, 0x42DDC7
HENCH_FACING_BIT = 0x10  # [V] faces left when x & 16, 0x42DDAB
HENCH_AHEAD_SAME_KIND = 80  # [V] px, 0x42DED8
HENCH_AHEAD_Y_OFFSET = 16  # [V] window is |dy + 16| < 40, 0x4146EB-0x4146F3
HENCH_AHEAD_Y_WINDOW = 40  # [V] 0x4146EB-0x4146F3
HENCH_LOOKAHEAD_COLUMNS = 3  # [V] n = 3 -> 4 columns, 0x42DEEB
LOOKAHEAD_COLUMN_PX = 16  # [V] column step of 0x414510
LOOKAHEAD_STEP_LIMIT = 16  # [V] px, a floor this far above/below turns, 0x41457D
LANDING_DEPTH_LIMIT = 8  # [V] px, 0x4144A9
PROBE_ROWS = 4  # [V] 0x414466 / 0x41453D
#: Airborne pose thresholds on vy (16.16): < -3.0 pose 1, < -1.0 pose 2,
#: < 0.5 pose 3, < 2.0 pose 4, else 5 (0x42DF94/0x42DFA3/0x42DFB2/0x42DFC7) [V].
HENCH_POSE_THRESHOLDS = (-0x30000, -0x10000, 0x8000, 0x20000)
#: Steep slope kind of the floor probe (0x52C4C8 = 2) [V].
FLOOR_KIND_STEEP = 2
#: Spawn / despawn margins (mx, my) per class: table 0x464540 [M]; the
#: Henchlemming's despawn class is 1 (0x42DD98) [V], its spawn field is 0 [derived].
HENCH_SPAWN_MARGIN = (80, 80)
HENCH_DESPAWN_MARGIN = (160, 110)
VIEW_W = 320
VIEW_H = 240
#: Phase alignment of the original's cycling spawn (0-3) and despawn (0-2)
#: counters with logic tick 0 [H]: the phases cycle 0x412682-0x412697 /
#: 0x40F3F3-0x40F403 but their start is unmeasured.  L1's Henc spawn field is 0
#: and its despawn class is 1.
HENCH_SPAWN_PERIOD = 4  # [V] phase cycles 0-3
HENCH_SPAWN_PHASE_TICK = 0  # [H] tick_count % 4 == 0 runs field 0
HENCH_DESPAWN_PERIOD = 3  # [V] phase cycles 0-2
HENCH_DESPAWN_PHASE_TICK = 1  # [H] tick_count % 3 == 1 runs class 1

#: Hero SPIN attack (FL15b, docs/file-formats.md §2.14.c).  Rates are in 1/256 pose
#: per tick; the loop is SPIN_POSES * 256 / SPIN_RATE = 16 ticks.
SPIN_RATE = 128  # [V] 0x411FDF, rate forced to 128
SPIN_POSES = 8  # [M] SPIN clip pose count
SPIN_GROUND_TICKS = 15  # [V] 0x410ED8, touchdown sets 0x498F70 := 15
SPIN_JUMP_HOLD_LIMIT = 0x9000  # [V] 0x41074D, trigger needs the hold counter below this
SPIN_COOLDOWN_TICKS = 0  # [V] §2.14.c "Cooldown": none
SPIN_BOX = (-7, -50, 7, -8)  # [M] left, top, right, bottom around the feet; not mirrored
SPIN_LOOP = SPIN_POSES * 256  # the clip loop in 1/256 poses
TUMB_BOX = (-12, -41, 12, -9)  # [M] §2.14.g, around the feet; not mirrored
#: TUMB clip (§2.26.c): 9 poses at rate 64 = 36 ticks per loop [M/derived]; DIZZ: 8 poses at
#: rate 76 = 27 ticks per loop, 3 loops, 180-tick counter, sound at pose 3 [V].
#: FL56 ledge teeter [V] (docs/file-formats.md §2.33.a): rate 68, 10 poses, one pass
#: (38 ticks) ending on the wrap.  §2.33.c [V]: probe offset x +- 7, drop > 10 px is a
#: ledge, object-platform box inset 8.
EDGE_RATE = 68
#: FL97 PUSH clip (§2.46.d [M]): 14 poses at rate 64 (4 ticks a pose).
PUSH_RATE = 64
PUSH_POSES = 14
EDGE_POSES = 10
LEDGE_PROBE_DX = 7
LEDGE_DROP_PX = 10
LEDGE_PLATFORM_INSET = 8
TUMB_RATE = 64
TUMB_POSES = 9
DIZZ_RATE = 76
DIZZ_POSES = 8
DIZZ_LOOPS = 3  # 0x4770B0 := 3
DIZZ_TICKS = 180  # 0x46AB4C := 180
DIZZ_SOUND_POSE = 3  # 0x411E1B-0x411E35
#: RU45 pose rate is ``|vx|`` (16.16) // 0x900 (``0x411F1B``-``0x411F47``): 113 at 4.0.
RU45_RATE_DIVISOR = 0x900

#: Rope (FL17, docs/file-formats.md §2.15).  Grades: [V] verified in the exe, [H] hypothesis.
ROPE_SPAN_PER_P1 = 32  # [V] 0x429F9A-0x429FA1: span L = p1 * 32 px
ROPE_REGRAB_DELAY = 10  # [V] 0x42A02E/0x42A08C/0x42A161: +0x80 := 10 at a release
ROPE_GRAB_DX = 2  # [V] 0x413DAC-0x413DC1: |feet x - rope x| <= 2, inclusive
ROPE_TOP_OFFSET = 20  # [V] 0x413DC3: rope y + 20 <= feet y (also the climb's top stop)
ROPE_BOTTOM_EXTRA = 20  # [V] 0x413DDE/0x42A14E: feet y <= rope y + L + 20
ROPE_CLIMB_SPEED = 1  # [V] 0x42A0D3-0x42A161: 1 px/tick, Up and Down
ROPE_RELEASE_VX = 2.0  # [V] 0x42A06E-0x42A0C9: +-2.0 by facing at a jump or hurt release
ROPE_HOP_VY = -2.0  # [V] 0x41067B: the launch right after a rope jump (not -4.0)
#: Clip pose counts [M] and own rates (1/256 pose per tick) [V] (§2.15.c).  ``CLIM`` is only
#: ever set with a forced rate of +-128 (0x411811 / 0x4118B4).
ROPE_CLIP_POSES = {"CLIM": 16, "CLI2": 3, "CLI3": 32, "CLI4": 3}
ROPE_CLIP_RATES = {"CLIM": 128, "CLI2": 60, "CLI3": 64, "CLI4": 64}

#: Jumppad (FL18, docs/file-formats.md §2.15.f/g).  Grades: [V] verified in the exe, [M] measured,
#: [H] hypothesis.  Box top, pose count and rate belong to the world's ``PAD`` clip
#: (:class:`PadClip`); the three below are the ``MEDIEVAL``/``VILLAGE`` ones, the fallback.
JUMPPAD_BOX_TOP = -16  # [M] ``PAD`` clip box (-16, -16, 15, -2): surface = pad y + top + h(pose)
#: s16 table ``0x466870``, indexed by pose [M]: surface offset added to ``JUMPPAD_BOX_TOP``.
JUMPPAD_POSE_HEIGHTS = (0, 2, -15, -17, -17, 0, 1, 2, 0)
JUMPPAD_POSES = len(JUMPPAD_POSE_HEIGHTS)  # [M] ``PAD`` has 9 poses
JUMPPAD_RATE = 103  # [M] ``PAD`` clip rate, 1/256 pose per tick (0x433F48)
JUMPPAD_X_LEFT = 16  # [V] 0x413625-0x41364D: pad x - 16 < feet x ...
JUMPPAD_X_RIGHT = 15  # [V] ... < pad x + 15 (both strict)
JUMPPAD_LAUNCH_POSE = 4  # [V] 0x433F04-0x433F18: ``+0x88`` = 4 if the clip has > 5 poses
JUMPPAD_VY = -6.0  # [V] 0x433FB5-0x433FDE
#: [V] 0x433FB5-0x433FDE: 0x59E94C := 0xA000 (16.16, same unit as ``JUMP_HOLD_START``).
JUMPPAD_HOLD_START = 0xA000
JUMPPAD_REST_RISE_LIMIT = 1.0  # [V] 0x4135F1-0x413623: the hero may not rise faster than 1.0
#: ``JPAD`` (the hero's pad-rise clip, row 15, 0x411983-0x4119A8): own rate and pose count [M].
JPAD_RATE = 186
JPAD_POSES = 21


@dataclass(frozen=True)
class Input:
    """One tick of player intent.

    ``jump`` is the *held* jump button (the original's ``0x464434``), a level.  A
    grounded launch needs the hold counter released, so a held ``jump`` does not
    re-jump on landing; SPIN and the throw take their own press edge from
    ``prev_jump``/``prev_throw``.  ``down`` is level-triggered: ``True`` while the
    down key is held.
    """

    left: bool = False
    right: bool = False
    jump: bool = False
    down: bool = False
    #: Level-triggered like ``jump``; the throw edge is derived from
    #: ``Player.prev_throw`` (FL15c, §2.14.d).
    throw: bool = False
    #: Level-triggered like ``down``: the original's held mask ``0x1000`` (FL17,
    #: §2.15.i).  Climbs a rope; no other effect.
    up: bool = False
    #: Level-triggered: the original's held mask ``0x000A`` (Right Ctrl by default,
    #: §2.17.d); selects the run rows of the movement table.  The name is [H].
    run: bool = False
    #: Level-triggered: the original's spare key mask ``0x46AB54`` drops the spare helmet
    #: (``docs/file-formats.md`` §2.14.f/§2.28).
    spare: bool = False
    #: Level-triggered: the original's ``Select`` (0x0100, §2.43), the weapon wheel.  The
    #: new-press edge is taken by ``GameState`` from the true previous raw tick.
    select: bool = False
    #: Level-triggered: the original's ``Ability`` key (mask ``0x0080``, DIK 16 = Q, §2.28.a, §2.45);
    #: the new-press edge is taken by ``GameState`` from the true previous raw tick, like ``select``.
    weapon: bool = False


@dataclass
class Player:
    """The player's body: a top-left position in pixels plus velocity.

    The bounding box is 12x14 px, smaller than a 16x16 cell so the player fits
    through a one-cell gap.
    """

    #: True only for the stand-in other planes' objects see (:mod:`planelife`).
    away: ClassVar[bool] = False

    x: float
    y: float
    vx: float = 0.0
    vy: float = 0.0
    on_ground: bool = False
    width: int = 12
    height: int = 14
    #: Facing direction: +1 right, -1 left.  Drives the sprite's horizontal flip.
    facing: int = 1
    #: Index of the current moving-clip pose; the selector
    #: (``state.select_clip``) picks the clip, ``Level.clip_pose`` wraps the index.
    anim_frame: int = 0
    #: Sub-pose accumulator in 1/256-pose units (0..255 is the remainder); the
    #: pose advances whenever it reaches 256 (``state.advance_pose``).
    anim_phase: int = 0
    jump_straight: bool = False  # state bit 0x2; straight == JMP1/FLO1
    jump_lockout: int = 0  # 0x59E764, ticks of the time-driven jump clip still to draw
    #: S0-10b (§2.41.f): state bit 0x200 (the water state), the breath counter ``0x59E95C``
    #: (120 at a level build and at every landing) and the permanent input lock ``0x59F174``.
    in_water: bool = False
    #: LV-23 (§2.61.b): state bit 0x10 held by a ``Magic box`` (the box writes the position).
    in_box: bool = False
    #: LV-24 (§2.61.e): state bits 0x10 + 0x800000 held by a rising ``Bubble`` (the bubble writes
    #: the position); ``bubble_age`` counts the carried ticks (the ``DROW`` pose step [H]).
    in_bubble: bool = False
    bubble_age: int = 0
    breath: int = BREATH_MAX
    water_lock: bool = False
    water_age: int = 0  # ticks in state 0x200: the DROW pose step [H]
    jump_hold: int = JUMP_HOLD_RELEASED  # 0x59E94C, raw 16.16 hold-to-rise counter
    landing_counter: int = 0  # 0x59F1CC, ticks of LND1 still to draw
    lnd1_shown: bool = False  # set by step_player when this tick's ground branch drew LND1
    #: FL97 (§2.46.d): this tick showed ``PUSH`` (a tree's solid box armed, state 0x200000
    #: clear) and the clip's 1/256-pose position (rate 64, 14 poses = 3584).
    push_shown: bool = False
    push_phase: int = 0
    #: FL102 (§2.47.d): index into ``falling_trees`` of the sticky pushed object (the pointer
    #: ``0x59F1FC``); -1 = clear.
    push_tree: int = -1
    air_clip_tag: str = ""  # the air clip set last tick (actor+0x08's role in the air branch)
    air_frame: int = 0  # its pose index
    air_phase: int = 0  # its 1/256-pose position (rate 64/68 while it runs)
    # The one-shot DUCK clip.  The advance routine 0x4161B0 holds the last pose
    # because bit 0 of actor+0x58 is set for a one-shot clip, so the position
    # must never wrap to pose 0.
    duck_frame: int = 0  # the clip's current pose index
    duck_phase: int = 0  # its 1/256-pose position (advanced at DUCK_RATE)
    duck_shown: bool = False  # set by step_player when this tick selected DUCK
    # The idle cycle (rows 30-31).  The counter's increment site and the reset on
    # leaving the idle branch are [H].
    idle_counter: int = 0  # 0x46ABBC
    idle_threshold: int = IDLE_START_THRESHOLD  # 0x52C584
    idle_clip_tag: str = ""  # "" = frozen STA1; else the clip being played once
    idle_frame: int = 0  # its pose index
    idle_phase: int = 0  # its 1/256-pose position
    # FL15 hurt state (engine/contact.py): the OUCH/OHNO clip being drawn ("" = none),
    # its 1/256-pose position, and the knockback vx applied while airborne [H].
    hurt_clip: str = ""
    hurt_phase: int = 0
    knockback_vx: float = 0.0
    #: FL35 (§2.22.a): entity flag 0x4, set at the death burst; the hero is not drawn.
    hidden: bool = False
    # FL15b SPIN (engine/state.py ``_update_spin``): the air flag 0x59F164, the ground
    # counter 0x498F70 (ticks, held at 1 until the loop wraps), the clip's 1/256-pose
    # position, and the previous tick's jump flag (``Input.jump`` is level).
    spin_air: bool = False
    spin_ground: int = 0
    spin_phase: int = 0
    prev_jump: bool = False
    spin_started: bool = False  # transient: this step_player call began a fresh spin
    spin_pressed: bool = False  # transient: an air press armed ``spin_air`` (FL60 chain)
    spin_launch_bridged: bool = False  # transient: a launch made while spin_active
    #: FL15d TUMB (§2.14.g, §2.26.c, state 0x8): Down on a steep cell; held until the clip
    #: wraps once Down is released.  No motion of its own (the slide is the steep row).
    tumb_active: bool = False
    tumb_phase: int = 0  # TUMB clip position in 1/256 poses
    #: FL56 ledge teeter (§2.33.b): ``edge_spent`` is the one-pass flag ``0x46ABB4``,
    #: ``edge_shown`` says this tick drew ``EDGE``, then its pose and 1/256-pose position.
    edge_spent: bool = False
    edge_shown: bool = False
    edge_frame: int = 0
    edge_phase: int = 0
    edge_started: bool = False  # transient: EDGE started on this tick (slice report)
    #: After a roll (§2.26.c): ``0x46AB4C`` ticks left, ``0x4770B0`` DIZZ loops left, the
    #: DIZZ clip position, and whether this tick drew DIZZ.
    dizzy_ticks: int = 0
    dizzy_loops: int = 0
    dizzy_phase: int = 0
    dizzy_shown: bool = False
    #: The floor probe latched at the end of the last tick (``0x52C574``/``0x52C5B0``,
    #: §2.26.b): kind 0 flat / 1 shallow / 2 steep, and the cell rises to the right.
    floor_kind: int = 0
    floor_mirror: bool = False
    # FL15c helmet throw (engine/helmet.py): state bit 0x100, the THR clip being drawn,
    # its 1/256-pose position, whether the event keyframe has fired, the previous tick's
    # throw flag, and two transients set by ``step_player``.
    throw_active: bool = False
    throw_clip: str = ""
    throw_phase: int = 0
    throw_released: bool = False
    prev_throw: bool = False
    #: FL17 rope (§2.15): index into ``Entities.ropes`` of the held rope, -1 = none; the
    #: rope clip (``CLIM``/``CLI2``/``CLI3``/``CLI4``/``THR3``), its pose index, 1/256-pose
    #: position and signed rate; ``rope_up``/``rope_down`` are the rope update's per-tick
    #: sub-state (the original's ``0x2000``/``0x4000``).
    rope: int = -1
    rope_clip: str = ""
    rope_frame: int = 0
    rope_phase: int = 0
    rope_rate: int = 0
    rope_up: bool = False
    rope_down: bool = False
    #: FL18 jumppad (§2.15.g): state bit ``0x400`` (set by the launch, cleared by a touchdown or
    #: a rope grab) and the index of the pad that was the hero's platform last tick (-1 none).
    on_pad: bool = False
    pad_platform: int = -1
    #: The plane the hero is in (``0x59F25E``); ``None`` until a ``GameState`` adopts the player.
    plane: int | None = None
    #: S0-18 (§2.43.b row 2): the weapon wheel is open, so the selector shows ``WAHL`` at
    #: ``wheel_phase`` (1/256-pose position, rate 47, 30 poses; reset at creation).
    wheel_shown: bool = False
    wheel_phase: int = 0
    #: LV-13 (§2.57.d): ``IN`` / ``OUT`` while crossing a ``Bridge`` ("" = none), 1/256-pose position.
    door_clip: str = ""
    door_phase: int = 0
    throw_started: bool = False  # transient: this step_player call began a throw
    throw_release_now: bool = False  # transient: the event keyframe fired this call
    #: S0-20 (§2.45.c/d): selection 4's ``BUI1``: state bit ``0x80000`` (running), whether the
    #: hero's clip *is* ``BUI1`` (the selector's ``tag``), its position word (1/256 poses, +64 a
    #: tick, held at ``0x5FF``), and the head's advance results of this tick (``fin`` = "finished",
    #: ``spawn_tick`` = the position word is exactly ``0x480`` with the clip ``BUI1``; part B
    #: spawns the bubble on it).  ``bui1_started`` is a transient: this call spent a charge.
    bui1_active: bool = False
    bui1_tag: bool = False
    bui1_pos: int = 0
    bui1_fin: bool = False
    bui1_spawn_tick: bool = False
    bui1_started: bool = False
    #: LV-21 (§2.60): selection 0's hook: state bit ``0x8000`` (running), ``0x10000`` (the up hook
    #: A; left stale by A's end like the original), the hero's ``HEL*`` clip tag ("" = none), its
    #: position word and last "finished", ``0x46AB74`` (the one-hook flag) and the hook entity
    #: (:class:`lomax_modern.engine.hook.Hook` or ``None``).
    hook_active: bool = False
    hook_a: bool = False
    hook_tag: str = ""
    hook_pos: int = 0
    hook_fin: bool = False
    hook_flag: bool = False
    hook: Any = None

    @property
    def on_rope(self) -> bool:
        """State bit ``0x10``: held by a rope (§2.15.b)."""
        return self.rope >= 0

    @property
    def spin_active(self) -> bool:
        return self.spin_air or self.spin_ground > 0

    def cancel_spin(self) -> None:
        """Hurt, death, rope grab, respawn and level entry zero the spin [V] §2.14.c, §2.35.

        A jump launch does not: it clears only ``spin_air`` (§2.35.b item 3).
        """
        self.tumb_active = False
        self.spin_air = False
        self.spin_ground = 0
        self.spin_phase = 0

    def cancel_throw(self) -> None:
        """Hurt, death and respawn end a throw in progress [H] (the original's gate is unread)."""
        self.throw_active = False
        self.throw_clip = ""
        self.throw_phase = 0
        self.throw_released = False

    def cancel_hook(self) -> None:
        """A rebuild / respawn sets the state word to 0 and frees the hook (§2.60.i)."""
        self.hook_active = self.hook_a = self.hook_fin = self.hook_flag = False
        self.hook_tag, self.hook_pos, self.hook = "", 0, None

    def cancel_bui1(self) -> None:
        """A rebuild / respawn sets the state word to 0 (§2.45.d): the bit and the clip go."""
        self.bui1_active = self.bui1_tag = False
        self.bui1_pos = 0
        self.bui1_fin = self.bui1_spawn_tick = self.bui1_started = False

    @property
    def centre_x(self) -> float:
        return self.x + self.width / 2.0

    @property
    def centre_y(self) -> float:
        return self.y + self.height / 2.0


@dataclass(frozen=True)
class Exit:
    """A level exit: a rectangular cell region that completes the level."""

    cell_x: int
    cell_y: int
    width_cells: int = 1
    height_cells: int = 1
    #: The placement's pixel y; ``None`` falls back to ``cell_y * 16``.  Only y is
    #: read by the Exit trigger [V].
    px_y: int | None = None

    @property
    def y_px(self) -> int:
        return self.px_y if self.px_y is not None else self.cell_y * 16


@dataclass(frozen=True)
class Revive:
    """A Revive placement's pixel point (also the respawn feet origin [H])."""

    x: int
    y: int


@dataclass
class Henchlemming:
    """One ``Henc*`` placement and its live state (§2.13.b).

    Positions ``x16``/``y16`` and velocities are 16.16 ints, y grows downward.
    ``x``/``y`` persist after a release so a report can show where it was.
    ``rest`` is ``+0x80`` (-1 = just landed), ``ground`` ``+0x84`` (0 = airborne),
    ``turn_next`` ``+0x88``.  ``pose_phase`` is 8.8 and only advances in ``STAY``.
    ``hops`` counts take-offs within one life: the rebuild after a lost life re-creates
    the enemy (§2.31).  A static-fallback enemy (Generator-spawned, flag ``0x2000``)
    does not spawn until its Generator fires.
    """

    index: int
    place_x: int
    place_y: int
    flags: int
    spawned: bool = False
    #: Set when the despawn window released it (report only).
    released: bool = False
    x: int = 0
    y: int = 0
    x16: int = 0
    y16: int = 0
    vx16: int = 0
    vy16: int = 0
    facing_left: bool = False
    rest: int = 0
    ground: int = 0
    turn_next: int = 0
    clip: str = "STAY"
    pose: int = 0
    pose_phase: int = 0
    hops: int = 0
    static_fallback: bool = False
    #: FL15d: defeated for good (``+0x4`` := 0, §2.14.h); index into ``level.gnmy``.
    killed: bool = False
    gnmy_index: int = -1


@dataclass
class Entities:
    """Mutable entity lists."""

    exits: list[Exit] = field(default_factory=list)
    revives: list[Revive] = field(default_factory=list)
    #: Index into ``revives`` of the last-touched Revive, or ``None``.
    touched_revive: int | None = None
    #: Indices into ``revives`` whose node bit is set (§2.10.b); cleared only at level load.
    touched_revives: set[int] = field(default_factory=set)
    #: One per ``Henc*`` placement, in placement order (§2.13).
    enemies: list[Henchlemming] = field(default_factory=list)
    #: FL15d: pots, generators, and the ``level.gnmy`` indices a Generator has spawned.
    pots: list[Pot] = field(default_factory=list)
    generators: list[Generator] = field(default_factory=list)
    generated: set[int] = field(default_factory=set)
    #: FL17: one per ``Rope`` placement, in placement order (§2.15).
    ropes: list[Rope] = field(default_factory=list)
    #: FL18: one per ``Jumppad`` placement, in placement order (§2.15.f/g).
    jumppads: list[Jumppad] = field(default_factory=list)
    #: LV-23: one per ``Magic box`` placement (:mod:`magicbox`, §2.61).
    magic_boxes: list = field(default_factory=list)
    #: LV-24: one spawner per ``Bubble`` placement and the free / carried bubbles they made
    #: (:mod:`risingbubble`, §2.61.e).
    bubble_spawners: list = field(default_factory=list)
    rising_bubbles: list = field(default_factory=list)
    #: the popped bubbles' ``PLOP`` bursts, ``[x, y, 8.8 pose position]`` (draw only)
    bubble_puffs: list = field(default_factory=list)
    #: S0-05: one per ``Mega`` placement with resolved art (:mod:`megaplatform`).
    megas: list = field(default_factory=list)
    #: S0-11: one per ``Vissekop`` placement with resolved art (:mod:`vissekop`).
    vissekops: list = field(default_factory=list)
    #: S0-13: one spawner per ``Ball`` placement with resolved art (:mod:`ballon`).
    ballons: list = field(default_factory=list)
    #: S0-07: one per ``Loose tree`` / ``Falling tree`` placement with resolved art
    #: (:mod:`trees`).
    loose_trees: list = field(default_factory=list)
    falling_trees: list = field(default_factory=list)
    #: S0-08: one per ``Seesaw tree`` placement with resolved art (:mod:`seesaw`).
    seesaws: list = field(default_factory=list)
    #: LV-04: one per ``Kippfelsen`` placement with resolved art (:mod:`kippfelsen`), one per
    #: ``Turm`` / ``Tumble`` placement (:mod:`tower`; modelled, not drawn).
    kippfelsen: list = field(default_factory=list)
    turms: list = field(default_factory=list)
    #: LV-16: one per ``Clock`` placement (:mod:`clock`; modelled, not drawn).
    clocks: list = field(default_factory=list)
    #: BON-B3a: one per ``Timer`` placement (:mod:`timer`, §2.67.d).
    timers: list = field(default_factory=list)
    #: BON-B3c: one per ``Flash`` placement with resolved art (:mod:`flash`).
    flashes: list = field(default_factory=list)
    #: LV-06: one per ``Blowfish`` (:mod:`blowfish`) / ``Boot`` (:mod:`boot`) placement with
    #: resolved art.
    blowfish: list = field(default_factory=list)
    boots: list = field(default_factory=list)
    #: LV-06: one per ``Tonnetje`` placement with resolved art (:mod:`tonnetje`).
    tonnetjes: list = field(default_factory=list)
    #: LV-08: one per ``Swing`` placement with resolved art (:mod:`swing`) and one per ``Spikes``
    #: placement with a resolved hurt box (:mod:`spikes`).
    swings: list = field(default_factory=list)
    spikes: list = field(default_factory=list)
    #: LV-13: one per ``Bridge`` placement (:mod:`bridge`); static, the crossing is on the state.
    bridges: list = field(default_factory=list)
    #: LV-14a: one per ``Barrel`` placement with resolved art (:mod:`barrel`).
    barrels: list = field(default_factory=list)
    #: LV-14b: one per ``Boulders`` placement with resolved art (:mod:`boulders`).
    boulders: list = field(default_factory=list)
    #: LV-09: one per ``Flower`` placement with resolved art (:mod:`flower`).
    flowers: list = field(default_factory=list)
    #: LV-30: the level's ``Lock`` + ``ForceScrolling`` (:mod:`finale`); ``None`` = neither.
    finale: object = None
    #: LV-31: the level's ``Airship`` (:mod:`airship`); ``None`` = none.
    airship: object = None
    tumbles: list = field(default_factory=list)
    #: S0-10: one per ``Finish`` placement with flag 0x4000 clear (:mod:`finish`).
    finishes: list = field(default_factory=list)
    #: S0-10b: the level's ``Water`` (§2.41); ``None`` = no water, the surface is 20000.
    water: object = None
    #: FL19: one per ``Moneybag`` placement, and the live coins (§2.16); typed in moneybag.py.
    moneybags: list = field(default_factory=list)
    #: FL50: one per ``Thief`` placement (§2.30); typed in thief.py.
    thieves: list = field(default_factory=list)
    coins: list = field(default_factory=list)
    #: Sparkle trails of picked-up coins, still fading (§2.32); not pool users.
    fading_trails: list = field(default_factory=list)
    #: FL28: one per ``Lorock`` placement (§2.18); typed in lorock.py.
    lorocks: list = field(default_factory=list)
    #: FL38: the flying pot lids (§2.24.b).
    lids: list[Lid] = field(default_factory=list)
    #: FL40: the flying ``HELM`` / ``UP`` contents of opened pots (:mod:`pot_items`).
    #: FL49: a lost life replaces these lists (``GameState.rebuild_level``).
    pot_items: list = field(default_factory=list)


@dataclass
class Pot:
    """A ``Pots`` placement (FL15d, §2.12.b / §2.14.h).

    ``state``: 0 closed, 1 opened and in its 40-tick delay, 2 opened (content released),
    3 shattered.  ``exists`` is False for a Generator-spawned pot until it fires.
    """

    index: int
    gnmy_index: int
    x: int
    y: int
    p1: int
    exists: bool = True
    state: int = 0
    timer: int = 0
    #: FL47 (§2.29.a): hero vx (16.16) of the opening hit, 0 for a helmet; a helmet
    #: shatter reads this stale value.
    hit_vx: int = 0
    #: FL38 (§2.24.a): hop state, 16.16 offset ``hop_dy`` of the pot from its placement y (up is
    #: negative), ``hop_vy``, the landing ``hop_timer``, the CLAY keyframe index ``hop_pose``
    #: (0 = contact, nothing drawn), ticks since the hop started and the bounce bookkeeping
    #: the slice report reads.  ``rising`` = placement flag 0x2000 (starts 40 px low).
    rising: bool = False
    hop_started: bool = False
    hop_dy: int = 0
    hop_vy: int = -0x40000
    hop_timer: int = 0
    hop_pose: int = 2
    hop_age: int = 0
    bounces: int = 0
    last_bounce: int = -1
    bad_gap: int = 0
    lid_tick: int = -1
    #: FL40: tick of the first hop update of a rising pot (the first rows drawn) and of the release.
    grow_tick: int = -1
    release_tick: int = -1
    #: FL49 (§2.31.c): placement flag bit 0, and the placement's persistent "created once"
    #: bit, which survives the rebuild after a lost life.
    one_time: bool = False
    persist_bit: bool = False


@dataclass
class Lid:
    """The ``LID`` child spawned by a hit on a closed pot (§2.24.b); 16.16 position/velocity."""

    x: int
    y: int
    vx: int
    vy: int
    age: int = 0


@dataclass
class Generator:
    """A ``Generator`` placement (§2.12.b): fires its target chain once the hero is in range."""

    gnmy_index: int
    x: int
    y: int
    height: int
    repeat: bool
    target: int | None
    fired: bool = False


@dataclass
class Rope:
    """A ``Rope`` placement (§2.12.b, §2.15): span ``length = p1 * 32`` px below ``y``.

    ``delay`` is ``+0x80``, the re-grab delay: a release sets it to 10 and it counts down
    one per tick; the grab test runs again once it is 0.
    """

    index: int
    gnmy_index: int
    x: int
    y: int
    p1: int
    delay: int = 0

    @property
    def length(self) -> int:
        return self.p1 * ROPE_SPAN_PER_P1


@dataclass
class MagicBox:
    """A ``Magic box`` placement (§2.61.b); the field comments name the original's offsets.

    ``y16`` is the bobbing y (16.16, ``+0x80`` is ``age``); ``occupied`` is ``+0x84``; the hero's
    own position (``hx16``/``hy16``) and velocity (``hvx16``/``hvy16``, 16.16) are kept here
    while he is inside; ``tunnel`` is ``+0x90``; ``rest`` is ``+0x94``; ``angle`` / ``step`` are
    ``+0x98`` / ``+0x9C``; ``resting`` is hero state bit ``0x2000000`` (seated).  ``sparks`` are
    the decor children (x, x16, y16, vy16, limit, clip).
    """

    index: int
    gnmy_index: int
    x: int
    y: int
    flags: int
    rest: int
    spawned: bool = False
    age: int = 0
    y16: int = 0
    occupied: bool = False
    resting: bool = False
    tunnel: bool = False
    angle: int = 0
    step: int = 0
    hx16: int = 0
    hy16: int = 0
    hvx16: int = 0
    hvy16: int = 0
    captures: int = 0
    launches: int = 0
    rng_state: int = 1
    sparks: list = field(default_factory=list)

    @property
    def cy(self) -> int:
        """The integer y the draw and the tests use (high word of ``y16``)."""
        return self.y16 >> 16


@dataclass
class BubbleSpawner:
    """A ``Bubble`` placement (§2.61.e): ``period`` is ``p0`` (``+0x80``), ``countdown`` is
    ``+0x84``; ``rng_state`` is the engine's own stream for the x offset (the original's seed
    ``0x498F24`` is shared and not reproducible)."""

    index: int
    gnmy_index: int
    x: int
    y: int
    period: int
    spawned: bool = False
    countdown: int = 0
    children: int = 0
    rng_state: int = 1


@dataclass
class RisingBubble:
    """One child of a :class:`BubbleSpawner` (§2.61.e): 16.16 position and speed, ``age``
    (``+0x80``), ``carried`` (``+0x84``) and the hero's offsets ``off_x`` / ``off_y``."""

    x16: int
    y16: int
    vx16: int = 0
    vy16: int = -0x10000
    age: int = 0
    carried: bool = False
    off_x: int = 0
    off_y: int = 0
    spawner: int = 0

    @property
    def x(self) -> int:
        return self.x16 >> 16

    @property
    def y(self) -> int:
        return self.y16 >> 16


@dataclass(frozen=True)
class PadClip:
    """What the ``Jumppad`` handler reads from its world's ``PAD`` clip (§2.68.e).

    The defaults are the ``MEDIEVAL``/``VILLAGE`` clip's; ``BONUS`` has 4 poses, rate 64, box
    top -18.  The surface table ``0x466870`` is the exe's and serves every clip.
    """

    poses: int = JUMPPAD_POSES
    rate: int = JUMPPAD_RATE
    box_top: int = JUMPPAD_BOX_TOP

    @property
    def launch_pose(self) -> int:
        """[V] 0x433F04-0x433F18: 4 if poses > 5, else poses - 2."""
        return JUMPPAD_LAUNCH_POSE if self.poses > 5 else self.poses - 2


@dataclass
class Jumppad:
    """A ``Jumppad`` placement (§2.12.b, §2.15.f/g).

    ``pos`` is the ``PAD`` clip position (8.8, 256 per pose); ``animating`` is ``+0x80``;
    ``armed`` is ``+0x84`` inverted (True = the touch sound may play; it re-arms when the
    platform test fails).  ``touch_tick``/``launch_tick`` are -1 until they happen; the report
    reads them.
    """

    index: int
    gnmy_index: int
    x: int
    y: int
    pos: int = 0
    animating: bool = False
    armed: bool = True
    touch_tick: int = -1
    launch_tick: int = -1
    #: Report bookkeeping: touches/launches so far, the lowest feet y since the last launch
    #: and whether that flight is still being tracked.
    touches: int = 0
    launches: int = 0
    apex_y: int = 0
    tracking: bool = False
    #: The numbers of this world's ``PAD`` clip; from the level, never saved.
    clip: PadClip = PadClip()

    @property
    def pose(self) -> int:
        return self.pos >> 8

    def surface(self, pose: int | None = None) -> int:
        """The platform surface y at ``pose`` (default: the current pose)."""
        p = self.pose if pose is None else pose
        return self.y + self.clip.box_top + JUMPPAD_POSE_HEIGHTS[p]
