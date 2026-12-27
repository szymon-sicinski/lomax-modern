"""Ambient critters (FL29): ``Birds``, ``Ufos`` bugs and walking ``Beestjes``.

Implements ``docs/file-formats.md`` §2.19 (b-d, f, h).  Tags: [V] verified in the exe,
[M] measured, [H] hypothesis, [derived] computed.  Every ``[H]`` is named in
:data:`RULES_LINE`, which the slice report prints.

Purely cosmetic and isolated: the critters live in their own object (``state.critters``),
draw every random number from their own stream (:class:`CritterRng`, never ``GameState.rand``),
and only *read* the hero, the level and the camera.  Nothing here writes a field gameplay uses.

Order of a tick (``GameState.tick``): :func:`step_critters` runs right after the moneybags,
before the hero.  Inside it: birds, spawners, bugs, beestjes update; then the class-0 release
pass; then the class-0 spawn pass, so a critter spawned on tick T first updates on T + 1
(a ``Ufos`` child therefore first appears p0 ticks after its spawner did).

Draw order, back to front, with the engine's existing sequence (§2.19.e): backdrop plane 12
tiles/sky -> **Birds (depth 35)** inside :meth:`render.BackdropCache.draw` -> plane 11 ... ->
playfield tiles and placed sprites -> enemies -> ``Ufos`` bugs of depth 147/148 -> **hero
(150)** -> ``Beestjes`` and ``Ufos`` bugs of depth 152/154 -> HUD.  Within one depth bucket
the order is creation order [H].

Positions and velocities are 16.16 integers; y grows downward.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from ..renderer import head_palette565
from .backdrop_geom import backdrop_plane_origin
from .entities import (
    HENCH_SPAWN_MARGIN,
    HENCH_SPAWN_PERIOD,
    HENCH_SPAWN_PHASE_TICK,
    PROBE_ROWS,
    VIEW_H,
    VIEW_W,
)
from .planelife import window_margin

if TYPE_CHECKING:
    from .level import Level
    from .state import GameState, Snapshot

# --- the critters' own random source (§2.19.f) -----------------------------------------------
#: [H] The original's seed was not read (who seeds ``0x43AAD0`` is open, Q66); any fixed value.
CRITTER_SEED = 0x1C0FFEE
_RNG_A, _RNG_C, _RNG_MASK = 214013, 2531011, 0xFFFFFFFF  # [V] 0x43AAD5-0x43AAFB


class CritterRng:
    """MSVC ``rand``: ``s = s * 214013 + 2531011 (mod 2^32)``, return ``(s >> 16) & 0x7FFF``."""

    def __init__(self, seed: int = CRITTER_SEED) -> None:
        self.state = seed & _RNG_MASK

    def next(self) -> int:
        self.state = (self.state * _RNG_A + _RNG_C) & _RNG_MASK
        return (self.state >> 16) & 0x7FFF


# --- clips: rate (8.8 pose units per tick) and pose count, [M] §2.19.b-d ----------------------
CLIP_RATE_POSES: dict[str, dict[str, tuple[int, int]]] = {
    "Birds": {"EINS": (70, 8), "ZWEI": (73, 8)},
    "Beestjes": {"EINS": (46, 4), "ZWEI": (76, 2), "DREI": (55, 4), "VIER": (73, 2)},
    "Ufos": {"EINS": (60, 4), "ZWEI": (55, 2), "DREI": (56, 2)},
}
UFO_DEFAULT_CLIPS = (
    "EINS",
    "ZWEI",
    "DREI",
)  # [H] file order when the record is not resolved

# --- birds (§2.19.b) ---------------------------------------------------------------------------
BIRD_START_X = -1000  # [V] 0x43111D
BIRD_RIGHT_LIMIT = 420  # [V] x - plane.x > 420 re-seeds (0x431168); = view_w + 100
BIRD_LEFT_LIMIT = -100  # [V] x - plane.x < -100 re-seeds (0x43116F)
BIRD_TOP_LIMIT = -20  # [V] y - plane.y < -20 re-seeds (0x431180)
BIRD_VX_BASE16 = 0xA000  # [V] 0.625
BIRD_VX_STEP16 = 0x800  # [V] 0.03125 * (r & 15)
BIRD_ENTRY_MIN = 20  # [V] d = 20 + (r & 31)
BIRD_RIGHT_ENTRY = 320  # [V] right side x = plane.x + 320 + d; = view_w
BIRD_Y_BASE = 70  # [V] y = plane.y + 70 + (r & 63)
BIRD_VY_STEP16 = 256  # [V] vy = -(r & 31) * 256 / 65536

# --- ufos (§2.19.d) ----------------------------------------------------------------------------
UFO_VEL_SCALE = 655  # [V] vx0 = p1 * 655, vy0 = p2 * 655
UFO_DEPTHS = (147, 148, 152, 154)  # [V] 144 + (3, 4, 8, 10)
UFO_VY_STEP16 = 2048  # [V] vy = vy0 + (r & 63) * 2048 - 0x5000
UFO_VY_BIAS16 = 0x5000
UFO_BELOW_X_SCALE = (4, 3)  # [V] x = plane.x + (r & 255) * 4 / 3 - 10
UFO_BELOW_X_OFFSET = -10
UFO_BELOW_Y = 240 + 10  # [V] plane.y + 240 + 10
UFO_SIDE_RIGHT_X = 330  # [V] from the right: plane.x + 330 (= view_w + 10); left plane.x - 10
DESIGN_VIEW_W = 320  # the width the [V] constants above were measured at
BIRD_RIGHT_LIMIT_MARGIN = BIRD_RIGHT_LIMIT - DESIGN_VIEW_W  # 100
UFO_SIDE_RIGHT_MARGIN = UFO_SIDE_RIGHT_X - DESIGN_VIEW_W  # 10
UFO_BUG_CAP = 61  # [H fallback] 61 dynamic slots, shared in the original; all ours here

# --- beestjes (§2.19.c) ------------------------------------------------------------------------
BEESTJE_DEPTH = 152  # [V] 144 + 8
BEESTJE_VX16 = 8192  # [V] 0.125
BEESTJE_LIFE_BASE, BEESTJE_LIFE_STEP = 240, 60  # [V] 60 * (r & 7) + 240
BEESTJE_WALK_BASE, BEESTJE_WALK_STEP = 30, 10  # [V] 10 * (r & 31) + 30
BEESTJE_PAUSE_BASE, BEESTJE_PAUSE_STEP = 30, 10  # [V] 10 * (r & 15) + 30
BEESTJE_TURN_BASE, BEESTJE_TURN_STEP = 30, 20  # [V] 20 * (r & 31) + 30
BEESTJE_TAKEOFF_VY16 = 512  # [V] vy = (r & 31) * 512 - 65536
BEESTJE_TAKEOFF_AX16 = 64  # [V] ax = (r & 31) * 64 - 1024
HERO_DEPTH = 150  # [V] 144 + 6

#: Class-0 release cadence phase: ``tick % 3`` (§2.13.f cycles 0-2; which tick is [H]).
RELEASE_PERIOD, RELEASE_PHASE = 3, 0

RULES_LINE = (
    "critter rules [V §2.19]: one bird per Birds placement, re-seed outside plane "
    "x -100..420 / y < -20 with six rand calls, clip rates EINS 70 / ZWEI 73; Ufos spawner "
    "one child per p0 ticks (first after p0), child vy = vy0 + (r&63)/32 - 0.3125, released "
    "outside cam x -80..+400, y -80..+320; Beestjes life 240..660, take-off vy -1.0..-0.758 "
    "on life end, ledge or hero touch; "
    "[H]: widescreen bands follow view_w (bird entry view_w+20-51, limit view_w+100, bug band "
    "-10..view_w+10; 320 reproduces the original 420/-100, 20-51, -10..330), "
    "depth-bucket order = creation order, Ufos clip list in file order EINS,ZWEI,DREI, "
    "CRITTER_SEED (the original's seed not read), 61-bug cap here instead of 61 shared slots, "
    "class-0 phases (spawn tick%4==0, release tick%3==0), opening exclusion box not modelled, "
    "hero touch = the bug's point in the hero box, side-spawn bugs not mirrored"
)


def _s16(word: int) -> int:
    return word - 0x10000 if word & 0x8000 else word


def _animate(obj, kind: str) -> None:
    rate, poses = CLIP_RATE_POSES[kind][obj.clip]
    obj.phase = (obj.phase + rate) % (poses << 8)


def _set_int_word(value16: int, new_int: int) -> int:
    """Write only the integer word of a 16.16 value; the fraction word is kept (§2.19.b)."""
    return (new_int << 16) + (value16 & 0xFFFF)


# --- entities ------------------------------------------------------------------------------------


@dataclass
class Bird:
    index: int
    backdrop: int  # index into ``level.backdrops``
    seq: int
    x16: int = BIRD_START_X << 16
    y16: int = 0
    vx16: int = 0
    vy16: int = 0
    clip: str = "EINS"
    phase: int = 0
    mirrored: bool = False

    @property
    def x(self) -> int:
        return self.x16 >> 16

    @property
    def y(self) -> int:
        return self.y16 >> 16


@dataclass
class UfoSpawner:
    index: int
    px: int
    py: int
    interval: int
    vx0: int
    vy0: int
    clips: tuple[str, ...]
    seq: int = 0
    alive: bool = False
    countdown: int = 0


@dataclass
class UfoBug:
    x16: int
    y16: int
    vx16: int
    vy16: int
    ax16: int
    ay16: int
    clip: str
    depth: int
    mirrored: bool
    seq: int
    phase: int = 0

    @property
    def x(self) -> int:
        return self.x16 >> 16

    @property
    def y(self) -> int:
        return self.y16 >> 16


@dataclass
class Beestje:
    index: int
    px: int
    py: int
    gnmy_index: int = -1
    seq: int = 0
    alive: bool = False
    x16: int = 0
    y16: int = 0
    vx16: int = 0
    vy16: int = 0
    ax16: int = 0
    clip: str = "EINS"
    phase: int = 0
    life: int = 0
    walk: int = 0
    pause: int = 0
    turn: int = 0
    mirrored: bool = False

    @property
    def x(self) -> int:
        return self.x16 >> 16

    @property
    def y(self) -> int:
        return self.y16 >> 16

    @property
    def flying(self) -> bool:
        return self.life < 0


@dataclass
class Critters:
    """All ambient critters of a level plus their random stream."""

    rng: CritterRng = field(default_factory=CritterRng)
    seq: int = 0
    birds: list[Bird] = field(default_factory=list)
    spawners: list[UfoSpawner] = field(default_factory=list)
    beestjes: list[Beestje] = field(default_factory=list)
    bugs: list[UfoBug] = field(default_factory=list)
    #: HEAD palette per slot, built lazily for drawing; not part of any snapshot.
    palettes: dict = field(default_factory=dict, repr=False, compare=False)

    @property
    def placed(self) -> bool:
        return bool(self.birds or self.spawners or self.beestjes)

    def next_seq(self) -> int:
        self.seq += 1
        return self.seq


def new_critters(level: Level) -> Critters:
    """One bird per ``Birds`` backdrop placement, one spawner/beestje per placement."""
    c = Critters()
    for b_index, plane in enumerate(level.backdrops):
        for entry in plane.gnmy:
            if (entry.name or "")[:4] == "Bird":
                c.birds.append(
                    Bird(len(c.birds), b_index, c.next_seq(), y16=entry.y << 16)
                )
    ufo_clips = tuple(level.critter_clips.get("Ufos", {})) or UFO_DEFAULT_CLIPS
    for g_index, entry in enumerate(level.gnmy):
        prefix = (entry.name or "")[:4]
        if prefix == "Ufos":
            p = [_s16(w) for w in entry.params] + [0, 0, 0]
            c.spawners.append(
                UfoSpawner(
                    len(c.spawners),
                    entry.x,
                    entry.y,
                    p[0],
                    p[1] * UFO_VEL_SCALE,
                    p[2] * UFO_VEL_SCALE,
                    ufo_clips,
                )
            )
        elif prefix == "Bees":
            c.beestjes.append(Beestje(len(c.beestjes), entry.x, entry.y, g_index))
    return c


# --- birds ---------------------------------------------------------------------------------------


def reseed_bird(
    bird: Bird, rng, plane_x: int, plane_y: int, view_w: int = DESIGN_VIEW_W
) -> None:
    """The six ``0x43AAD0`` calls of ``0x431189``-``0x43126B``, in order (§2.19.b)."""
    bird.clip = "EINS" if rng.next() & 4 else "ZWEI"
    bird.mirrored = False
    bird.vx16 = BIRD_VX_BASE16 + (rng.next() & 15) * BIRD_VX_STEP16
    d = BIRD_ENTRY_MIN + (rng.next() & 31)
    if rng.next() & 4:
        x = plane_x + view_w + d
        bird.mirrored = True
        bird.vx16 = -bird.vx16
    else:
        x = plane_x - d
    y = plane_y + BIRD_Y_BASE + (rng.next() & 63)
    bird.vy16 = -(rng.next() & 31) * BIRD_VY_STEP16
    bird.x16 = _set_int_word(bird.x16, x)  # fraction words keep their old values
    bird.y16 = _set_int_word(bird.y16, y)


def bird_needs_reseed(
    bird: Bird, plane_x: int, plane_y: int, view_w: int = DESIGN_VIEW_W
) -> bool:
    dx, dy = bird.x - plane_x, bird.y - plane_y
    return dx > view_w + BIRD_RIGHT_LIMIT_MARGIN or dx < BIRD_LEFT_LIMIT or dy < BIRD_TOP_LIMIT


def step_bird(
    bird: Bird, rng, plane_x: int, plane_y: int, view_w: int = DESIGN_VIEW_W
) -> None:
    """Test, re-seed, animate, move (§2.19.b)."""
    if bird_needs_reseed(bird, plane_x, plane_y, view_w):
        reseed_bird(bird, rng, plane_x, plane_y, view_w)
    _animate(bird, "Birds")
    bird.x16 += bird.vx16
    bird.y16 += bird.vy16


def _bird_plane_origin(level: Level, bird: Bird, cam_x: int, cam_y: int, ticks: int):
    return backdrop_plane_origin(level.backdrops[bird.backdrop], cam_x, cam_y, ticks)


# --- ufos ----------------------------------------------------------------------------------------


def make_ufo_bug(
    sp: UfoSpawner, rng, plane_x: int, plane_y: int, seq: int, view_w: int = DESIGN_VIEW_W
) -> UfoBug:
    """The child of ``0x4275F0``'s init (§2.19.d): five (from a side: six) rand calls."""
    clip = sp.clips[(rng.next() & 255) % len(sp.clips)]
    depth = UFO_DEPTHS[rng.next() & 3]
    vy = sp.vy0 + (rng.next() & 63) * UFO_VY_STEP16 - UFO_VY_BIAS16
    vx = sp.vx0
    ax = ay = 0
    mirrored = False
    if abs(sp.vy0) > abs(sp.vx0):  # from below (L1)
        num, den = UFO_BELOW_X_SCALE
        x = plane_x + (rng.next() & 255) * num * view_w // (den * DESIGN_VIEW_W) + UFO_BELOW_X_OFFSET
        y = plane_y + UFO_BELOW_Y
        ax = (rng.next() & 31) * 32 - 512
        mirrored = ax < 0
    else:  # from a side (not in L1)
        vx = abs(vx) + (rng.next() & 31) * 4096 - 65536
        if sp.vx0 > 0:
            x = plane_x - 10
        else:
            vx = -vx
            x = plane_x + view_w + UFO_SIDE_RIGHT_MARGIN
        y = plane_y + (rng.next() & 255)
        ay = (rng.next() & 31) * 64 + 256
    return UfoBug(x << 16, y << 16, vx, vy, ax, ay, clip, depth, mirrored, seq)


def step_ufo_bug(bug: UfoBug) -> None:
    _animate(bug, "Ufos")
    bug.vy16 -= bug.ay16
    bug.vx16 += bug.ax16
    bug.x16 += bug.vx16
    bug.y16 += bug.vy16


# --- beestjes ------------------------------------------------------------------------------------


def init_beestje(be: Beestje, rng, seq: int) -> None:
    """``0x4270A0``: five more ``0x43AAD0`` calls than the clip pick (§2.19.c)."""
    be.alive = True
    be.seq = seq
    be.x16, be.y16 = be.px << 16, be.py << 16
    be.vy16 = be.ax16 = 0
    be.phase = 0
    be.clip = "EINS" if rng.next() & 1 else "DREI"
    be.vx16 = BEESTJE_VX16 if rng.next() & 1 else -BEESTJE_VX16
    be.life = BEESTJE_LIFE_STEP * (rng.next() & 7) + BEESTJE_LIFE_BASE
    be.walk = BEESTJE_WALK_STEP * (rng.next() & 31) + BEESTJE_WALK_BASE
    be.pause = BEESTJE_PAUSE_STEP * (rng.next() & 15) + BEESTJE_PAUSE_BASE
    be.turn = BEESTJE_TURN_STEP * (rng.next() & 31) + BEESTJE_TURN_BASE
    be.mirrored = be.vx16 > 0


def beestje_take_off(be: Beestje, rng) -> None:
    """``0x42728B``-``0x4272F6``: ZWEI from EINS else VIER, vy then ax from two rand calls."""
    be.clip = "ZWEI" if be.clip == "EINS" else "VIER"
    be.life = -1
    be.phase = 0
    be.vy16 = (rng.next() & 31) * BEESTJE_TAKEOFF_VY16 - 65536
    be.ax16 = (rng.next() & 31) * BEESTJE_TAKEOFF_AX16 - 1024


def _hero_touches(player, x: int, y: int) -> bool:
    """[H] the bug's point against the hero box (``0x414390``'s bug box was not read)."""
    return (
        not getattr(player, "away", False)
        and player.x <= x <= player.x + player.width
        and player.y <= y <= player.y + player.height
    )


def step_beestje(level, be: Beestje, player, rng) -> None:
    """One tick of ``0x427150`` (§2.19.c): mirror, then flying or ground rules."""
    be.mirrored = be.vx16 > 0
    if be.life < 0:
        _animate(be, "Beestjes")
        be.x16 += be.vx16
        be.y16 += be.vy16
        be.vx16 += be.ax16
        return
    if be.life > 0:
        be.life -= 1
    if be.life == 0:
        beestje_take_off(be, rng)
        return
    found = level.floor_probe(be.x, be.y, PROBE_ROWS)  # vy = 0: only "no floor" fails
    if found is None:
        beestje_take_off(be, rng)
        return
    be.y16 = _set_int_word(be.y16, found[0])
    if _hero_touches(player, be.x, be.y):
        beestje_take_off(be, rng)
        return
    if be.walk > 0:
        be.walk -= 1
        _animate(be, "Beestjes")
        be.x16 += be.vx16
    else:
        be.pause -= 1
        if be.pause <= 0:
            be.walk = BEESTJE_WALK_STEP * (rng.next() & 31) + BEESTJE_WALK_BASE
            be.pause = BEESTJE_PAUSE_STEP * (rng.next() & 15) + BEESTJE_PAUSE_BASE
    be.turn -= 1
    if be.turn <= 0:
        be.vx16 = -be.vx16
        be.turn = BEESTJE_TURN_STEP * (rng.next() & 31) + BEESTJE_TURN_BASE


# --- the per-tick step ---------------------------------------------------------------------------


def in_class0_window(
    x: int, y: int, cam_x: int, cam_y: int, view_w: int = VIEW_W, margin=HENCH_SPAWN_MARGIN
) -> bool:
    """§2.13.f class 0: [cam - 80, cam + 320 + 80] x [cam - 80, cam + 240 + 80]."""
    if margin is None:
        return False
    mx, my = margin
    return (
        cam_x - mx <= x <= cam_x + view_w + mx
        and cam_y - my <= y <= cam_y + VIEW_H + my
    )


def step_critters(state: GameState) -> None:
    """Update, release outside the class-0 window, spawn inside it."""
    c = state.critters
    if state.game_over or state.camera is None or not (c.placed or c.bugs):
        return
    level, player, tick = state.level, state.player, state.tick_count
    cam_x, cam_y = state.camera.cam_x, state.camera.cam_y
    rng = c.rng
    window = (cam_x, cam_y, state.view_w, window_margin(state, HENCH_SPAWN_MARGIN))
    for bird in c.birds:
        px, py = _bird_plane_origin(level, bird, cam_x, cam_y, tick)
        step_bird(bird, rng, px, py, state.view_w)
    for sp in c.spawners:
        if not sp.alive:
            continue
        if sp.countdown > 0:
            sp.countdown -= 1
        if sp.countdown == 0:
            sp.countdown = sp.interval
            if len(c.bugs) < UFO_BUG_CAP:  # a full pool skips the spawn silently
                c.bugs.append(make_ufo_bug(sp, rng, cam_x, cam_y, c.next_seq(), state.view_w))
    for bug in c.bugs:
        step_ufo_bug(bug)
    for be in c.beestjes:
        if be.alive:
            step_beestje(level, be, player, rng)
    if tick % RELEASE_PERIOD == RELEASE_PHASE:
        for sp in c.spawners:
            if sp.alive and not in_class0_window(sp.px, sp.py, *window):
                sp.alive = False
        for be in c.beestjes:
            if be.alive and not in_class0_window(be.x, be.y, *window):
                be.alive = False
        c.bugs = [b for b in c.bugs if in_class0_window(b.x, b.y, *window)]
    if tick % HENCH_SPAWN_PERIOD == HENCH_SPAWN_PHASE_TICK:
        for sp in c.spawners:
            if not sp.alive and in_class0_window(sp.px, sp.py, *window):
                sp.alive = True
                sp.countdown = sp.interval
                sp.seq = c.next_seq()
        for be in c.beestjes:
            if not be.alive and in_class0_window(be.px, be.py, *window):
                init_beestje(be, rng, c.next_seq())


# --- drawing -------------------------------------------------------------------------------------


def _pose_rect(clip, phase: int, mirrored: bool, x: int, y: int):
    """``(pixels, left, top)`` of the pose a critter at ``(x, y)`` shows (draw_enemies' rule)."""
    i = (phase >> 8) % len(clip.poses)
    pose = clip.poses[i]
    pixels = clip.mirrored[i] if mirrored else pose.pixels
    dx = 1 - pixels.width - pose.dx if mirrored else pose.dx
    return pixels, x + dx, y + pose.dy


def _palette(c: Critters, level: Level, slot: int):
    pal = c.palettes.get(slot)
    if pal is None:
        pal = c.palettes[slot] = head_palette565(
            level.sections[level.playfield].head, slot
        )
    return pal


def _blit(fb, c: Critters, level: Level, clip, phase, mirrored, x: int, y: int) -> None:
    pixels, left, top = _pose_rect(clip, phase, mirrored, x, y)
    if (
        left >= fb.width
        or top >= fb.height
        or left + pixels.width <= 0
        or top + pixels.height <= 0
    ):
        return  # cull off-screen sprites before any pixel work
    fb.blit_sprite(
        pixels.indices,
        pixels.width,
        pixels.height,
        _palette(c, level, clip.palette_slot),
        left,
        top,
    )


def birds_drawer(level: Level, c: Critters, fb, cam_x: int, cam_y: int):
    """Callback for :meth:`render.BackdropCache.draw`: birds of one plane, in its coordinates."""
    clips = level.critter_clips.get("Birds", {})
    if not c.birds or not clips:
        return None

    def draw(plane_number: int, plane_x: int, plane_y: int) -> None:
        for bird in c.birds:
            if level.backdrops[bird.backdrop].plane != plane_number:
                continue
            clip = clips.get(bird.clip)
            if clip is not None:
                _blit(
                    fb,
                    c,
                    level,
                    clip,
                    bird.phase,
                    bird.mirrored,
                    bird.x - plane_x,
                    bird.y - plane_y,
                )

    return draw


def _live_bugs(c: Critters):
    """Ufos children and live Beestjes as ``(depth, seq, record, obj)``, creation order per bucket."""
    out = [(b.depth, b.seq, "Ufos", b) for b in c.bugs]
    out += [(BEESTJE_DEPTH, be.seq, "Beestjes", be) for be in c.beestjes if be.alive]
    out.sort(key=lambda t: (t[0], t[1]))
    return out


def draw_critters(
    fb, level: Level, c: Critters, cam_x: int, cam_y: int, *, front: bool
) -> None:
    """Bugs behind (depth < 150) or in front of (>= 150) the hero, in plane-0 coordinates."""
    if not (c.bugs or c.beestjes):
        return
    for depth, _seq, record, obj in _live_bugs(c):
        if (depth >= HERO_DEPTH) != front:
            continue
        clip = level.critter_clips.get(record, {}).get(obj.clip)
        if clip is not None:
            _blit(
                fb,
                c,
                level,
                clip,
                obj.phase,
                obj.mirrored,
                obj.x - cam_x,
                obj.y - cam_y,
            )


def beestje_draw_sprites(sprites, state: GameState):
    """``sprites`` without the static ``Bees`` placement of every live ``Beestje``."""
    live = {
        id(state.level.gnmy[b.gnmy_index]) for b in state.critters.beestjes if b.alive
    }
    if not live:
        return sprites
    return [sp for sp in sprites if id(sp.entry) not in live]


# --- report --------------------------------------------------------------------------------------


def _rect_overlaps_view(
    level: Level, record: str, obj, x: int, y: int, view_w: int = VIEW_W
) -> bool:
    clip = level.critter_clips.get(record, {}).get(obj.clip)
    if clip is None:
        return 0 <= x < view_w and 0 <= y < VIEW_H
    pixels, left, top = _pose_rect(clip, obj.phase, obj.mirrored, x, y)
    return (
        left < view_w
        and top < VIEW_H
        and left + pixels.width > 0
        and top + pixels.height > 0
    )


def on_screen(state: GameState) -> int:
    """Live critters whose sprite overlaps the 320x240 view now."""
    c, level = state.critters, state.level
    cam = state.camera
    if cam is None:
        return 0
    view_w = getattr(state, "view_w", VIEW_W)
    n = 0
    for bird in c.birds:
        px, py = _bird_plane_origin(level, bird, cam.cam_x, cam.cam_y, state.tick_count)
        n += _rect_overlaps_view(level, "Birds", bird, bird.x - px, bird.y - py, view_w)
    n += sum(
        _rect_overlaps_view(level, "Ufos", b, b.x - cam.cam_x, b.y - cam.cam_y, view_w)
        for b in c.bugs
    )
    n += sum(
        _rect_overlaps_view(level, "Beestjes", b, b.x - cam.cam_x, b.y - cam.cam_y, view_w)
        for b in c.beestjes
        if b.alive
    )
    return n


def critters_report(state: GameState) -> str:
    """The ``critters:`` line plus its indented rules line; empty without critter placements."""
    c = state.critters
    if not c.placed:
        return ""
    parts = []
    if c.birds:
        parts.append(f"{len(c.birds)} bird" + ("" if len(c.birds) == 1 else "s"))
    if c.spawners:
        n = len(c.spawners)
        parts.append("ufo spawner" if n == 1 else f"{n} ufo spawners")
    if c.beestjes:
        parts.append(
            f"{len(c.beestjes)} beestje" + ("" if len(c.beestjes) == 1 else "s")
        )
    parts.append(f"{on_screen(state)} on screen at tick {state.tick_count}")
    return f"critters: {', '.join(parts)}\n  {RULES_LINE}"


# --- snapshot ------------------------------------------------------------------------------------


def capture_critters(state: GameState) -> dict:
    """The FL29 field of a :class:`Snapshot`: plain lists, exact including the rng state."""
    c = state.critters
    return {
        "critters": {
            "rng": c.rng.state,
            "seq": c.seq,
            "birds": [
                [b.x16, b.y16, b.vx16, b.vy16, b.clip, b.phase, int(b.mirrored), b.seq]
                for b in c.birds
            ],
            "spawners": [[int(s.alive), s.countdown, s.seq] for s in c.spawners],
            "beestjes": [
                [
                    int(b.alive),
                    b.seq,
                    b.x16,
                    b.y16,
                    b.vx16,
                    b.vy16,
                    b.ax16,
                    b.clip,
                    b.phase,
                    b.life,
                    b.walk,
                    b.pause,
                    b.turn,
                    int(b.mirrored),
                ]
                for b in c.beestjes
            ],
            "bugs": [
                [
                    b.x16,
                    b.y16,
                    b.vx16,
                    b.vy16,
                    b.ax16,
                    b.ay16,
                    b.clip,
                    b.depth,
                    int(b.mirrored),
                    b.seq,
                    b.phase,
                ]
                for b in c.bugs
            ],
        }
    }


def restore_critters(state: GameState, snapshot: Snapshot) -> None:
    """Rebuild from the level, then apply the snapshot (an old save without the field: fresh)."""
    c = state.critters = new_critters(state.level)
    d = snapshot.critters
    if not d:
        return
    c.rng.state, c.seq = d["rng"], d["seq"]
    if len(d["birds"]) == len(c.birds):
        for b, v in zip(c.birds, d["birds"]):
            b.x16, b.y16, b.vx16, b.vy16, b.clip, b.phase, mirrored, b.seq = v
            b.mirrored = bool(mirrored)
    if len(d["spawners"]) == len(c.spawners):
        for sp, (alive, countdown, seq) in zip(c.spawners, d["spawners"]):
            sp.alive, sp.countdown, sp.seq = bool(alive), countdown, seq
    if len(d["beestjes"]) == len(c.beestjes):
        for b, v in zip(c.beestjes, d["beestjes"]):
            alive, b.seq, b.x16, b.y16, b.vx16, b.vy16, b.ax16, b.clip = v[:8]
            b.phase, b.life, b.walk, b.pause, b.turn, mirrored = v[8:]
            b.alive, b.mirrored = bool(alive), bool(mirrored)
    c.bugs = [
        UfoBug(v[0], v[1], v[2], v[3], v[4], v[5], v[6], v[7], bool(v[8]), v[9], v[10])
        for v in d["bugs"]
    ]
