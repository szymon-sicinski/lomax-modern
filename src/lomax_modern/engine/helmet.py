"""Hero helmet throw and projectile (FL15c; ``docs/file-formats.md`` §2.14.d-f, §2.14.m).

Hero side only: no target is touched here (the hit/kill is FL15d).  Tags: [V] verified in
the exe, [M] measured, [H] hypothesis.  Pure step functions over :class:`GameState`; no
random number is drawn.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from .entities import Input
from .sound import (
    LOOP_HELMET,
    SND_HELMSPN2,
    SND_THROW1,
    SND_WOODSTP1,
    START_LOOP,
    STOP_LOOP,
)

if TYPE_CHECKING:
    from .state import GameState, Snapshot

# --- throw (hero side, §2.14.d) -------------------------------------------------
THROW_HOP_VY = -4.0  # [V] 0x41083C (the throw hop's launch)
#: Clip rates in 1/256 pose per tick and pose counts [M]; the clip is one-shot.
THROW_RATES = {"THR1": 96, "THR2": 91, "THR3": 64}  # [M]
THROW_POSES = {"THR1": 7, "THR2": 7, "THR3": 5}  # [M]
#: The event keyframe: the pose at which the callback 0x42F5F0 fires [M], and its offset
#: from the feet origin (x mirrored by facing) [M].
THROW_RELEASE_POSE = {"THR1": 4, "THR2": 4, "THR3": 2}  # [M]
THROW_OFFSETS = {"THR1": (22, -41), "THR2": (25, -24), "THR3": (14, -26)}  # [M]

# --- projectile (§2.14.e) -------------------------------------------------------
HELMET_OUT_TICKS = 18  # [V] 0x42F4D1
HELMET_RETURN_COUNTER = 12  # [V] 0x42F809-0x42F829
HELMET_SPAWN_DY = 16  # [V] 0x42F4F2-0x42F4FD
HELMET_SPAWN_DY_DUCK = 5  # [V] extra when ducking
HELMET_VX = 5.0  # [V] 0x42F54C/0x42F55A, sign by facing
HELMET_HERO_VX_SHARE = 0.75  # [V] 0x42F560-0x42F590
HELMET_VY0 = 3.0  # [V] 0x42F569
HELMET_RISE_RATE = 0.1875  # [V] 0x42F570
HELMET_RISE_RATE_DOWN = 0.125  # [V] 0x42F5CB
HELMET_RISE_LIMIT = -2.5  # [V] 0x42F57A
HELMET_HOVER_PROBE_DY = -48  # [V] 0x413B90(plane, x, y - 48, 8)
HELMET_HOVER_PROBE_ROWS = 8  # [V]
HELMET_HOVER_HEIGHT = 24  # [V] pushed toward 24 px above the floor
HELMET_HOVER_WINDOW = 40  # [V]
HELMET_HOVER_GAIN = (1 / 128, 1 / 64, 1 / 32)  # [V] 0x42F663-0x42F673 by slope kind
HELMET_HOVER_VY_LIMIT = 3.0  # [V] up-push needs vy > -3.0, down-push vy < 3.0
HELMET_STEEP_KIND = 2
HELMET_STEEP_DECAY = 0.125  # [V] 0x42F79B-0x42F7B8
HELMET_STEEP_VX_FLOOR = 3.0  # [V]
RETURN_VX_ACCEL = 0.34375  # [V] 0x42F82E
RETURN_VX_CAP = 5.5  # [V]
RETURN_VX_MIN_TARGET = 4.0  # [V]
RETURN_VX_DIVISOR = 8  # [V] target = (hero x - x) / 8
RETURN_VY_STEP = 0.1875  # [V] 0x42F917
RETURN_VY_MIN_TARGET = 1.5  # [V]
RETURN_VY_DIVISOR = 16  # [V]
RETURN_AIM_DY = 8  # [V] hero y + box top + 8
RETURN_DEATH_LIFT = 500  # [V] 0x42F8BE-0x42F925: flies off while dying
CATCH_DX = 4  # [V] 0x42F9CE-0x42F9EC
CATCH_TOP_SLACK = 4  # [V] hero y + box top - 4 ...
CATCH_BOTTOM_SLACK = 20  # [V] ... hero y + box top + 20
#: The hero's STA1 box top relative to the feet origin; the original reads the live box
#: top [H] (the catch window uses STA1's for every clip).
HERO_CATCH_BOX_TOP = -41  # [M] §2.10.c
HELMET_POSE_RATE = 128  # [V] 0x42F495-0x42F4B2
HELMET_BOX = (-10, -18, 10, -1)  # [M] Helmet EINS, not mirrored
#: FL95 (§2.46.b): the clips of the projectile.  ``EINS`` is the plain helmet, ``ZWEI`` what
#: it becomes on its first hit (never tested again), ``DREI`` the fire helmet (selection 5).
CLIP_PLAIN, CLIP_BOUNCED, CLIP_FIRE = "EINS", "ZWEI", "DREI"
FIRE_WEAPON_SELECTION = 5  # [V] 0x41084F-0x410A47 (count 0x52C544, state 0x40100)
FIRE_BOX = (-15, -23, 16, -2)  # [M] Helmet DREI
BOUNCE_VY = -3.0  # [V] 0x42F6CD (0xFFFD0000)
TRAIL_LEN = 16  # [V] 0x42F518-0x42F53B
TRAIL_DRAW = (4, 8, 12)  # [V] trail images 4/8/12 ticks old
REMOVE_AFTER_CATCH = 12  # [derived] 0x42FA5D-0x42FB20

PHASE_OUT, PHASE_RETURN, PHASE_CAUGHT = 0, 1, -1

RULES_LINE = (
    "throw rules: throw newly pressed + helmet worn, no weapon count read, one at a time "
    "[V §2.14.d]; hop vy -4.0 unless airborne/ducking [V]; THR1/THR2/THR3 one-shot rates "
    "96/91/64, release pose 4/4/2 at offsets (22,-41)/(25,-24)/(14,-26) [M]; projectile out "
    "18 ticks (vx 5.0 + 3/4 hero vx, vy 3.0, rise 0.1875 / 0.125 Down) then homing return "
    "(cap 5.5), no terrain collision, caught = helmet back [V §2.14.e]; box (-10,-18,10,-1) "
    "[M]; [H]: return rising stage bounded by the 12-tick counter, hover omitted when no "
    "floor, Up-held variant not implemented (no up input), "
    "spawn on tick vs draw, catch box uses STA1 top, trail drawn opaque (fade not drawn), "
    "sounds 0x13 loop/0x30/0x37 logged as events, HELM drop on hurt not drawn, throw cancelled by a "
    "hurt; target hits = FL15d"
)


@dataclass
class Projectile:
    """The ``Helmet`` entity (``0x42F440``): position, velocity, phase, trail."""

    x: float
    y: float
    vx: float
    vy: float
    facing: int
    rise_rate: float = HELMET_RISE_RATE
    rise_limit: float = HELMET_RISE_LIMIT
    phase: int = PHASE_OUT
    counter: int = HELMET_OUT_TICKS
    pose_phase: int = 0  # clip position in 1/256 pose
    caught_ticks: int = 0
    clip: str = CLIP_PLAIN  # FL95: EINS / ZWEI (after a hit) / DREI (fire helmet)
    trail: list[tuple[float, float]] = field(default_factory=list)

    def __post_init__(self) -> None:
        if not self.trail:
            self.trail = [(self.x, self.y)] * TRAIL_LEN

    def to_dict(self) -> dict:
        out = {
            "x": self.x,
            "y": self.y,
            "vx": self.vx,
            "vy": self.vy,
            "facing": self.facing,
            "rise_rate": self.rise_rate,
            "rise_limit": self.rise_limit,
            "phase": self.phase,
            "counter": self.counter,
            "pose_phase": self.pose_phase,
            "caught_ticks": self.caught_ticks,
            "trail": [list(t) for t in self.trail],
        }
        if self.clip != CLIP_PLAIN:  # absent for the plain helmet: old output unchanged
            out["clip"] = self.clip
        return out

    @classmethod
    def from_dict(cls, d: dict) -> Projectile:
        return cls(
            x=d["x"],
            y=d["y"],
            vx=d["vx"],
            vy=d["vy"],
            facing=d["facing"],
            rise_rate=d["rise_rate"],
            rise_limit=d["rise_limit"],
            phase=d["phase"],
            counter=d["counter"],
            pose_phase=d["pose_phase"],
            caught_ticks=d["caught_ticks"],
            trail=[(t[0], t[1]) for t in d["trail"]],
            clip=d.get("clip", CLIP_PLAIN),
        )


def _toward(value: float, target: float, step: float) -> float:
    """Move ``value`` toward ``target`` by at most ``step`` (no overshoot) [H]."""
    if value < target:
        return min(value + step, target)
    return max(value - step, target)


def _at_least(value: float, minimum: float) -> float:
    """``value`` pushed out to magnitude ``minimum`` keeping its sign (0 -> positive) [H]."""
    if abs(value) >= minimum:
        return value
    return -minimum if value < 0 else minimum


def spawn_projectile(state: GameState, inp: Input) -> None:
    """The event keyframe fired: the helmet leaves the hero (``0x42F5F0``/``0x42F440``)."""
    from .state import _feet

    player = state.player
    clip = player.throw_clip
    ox, oy = THROW_OFFSETS[clip]
    feet_x, feet_y = _feet(player)
    ducking = clip == "THR2"
    vx = HELMET_VX * player.facing + HELMET_HERO_VX_SHARE * player.vx
    vy = HELMET_VY0
    rate = (
        HELMET_RISE_RATE_DOWN if inp.down else HELMET_RISE_RATE
    )  # Up variant [H] absent
    state.projectile = Projectile(
        x=float(feet_x + ox * player.facing),
        y=float(
            feet_y + oy + HELMET_SPAWN_DY + (HELMET_SPAWN_DY_DUCK if ducking else 0)
        ),
        vx=vx,
        vy=vy,
        facing=player.facing,
        rise_rate=rate,
        # Selection 5 spawns the DREI clip [V 0x42F447-0x42F492]; whether it spends a count
        # (slot 5) is not pinned by §2.46 [H]: none is taken here.
        clip=CLIP_FIRE if state.weapon_select == FIRE_WEAPON_SELECTION else CLIP_PLAIN,
    )
    state.helmet = False
    state.helmet_flying = True
    # 0x42F4B6-0x42F4CC: the hum starts (no other helmet is in flight), 0x42F5DF: THROW1.
    state.emit_sound(SND_HELMSPN2, 0, key=LOOP_HELMET, action=START_LOOP)
    state.emit_sound(SND_THROW1, (state.projectile.x, state.projectile.y))
    state.attacks.append(
        f"attack at tick {state.tick_count}: helmet thrown, count 1 -> 0"
    )


def _hover(state: GameState, p: Projectile) -> None:
    found = state.level.floor_at(
        int(p.x), int(p.y) + HELMET_HOVER_PROBE_DY, HELMET_HOVER_PROBE_ROWS
    )
    if found is None:
        return  # [H] hover omitted when the probe finds no floor
    floor, kind = found
    gain = HELMET_HOVER_GAIN[kind]
    if kind == HELMET_STEEP_KIND and abs(p.vx) > HELMET_STEEP_VX_FLOOR:
        decayed = abs(p.vx) - HELMET_STEEP_DECAY
        p.vx = max(decayed, HELMET_STEEP_VX_FLOOR) * (1 if p.vx > 0 else -1)
    d = p.y - floor + HELMET_HOVER_HEIGHT
    if 0 < d < HELMET_HOVER_WINDOW and p.vy > -HELMET_HOVER_VY_LIMIT:
        p.vy -= d * gain
    elif -HELMET_HOVER_WINDOW < d < 0 and p.vy < HELMET_HOVER_VY_LIMIT:
        p.vy -= d * gain / 2


def step_projectile(state: GameState) -> None:
    """One tick of ``0x42F660`` after the hero's update.

    The marker half (``0x414130``) ran in :func:`hits.step_attack_hits` and the thief pass,
    which set ``state.helmet_marked``; a plain helmet that was marked becomes ``ZWEI`` here and
    returns without the rising stage (FL95, §2.46.b).
    """
    from .state import _feet

    p = state.projectile
    marked, state.helmet_marked = state.helmet_marked, False
    if p is None:
        return
    if p.phase == PHASE_CAUGHT:
        p.caught_ticks += 1
        p.trail = [(p.x, p.y), *p.trail[: TRAIL_LEN - 1]]
        if p.caught_ticks >= REMOVE_AFTER_CATCH:
            state.projectile = None
        return
    if marked and p.clip == CLIP_PLAIN:  # 0x42F6BA-0x42F709; DREI jumps over it
        p.clip, p.pose_phase = CLIP_BOUNCED, 0  # the clip restarts (0x416140)
        p.vx, p.vy = 0.0, BOUNCE_VY
        p.phase, p.counter = PHASE_RETURN, 0  # +0x84 := 0: no rising stage
    p.pose_phase += HELMET_POSE_RATE
    hero_x, hero_y = _feet(state.player)
    dying = state.death_timer > 0
    if p.phase == PHASE_OUT:
        p.vy -= p.rise_rate
        _hover(state, p)
        p.counter -= 1
        if p.counter <= 0:
            p.phase, p.counter = PHASE_RETURN, HELMET_RETURN_COUNTER
    else:
        target = _at_least((hero_x - p.x) / RETURN_VX_DIVISOR, RETURN_VX_MIN_TARGET)
        p.vx = _toward(p.vx, target, RETURN_VX_ACCEL)
        p.vx = max(-RETURN_VX_CAP, min(RETURN_VX_CAP, p.vx))
        # [H] The "keeps rising until vy < limit" stage is bounded by the return counter
        # (+0x84 = 12 after the outbound phase, 0 after a hit): read per tick without a
        # bound the helmet limit-cycles at the limit and never comes back; with it a
        # standing throw on flat floor is caught 68 ticks after the spawn, 145 px out,
        # the §2.14.e [derived] figures.
        rising = p.counter > 0 and p.vy >= p.rise_limit
        if p.counter > 0:
            p.counter -= 1
        if rising:
            p.vy -= RETURN_VY_STEP
        else:
            aim = hero_y + HERO_CATCH_BOX_TOP + RETURN_AIM_DY
            if dying:
                aim -= RETURN_DEATH_LIFT
            p.vy = _toward(
                p.vy,
                _at_least((aim - p.y) / RETURN_VY_DIVISOR, RETURN_VY_MIN_TARGET),
                RETURN_VY_STEP,
            )
    p.x += p.vx
    p.y += p.vy
    p.trail = [(p.x, p.y), *p.trail[: TRAIL_LEN - 1]]
    top = hero_y + HERO_CATCH_BOX_TOP
    if (
        not dying
        and abs(p.x - hero_x) <= CATCH_DX
        and top - CATCH_TOP_SLACK <= p.y <= top + CATCH_BOTTOM_SLACK
    ):
        p.phase = PHASE_CAUGHT
        state.helmet = True
        state.helmet_flying = False
        # 0x42FA05 / 0x42FA1A: stop the hum, then WOODSTP1.
        state.emit_sound(SND_HELMSPN2, (p.x, p.y), key=LOOP_HELMET, action=STOP_LOOP)
        state.emit_sound(SND_WOODSTP1, (p.x, p.y))


def helmet_hits(snapshot: Snapshot) -> list[tuple[int, int, int, int]]:
    """World-space helmet hit box ``(left, top, right, bottom)``; ``[]`` when none/caught."""
    d = snapshot.projectile
    if d is None or d["phase"] == PHASE_CAUGHT:
        return []
    clip = d.get("clip", CLIP_PLAIN)
    if clip == CLIP_BOUNCED:  # one hit per throw: never tested again (§2.46.b)
        return []
    left, top, right, bottom = FIRE_BOX if clip == CLIP_FIRE else HELMET_BOX
    x, y = int(d["x"]), int(d["y"])
    return [(x + left, y + top, x + right, y + bottom)]


def helmet_report(
    state: GameState, *, start_helmet: bool = False, start_spare: bool = False
) -> str:
    """The ``helmet:`` block of the slice report."""

    def describe(helmet: bool, flying: bool) -> str:
        return "in flight" if flying else ("worn" if helmet else "none")

    counts = " ".join(str(c) for c in state.weapon_counts)
    if start_helmet:
        head = "helmet: worn at start (--helmet QA hook until FL15d's Pots)"
    else:
        head = "helmet: none at start (L1 holds no HELM; Pots = FL15d)"
    if start_spare:
        head += "; spare at start (--spare QA hook)"
    summary = (
        f"{head}; spare {int(state.spare_helmet)}; weapon {state.weapon_select}; "
        f"counts {counts}"
    )
    lines = [summary]
    thrown = any("helmet thrown" in a for a in state.attacks)
    changed = state.helmet != start_helmet or state.spare_helmet != start_spare
    if thrown or changed or state.helmet_flying:
        lines.append(
            f"  final: helmet {describe(state.helmet, state.helmet_flying)}; "
            f"spare {int(state.spare_helmet)}; weapon {state.weapon_select}; counts {counts}"
        )
    return "\n".join(lines)
