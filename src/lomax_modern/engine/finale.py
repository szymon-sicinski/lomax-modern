"""Level 5.1's props: ``Lock``, ``ForceScrolling``, the ``Pinball`` swing, and the Airship's two
by-name children ``EndSpikes`` and ``Obstacle`` (``docs/file-formats.md`` §2.62, LV-30).

* ``Lock`` (``0x41A3D0``): not an entity of the draw pass but a **vertical camera lock**.  Created
  at the level build (placement flag ``0x4000``); every tick ``cam.y := p0`` and hero state
  bit ``0x40`` (no vertical follow).  5.1: p0 = 50.
* ``ForceScrolling`` (``0x41C270``): an invisible **autoscroll**.  Created by the windowed spawn
  (field 0, margins 80 x 80, inner no-pop box), never despawned.  cam.x ramps to ``p0 * 655``
  (16.16 px/tick) by 1/16 px/tick per tick, then moves **exactly 1 px per tick**; the hero is held
  between screen x 16 and the right edge; a hero pressed against a wall on his right at the left
  edge dies.  There is **no clamp of cam.x to the plane**; the floor and wall probes wrap in x
  (hero state ``0x20000000``) and the renderer draws the plane twice at the seam.
* ``Pinball`` (``0x41E190``): a ball on a chain.  **5.1 never makes one** (§2.63.d): this module is
  the pure swing law and the placed init, tested on synthetic values, not wired into a level.
* ``EndSpikes`` / ``Obstacle``: records only; their placements are inert (flag ``0x2000``).  The
  **Airship** makes them; :func:`airship_child_spawn` and the camera tests are the query side the
  Airship card will call.

Grades as §2.10: **[V]** an instruction, **[M]** a run, **[H]** a guess.  Nothing here reads the
game; the tables of ``Pinball`` come from :attr:`Level.wheel_sine` at run time.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from .level import GENERATOR_SPAWNED_FLAG
from .megaplatform import MEGA_MARGINS, SPAWN_PERIOD

if TYPE_CHECKING:
    from .level import Level
    from .state import GameState

# --- Lock (§2.62.b) -----------------------------------------------------------------------------

#: Placement flag: created at the level build (``0x4123A0``, §2.12.a) [V].
FLAG_AT_BUILD = 0x4000

# --- ForceScrolling (§2.62.c) -------------------------------------------------------------------

TARGET_UNIT = 655  # [V] target = p0 * 655 (16.16 px/tick)
RAMP_STEP = 0x1000  # [V] 1/16 px/tick per tick (``0x413A80``)
HOLD_LEFT = 16  # [V] the hero's least screen x
HOLD_RIGHT_INSET = (
    16  # [V at 320: 304 = 320 - 16; derived for a wider view, [H] Q119 a]
)
CRUSH_BELOW = 20  # [V] d < 20 with a wall on the right
CRUSH_VY = -5.0  # [V] hero vy := -5.0 (``0xFFFB0000``)
CRUSH_SOUND = 0x20  # [V] ``0x40D5F0(0, 0x20)`` (= OHNO)
#: The spawn rule is measured against the original's 320 x 240 view, not the wide one (a wide
#: view would put the placement inside the inner no-pop box for good) [H] Q119 a.
SPAWN_VIEW_W, SPAWN_VIEW_H = 320, 240
INNER_X, INNER_Y = 40, 30  # [V] the inner no-pop box margins (§2.13.f)
FORCE_FIELD_MASK = 3  # flags >> 8 & 3 selects the margins


def trunc_div(a: int, b: int) -> int:
    """C integer division: truncation toward zero."""
    q = abs(a) // abs(b)
    return q if (a >= 0) == (b >= 0) else -q


def approach(cur: int, target: int, step: int) -> int:
    """``0x413A80``: move ``cur`` toward ``target`` by at most ``step``, never past it."""
    if cur < target:
        return min(cur + step, target)
    if cur > target:
        return max(cur - step, target)
    return cur


def in_spawn_window(
    x: int,
    y: int,
    cam_x: int,
    cam_y: int,
    margin: tuple[int, int] = (80, 80),
    view_w: int = SPAWN_VIEW_W,
    view_h: int = SPAWN_VIEW_H,
) -> bool:
    """The windowed spawn (§2.13.f): inside the outer box, outside the inner no-pop box."""
    mx, my = margin
    outer = (
        cam_x - mx <= x <= cam_x + view_w + mx
        and cam_y - my <= y <= cam_y + view_h + my
    )
    inner = (
        cam_x - INNER_X <= x <= cam_x + view_w + INNER_X
        and cam_y - INNER_Y <= y <= cam_y + view_h + INNER_Y
    )
    return outer and not inner


@dataclass(frozen=True)
class ForceStep:
    """What one ``ForceScrolling`` update wrote: the new camera x and the hero changes."""

    cam_x: int
    speed: int
    acc: int
    #: New hero feet x (integer part; the fraction is kept by the caller); ``None`` = untouched.
    hero_x: int | None = None
    #: New hero vx in 16.16; ``None`` = untouched.
    hero_vx16: int | None = None
    crush: bool = False


def force_step(
    *,
    target: int,
    speed: int,
    acc: int,
    cam_x: int,
    hero_x: int,
    hero_vx16: int,
    stopped: bool,
    wall: int,
    dying: bool,
    view_w: int = SPAWN_VIEW_W,
) -> ForceStep:
    """One update of ``ForceScrolling`` (``0x41C2E0``–``0x41C42E``, §2.62.c) on plain integers.

    ``speed``/``target``/``acc`` are 16.16 (``acc`` = cam.x << 16 at creation); ``hero_x`` is the
    hero's integer feet x, ``hero_vx16`` his vx; ``stopped`` is the death timer / ``0x59F174`` /
    ``0x59E75C``; ``wall`` is the wall probe's last result (2 = blocked on the right);
    ``dying`` is the death timer alone (the crush needs it clear).
    """
    speed = approach(speed, target, RAMP_STEP)  # 1
    if not stopped:  # 2
        if speed == target:
            cam_x += 1  # the accumulator is not touched
        else:
            acc += speed
            cam_x = trunc_div(acc, 0x10000)
    d = hero_x - cam_x  # 3
    new_x: int | None = None
    new_vx: int | None = None
    if d <= HOLD_LEFT:
        new_x = cam_x + HOLD_LEFT
        if hero_vx16 < speed:
            new_vx = speed
    elif d >= view_w - HOLD_RIGHT_INSET:
        new_x = cam_x + view_w - HOLD_RIGHT_INSET
        if hero_vx16 > speed:
            new_vx = speed
    crush = d < CRUSH_BELOW and wall == 2 and not dying  # 4
    return ForceStep(cam_x, speed, acc, new_x, new_vx, crush)


@dataclass
class ForceScroll:
    """One ``ForceScrolling`` placement and, once spawned, its running state."""

    index: int
    gnmy_index: int
    x: int
    y: int
    p0: int
    flags: int = 0
    spawned: bool = False
    speed: int = 0  # +0x84
    acc: int = 0  # +0x88
    ticks: int = 0

    @property
    def target(self) -> int:
        return self.p0 * TARGET_UNIT  # +0x80

    @property
    def field(self) -> int:
        return (self.flags >> 8) & FORCE_FIELD_MASK


@dataclass
class Finale:
    """The level's ``Lock`` and ``ForceScrolling`` placements (one object per level build)."""

    lock_y: int | None = None
    forces: list[ForceScroll] = field(default_factory=list)

    @property
    def scrolling(self) -> bool:
        return any(f.spawned for f in self.forces)


def _s16(value: int) -> int:
    value &= 0xFFFF
    return value - 0x10000 if value & 0x8000 else value


def new_finale(level: Level) -> Finale | None:
    """``None`` unless the level has a ``Lock`` or a ``ForceScrolling`` placement."""
    fin = Finale()
    for gnmy_index, entry in enumerate(level.gnmy):
        prefix = (entry.name or "")[:4]
        params = entry.params or (0,)
        if prefix == "Lock" and entry.flags & FLAG_AT_BUILD:
            if fin.lock_y is None:
                fin.lock_y = _s16(params[0])  # [V] +0x80 := movsx p0
        elif prefix == "Forc":
            fin.forces.append(
                ForceScroll(
                    len(fin.forces),
                    gnmy_index,
                    entry.x,
                    entry.y,
                    _s16(params[0]),
                    entry.flags,
                )
            )
    if fin.lock_y is None and not fin.forces:
        return None
    return fin


# --- the wall probe (§2.9.c) ---------------------------------------------------------------------


def wall_probe(level: Level, feet_x: int, feet_y: int, vx: float) -> int:
    """``0x412F50`` over the collision plane: 0 free, 1 blocked on the left, 2 on the right.

    Moving left tests ``x - 8`` with mask ``0x10``; moving right ``x + 8`` with ``0x20``;
    ``vx = 0`` tests right, then left.  Rows ``y - 1``, ``y - 17``, ``y - 33``; a hit is
    ``(b & 0xC0) == 0x80`` and ``b & mask`` [V].  The ``plane + 0x48`` early-out is not modelled.
    """

    def blocked(dx: int, mask: int) -> bool:
        cell_x = (feet_x + dx) >> 4
        for dy in (1, 17, 33):
            byte = level.collision_at(cell_x, (feet_y - dy) >> 4)
            if (byte & 0xC0) == 0x80 and byte & mask:
                return True
        return False

    if vx < 0:
        return 1 if blocked(-8, 0x10) else 0
    if blocked(8, 0x20):
        return 2
    if vx == 0 and blocked(-8, 0x10):
        return 1
    return 0


# --- the per-tick step (called by GameState.tick, before the hero) --------------------------------


def _feet_x(state: GameState) -> tuple[int, float]:
    """Integer feet x (``0x59F23C``) and the kept fraction."""
    exact = state.player.x + state.player.width / 2
    whole = int(exact // 1)
    return whole, exact - whole


def sync_wrap(state: GameState) -> None:
    """Hero state ``0x20000000``: the probes wrap x modulo the plane width while a scroll runs."""
    fin = state.entities.finale
    state.level.x_wrap[0] = bool(fin is not None and fin.scrolling)


def apply_lock(state: GameState) -> None:
    """The ``Lock``'s init write (``cam.y := p0``), at a level build or a respawn."""
    fin = state.entities.finale
    if fin is not None and fin.lock_y is not None:
        state.camera.cam_y_fp = fin.lock_y << 16


def step_finale(state: GameState) -> None:
    """``Lock`` write, then the ``ForceScrolling`` spawn and update (entity pass)."""
    fin = state.entities.finale
    if fin is None:
        state.level.x_wrap[0] = False
        return
    cam = state.camera
    if fin.lock_y is not None:
        cam.cam_y_fp = (
            fin.lock_y << 16
        )  # +0x80 -> cam.y, after the entity pass's own writers
    tick = state.tick_count
    for f in fin.forces:
        if (
            not f.spawned
            and tick % SPAWN_PERIOD == f.field  # [H] phase, as the Mega platform's
            and not f.flags & GENERATOR_SPAWNED_FLAG
            and in_spawn_window(f.x, f.y, cam.cam_x, cam.cam_y, MEGA_MARGINS[f.field])
        ):
            _init_force(state, f)
        if f.spawned:
            _update_force(state, f)
    sync_wrap(state)


def _init_force(state: GameState, f: ForceScroll) -> None:
    f.spawned = True
    f.speed = int(state.player.vx * 0x10000)  # [V] +0x84 := the hero's vx
    f.acc = state.camera.cam_x << 16  # [V] +0x88 := cam.x << 16
    f.ticks = 0


def force_stopped(state: GameState) -> bool:
    """Death timer ``0x59C708``, ``0x59F174`` (the permanent input lock), ``0x59E75C`` [H map]."""
    return (
        state.death_timer > 0
        or state.player.water_lock
        or state.exit_run is not None
        or state.complete
        or state.airship_defeated  # LV-32: the defeat writes 0x59E75C (§2.64.c)
        or state.game_over
    )


def _update_force(state: GameState, f: ForceScroll) -> None:
    player = state.player
    cam = state.camera
    hero_x, frac = _feet_x(state)
    feet_y = int((player.y + player.height) // 1)
    wall = wall_probe(state.level, hero_x, feet_y, player.vx)
    state.level.x_wrap[0] = True  # the probes in this tick wrap too
    step = force_step(
        target=f.target,
        speed=f.speed,
        acc=f.acc,
        cam_x=cam.cam_x,
        hero_x=hero_x,
        hero_vx16=int(player.vx * 0x10000),
        stopped=force_stopped(state),
        wall=wall,
        dying=state.death_timer > 0,
        view_w=state.view_w,
    )
    f.speed, f.acc, f.ticks = step.speed, step.acc, f.ticks + 1
    cam.cam_x = step.cam_x
    if step.hero_x is not None:
        player.x = step.hero_x + frac - player.width / 2
    if step.hero_vx16 is not None:
        player.vx = step.hero_vx16 / 0x10000
    if step.crush:
        state.start_crush_death()


# --- reports and snapshots ------------------------------------------------------------------------


def finale_report(state: GameState) -> str:
    fin = state.entities.finale
    if fin is None:
        return ""
    parts = []
    if fin.lock_y is not None:
        parts.append(f"Lock: camera y pinned to {fin.lock_y}")
    for f in fin.forces:
        parts.append(
            f"ForceScrolling {f.index}: target {f.target / 0x10000:.5f} px/tick, "
            + (
                f"running {f.ticks} ticks, speed {f.speed}"
                if f.spawned
                else "not yet spawned"
            )
        )
    return "finale: " + "; ".join(parts)


def capture_finale(state: GameState) -> dict:
    fin = state.entities.finale
    if fin is None:
        return {"finale": ()}
    return {
        "finale": tuple((int(f.spawned), f.speed, f.acc, f.ticks) for f in fin.forces)
    }


def restore_finale(state: GameState, snapshot) -> None:
    fin = new_finale(state.level)
    state.entities.finale = fin
    if fin is None or len(snapshot.finale) != len(fin.forces):
        return
    for f, d in zip(fin.forces, snapshot.finale):
        f.spawned, (f.speed, f.acc, f.ticks) = bool(d[0]), d[1:4]


# --- Pinball (§2.62.d): the swing law, a self-contained module ------------------------------------

#: ``0x12`` is requested at every update with |pos| < 160 (``0x40D570(entity, 0x12, 5)``) [V].
PINBALL_SOUND = 0x12
PINBALL_SOUND_POS = 160
#: ``+0x58`` ``0x200020`` (hurts) except for idx in (30, 994) [V].
HURT_IDX_LOW, HURT_IDX_HIGH = 30, 994


@dataclass
class Swing:
    """The ``Pinball`` update (``0x41E320``–``0x41E475``) over 1024-step sine tables.

    ``L`` chain length (multiple of 8), ``v`` phase speed, ``a`` phase acceleration, ``vmax`` peak
    speed, ``pos`` the phase (1/16 of a 1/1024-turn step), ``A`` the horizontal amplitude, the
    swing centre ``(x0, ypiv)``.  ``x``/``y`` are the ball's last position.
    """

    L: int
    v: int
    a: int
    vmax: int
    A: int
    x0: int
    ypiv: int
    pos: int = 0
    x: int = 0
    y: int = 0
    hurts: bool = False
    sound: bool = False
    retired: bool = False

    @classmethod
    def from_placement(
        cls,
        x: int,
        y: int,
        p0: int,
        p1: int,
        p2: int,
        p3: int,
        p4: int = 0,
        K: int = 0,
        sine=None,
    ) -> Swing:
        """The placed init (``0x41E190``–``0x41E314``).  ``p2 = 0`` divides by zero in the
        original: it is refused here.  The pre-roll needs ``K >= 5`` and ``p4 != 0``."""
        if p2 == 0:
            raise ValueError(
                "Pinball p2 = 0 (a divide by zero in the original; never placed)"
            )
        L = _s16(p0 & 0xFFF8)
        v = trunc_div(p1, p2) * p2
        swing = cls(L=L, v=v, a=p2, vmax=v, A=_s16(p3), x0=x, ypiv=y - L, x=x, y=y)
        if K >= 5 and p4 != 0:
            for _ in range(_s16(p4)):
                swing.update(sine, quiet=True)
        return swing

    def update(self, sine, *, quiet: bool = False) -> None:
        v, a, pos = self.v, self.a, self.pos
        if abs(v) > self.vmax:  # the speed overshoots by one step
            if v > 0 and pos >= 0 and a > 0:
                a = -a
                if self.vmax < v:
                    v += a
            elif v < 0 and pos <= 0 and a < 0:
                a = -a
                if self.vmax < -v:
                    v += a
        v += a
        pos += v
        self.v, self.a, self.pos = v, a, pos
        idx = ((pos + 7) & 0x3FF0) >> 4
        self.x = self.x0 - trunc_div(sine[idx] * self.A, 16384)
        self.y = self.ypiv + trunc_div(sine[(idx + 256) & 1023] * self.L, 16384)
        if quiet:
            return
        self.sound = abs(pos) < PINBALL_SOUND_POS
        self.hurts = not (HURT_IDX_LOW < idx < HURT_IDX_HIGH)


# --- EndSpikes / Obstacle (§2.62.e, §2.63): the query side for the Airship -------------------------

OBSTACLE_CLIP, END_SPIKES_CLIP = "BOOM", "OUCH"
#: Spawn x = cam.x + 350 (30 px beyond the 320 view); y per name [V].
CHILD_SPAWN_DX = 350
CHILD_SPAWN_Y = {"Obstacle": 216, "EndSpikes": 224}
#: ``Obstacle`` camera test: ``cam.x mod W + 350`` equals one of the four words of the Airship's
#: variant row (``0x466740 + 8 * variant``) [M]; 5.1 selects row 0 (§2.63.c).
OBSTACLE_TEST_ROWS = {
    0: (960, 1200, 590, 700),
    1: (970, 1130, 355, 620),
    2: (955, 1075, 355, 605),
}
#: ``EndSpikes`` camera test in the Airship's ``BIG`` form (``0x466710``, 5.1's row) [M].
END_SPIKES_TEST_5_1 = (960, 1120, 370, 640)


def camera_test_x(cam_x: int, plane_w: int) -> int:
    """The Airship's camera test value ``X = cam.x mod W + 350`` (§2.62.e)."""
    return cam_x % plane_w + CHILD_SPAWN_DX


def obstacle_due(cam_x: int, plane_w: int, variant: int = 0) -> bool:
    return camera_test_x(cam_x, plane_w) in OBSTACLE_TEST_ROWS[variant]


def end_spikes_due(cam_x: int, plane_w: int) -> bool:
    return camera_test_x(cam_x, plane_w) in END_SPIKES_TEST_5_1


def airship_child_spawn(name: str, cam_x: int) -> tuple[int, int]:
    """Where the Airship makes ``Obstacle`` (y 216) or ``EndSpikes`` (y 224): ``(cam.x + 350, y)``."""
    return cam_x + CHILD_SPAWN_DX, CHILD_SPAWN_Y[name]
