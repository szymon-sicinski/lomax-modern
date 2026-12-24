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

**Not here (LV-32, §2.64):** what the Airship does with a hit.  A bomb that strikes an ``Obstacle`` and
flies back sets :attr:`Airship.hit_pending` (the original's ``+0x58 |= 0x20000``) and nothing reads it:
the hit counter, the callback mask and the smoke vents, the defeat, the fall and the end of 5.1 are
unbuilt, so **the Airship cannot be beaten yet**.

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
from .boom import trunc_div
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
from .sound import SND_AIRSHIP_BOMB, SND_EXPLOS1, SND_TREEFALL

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
STRUCK_ANGLE_STEP = 16  # [V] +0x94 += 16 (the angle word, not drawn: Q116 a)
PUFF_PERIOD_MASK = 7  # [V] a struck bomb leaves a smoke puff on every 8th tick
PUFF_EXTRA = 50  # [V] +0x84 := the bomb's size + 50
SMOKE_SIZE = 600  # [V] +0x84 of the release smoke (per mille)
SMOKE_VX16 = 0x10000  # [V] vx = +1.0
BOMB_LAYER_BASE, BOMB_LAYER_FRONT = 28, 2  # [V] layer 28 + trunc(size / -50) below 1000, else 2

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
    "[H]: the spawn phase, the order of children against the Airship, the random streams (own), the "
    "Obstacle's removal and blast (the blast is Explosions EINS), the debris order and delay, whether "
    "the hull's clip advances, the BOSS tilt (not drawn), the draw buckets, wide-view offsets; "
    "NOT BUILT (§2.64): the Airship's hit counter, the vents, the defeat and the end"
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


@dataclass
class Smoke:
    """A ``TAIL`` puff (``0x41B830``): drifts at +1.0, advances its clip, gone when the clip ends."""

    x16: int
    y16: int
    size: int
    pos: int = 0
    vx16: int = SMOKE_VX16
    bomb_layer: bool = False  # a struck bomb's puffs use the bomb's draw (layer by size)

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
class Slam:
    """One of the 16 debris of the slam (``0x41C150``): hidden for ``delay`` ticks, then moves."""

    x16: int
    y16: int
    vx16: int
    vy16: int
    delay: int
    pos: int = 0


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
    angle: int = 0  # +0x9C (the BOSS tilt, not drawn)
    hit_countdown: int = 0  # +0xA0 (§2.64; stays 0 here)
    bombs_left: int = BOMBS_PER_BOSS  # +0xA4
    sway: int = 0  # +0xA8
    sway_v: int = SWAY_START  # +0xAC
    sway_t: int = SWAY_TARGET  # +0xB0
    centred: bool = False  # +0xF4 == 12,345,678
    texture16: int = 0  # +0x80 (BIG)
    phase: int = 0  # +0x8C (BIG)
    bob_px: int = 0
    deck: int = 0
    #: the bomb's ``+0x58 |= 0x20000``; nothing reads it until §2.64 (LV-32).
    hit_pending: bool = False
    hits_flagged: int = 0
    bombs: list[Bomb] = field(default_factory=list)
    smoke: list[Smoke] = field(default_factory=list)
    children: list[Child] = field(default_factory=list)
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
    start_form(state, a)


# --- the shared spawner (§2.63.f) -----------------------------------------------------------------


def child_dx(state: GameState) -> int:
    """x offset of a by-name child from cam.x: 350 (30 px beyond the original's right edge); a wide
    view keeps the 30 px beyond its own edge so nothing pops in on screen [H]."""
    return CHILD_SPAWN_DX + _wide(state)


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
    """One ``BOSS`` update after the spawner, steps 2-10 of §2.63.e (steps 5 and 11 are §2.64)."""
    cam_x = state.camera.cam_x
    wide = _wide(state)
    if a.hit_countdown != 0:  # 2: pinned while the countdown runs (never here)
        a.timer = 20
    a.centred = a.distance < CENTRED_BELOW  # 3: the draw clears the marker (0x41B71C)
    if x_test in OBSTACLE_TEST_ROWS[0]:  # 4
        make_child(state, a, OBSTACLE)
    if a.state == 0:  # 6: hover
        chase(a, cam_x + HOVER_DX + wide // 2, HOVER_Y, HOVER_VMAX, CHASE_ACC)
        if a.timer > 0:
            a.timer -= 1
        if a.timer == 0:
            a.state, a.timer = 1, LEAVE_TIMER
    if a.state == 1:  # 7: leave, on the tick of the switch too
        chase(a, cam_x + LEAVE_DX, LEAVE_Y, LEAVE_VMAX, CHASE_ACC)
        a.timer -= 1
        if a.timer == 0:
            start_form(state, a)
            return
    a.sway, a.sway_v, a.sway_t, a.angle = sway_step(a.sway, a.sway_v, a.sway_t)  # 8
    a.distance = distance_word(a.x, cam_x, CENTRE_DX + wide // 2)  # 9
    if a.distance < NEAR_BELOW:  # 10
        a.near += 1
        if a.near & BOMB_PERIOD_MASK == 0 and a.bombs_left != 0:
            _release_bomb(state, a)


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


def update_big(state: GameState, a: Airship, x_test: int, sine) -> None:
    """One ``BIG`` (form 0) update: steps 1-9 of §2.63.h."""
    a.texture16 += BIG_TEXTURE_STEP  # 2
    a.phase += BIG_PHASE_STEP
    a.bob_px = bob(sine, a.phase)
    a.deck = deck_y(a.y, a.bob_px)
    if x_test in END_SPIKES_TEST_5_1:  # 3: in any state of this form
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


def _blow_up(state: GameState, a: Airship, art: AirshipArt, ch: Child) -> None:
    """The ``Obstacle``'s own update on a hit: it is gone and its child explodes (``0x42FD40(child, 0)``:
    ``EINS``, sound ``0x0A``, hurts for 10 hero ticks, marks the ``0x10000`` entities in its box once,
    eight debris) [H: that the Obstacle itself is removed; ``0x430690(entity, 0x1400)`` is unread]."""
    ex = Explosion(ch.x, ch.y)
    a.explosions.append(ex)
    state.emit_sound(SND_EXPLOS1, (ch.x, ch.y))
    left, top, right, bottom = art.eins_box
    apply_attack_sources(
        state, [("bomb", (ch.x + left, ch.y + top, ch.x + right, ch.y + bottom), 0.0)]
    )
    a.blast_debris.extend(make_debris(state, ch.x, ch.y))


def update_children(state: GameState, a: Airship) -> None:
    """Everything the Airship made, after the Airship's own update [H order]."""
    art = state.level.airship_art
    tick = state.tick_count
    # a blast made this tick first advances on the next one (its 10 hurt ticks start now)
    a.explosions = [ex for ex in a.explosions if advance_explosion(ex, art.eins)]
    a.blast_debris = [d for d in a.blast_debris if advance_debris(d)]
    a.bombs = [b for b in a.bombs if update_bomb(state, a, b)]
    keep_smoke: list[Smoke] = []
    for sm in a.smoke:
        sm.x16 += sm.vx16
        sm.pos += art.tail.rate
        if sm.pos < len(art.tail.poses) * 256:
            keep_smoke.append(sm)
    a.smoke = keep_smoke
    keep: list[Child] = []
    for ch in a.children:
        if ch.hit and ch.kind == OBSTACLE:
            _blow_up(state, a, art, ch)
            continue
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
    _prune_pots(state)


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
    x_test = camera_test_x(state.camera.cam_x, state.level.width_px)
    _spawner(state, a, x_test)
    if a.form == BOSS:
        update_boss(state, a, x_test)
    else:
        update_big(state, a, x_test, state.level.wheel_sine or state.level.sine_table)
    update_children(state, a)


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


def _blit_scaled(fb, clip, pose: int, palettes, x: int, y: int, per_mille: int) -> None:
    """:func:`ballon._blit_scaled` for the Airship, minus every layer that lies wholly off the frame:
    a ``BOSS`` at 2.4 times its size (and a bomb at 2.0) is expensive to scale and is off screen
    for its first 30 ticks.  The geometry is :func:`ballon.scaled_layer`'s, so what is drawn is the
    same pixels; only the work that no pixel can show is skipped."""
    if clip is None or not clip.poses or per_mille <= 0:
        return
    width, height = fb.width, fb.height
    for layer in clip.poses[min(max(pose, 0), len(clip.poses) - 1)]:
        w = max(1, layer.width * per_mille // 1000) if per_mille != 1000 else layer.width
        h = max(1, layer.height * per_mille // 1000) if per_mille != 1000 else layer.height
        lx = x + (layer.dx * per_mille // 1000 if per_mille != 1000 else layer.dx)
        ly = y + (layer.dy * per_mille // 1000 if per_mille != 1000 else layer.dy)
        if lx >= width or ly >= height or lx + w <= 0 or ly + h <= 0:
            continue
        slot = clip.palette_slot if layer.palette_slot is None else layer.palette_slot
        indices, w, h, dx, dy = scaled_layer(layer, per_mille)
        fb.blit_sprite(indices, w, h, palettes(slot), x + dx, y + dy)


def draw_airship(fb, state: GameState, palettes, cam_x: int, cam_y: int, bucket: int) -> None:
    """One depth bucket: ``BELOW`` the tiles (BOSS 28, smoke 27, bombs below size 1000: layers 22...9),
    ``BEHIND`` the hero (Obstacle 7, EndSpikes 0, the hull 1), ``FRONT`` (bombs from size 1000: layer 2,
    the debris, the blast).  The BOSS is scaled by ``+0x98`` per mille about its origin; its tilt
    ``+0x9C`` is not drawn (Q116 a) [H]."""
    a = state.entities.airship
    art = state.level.airship_art
    if a is None or art is None or not a.spawned:
        return
    if bucket == BELOW:
        if a.form == BOSS:
            _blit_scaled(
                fb, art.boss, 0, palettes, *_screen(a.x, a.y, cam_x, cam_y), a.distance
            )
        for sm in a.smoke:
            if not sm.bomb_layer or bomb_layer(sm.size) >= 8:
                _blit_scaled(
                    fb, art.tail, sm.pos >> 8, palettes,
                    *_screen(sm.x, sm.y, cam_x, cam_y), sm.size,
                )  # fmt: skip
        for b in sorted(a.bombs, key=lambda b: -bomb_layer(b.size)):
            if bomb_layer(b.size) >= 8:
                _blit_scaled(
                    fb, art.bomb, 0, palettes, *_screen(b.x, b.y, cam_x, cam_y), b.size
                )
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
    for b in a.bombs:
        if bomb_layer(b.size) < 8:
            _blit_scaled(fb, art.bomb, 0, palettes, *_screen(b.x, b.y, cam_x, cam_y), b.size)
    for sm in a.smoke:
        if sm.bomb_layer and bomb_layer(sm.size) < 8:
            _blit_scaled(
                fb, art.tail, sm.pos >> 8, palettes, *_screen(sm.x, sm.y, cam_x, cam_y), sm.size
            )
    if art.eins is not None:
        for ex in a.explosions:
            _blit_scaled(
                fb, art.eins, ex.pos >> 8, palettes, *_screen(ex.x, ex.y, cam_x, cam_y), 1000
            )
    for d in a.blast_debris:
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
        f"{a.pots_made} pots, {a.slams} slams, {a.crushes} crushes, {a.hits_flagged} hit flags "
        f"(unused: §2.64 is not built)"
    )
    return "\n".join([head, *a.log, f"  {RULES_LINE}"])


_SCALARS = (
    "spawned form counter x16 y16 vx16 vy16 state timer near pot_timer distance angle hit_countdown "
    "bombs_left sway sway_v sway_t centred texture16 phase bob_px deck hit_pending hits_flagged forms "
    "bombs_made obstacles_made spikes_made pots_made slams crushes pushes hurts first_form_tick"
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
            tuple((s.x16, s.y16, s.size, s.pos, s.vx16, int(s.bomb_layer)) for s in a.smoke),
            tuple((c.kind == OBSTACLE, c.x, c.y, int(c.hit), c.pos) for c in a.children),
            tuple((e.x, e.y, e.vx16, e.age, e.pos) for e in a.explosions),
            tuple((d.kind, d.x16, d.y16, d.vx16, d.vy16, d.pos, d.age) for d in a.blast_debris),
            tuple((s.x16, s.y16, s.vx16, s.vy16, s.delay, s.pos) for s in a.slam),
        )
    }


def restore_airship(state: GameState, snapshot: Snapshot) -> None:
    ents = state.entities
    ents.airship = new_airship(state.level)
    a = ents.airship
    data = snapshot.airship
    if a is None or not data:
        return
    scalars, rng, bombs, smoke, children, explosions, debris, slam = data
    for name, value in zip(_SCALARS, scalars):
        current = getattr(a, name)
        setattr(a, name, bool(value) if isinstance(current, bool) else value)
    a.rng = MsvcRand(rng)
    a.bombs = [Bomb(*c[:8], hurting=bool(c[8]), age=c[9]) for c in bombs]
    a.smoke = [Smoke(c[0], c[1], c[2], c[3], c[4], bool(c[5])) for c in smoke]
    a.children = [Child(OBSTACLE if c[0] else ENDSPIKES, c[1], c[2], bool(c[3]), c[4]) for c in children]
    a.explosions = [Explosion(*c) for c in explosions]
    a.blast_debris = [Debris(*c) for c in debris]
    a.slam = [Slam(*c) for c in slam]
