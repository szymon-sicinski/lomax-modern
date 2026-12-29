"""FL16: a deterministic witness search over the engine's own ``GameState.tick``.

The solver never re-implements physics: every node is a real :class:`GameState`
advanced with the same ``tick(Input)`` the slice runner calls, so one input list is
one run.  It branches on *macro-moves* (a key set held for a few ticks) and orders
the frontier by weighted A* (remaining x distance along the waypoints / walk
speed).  Everything it assumes about the engine is **[M]** (measured on this
engine, not a retail claim): ``Input.jump`` is a level flag whose rising edge while
airborne starts the SPIN, the throw is a ``throw`` rising edge with the helmet, a
lost life/helmet (``hurt_timer`` / ``death_timer`` / ``lives``) or the pit prunes a
path.  Rope and Jumppad (FL17/FL18) are simulated by the engine itself; the solver only
adds macro plans that board a rope, climb, release or wait on a pad (FL20).  ``collect``
means the engine's own coin counter (FL19) reaches a goal before the Exit.

The search runs on a deep copy of the state serialised with :mod:`pickle` (the
immutable :class:`Level` is shared), so a frontier of tens of thousands of nodes
stays small.  A node limit and a wall-clock limit are mandatory.
"""

from __future__ import annotations

import heapq
import pickle
import time
from dataclasses import dataclass, fields
from random import Random

from ..anim_nmy import placement_role
from .barrel import barrel_to_tuple
from .boulders import boulders_to_tuple
from .enemies import enemy_to_tuple
from .entities import COINS_PER_LIFE, EXIT_ZONE_PX, WALK_SPEED, Input
from .entry import entry_key, fast_forward_entry
from .level import Level
from .state import IDLE_DEFAULT_SEED, GameState, new_game_state

DEFAULT_NODE_LIMIT = 200_000
DEFAULT_TIME_LIMIT = 300.0
#: Cap on landing states of the enemies-off pre-check (a far coarser graph than the A*).
DEFAULT_REACH_LIMIT = 50_000
#: Ticks a macro-move is held for.
DEFAULT_DURATIONS = (2, 6, 16)
#: Weight on the heuristic (1.0 = A*, larger = greedier).
DEFAULT_WEIGHT = 3.0
#: The shortest route the original level is believed to allow; a shorter witness is
#: reported with a note, never padded.
REFERENCE_TICKS = 1495

_KEYS = tuple(f.name for f in fields(Input))
#: Default coin goal of ``collect``: the Pots at (1238, 464).
DEFAULT_COINS = 5


class _IdleRand:
    """The engine's default idle bit source (``Random(seed).getrandbits(32)``), copyable."""

    def __init__(self, seed: int = IDLE_DEFAULT_SEED) -> None:
        self._rng = Random(seed)

    def __call__(self) -> int:
        return self._rng.getrandbits(32)


@dataclass(frozen=True)
class SolveResult:
    """Outcome of :func:`solve`: ``inputs`` is one list of held key names per tick."""

    found: bool
    inputs: list[list[str]]
    nodes: int
    enemies: bool
    collect: bool
    #: Coin total of the witness (counter + 100 per life gained); 0 when nothing was found.
    coins: int
    #: Why nothing was found (empty when ``found``).
    cause: str = ""
    furthest_x: float = 0.0
    furthest_tick: int = 0
    seconds: float = 0.0
    #: Landing-graph pre-check: states found, and whether the space was exhausted.
    landing_states: int = 0
    exhausted: bool = False

    @property
    def ticks(self) -> int:
        return len(self.inputs)


def input_to_names(inp: Input) -> list[str]:
    return [k for k in _KEYS if getattr(inp, k)]


def names_to_input(names: list[str]) -> Input:
    return Input(**dict.fromkeys(names, True))


def _moves(durations: tuple[int, ...]) -> list[tuple[Input, int]]:
    moves: list[tuple[Input, int]] = []
    for left, right in ((False, False), (False, True), (True, False)):
        for jump in (False, True):
            for n in durations:
                moves.append((Input(left=left, right=right, jump=jump), n))
    moves.append((Input(down=True), 6))
    moves.extend((Input(up=True), n) for n in durations)  # rope climb (FL20)
    return moves


_THROWS = [
    (Input(left=left, right=right, throw=True), 1)
    for left, right in ((False, False), (False, True), (True, False))
]


def fresh_state(
    level: Level, *, enemies: bool, entry: bool = False, skip_entry: bool = True
) -> GameState:
    """The start state the solver and the replay both use.

    ``entry`` builds the FL30 level entry (§2.20); ``skip_entry`` fast-forwards it so tick 0 is
    the first controlled tick (``tick_count`` 0).
    """
    state = new_game_state(level, entry=entry)
    state.rand = _IdleRand()
    if not enemies:
        state.entities.enemies = []
        state.entities.barrels = []
        state.entities.boulders = []
    if entry and skip_entry:
        fast_forward_entry(state)
    return state


def _dump(state: GameState) -> bytes:
    level, state.level = state.level, None  # type: ignore[assignment]
    try:
        return pickle.dumps(state, protocol=pickle.HIGHEST_PROTOCOL)
    finally:
        state.level = level


def _load(blob: bytes, level: Level) -> GameState:
    state = pickle.loads(blob)  # our own bytes, produced by _dump
    state.level = level.on_plane(state.player.plane) if state.player.plane is not None else level
    return state


def coin_total(state: GameState, lives0: int) -> int:
    """The engine's coin counter plus 100 per life it paid out (the counter wraps at 100)."""
    return state.coins + COINS_PER_LIFE * (state.lives - lives0)


def _heuristic(state: GameState) -> float:
    """Remaining x distance to the Exit / walk speed, plus a quarter of the y distance."""
    p = state.player
    exit_y = state.entities.exits[0].y_px if state.entities.exits else 0
    tx, ty = state.level.width_px - EXIT_ZONE_PX + 4.0, float(exit_y)
    return (abs(tx - p.centre_x) + 0.25 * abs(ty - (p.y + p.height))) / WALK_SPEED


def _fx_key(state: GameState) -> tuple:
    """Rope and pad state that must keep otherwise equal nodes apart (FL17/FL18)."""
    p, ents = state.player, state.entities
    return (
        p.rope,
        tuple(r.delay for r in ents.ropes),
        p.pad_platform,
        p.on_pad,
        tuple(q.animating for q in ents.jumppads),
    )


def _key(state: GameState, enemies: bool, goal: int | None, lives0: int) -> tuple:
    p = state.player
    # Airborne y/vy are bucketed (4 px, half a px/tick): jump holds of different length
    # otherwise make a continuum of arcs and the space never closes.  The route that is
    # kept is still replayed exactly; only the "seen" test is coarse.
    y, vy = (p.y, p.vy) if p.on_ground else (round(p.y / 4), round(p.vy * 2))
    key = (
        p.x,
        y,
        p.vx,
        vy,
        p.on_ground,
        p.jump_hold >> 12,
        p.prev_jump,
        p.prev_throw,
        p.spin_air,
        p.spin_ground,
        p.throw_active,
        p.jump_lockout,
        p.jump_straight,
        p.knockback_vx,
        state.lives,
        state.helmet,
        state.helmet_flying,
        None if goal is None else min(coin_total(state, lives0), goal),
        tuple((q.state, q.exists) for q in state.entities.pots),
        _fx_key(state),
        entry_key(state),  # FL30: only while the entry still runs
        # FL35: the death burst (PLOP, confetti, its own rand stream) is left out on
        # purpose: it reads and writes nothing the hero, enemies or rules use (§2.22.g).
    )
    if state.timed_out:
        key += ("timed out",)  # BON-B3a: the input is dead; the ticks left are not keyed
    if enemies:
        cam = state.camera
        key += (
            state.tick_count % 12,
            cam.cam_y_fp,
            cam.speed_fp,
            tuple(enemy_to_tuple(e) for e in state.entities.enemies),
            tuple(barrel_to_tuple(b) for b in state.entities.barrels),
            tuple(boulders_to_tuple(b) for b in state.entities.boulders),
        )
    return key


def _lost(state: GameState, lives: int) -> bool:
    return (
        state.lives < lives
        or state.game_over
        or state.hurt_timer > 0
        or state.death_timer > 0
    )


def _advance(
    state: GameState, move: Input, n: int, lives: int, ropes: bool, pads: bool
) -> bool:
    """Run ``n`` ticks of ``move``; ``False`` when the path lost a life/helmet (or used an
    edge kind that is switched off)."""
    for _ in range(n):
        state.tick(move)
        state.sounds.clear()  # output only; the search never reads it (§2.21.g.3)
        if _lost(state, lives):
            return False
        if (not ropes and state.player.on_rope) or (not pads and state.player.on_pad):
            return False
        if state.complete:
            break
    return True


#: One macro plan: ``(steps, settle)``.  ``steps`` is ``[(Input, ticks), ...]``; after
#: them the hero idles until grounded, and (``settle`` > 0) until it also stands still or
#: ``settle`` idle ticks have passed.
Plan = tuple[list[tuple[Input, int]], int]

MAX_IDLE = 80
_SETTLE = 70
#: Ticks a pad plan waits for the launch (touch + 10 in the engine).
PAD_WAIT = 20
#: Rope climb lengths (ticks) of the hang plans; the "step off at the top" plan holds Up
#: longer than any rope (Up stops itself at the top).
HANG_CLIMBS = (4, 8, 16, 32, 64)
_TOP_TICKS = 200
#: Ticks the direction is held after a release: the rope is re-grabbed after its 10-tick delay
#: unless the hero has left the grab window by then.
HANG_STEER = (12, 30)
#: Steering in flight after a pad launch: ticks of left/right held.
PAD_STEER = (0, 10, 25, 45)


def default_plans() -> list[Plan]:
    """Walk 8 ticks each way; jump held h ticks, direction kept r more ticks, then settle."""
    right, left = Input(right=True), Input(left=True)
    rj, lj = Input(right=True, jump=True), Input(left=True, jump=True)
    up = Input(jump=True)
    plans: list[Plan] = [([(right, 8)], 0), ([(left, 8)], 0)]
    for hold in (1, 3, 6, 10, 14, 20):
        for rel in (0, 10, 25, 45):
            plans.append(([(rj, hold), (right, rel)], _SETTLE))
            plans.append(([(lj, hold), (left, rel)], _SETTLE))
        plans.append(([(up, hold)], _SETTLE))
    return plans


def hang_plans() -> list[Plan]:
    """Plans from a hero hanging on a rope: climb up/down k ticks (stay on the rope), release
    left/right by a NEW jump press (an idle tick first clears ``prev_jump``) and keep the
    direction held, or climb to the top and step off."""
    idle, up, down = Input(), Input(up=True), Input(down=True)
    plans: list[Plan] = []
    for k in HANG_CLIMBS:
        plans.append(([(up, k)], 0))
        plans.append(([(down, k)], 0))
    for side in ("left", "right"):
        rel, steer = Input(**{side: True, "jump": True}), Input(**{side: True})
        for keep in HANG_STEER:
            plans.append(([(idle, 1), (rel, 1), (steer, keep)], _SETTLE))
        plans.append(
            ([(up, _TOP_TICKS), (idle, 1), (rel, 1), (steer, HANG_STEER[0])], _SETTLE)
        )
    return plans


def pad_plans() -> list[Plan]:
    """Plans from a hero standing on a pad: wait for the launch, steer n ticks, settle."""
    plans: list[Plan] = [([], _SETTLE)]
    for n in PAD_STEER[1:]:
        for steer in (Input(left=True), Input(right=True)):
            plans.append(([(steer, n)], _SETTLE))
        plans.append(([(Input(), n)], _SETTLE))
    return plans


@dataclass(frozen=True)
class ReachResult:
    found: bool
    inputs: list[list[str]]
    states: int
    #: True when the queue emptied: every landing state reachable with the plans was seen.
    exhausted: bool
    furthest_x: float
    furthest_y: float
    furthest_tick: int
    #: Coin total of the witness, or the best total seen when nothing was found.
    coins: int = 0
    cause: str = ""
    seconds: float = 0.0
    #: Hang plans run, rope hangs reached (new nodes), pad launches seen.
    rope_tried: int = 0
    rope_hangs: int = 0
    pad_launches: int = 0
    #: Exits reached with fewer coins than the goal.
    short_exits: int = 0


def _landing_key(state: GameState, goal: int | None = None, lives0: int = 0) -> tuple:
    p = state.player
    if p.on_rope:
        base: tuple = ("hang", p.rope, int(p.y))
    else:
        base = (int(p.x) // 2, int(p.y), p.vx > 0, p.vx < 0, p.plane)
    total = None if goal is None else min(coin_total(state, lives0), goal)
    return base + (total, _fx_key(state))


def _run_plan(
    blob: bytes,
    level: Level,
    plan: Plan,
    lives: int,
    *,
    ropes: bool = True,
    pads: bool = True,
    mode: str = "ground",
) -> tuple[GameState, list[list[str]]] | None:
    """Play ``plan`` and the idle tail; ``(state, ticks run as key-name lists)`` or ``None``.

    The run ends grounded, on a rope (a hang node), or at the Exit.  ``mode`` is ``ground``
    (a hero not on a rope), ``hang`` (the steps run on the rope; a hero still on it after them
    is a new hang node) or ``pad`` (idle until the launch first, at most :data:`PAD_WAIT`
    ticks).  A plan during which the hero boards a rope (``ropes`` off) or is launched by a
    pad (``pads`` off) is dropped.
    """
    state = _load(blob, level)
    steps, settle = plan
    log: list[list[str]] = []
    idle = Input()
    idle_names: list[str] = []

    def tick(move: Input, names: list[str], watch_rope: bool) -> str | None:
        """One tick; ``"drop"``, ``"done"``, ``"rope"`` or ``None`` (go on)."""
        state.tick(move)
        log.append(names)
        p = state.player
        if _lost(state, lives) or (not pads and p.on_pad):
            return "drop"
        if state.complete:
            return "done"
        if watch_rope and p.on_rope:
            return "rope" if ropes else "drop"
        return None

    if mode == "pad":
        for _ in range(PAD_WAIT):
            if state.player.on_pad:
                break
            status = tick(idle, idle_names, True)
            if status == "drop":
                return None
            if status is not None:
                return state, log
        if not state.player.on_pad:
            return None
    for move, n in steps:
        names = input_to_names(move)
        for _ in range(n):
            status = tick(move, names, mode != "hang")
            if status == "drop":
                return None
            if status is not None:
                return state, log
    if mode == "hang" and state.player.on_rope:
        return state, log
    waited = 0
    while waited < MAX_IDLE:
        p = state.player
        if p.on_ground and (p.vx == 0 or waited >= settle):
            break
        status = tick(idle, idle_names, True)
        waited += 1
        if status == "drop":
            return None
        if status is not None:
            return state, log
    return (state, log) if state.player.on_ground else None


def reach(
    level: Level,
    *,
    collect: bool = False,
    coins: int = DEFAULT_COINS,
    plans: list[Plan] | None = None,
    ropes: bool = True,
    pads: bool = True,
    node_limit: int = DEFAULT_NODE_LIMIT,
    time_limit: float = DEFAULT_TIME_LIMIT,
    root: GameState | None = None,
) -> ReachResult:
    """Exhaustive search over landing states (closest to the goal first) (enemies off).

    Every edge is a macro plan followed by idling until the hero lands; a plan that
    loses a life or falls into the pit is dropped.  Three node kinds: grounded (``plans``),
    hanging on a rope (:func:`hang_plans`, ``ropes``) and standing on a pad
    (``plans`` + :func:`pad_plans`, ``pads``).  A landing state is new by its position, its
    direction, the capped coin total (collect) and the rope/pad state.  Stops at the first
    ``complete`` state (with the coin goal met when ``collect``).  ``exhausted`` is True
    only when the queue emptied, i.e. no plan sequence goes further.
    """
    started = time.monotonic()
    plans = default_plans() if plans is None else plans
    hangs, padp = hang_plans(), pad_plans()
    if root is None:
        root = fresh_state(level, enemies=False)
    lives0 = root.lives
    goal = coins if collect else None
    # nodes[i] = (parent index, edge ticks as input lists); node 0 is the root.
    nodes: list[tuple[int, list[list[str]]]] = [(-1, [])]
    queue: list[tuple[float, int, int, bytes, str]] = [
        (0.0, 0, 0, _dump(root), "ground")
    ]
    seq = 0
    seen = {_landing_key(root, goal, lives0)}
    p0 = root.player
    best = (p0.x, p0.y, root.tick_count)
    stats = {"tried": 0, "hangs": 0, "launches": 0, "short": 0, "coins": 0}

    def done(**kw) -> ReachResult:
        return ReachResult(
            states=len(seen),
            furthest_x=best[0],
            furthest_y=best[1],
            furthest_tick=best[2],
            seconds=time.monotonic() - started,
            rope_tried=stats["tried"],
            rope_hangs=stats["hangs"],
            pad_launches=stats["launches"],
            short_exits=stats["short"],
            **kw,
        )

    def path(idx: int) -> list[list[str]]:
        edges: list[list[list[str]]] = []
        while idx > 0:
            idx, ticks = nodes[idx][0], nodes[idx][1]
            edges.append(ticks)
        return [t for edge in reversed(edges) for t in edge]

    def kind_of(state: GameState) -> str:
        if state.player.on_rope:
            return "hang"
        return "pad" if state.player.pad_platform >= 0 and pads else "ground"

    while queue:
        if len(seen) >= node_limit:
            return done(
                found=False, inputs=[], exhausted=False, coins=stats["coins"],
                cause=f"landing-state limit {node_limit} reached",
            )  # fmt: skip
        if time.monotonic() - started > time_limit:
            return done(
                found=False, inputs=[], exhausted=False, coins=stats["coins"],
                cause=f"time limit {time_limit:.0f} s reached after {len(seen)} landing states",
            )  # fmt: skip
        _h, _s, idx, blob, kind = heapq.heappop(queue)
        if kind == "hang":
            todo = [(p, "hang") for p in hangs]
        else:
            todo = [(p, "ground") for p in plans]
            if kind == "pad":
                todo += [(p, "pad") for p in padp]
        for plan, mode in todo:
            if mode == "hang":
                stats["tried"] += 1
            ran = _run_plan(
                blob, level, plan, lives0, ropes=ropes, pads=pads, mode=mode
            )
            if ran is None:
                continue
            if mode == "pad":
                stats["launches"] += 1
            state, edge = ran
            total = coin_total(state, lives0)
            stats["coins"] = max(stats["coins"], total)
            if state.complete:
                if collect and total < coins:
                    stats["short"] += 1
                    continue
                nodes.append((idx, edge))
                return done(
                    found=True,
                    inputs=path(len(nodes) - 1),
                    exhausted=False,
                    coins=total,
                )
            key = _landing_key(state, goal, lives0)
            if key in seen:
                continue
            seen.add(key)
            p = state.player
            nk = kind_of(state)
            if nk == "hang":
                stats["hangs"] += 1
            elif p.x > best[0]:
                best = (p.x, p.y, state.tick_count)
            nodes.append((idx, edge))
            seq += 1
            heapq.heappush(
                queue, (_heuristic(state), seq, len(nodes) - 1, _dump(state), nk)
            )
    return done(found=False, inputs=[], exhausted=True, coins=stats["coins"], cause="")


def _rope_jumppad_placements(
    level: Level, fx: float, fy: float
) -> list[tuple[str, int, int]]:
    """Rope/Jumppad placements within 200 px beyond ``(fx, fy)`` or above it."""
    out = []
    for e in level.gnmy:
        name = e.name or ""
        if placement_role(name) in ("rope", "jumppad") and (
            fx <= e.x <= fx + 200 or (e.y < fy and e.x <= fx + 200)
        ):
            out.append((name, e.x, e.y))
    return sorted(out, key=lambda t: (t[1], t[2]))


def _edge_kinds_note(level: Level, r: ReachResult, ropes: bool, pads: bool) -> str:
    """What the engine has for the Rope/Jumppad placements, and what the search tried."""
    built = fresh_state(level, enemies=False).entities
    rows = (
        ("rope", "Rope", len(built.ropes), ropes,
         f"rope hang edges: {r.rope_tried} tried, {r.rope_hangs} hangs reached",
         "rope edges disabled"),
        ("jumppad", "Jumppad", len(built.jumppads), pads,
         f"pad launches: {r.pad_launches}", "pad edges disabled"),
    )  # fmt: skip
    parts = []
    for role, label, n_built, on, tried, off in rows:
        placed = sum(placement_role(e.name) == role for e in level.gnmy)
        if n_built < placed:
            parts.append(
                f"the engine has no {label} behaviour for {placed} placement(s)"
            )
        else:
            parts.append(tried if on else off)
    return "; ".join(parts)


def _exhausted_cause(
    level: Level,
    r: ReachResult,
    *,
    collect: bool = False,
    coins: int = DEFAULT_COINS,
    ropes: bool = True,
    pads: bool = True,
) -> str:
    near = _rope_jumppad_placements(level, r.furthest_x, r.furthest_y)
    listed = (
        "; ".join(f"{n} at ({x},{y})" for n, x, y in near)
        if near
        else "no Rope/Jumppad placement nearby"
    )
    cause = (
        f"the reachable space is exhausted ({r.states} landing states); furthest "
        f"grounded x {r.furthest_x:.0f} at y {r.furthest_y:.0f} (tick {r.furthest_tick}); "
        f"{listed}; {_edge_kinds_note(level, r, ropes, pads)}"
    )
    if collect:
        cause += (
            f"; coin goal {coins} not reached (best coin total {r.coins}, "
            f"{r.short_exits} Exit(s) reached short of it)"
        )
    return cause


def solve(
    level: Level,
    *,
    enemies: bool = True,
    collect: bool = False,
    coins: int = DEFAULT_COINS,
    ropes: bool = True,
    pads: bool = True,
    node_limit: int = DEFAULT_NODE_LIMIT,
    time_limit: float = DEFAULT_TIME_LIMIT,
    prefix: list[list[str]] | None = None,
    durations: tuple[int, ...] = DEFAULT_DURATIONS,
    weight: float = DEFAULT_WEIGHT,
    reach_limit: int = DEFAULT_REACH_LIMIT,
    plans: list[Plan] | None = None,
    entry: bool = False,
    skip_entry: bool = True,
) -> SolveResult:
    """Search for an input list that takes the hero from Start to the Exit.

    ``entry`` runs the FL30 level entry (§2.20).  The search always starts at the first
    controlled tick; with ``skip_entry`` that is witness tick 0, without it the witness is
    prefixed with the idle entry ticks and replayed through the whole entry.

    With ``collect`` the Exit only counts once the coin total (counter + 100 per life gained)
    is at least ``coins``; ``SolveResult.coins`` is the witness's total either way.
    """
    started = time.monotonic()
    prefix = prefix or []

    def result(**kw) -> SolveResult:
        kw.setdefault("coins", 0)
        return SolveResult(
            enemies=enemies, collect=collect, seconds=time.monotonic() - started, **kw
        )

    root = fresh_state(level, enemies=enemies, entry=entry)
    lead = [[] for _ in range(root.entry.skipped_ticks)] if entry and not skip_entry else []
    if not root.entities.exits:
        return result(
            found=False, inputs=[], nodes=0, cause="no Exit placement in this level"
        )
    lives0 = root.lives
    goal = coins if collect else None
    for names in prefix:
        root.tick(names_to_input(names))
        if _lost(root, lives0):
            return result(
                found=False,
                inputs=[],
                nodes=0,
                cause=f"the prefix loses a life or the helmet by tick {root.tick_count}",
            )
    if root.complete and (not collect or coin_total(root, lives0) >= coins):
        return result(
            found=True,
            inputs=lead + [list(n) for n in prefix],
            nodes=0,
            coins=coin_total(root, lives0),
        )

    # Landing-graph pre-check (enemies off): decisive when it finds a route or exhausts.
    pre_note = ""
    off = fresh_state(level, enemies=False, entry=entry)
    for names in prefix:
        off.tick(names_to_input(names))
    if not _lost(off, lives0):
        rr = reach(
            level,
            collect=collect,
            coins=coins,
            plans=plans,
            ropes=ropes,
            pads=pads,
            node_limit=reach_limit,
            time_limit=time_limit * 0.75,
            root=off,
        )
        landing = {
            "landing_states": rr.states,
            "furthest_x": rr.furthest_x,
            "furthest_tick": rr.furthest_tick,
        }
        if rr.found:
            inputs = lead + [list(n) for n in prefix] + rr.inputs
            ok, done_at, got = _verify(
                level, inputs, False, collect, coins, entry=entry, skip_entry=skip_entry
            )
            if not ok:
                return result(
                    found=False, inputs=[], nodes=rr.states,
                    cause=f"internal: replay of the reach route did not complete "
                    f"(ended at tick {done_at})",
                    **landing,
                )  # fmt: skip
            if not enemies:
                return result(
                    found=True, inputs=inputs, nodes=rr.states, coins=got, **landing
                )
            pre_note = f"route exists without enemies ({len(inputs)} ticks); "
        elif rr.exhausted:
            cause = _exhausted_cause(
                level, rr, collect=collect, coins=coins, ropes=ropes, pads=pads
            )
            if enemies:
                cause = "without enemies already: " + cause
            return result(
                found=False, inputs=[], nodes=rr.states, cause=cause,
                exhausted=True, **landing,
            )  # fmt: skip
        else:
            pre_note = f"landing-graph pre-check stopped: {rr.cause}; "

    found, nodes, cause, best_x, best_tick = _search(
        root, level, _moves(durations), enemies, goal, ropes, pads,
        node_limit, time_limit - (time.monotonic() - started), weight, lives0,
    )  # fmt: skip
    if found is not None:
        inputs = lead + [list(n) for n in prefix] + found
        ok, done_at, got = _verify(
            level, inputs, enemies, collect, coins, entry=entry, skip_entry=skip_entry
        )
        if not ok:
            return result(
                found=False,
                inputs=[],
                nodes=nodes,
                cause=f"internal: replay of the found route did not complete "
                f"(ended at tick {done_at})",
                furthest_x=best_x,
                furthest_tick=best_tick,
            )
        return result(
            found=True,
            inputs=inputs,
            nodes=nodes,
            coins=got,
            furthest_x=best_x,
            furthest_tick=best_tick,
        )
    return result(
        found=False,
        inputs=[],
        nodes=nodes,
        cause=pre_note
        + (
            "with enemies the search stopped: "
            if pre_note.startswith("route exists")
            else ""
        )
        + cause
        + f"; furthest grounded x {best_x:.0f} px at tick {best_tick}"
        + (f"; coin goal {coins} not reached" if collect else ""),
        furthest_x=best_x,
        furthest_tick=best_tick,
    )


def _search(
    root: GameState,
    level: Level,
    moves: list[tuple[Input, int]],
    enemies: bool,
    goal: int | None,
    ropes: bool,
    pads: bool,
    node_limit: int,
    time_limit: float,
    weight: float,
    lives0: int,
) -> tuple[list[list[str]] | None, int, str, float, int]:
    """One weighted-A* run; ``(inputs | None, nodes, cause, furthest_x, furthest_tick)``.

    ``goal`` is the coin goal (``None`` = collect off: the Exit counts at once).
    """
    started = time.monotonic()
    # parents[i] = (parent index, move index); node 0 is the root.
    parents: list[tuple[int, int]] = [(-1, -1)]
    root_blob = _dump(root)
    heap: list[tuple[float, int, int, int, bytes]] = []
    seq = 0
    heapq.heappush(heap, (0.0, seq, 0, 0, root_blob))
    best_g: dict[tuple, int] = {_key(root, enemies, goal, lives0): 0}
    best_x, best_tick = root.player.x, root.tick_count
    expanded = 0
    all_moves = moves

    def path(idx: int) -> list[list[str]]:
        seq_moves: list[tuple[Input, int]] = []
        while idx > 0:
            parent, mi = parents[idx]
            seq_moves.append(
                all_moves[mi] if mi < len(all_moves) else _THROWS[mi - len(all_moves)]
            )
            idx = parent
        out: list[list[str]] = []
        for inp, n in reversed(seq_moves):
            out.extend(input_to_names(inp) for _ in range(n))
        return out

    while heap:
        if expanded >= node_limit:
            return None, expanded, f"node limit {node_limit} reached", best_x, best_tick
        if time.monotonic() - started > time_limit:
            return (
                None,
                expanded,
                f"time limit {time_limit:.0f} s reached after {expanded} nodes",
                best_x,
                best_tick,
            )
        _f, _s, _g, idx, blob = heapq.heappop(heap)
        expanded += 1
        state = _load(blob, level)
        candidates = list(enumerate(moves))
        if state.helmet:
            candidates += [(len(moves) + i, m) for i, m in enumerate(_THROWS)]
        for mi, (inp, n) in candidates:
            child = _load(blob, level)
            if not _advance(child, inp, n, lives0, ropes, pads):
                continue
            cg = child.tick_count - root.tick_count
            if child.complete:  # the macro may have been cut short by the Exit
                if goal is not None and coin_total(child, lives0) < goal:
                    continue  # the Exit before the coin goal is not the asked-for route
                parents.append((idx, mi))
                return path(len(parents) - 1)[:cg], expanded, "", best_x, best_tick
            # "Furthest" counts grounded states only: an airborne x over a chasm is not
            # progress (the hero falls into the pit).
            if child.player.on_ground and child.player.x > best_x:
                best_x, best_tick = child.player.x, child.tick_count
            key = _key(child, enemies, goal, lives0)
            if best_g.get(key, 1 << 30) <= cg:
                continue
            best_g[key] = cg
            parents.append((idx, mi))
            seq += 1
            heapq.heappush(
                heap,
                (
                    cg + weight * _heuristic(child),
                    seq,
                    cg,
                    len(parents) - 1,
                    _dump(child),
                ),
            )
    return None, expanded, "search space exhausted", best_x, best_tick


def _verify(
    level: Level,
    inputs: list[list[str]],
    enemies: bool,
    collect: bool,
    coins: int,
    *,
    entry: bool = False,
    skip_entry: bool = True,
) -> tuple[bool, int, int]:
    """Replay ``inputs`` on a fresh state; ``(completed with the goal met, tick, coin total)``."""
    state = fresh_state(level, enemies=enemies, entry=entry, skip_entry=skip_entry)
    lives0 = state.lives
    for names in inputs:
        state.tick(names_to_input(names))
        if state.complete:
            break
    total = coin_total(state, lives0)
    return state.complete and (not collect or total >= coins), state.tick_count, total
