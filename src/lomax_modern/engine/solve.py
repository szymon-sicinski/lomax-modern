"""FL16: a deterministic witness search over the engine's own ``GameState.tick``.

The solver never re-implements physics: every node is a real :class:`GameState`
advanced with the same ``tick(Input)`` the slice runner calls, so one input list is
one run.  It branches on *macro-moves* (a key set held for a few ticks) and orders
the frontier by weighted A* (remaining x distance along the waypoints / walk
speed).  Everything it assumes about the engine is **[M]** (measured on this
engine, not a retail claim): ``Input.jump`` is a level flag whose rising edge while
airborne starts the SPIN, the throw is a ``throw`` rising edge with the helmet, a
lost life/helmet (``hurt_timer`` / ``death_timer`` / ``lives``) or the pit prunes a
path, and the engine has no Jumppad or Rope behaviour.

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

from .enemies import enemy_to_tuple
from .entities import EXIT_ZONE_PX, WALK_SPEED, Input
from .level import CELL_PX, Level
from .state import IDLE_DEFAULT_SEED, GameState, _overlaps_cell, new_game_state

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
_NO_BEHAVIOUR = ("Jumppad", "Rope")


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
    collected: tuple[int, ...]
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
    return moves


_THROWS = [
    (Input(left=left, right=right, throw=True), 1)
    for left, right in ((False, False), (False, True), (True, False))
]


def fresh_state(level: Level, *, enemies: bool) -> GameState:
    """The start state the solver and the replay both use."""
    state = new_game_state(level)
    state.rand = _IdleRand()
    if not enemies:
        state.entities.enemies = []
    return state


def _bag_cells(level: Level) -> list[tuple[int, int]]:
    """Map cells of the ``Moneybag`` placements: the ``collect`` option's waypoints.

    FL19 made the bag a hit-started entity, so "collected" is no longer a game event.  The
    solver keeps its own meaning: a position goal, "the hero's box overlapped the bag's cell"
    (the placeholder's old rule).  FL20 replaces this.
    """
    return [(x // CELL_PX, y // CELL_PX) for x, y in level.collectables]


def _reached(state: GameState) -> set[int]:
    """Indices of the bag cells the hero has reached; carried on the (pickled) state."""
    return state.__dict__.setdefault("_solver_reached", set())


def _tick(state: GameState, inp: Input) -> None:
    state.tick(inp)
    for i, (cx, cy) in enumerate(_bag_cells(state.level)):
        if i not in _reached(state) and _overlaps_cell(state.player, cx, cy):
            _reached(state).add(i)


def _dump(state: GameState) -> bytes:
    level, state.level = state.level, None  # type: ignore[assignment]
    try:
        return pickle.dumps(state, protocol=pickle.HIGHEST_PROTOCOL)
    finally:
        state.level = level


def _load(blob: bytes, level: Level) -> GameState:
    state = pickle.loads(blob)  # our own bytes, produced by _dump
    state.level = level
    return state


def _heuristic(state: GameState, collect: bool, order: tuple[int, ...] | None) -> float:
    p = state.player
    x, y = p.centre_x, p.y + p.height
    total = 0.0
    for tx, ty in _targets_ordered(state, collect, order):
        total += abs(tx - x) + 0.25 * abs(ty - y)
        x, y = tx, ty
    return total / WALK_SPEED


def _targets_ordered(
    state: GameState, collect: bool, order: tuple[int, ...] | None
) -> list[tuple[float, float]]:
    level = state.level
    bags = _bag_cells(level)
    out: list[tuple[float, float]] = []
    if collect:
        seq = (
            order
            if order is not None
            else tuple(sorted(range(len(bags)), key=lambda i: bags[i][0]))
        )
        out = [
            (bags[i][0] * 16 + 8.0, bags[i][1] * 16 + 8.0)
            for i in seq
            if i not in _reached(state)
        ]
    exit_y = state.entities.exits[0].y_px if state.entities.exits else 0
    out.append((level.width_px - EXIT_ZONE_PX + 4.0, float(exit_y)))
    return out


def _key(state: GameState, enemies: bool) -> tuple:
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
        tuple(sorted(_reached(state))),
        tuple((q.state, q.exists) for q in state.entities.pots),
    )
    if enemies:
        cam = state.camera
        key += (
            state.tick_count % 12,
            cam.cam_y_fp,
            cam.speed_fp,
            tuple(enemy_to_tuple(e) for e in state.entities.enemies),
        )
    return key


def _lost(state: GameState, lives: int) -> bool:
    return (
        state.lives < lives
        or state.game_over
        or state.hurt_timer > 0
        or state.death_timer > 0
    )


def _advance(state: GameState, move: Input, n: int, lives: int) -> bool:
    """Run ``n`` ticks of ``move``; ``False`` when the path lost a life/helmet."""
    for _ in range(n):
        _tick(state, move)
        if _lost(state, lives):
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
    collected: tuple[int, ...] = ()
    cause: str = ""
    seconds: float = 0.0


def _landing_key(state: GameState) -> tuple:
    p = state.player
    return (int(p.x) // 2, int(p.y), p.vx > 0, p.vx < 0, len(_reached(state)))


def _run_plan(
    blob: bytes, level: Level, plan: Plan, lives: int
) -> tuple[GameState, int] | None:
    """Play ``plan`` and the idle tail; ``(state, ticks run)`` or ``None`` if not landed/lost."""
    state = _load(blob, level)
    steps, settle = plan
    ticks = 0
    idle = Input()
    for move, n in steps:
        for _ in range(n):
            _tick(state, move)
            ticks += 1
            if _lost(state, lives):
                return None
            if state.complete:
                return state, ticks
    waited = 0
    while waited < MAX_IDLE:
        p = state.player
        if p.on_ground and (p.vx == 0 or waited >= settle):
            break
        _tick(state, idle)
        ticks += 1
        waited += 1
        if _lost(state, lives):
            return None
        if state.complete:
            return state, ticks
    return (state, ticks) if state.player.on_ground else None


def reach(
    level: Level,
    *,
    collect: bool = True,
    plans: list[Plan] | None = None,
    node_limit: int = DEFAULT_NODE_LIMIT,
    time_limit: float = DEFAULT_TIME_LIMIT,
    root: GameState | None = None,
) -> ReachResult:
    """Exhaustive search over grounded landing states (closest to the goal first) (enemies off).

    Every edge is a macro plan followed by idling until the hero lands; a plan that
    loses a life or falls into the pit is dropped.  A landing state is new when its
    ``(x // 2, y, moving right, moving left, collected count)`` is.  Stops at the first
    ``complete`` state (every Moneybag collected when ``collect``).  ``exhausted`` is
    True only when the queue emptied, i.e. no plan sequence in ``plans`` goes further.
    """
    started = time.monotonic()
    plans = default_plans() if plans is None else plans
    if root is None:
        root = fresh_state(level, enemies=False)
    lives0 = root.lives
    # nodes[i] = (parent index, edge ticks as input lists); node 0 is the root.
    nodes: list[tuple[int, list[list[str]]]] = [(-1, [])]
    queue: list[tuple[float, int, int, bytes]] = [(0.0, 0, 0, _dump(root))]
    seq = 0
    seen = {_landing_key(root)}
    p0 = root.player
    best = (p0.x, p0.y, root.tick_count)

    def done(**kw) -> ReachResult:
        return ReachResult(
            states=len(seen),
            furthest_x=best[0],
            furthest_y=best[1],
            furthest_tick=best[2],
            seconds=time.monotonic() - started,
            **kw,
        )

    def path(idx: int) -> list[list[str]]:
        edges: list[list[list[str]]] = []
        while idx > 0:
            idx, ticks = nodes[idx][0], nodes[idx][1]
            edges.append(ticks)
        return [t for edge in reversed(edges) for t in edge]

    while queue:
        if len(seen) >= node_limit:
            return done(
                found=False, inputs=[], exhausted=False,
                cause=f"landing-state limit {node_limit} reached",
            )  # fmt: skip
        if time.monotonic() - started > time_limit:
            return done(
                found=False, inputs=[], exhausted=False,
                cause=f"time limit {time_limit:.0f} s reached after {len(seen)} landing states",
            )  # fmt: skip
        _h, _s, idx, blob = heapq.heappop(queue)
        for plan in plans:
            ran = _run_plan(blob, level, plan, lives0)
            if ran is None:
                continue
            state, used = ran
            if state.complete:
                if collect and len(_reached(state)) < len(_bag_cells(level)):
                    continue
                edge = _edge_inputs(plan, used)
                nodes.append((idx, edge))
                return done(
                    found=True,
                    inputs=path(len(nodes) - 1),
                    exhausted=False,
                    collected=tuple(sorted(_reached(state))),
                )
            key = _landing_key(state)
            if key in seen:
                continue
            seen.add(key)
            p = state.player
            if p.x > best[0]:
                best = (p.x, p.y, state.tick_count)
            nodes.append((idx, _edge_inputs(plan, used)))
            seq += 1
            heapq.heappush(
                queue,
                (_heuristic(state, collect, None), seq, len(nodes) - 1, _dump(state)),
            )
    return done(found=False, inputs=[], exhausted=True, cause="")


def _edge_inputs(plan: Plan, used: int) -> list[list[str]]:
    out: list[list[str]] = []
    for move, n in plan[0]:
        out.extend(input_to_names(move) for _ in range(n))
    out.extend([] for _ in range(max(0, used - len(out))))
    return out[:used]


def _rope_jumppad_placements(
    level: Level, fx: float, fy: float
) -> list[tuple[str, int, int]]:
    """Rope/Jumppad placements within 200 px beyond ``(fx, fy)`` or above it."""
    out = []
    for e in level.gnmy:
        name = e.name or ""
        for kind in _NO_BEHAVIOUR:
            if name.startswith(kind) and (
                fx <= e.x <= fx + 200 or (e.y < fy and e.x <= fx + 200)
            ):
                out.append((name, e.x, e.y))
    return sorted(out, key=lambda t: (t[1], t[2]))


def _exhausted_cause(level: Level, r: ReachResult) -> str:
    near = _rope_jumppad_placements(level, r.furthest_x, r.furthest_y)
    listed = (
        "; ".join(f"{n} at ({x},{y})" for n, x, y in near)
        if near
        else "no Rope/Jumppad placement nearby"
    )
    return (
        f"the reachable space is exhausted ({r.states} landing states); furthest "
        f"grounded x {r.furthest_x:.0f} at y {r.furthest_y:.0f} (tick {r.furthest_tick}); "
        f"{listed}; the engine has no Jumppad or Rope behaviour (R1)"
    )


def _jumppad_note(level: Level) -> str:
    names = [(e.name or "") for e in level.gnmy]
    found = {k: sum(n.startswith(k) for n in names) for k in _NO_BEHAVIOUR}
    parts = [f"{v} {k}" for k, v in found.items() if v]
    if not parts:
        return ""
    return (
        f"; the level has {' and '.join(parts)} placement(s) and the engine has no "
        "Jumppad or Rope behaviour, so a route that needs one cannot be found"
    )


def solve(
    level: Level,
    *,
    enemies: bool = True,
    collect: bool = True,
    node_limit: int = DEFAULT_NODE_LIMIT,
    time_limit: float = DEFAULT_TIME_LIMIT,
    prefix: list[list[str]] | None = None,
    durations: tuple[int, ...] = DEFAULT_DURATIONS,
    weight: float = DEFAULT_WEIGHT,
    reach_limit: int = DEFAULT_REACH_LIMIT,
    plans: list[Plan] | None = None,
) -> SolveResult:
    """Search for an input list that takes the hero from Start to the Exit."""
    started = time.monotonic()
    prefix = prefix or []

    def result(**kw) -> SolveResult:
        return SolveResult(
            enemies=enemies, collect=collect, seconds=time.monotonic() - started, **kw
        )

    root = fresh_state(level, enemies=enemies)
    if not root.entities.exits:
        return result(
            found=False,
            inputs=[],
            nodes=0,
            collected=(),
            cause="no Exit placement in this level",
        )
    lives0 = root.lives
    for names in prefix:
        _tick(root, names_to_input(names))
        if _lost(root, lives0):
            return result(
                found=False,
                inputs=[],
                nodes=0,
                collected=(),
                cause=f"the prefix loses a life or the helmet by tick {root.tick_count}",
            )
    if root.complete:
        return result(
            found=True,
            inputs=[list(n) for n in prefix],
            nodes=0,
            collected=tuple(sorted(_reached(root))),
        )

    # Landing-graph pre-check (enemies off): decisive when it finds a route or exhausts.
    pre_note = ""
    off = fresh_state(level, enemies=False)
    for names in prefix:
        _tick(off, names_to_input(names))
    if not _lost(off, lives0):
        rr = reach(
            level,
            collect=collect,
            plans=plans,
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
            inputs = [list(n) for n in prefix] + rr.inputs
            ok, done_at, got = _verify(level, inputs, False)
            if not ok:
                return result(
                    found=False, inputs=[], nodes=rr.states, collected=(),
                    cause=f"internal: replay of the reach route did not complete "
                    f"(ended at tick {done_at})",
                    **landing,
                )  # fmt: skip
            if not enemies:
                return result(
                    found=True, inputs=inputs, nodes=rr.states, collected=got, **landing
                )  # fmt: skip
            pre_note = f"route exists without enemies ({len(inputs)} ticks); "
        elif rr.exhausted:
            cause = _exhausted_cause(level, rr)
            if enemies:
                cause = "without enemies already: " + cause
            return result(
                found=False, inputs=[], nodes=rr.states, collected=(), cause=cause,
                exhausted=True, **landing,
            )  # fmt: skip
        else:
            pre_note = f"landing-graph pre-check stopped: {rr.cause}; "

    orders: list[tuple[int, ...] | None] = [None]
    bags = _bag_cells(level)
    if collect and len(bags) > 1:
        by_x = tuple(sorted(range(len(bags)), key=lambda i: bags[i][0]))
        orders = [by_x, tuple(reversed(by_x))]
    moves = _moves(durations)
    budget_nodes = node_limit
    causes: list[str] = []
    best_x, best_tick = root.player.x, root.tick_count
    total_nodes = 0
    for oi, order in enumerate(orders):
        if collect and len(orders) > 1:
            # Split the budget so the second order is still tried; the first order
            # keeps the larger share because x-order is the natural route.
            share = (
                budget_nodes * 2 // 3 if oi == 0 and len(orders) > 1 else budget_nodes
            )
        else:
            share = budget_nodes
        remaining_time = time_limit - (time.monotonic() - started)
        t_share = (
            remaining_time * 2 / 3 if oi == 0 and len(orders) > 1 else remaining_time
        )
        found, nodes, cause, bx, bt = _search(
            root, level, moves, enemies, collect, order, share, t_share, weight, lives0
        )
        total_nodes += nodes
        budget_nodes = max(0, budget_nodes - nodes)
        if bx > best_x:
            best_x, best_tick = bx, bt
        if found is not None:
            inputs = [list(n) for n in prefix] + found
            ok, done_at, got = _verify(level, inputs, enemies)
            if not ok:
                return result(
                    found=False,
                    inputs=[],
                    nodes=total_nodes,
                    collected=(),
                    cause=f"internal: replay of the found route did not complete "
                    f"(ended at tick {done_at})",
                    furthest_x=best_x,
                    furthest_tick=best_tick,
                )
            return result(
                found=True,
                inputs=inputs,
                nodes=total_nodes,
                collected=got,
                furthest_x=best_x,
                furthest_tick=best_tick,
            )
        causes.append(cause)
    return result(
        found=False,
        inputs=[],
        nodes=total_nodes,
        collected=(),
        cause=pre_note
        + (
            "with enemies the search stopped: "
            if pre_note.startswith("route exists")
            else ""
        )
        + " / ".join(causes)
        + f"; furthest grounded x {best_x:.0f} px at tick {best_tick}"
        + _jumppad_note(level),
        furthest_x=best_x,
        furthest_tick=best_tick,
    )


def _search(
    root: GameState,
    level: Level,
    moves: list[tuple[Input, int]],
    enemies: bool,
    collect: bool,
    order: tuple[int, ...] | None,
    node_limit: int,
    time_limit: float,
    weight: float,
    lives0: int,
) -> tuple[list[list[str]] | None, int, str, float, int]:
    """One weighted-A* run; ``(inputs | None, nodes, cause, furthest_x, furthest_tick)``."""
    started = time.monotonic()
    # parents[i] = (parent index, move index); node 0 is the root.
    parents: list[tuple[int, int]] = [(-1, -1)]
    root_blob = _dump(root)
    heap: list[tuple[float, int, int, int, bytes]] = []
    seq = 0
    heapq.heappush(heap, (0.0, seq, 0, 0, root_blob))
    best_g: dict[tuple, int] = {_key(root, enemies): 0}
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
            return (
                None,
                expanded,
                (f"node limit {node_limit} reached"),
                best_x,
                best_tick,
            )
        if time.monotonic() - started > time_limit:
            return (
                None,
                expanded,
                (f"time limit {time_limit:.0f} s reached after {expanded} nodes"),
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
            if not _advance(child, inp, n, lives0):
                continue
            cg = child.tick_count - root.tick_count
            if child.complete:  # the macro may have been cut short by the Exit
                if collect and len(_reached(child)) < len(_bag_cells(level)):
                    continue  # the Exit before every Moneybag is not the asked-for route
                parents.append((idx, mi))
                return path(len(parents) - 1)[:cg], expanded, "", best_x, best_tick
            # "Furthest" counts grounded states only: an airborne x over a chasm is not
            # progress (the hero falls into the pit).
            if child.player.on_ground and child.player.x > best_x:
                best_x, best_tick = child.player.x, child.tick_count
            key = _key(child, enemies)
            if best_g.get(key, 1 << 30) <= cg:
                continue
            best_g[key] = cg
            parents.append((idx, mi))
            seq += 1
            h = _heuristic(child, collect, order)
            heapq.heappush(
                heap, (cg + weight * h, seq, cg, len(parents) - 1, _dump(child))
            )
    return None, expanded, "search space exhausted", best_x, best_tick


def _verify(
    level: Level, inputs: list[list[str]], enemies: bool
) -> tuple[bool, int, tuple[int, ...]]:
    """Replay ``inputs`` on a fresh state; ``(completed, tick, collected)``."""
    state = fresh_state(level, enemies=enemies)
    for names in inputs:
        _tick(state, names_to_input(names))
        if state.complete:
            break
    return state.complete, state.tick_count, tuple(sorted(_reached(state)))
