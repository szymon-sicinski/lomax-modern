"""FL16: the witness solver and the full ``slice --input`` replay.  Synthetic only."""

from __future__ import annotations

import copy
import json
import os
from pathlib import Path

import pytest

from lomax_modern.cli import main
from lomax_modern.engine import Input, load_level, new_game_state, run_slice
from lomax_modern.engine import solve as solve_module
from lomax_modern.engine.run import parse_input_script
from lomax_modern.engine.solve import (
    _SETTLE,
    PAD_WAIT,
    SolveResult,
    _dump,
    _run_plan,
    fresh_state,
    hang_plans,
    pad_plans,
    reach,
    solve,
)
from tests.fixtures.synth import (
    build_container,
    cell_payload,
    gnmy_entries_payload,
    head_payload,
    map_payload,
    nmy_payload,
    ttab_payload,
)

W, H, FLOOR_ROW = 40, 15, 10
FLOOR_Y = FLOOR_ROW * 16
NAMES = ("Start", "Exit", "Moneybag", "Henchlemming", "Rope", "Jumppad")
START, EXIT, MONEYBAG, HENCH, ROPE, PAD = range(6)
START_ENTRY = (START, 64, FLOOR_Y - 24 + 40, 0x4000, (1,), None)
EXIT_ENTRY = (EXIT, W * 16 - 8, FLOOR_Y, 0, (1,), None)


def _world(entries, *, gap=(), wall=(), lid=(), roof=(), tier=None) -> bytes:
    """A floor on row 10; optional gap columns, full-height walls, a lid on row 6, a
    tunnel roof (16 px of headroom) on row 8 and an upper tier ``(row, first column)``."""
    cells = []
    for row in range(H):
        for col in range(W):
            walled = (
                col in wall
                or (row == FLOOR_ROW - 4 and col in lid)
                or (row == FLOOR_ROW - 2 and col in roof)
            )
            floor = (row == FLOOR_ROW and col not in gap) or (
                tier is not None and row == tier[0] and col >= tier[1]
            )
            cells.append((0, 1 if walled else (0xC0 if floor else 0)))
    chunks = [
        ("WRLD", b"PS-X" + b"\0" * 4),
        ("NMY", nmy_payload([(n, 0) for n in NAMES], trailer=2)),
        ("PARA", b"\0" * 8),
        ("HEAD", head_payload(W * 2, H * 2)),
        ("TTAB", ttab_payload([[0, 0, 0, 0, 0, 0, 0, 0]])),
        ("MAP", map_payload(W * 2, H * 2, cells=cells)),
        ("GNMY", gnmy_entries_payload(entries)),
        ("MACR", b"\0" * 8),
        ("PAGE", b"\0" * 8),
        ("CELL", cell_payload([bytes(64)])),
        ("ANIM", b"\0" * 20),
        ("END", b""),
    ]
    return build_container(chunks, endian=">")


def _level(tmp_path: Path, entries, **kw):
    folder = tmp_path / "game" / "WORLDS"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "TEST.WLD"
    path.write_bytes(_world(entries, **kw))
    return load_level(path), path


def _replay(path: Path, inputs, **kw):
    script = parse_input_script(json.dumps(inputs))
    return run_slice(
        path.parent.parent,
        world_path=path,
        max_ticks=len(inputs),
        script=script,
        **kw,
    )[0]


GAP = (20, 21)


def test_route_over_a_gap_replays_to_the_same_tick(tmp_path: Path) -> None:
    level, path = _level(tmp_path, [START_ENTRY, EXIT_ENTRY], gap=GAP)
    result = solve(
        level, enemies=False, collect=False, node_limit=20_000, time_limit=60
    )
    assert result.found, result.cause
    assert result.ticks > 0 and result.nodes > 0
    # the hero cannot walk it: the plain right-held script falls into the gap
    state = new_game_state(level)
    for _ in range(400):
        state.tick(Input(right=True))
    assert not state.complete
    report = _replay(path, result.inputs)
    assert report.complete
    assert report.ticks == result.ticks


def test_witness_format_is_a_list_of_key_name_lists(tmp_path: Path) -> None:
    level, _path = _level(tmp_path, [START_ENTRY, EXIT_ENTRY])
    result = solve(level, enemies=False, collect=False, node_limit=5_000, time_limit=30)
    assert result.found
    assert all(isinstance(t, list) for t in result.inputs)
    assert {k for t in result.inputs for k in t} <= {
        "left",
        "right",
        "jump",
        "down",
        "throw",
        "up",
    }


SEALED = {"wall": (2, 6), "lid": (3, 4, 5)}


def test_reach_finds_the_route_and_the_witness_replays(tmp_path: Path) -> None:
    level, path = _level(tmp_path, [START_ENTRY, EXIT_ENTRY], gap=GAP)
    plans = [
        ([(Input(right=True), 8)], 0),
        ([(Input(right=True, jump=True), 14), (Input(right=True), 25)], 70),
    ]
    r = reach(level, collect=False, plans=plans, node_limit=5_000, time_limit=60)
    assert r.found and not r.exhausted, r.cause
    report = _replay(path, r.inputs)
    assert report.complete
    assert report.ticks == len(r.inputs)  # the witness ends at the reported tick


def test_reach_accepts_a_tiny_plan_set(tmp_path: Path) -> None:
    level, _path = _level(tmp_path, [START_ENTRY, EXIT_ENTRY], gap=GAP)
    walk_only = [([(Input(right=True), 8)], 0)]
    r = reach(level, collect=False, plans=walk_only, node_limit=5_000, time_limit=60)
    assert not r.found and r.exhausted  # walking alone never crosses the gap
    assert r.furthest_x < GAP[0] * 16


def test_a_sealed_level_exhausts_with_a_furthest_x(tmp_path: Path) -> None:
    level, _path = _level(tmp_path, [START_ENTRY, EXIT_ENTRY], **SEALED)
    result = solve(
        level, enemies=False, collect=False, node_limit=20_000, time_limit=60
    )
    assert not result.found and result.exhausted
    assert "the reachable space is exhausted (" in result.cause
    assert "landing states); furthest grounded x " in result.cause
    assert "rope hang edges: 0 tried, 0 hangs reached; pad launches: 0" in result.cause
    assert "(R1)" not in result.cause
    assert result.landing_states > 0
    assert result.furthest_x < 6 * 16  # never past the wall


def test_exhaustion_with_enemies_on_skips_the_enemy_search(tmp_path: Path) -> None:
    level, _path = _level(tmp_path, [START_ENTRY, EXIT_ENTRY], **SEALED)
    result = solve(
        level,
        enemies=True,
        collect=False,
        plans=SMALL_PLANS,
        node_limit=20_000,
        time_limit=60,
    )
    assert not result.found and result.exhausted
    assert result.cause.startswith("without enemies already: the reachable space")
    assert result.nodes == result.landing_states  # no A* nodes were spent


def test_the_cause_names_a_rope_placement(tmp_path: Path) -> None:
    rope = (ROPE, 100, FLOOR_Y - 90, 0, (1,), None)
    far = (ROPE, 900, FLOOR_Y - 90, 0, (1,), None)
    level, _path = _level(tmp_path, [START_ENTRY, EXIT_ENTRY, rope, far], **SEALED)
    result = solve(
        level,
        enemies=False,
        collect=False,
        plans=SMALL_PLANS,
        node_limit=20_000,
        time_limit=60,
    )
    assert result.exhausted
    assert f"Rope at (100,{FLOOR_Y - 90})" in result.cause
    assert "(900," not in result.cause  # too far to matter
    assert "(R1)" not in result.cause
    assert (
        "rope hang edges: " in result.cause
    )  # the engine builds the Rope: what was tried
    assert "no Rope behaviour" not in result.cause


def test_a_route_with_enemies_off_is_kept_as_the_named_fallback(tmp_path: Path) -> None:
    hench = (HENCH, 200, FLOOR_Y, 0, (1,), None)
    level, _path = _level(tmp_path, [START_ENTRY, EXIT_ENTRY, hench])
    result = solve(level, enemies=True, collect=False, node_limit=1, time_limit=60)
    assert not result.found
    assert result.cause.startswith("route exists without enemies (")
    assert "with enemies the search stopped: node limit 1" in result.cause


def test_node_limit_is_honoured(tmp_path: Path) -> None:
    level, _path = _level(tmp_path, [START_ENTRY, EXIT_ENTRY], gap=GAP)
    result = solve(
        level, enemies=False, collect=False, node_limit=3, reach_limit=3, time_limit=60
    )
    assert not result.found
    assert "node limit 3" in result.cause
    assert result.nodes <= 3


def test_no_exit_placement_is_named(tmp_path: Path) -> None:
    level, _path = _level(tmp_path, [START_ENTRY])
    result = solve(level, enemies=False, collect=False)
    assert not result.found
    assert "no Exit placement" in result.cause


def test_enemies_off_route_dies_when_replayed_with_enemies(tmp_path: Path) -> None:
    hench = (HENCH, 200, FLOOR_Y, 0, (1,), None)
    level, path = _level(tmp_path, [START_ENTRY, EXIT_ENTRY, hench])
    off = solve(level, enemies=False, collect=False, node_limit=5_000, time_limit=30)
    assert off.found
    report = _replay(path, off.inputs, stop_on_life_lost=True)
    assert not report.complete
    assert report.life_lost is not None
    tick, who = report.life_lost
    assert (
        report.format().count(f"result: life lost at tick {tick}: henchlemming {who}")
        == 1
    )


def test_enemies_on_search_never_returns_a_route_that_loses_a_life(
    tmp_path: Path,
) -> None:
    hench = (HENCH, 200, FLOOR_Y, 0, (1,), None)
    level, path = _level(tmp_path, [START_ENTRY, EXIT_ENTRY, hench])
    on = solve(level, enemies=True, collect=False, node_limit=5_000, time_limit=60)
    assert on.found, on.cause
    report = _replay(path, on.inputs, stop_on_life_lost=True)
    assert report.complete and report.life_lost is None
    assert report.ticks == on.ticks


def test_a_prefix_that_gets_hit_is_not_a_route(tmp_path: Path) -> None:
    hench = (HENCH, 200, FLOOR_Y, 0, (1,), None)
    level, _path = _level(tmp_path, [START_ENTRY, EXIT_ENTRY, hench])
    result = solve(level, enemies=True, collect=False, prefix=[["right"]] * 120)
    assert not result.found
    assert "prefix loses a life" in result.cause
    # the same prefix is fine when the Henchlemmings are off
    quiet = solve(level, enemies=False, collect=False, prefix=[["right"]] * 120)
    assert quiet.found


def test_a_prefix_is_played_first_and_kept_in_the_witness(tmp_path: Path) -> None:
    level, path = _level(tmp_path, [START_ENTRY, EXIT_ENTRY])
    prefix = [["right"]] * 30
    result = solve(
        level,
        enemies=False,
        collect=False,
        prefix=prefix,
        node_limit=5_000,
        time_limit=30,
    )
    assert result.found
    assert result.inputs[:30] == prefix
    assert _replay(path, result.inputs).ticks == result.ticks


# --- FL20: Rope, Jumppad and the coin goal --------------------------------------

# An upper tier (row 4) that a plain jump cannot reach: the highest plain jump rises
# 81.5 px (FL26; with the FL27 momentum a row-5 tier, 80 px up, became a plain moving
# jump), the row-4 tier surface is 96 px above the lower floor.
TIER = (4, 13)
TIER_FLOOR_Y = 4 * 16
UPPER_EXIT = (EXIT, W * 16 - 8, TIER_FLOOR_Y, 0, (1,), None)
ROPE_X = 208
ROPE_ENTRY = (ROPE, ROPE_X, 50, 0x100, (3,), None)  # grab span: feet y 70..166
# The pad's raised pose (surface 17 px up) plus a plain jump reaches row 5, so the pad level's
# tier is higher (row 3, 112 px up); the launch (apex ~140 px up) still clears it.
PAD_TIER = (3, 13)
PAD_X = 128
PAD_ENTRY = (PAD, PAD_X, FLOOR_Y, 0, (0,), None)
ROPE_LEVEL = [START_ENTRY, UPPER_EXIT, ROPE_ENTRY]
PAD_LEVEL = [
    START_ENTRY,
    (EXIT, W * 16 - 8, PAD_TIER[0] * 16, 0, (1,), None),
    PAD_ENTRY,
]
LIVES = 3


#: A small ground plan set: the mutation tests exhaust the whole space, which the default
#: set makes slow (~1 minute per level); the positive control uses the same set.
SMALL_PLANS = [
    ([(Input(right=True), 8)], 0),
    ([(Input(left=True), 8)], 0),
    ([(Input(right=True, jump=True), 14), (Input(right=True), 25)], 70),
    ([(Input(right=True, jump=True), 6), (Input(right=True), 10)], 70),
    ([(Input(left=True, jump=True), 14), (Input(left=True), 25)], 70),
    ([(Input(jump=True), 14)], 70),
]


#: ``_solve_small`` results, keyed by the world file's bytes: one per test process.
_SMALL_SOLVED: dict[bytes, SolveResult] = {}


def _solve_small(level, path: Path) -> SolveResult:
    """The ``SMALL_PLANS`` solve with enemies off, searched once per world and process.

    The route test of a level and the positive control of its mutation test ask the same
    question and each search takes seconds.  Whichever runs first searches, so neither depends
    on the order or on the xdist worker.  Callers get their own copy.
    """
    key = path.read_bytes()
    if key not in _SMALL_SOLVED:
        _SMALL_SOLVED[key] = solve(
            level, enemies=False, plans=SMALL_PLANS, node_limit=20_000, time_limit=120
        )
    return copy.deepcopy(_SMALL_SOLVED[key])


def _feet_y(state) -> int:
    p = state.player
    return int(p.y + p.height)


def _rope_state(level, *, feet_y: int | None = None):
    """A fresh state with the hero standing at the rope's x (or hanging at ``feet_y``)."""
    state = fresh_state(level, enemies=False)
    state.player.x = ROPE_X - state.player.width / 2.0
    if feet_y is not None:
        state.player.y = float(feet_y - state.player.height)
        state.player.on_ground = False
        state.tick(Input())  # the rope update sees the hero and grabs
    return state


def _hanging(level, feet_y: int = 120):
    state = _rope_state(level, feet_y=feet_y)
    assert state.player.on_rope
    return state


def _plan(plans, pred):
    return next(p for p in plans if pred(p))


def test_the_tier_is_out_of_reach_of_a_plain_jump(tmp_path: Path) -> None:
    level, _path = _level(tmp_path, ROPE_LEVEL, tier=TIER)
    base, lowest = 0, 10_000
    for hold in range(1, 40):
        s = fresh_state(level, enemies=False)
        s.player.x = 600.0  # away from the rope
        for _ in range(10):
            s.tick(Input())
        base = _feet_y(s)
        for t in range(120):
            s.tick(Input(jump=True) if t < hold else Input())
            lowest = min(lowest, _feet_y(s))
    assert base - lowest < base - TIER_FLOOR_Y  # cannot reach the tier's surface


def _walk(level, inputs):
    state = fresh_state(level, enemies=False)
    seen = {"rope": False, "pad": False}
    for names in inputs:
        state.tick(Input(**dict.fromkeys(names, True)))
        seen["rope"] = seen["rope"] or state.player.on_rope
        seen["pad"] = seen["pad"] or state.player.on_pad
    return state, seen


def test_rope_is_the_only_link_solve_finds_it_and_slice_replays(tmp_path: Path) -> None:
    level, path = _level(tmp_path, ROPE_LEVEL, tier=TIER)
    # SMALL_PLANS, not the default set: with the FL27 movement table the default plans
    # cost ~0.1 s per landing state here (89 s of the 90 s pre-check budget), a clock race.
    result = _solve_small(level, path)
    assert result.found, result.cause
    state, seen = _walk(level, result.inputs)
    assert seen["rope"] and state.complete
    report = _replay(path, result.inputs)
    assert report.complete and report.ticks == result.ticks
    assert "ropes: 1 placements, " in report.format()


def test_a_jumppad_is_the_only_link_solve_finds_it_and_slice_replays(
    tmp_path: Path,
) -> None:
    level, path = _level(tmp_path, PAD_LEVEL, tier=PAD_TIER)
    result = _solve_small(level, path)
    assert result.found, result.cause
    state, seen = _walk(level, result.inputs)
    assert seen["pad"] and state.complete
    report = _replay(path, result.inputs)
    assert report.complete and report.ticks == result.ticks


def test_cli_solve_finds_the_rope_route(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # The CLI has no plan switch: swap the default plan set for the small one (see above).
    monkeypatch.setattr(solve_module, "default_plans", lambda: SMALL_PLANS)
    for name, entries, tier in (("rope", ROPE_LEVEL, TIER),):  # pad: see the solve test
        sub = tmp_path / name
        game = _game(sub, entries, tier=tier)
        out = sub / "witness" / "w.json"
        argv = ["solve", str(game), "--world", "TEST", "--enemies", "off"]
        code = main(
            [*argv, "--node-limit", "20000", "--time-limit", "120", "--out", str(out)]
        )
        text = capsys.readouterr().out
        assert code == 0, text
        assert "collect off" in text and "coins: 0 reached" in text
        ticks = len(json.loads(out.read_text())["ticks"])  # FL30: object form
        code = main(
            ["slice", str(game), "--world", "TEST", "--input", str(out), "--skip-entry"]
        )
        text = capsys.readouterr().out
        assert code == 0
        assert f"result: level complete at tick {ticks}" in text


def test_macro_rope_board_inside_the_grab_window(tmp_path: Path) -> None:
    level, _path = _level(tmp_path, ROPE_LEVEL, tier=TIER)
    blob = _dump(_rope_state(level))
    jump = ([(Input(jump=True), 3)], _SETTLE)
    state, log = _run_plan(blob, level, jump, LIVES)
    assert state.player.on_rope and state.player.rope == 0
    assert len(log) == 1  # the plan stops on the tick that boarded the rope
    # outside the window (the hero is 40 px to the left) nothing is grabbed: it lands
    far = _rope_state(level)
    far.player.x -= 40
    state, _log = _run_plan(_dump(far), level, jump, LIVES)
    assert state.player.on_ground and not state.player.on_rope
    # ropes switched off: the same plan is dropped
    assert _run_plan(blob, level, jump, LIVES, ropes=False) is None


def test_macro_climb_up_and_down_and_the_top_stop(tmp_path: Path) -> None:
    level, _path = _level(tmp_path, ROPE_LEVEL, tier=TIER)
    blob = _dump(_hanging(level, 120))
    plans = hang_plans()
    up16 = _plan(plans, lambda p: p[0] == [(Input(up=True), 16)])
    down16 = _plan(plans, lambda p: p[0] == [(Input(down=True), 16)])
    state, log = _run_plan(blob, level, up16, LIVES, mode="hang")
    assert state.player.on_rope and _feet_y(state) == 120 - 16 and len(log) == 16
    state, _log = _run_plan(blob, level, down16, LIVES, mode="hang")
    assert state.player.on_rope and _feet_y(state) == 120 + 16
    # Up stops itself at the top of the span (rope y + 20)
    top = _plan(plans, lambda p: p[0] == [(Input(up=True), 64)])
    state, _log = _run_plan(blob, level, top, LIVES, mode="hang")
    assert state.player.on_rope and _feet_y(state) == 70
    # Down past the bottom drops the hero off the rope; it lands on the floor
    deep = _dump(_hanging(level, 160))
    state, _log = _run_plan(deep, level, down16, LIVES, mode="hang")
    assert not state.player.on_rope and state.player.on_ground


def test_macro_release_left_and_right(tmp_path: Path) -> None:
    level, _path = _level(tmp_path, ROPE_LEVEL, tier=TIER)
    blob = _dump(_hanging(level, 120))
    releases = [p for p in hang_plans() if p[0][0][0] == Input()]
    assert len(releases) == 4  # left/right x two steer lengths
    ends: dict[str, list[float]] = {"left": [], "right": []}
    for plan in releases:
        side = "left" if plan[0][1][0].left else "right"
        state, log = _run_plan(blob, level, plan, LIVES, mode="hang")
        assert state.player.on_ground and not state.player.on_rope
        assert log[0] == [] and log[1] == [side, "jump"]  # idle first, then a NEW press
        ends[side].append(state.player.centre_x)
    assert max(ends["left"]) < ROPE_X < min(ends["right"])
    # the release alone no longer re-grabs (FL27, §2.17.d): the -2.0 release speed decays
    # at only 0.03125/tick in the air, so the hero drifts off the rope instead of dropping
    bare = ([(Input(), 1), (Input(left=True, jump=True), 1)], 70)
    state, _log = _run_plan(blob, level, bare, LIVES, mode="hang")
    assert not state.player.on_rope


def test_macro_step_off_at_the_top(tmp_path: Path) -> None:
    level, _path = _level(tmp_path, ROPE_LEVEL, tier=TIER)
    blob = _dump(_hanging(level, 150))
    tops = [p for p in hang_plans() if p[0][0] == (Input(up=True), 200)]
    assert len(tops) == 2
    right = next(p for p in tops if p[0][3][0].right)
    state, _log = _run_plan(blob, level, right, LIVES, mode="hang")
    assert state.player.on_ground and not state.player.on_rope
    assert _feet_y(state) < 100  # standing on the upper tier


def _pad_state(level):
    state = fresh_state(level, enemies=False)
    state.player.x = PAD_X - state.player.width / 2.0
    for _ in range(12):
        if state.player.pad_platform >= 0 and state.player.on_ground:
            break
        state.tick(Input())
    assert state.player.pad_platform == 0 and state.player.on_ground
    return state


def test_macro_pad_wait_for_the_launch_and_steer_in_flight(tmp_path: Path) -> None:
    level, _path = _level(tmp_path, PAD_LEVEL, tier=PAD_TIER)
    blob = _dump(_pad_state(level))
    plans = pad_plans()
    wait_only = plans[0]
    state, log = _run_plan(blob, level, wait_only, LIVES, mode="pad")
    assert 0 < len(log) < 100
    assert state.player.on_ground and not state.player.on_pad
    assert state.entities.jumppads[0].launches == 1  # the engine launched the hero
    steered = _plan(plans, lambda p: p[0] == [(Input(right=True), 25)])
    state2, log2 = _run_plan(blob, level, steered, LIVES, mode="pad")
    assert state2.player.on_ground and state2.player.x > state.player.x + 20
    assert log2[0] == [] and ["right"] in log2
    # not on a pad: nothing to wait for within PAD_WAIT ticks
    cold = fresh_state(level, enemies=False)
    assert _run_plan(_dump(cold), level, wait_only, LIVES, mode="pad") is None
    assert PAD_WAIT == 20
    # pads off: a launch drops the plan, ordinary or pad
    assert _run_plan(blob, level, wait_only, LIVES, pads=False, mode="pad") is None
    ordinary = ([(Input(), 15)], 70)  # idles on the pad past touch + 10
    assert _run_plan(blob, level, ordinary, LIVES, pads=False) is None
    assert _run_plan(blob, level, ordinary, LIVES) is not None


def test_mutation_ropes_off_the_rope_level_is_exhausted(tmp_path: Path) -> None:
    level, path = _level(tmp_path, ROPE_LEVEL, tier=TIER)
    assert _solve_small(level, path).found  # control: the same plans do use the rope
    result = solve(
        level,
        enemies=False,
        plans=SMALL_PLANS,
        ropes=False,
        node_limit=20_000,
        time_limit=120,
    )
    assert not result.found and result.exhausted
    assert "rope edges disabled" in result.cause
    assert "(R1)" not in result.cause and "no Rope behaviour" not in result.cause
    assert "pad launches: 0" in result.cause


def test_mutation_pads_off_the_pad_level_is_exhausted(tmp_path: Path) -> None:
    level, path = _level(tmp_path, PAD_LEVEL, tier=PAD_TIER)
    assert _solve_small(level, path).found  # control: the same plans do use the pad
    result = solve(
        level,
        enemies=False,
        plans=SMALL_PLANS,
        pads=False,
        node_limit=20_000,
        time_limit=120,
    )
    assert not result.found and result.exhausted
    assert "pad edges disabled" in result.cause
    assert "(R1)" not in result.cause and "no Jumppad behaviour" not in result.cause
    assert "rope hang edges: 0 tried, 0 hangs reached" in result.cause


def test_reach_reports_what_was_tried(tmp_path: Path) -> None:
    level, _path = _level(tmp_path, ROPE_LEVEL, tier=TIER)
    r = reach(level, plans=SMALL_PLANS, node_limit=20_000, time_limit=120)
    assert r.found and r.rope_tried > 0 and r.rope_hangs > 0
    level, _path = _level(tmp_path / "p", PAD_LEVEL, tier=PAD_TIER)
    r = reach(level, plans=SMALL_PLANS, node_limit=20_000, time_limit=120)
    assert r.found and r.pad_launches > 0


def test_coin_goal_without_a_coin_source_is_not_reached(tmp_path: Path) -> None:
    # No Moneybag or Pots on this level: nothing can raise the counter (the predicate test).
    level, _path = _level(tmp_path, [START_ENTRY, EXIT_ENTRY])
    plain = solve(level, enemies=False, collect=False, node_limit=5_000, time_limit=30)
    assert plain.found and plain.coins == 0
    kw = {
        "enemies": False,
        "plans": SMALL_PLANS[:2],
        "node_limit": 5_000,
        "time_limit": 60,
    }
    goal = solve(level, collect=True, coins=5, **kw)
    assert not goal.found and goal.exhausted
    assert "coin goal 5 not reached" in goal.cause
    assert goal.coins == 0
    assert solve(level, collect=True, coins=0, **kw).found  # a goal of 0 is met


def test_old_witness_files_still_replay(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    game = _game(tmp_path, [START_ENTRY, EXIT_ENTRY])
    old = tmp_path / "old.json"  # FL16: left/right/jump/down/throw only
    old.write_text(
        json.dumps([["right"]] * 40 + [["right", "jump"]] * 3 + [["right"]] * 400)
    )
    code = main(["slice", str(game), "--world", "TEST", "--input", str(old)])
    assert code == 0
    assert "result: level complete at tick " in capsys.readouterr().out


# --- CLI ---------------------------------------------------------------------


def _game(tmp_path: Path, entries, **kw) -> Path:
    _level(tmp_path, entries, **kw)
    return tmp_path / "game"


def test_cli_solve_writes_the_witness_and_slice_replays_it(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    game = _game(tmp_path, [START_ENTRY, EXIT_ENTRY], gap=GAP)
    out = tmp_path / "witness" / "w.json"
    code = main(
        [
            "solve",
            str(game),
            "--world",
            "TEST",
            "--enemies",
            "off",
            "--node-limit",
            "20000",
            "--time-limit",
            "60",
            "--out",
            str(out),
        ]
    )
    text = capsys.readouterr().out
    assert code == 0, text
    assert "route found:" in text and f"witness written: {out}" in text
    assert "shorter than 1495 ticks" in text  # a short route is noted, never padded
    ticks = len(json.loads(out.read_text())["ticks"])  # FL30: object form
    code = main(["slice", str(game), "--world", "TEST", "--input", str(out), "--skip-entry"])
    text = capsys.readouterr().out
    assert code == 0
    assert f"result: level complete at tick {ticks}" in text


def test_cli_slice_input_prints_life_lost(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    hench = (HENCH, 200, FLOOR_Y, 0, (1,), None)
    game = _game(tmp_path, [START_ENTRY, EXIT_ENTRY, hench])
    script = tmp_path / "walk.json"
    script.write_text(json.dumps([["right"]] * 600))
    code = main(["slice", str(game), "--world", "TEST", "--input", str(script)])
    text = capsys.readouterr().out
    assert code == 0
    assert "result: life lost at tick " in text
    assert ": henchlemming 0" in text


def test_cli_slice_input_defaults_the_ticks_to_the_script_length(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    game = _game(tmp_path, [START_ENTRY, EXIT_ENTRY])
    script = tmp_path / "short.json"
    script.write_text(json.dumps([["right"]] * 100))
    argv = ["slice", str(game), "--world", "TEST", "--input", str(script), "--skip-entry"]
    assert main(argv) == 0
    assert "did not reach exit after 100 ticks" in capsys.readouterr().out


def test_cli_solve_refuses_out_inside_the_game_folder(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    game = _game(tmp_path, [START_ENTRY, EXIT_ENTRY])
    out = game / "w.json"
    code = main(["solve", str(game), "--world", "TEST", "--out", str(out)])
    assert code == 2
    assert "inside the game folder" in capsys.readouterr().err
    assert not out.exists()


def test_cli_solve_refuses_out_inside_the_repository(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    game = _game(tmp_path, [START_ENTRY, EXIT_ENTRY])
    repo = Path(__file__).resolve().parents[2]
    out = repo / "witness_should_not_exist.json"
    code = main(["solve", str(game), "--world", "TEST", "--out", str(out)])
    assert code == 2
    assert "repository checkout" in capsys.readouterr().err
    assert not out.exists()


def test_cli_solve_no_route_exits_one(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    game = _game(tmp_path, [START_ENTRY, EXIT_ENTRY], wall=(2, 6), lid=(3, 4, 5))
    out = tmp_path / "w.json"
    code = main(
        [
            "solve",
            str(game),
            "--world",
            "TEST",
            "--enemies",
            "off",
            "--out",
            str(out),
        ]
    )
    text = capsys.readouterr().out
    assert code == 1
    assert "no route: the reachable space is exhausted" in text
    assert "reachable landing states: " in text and "exhausted: yes" in text
    assert not out.exists()


def test_cli_solve_usage_errors_exit_two(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("LOMAX_GAME_DIR", raising=False)
    assert main(["solve", "--out", str(tmp_path / "w.json")]) == 2
    assert "LOMAX_GAME_DIR" in capsys.readouterr().err
    game = _game(tmp_path, [START_ENTRY, EXIT_ENTRY])
    bad = tmp_path / "bad.json"
    bad.write_text('{"not": "a list"}')
    code = main(
        [
            "solve",
            str(game),
            "--world",
            "TEST",
            "--prefix",
            str(bad),
            "--out",
            str(tmp_path / "w.json"),
        ]
    )
    assert code == 2


def test_cli_solve_collect_and_coins_options(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Three exhaustive searches of the sealed level, about the options and not the plans: the
    # small set.  The default set through the CLI: ``test_cli_solve_no_route_exits_one``.
    monkeypatch.setattr(solve_module, "default_plans", lambda: SMALL_PLANS)
    game = _game(tmp_path, [START_ENTRY, EXIT_ENTRY], wall=(2, 6), lid=(3, 4, 5))
    out = tmp_path / "w.json"
    argv = [
        "solve",
        str(game),
        "--world",
        "TEST",
        "--enemies",
        "off",
        "--out",
        str(out),
    ]
    code = main([*argv, "--collect", "--coins", "7"])
    text = capsys.readouterr().out
    assert code == 1
    assert "mode: enemies off, collect on (coins >= 7)" in text
    assert "coin goal 7 not reached" in text
    code = main(argv)  # --coins is accepted but ignored without --collect
    assert "collect off" in capsys.readouterr().out and code == 1
    code = main([*argv, "--coins", "3"])
    assert "collect off" in capsys.readouterr().out and code == 1


def test_cli_solve_option_errors_and_help(capsys: pytest.CaptureFixture[str]) -> None:
    for bad in (["--coins", "0"], ["--no-collect"]):
        with pytest.raises(SystemExit) as exc:
            main(["solve", "--out", "w.json", *bad])
        assert exc.value.code == 2
        capsys.readouterr()
    with pytest.raises(SystemExit) as exc:
        main(["solve", "--help"])
    assert exc.value.code == 0
    text = capsys.readouterr().out
    assert "--collect" in text and "--coins" in text and "--no-collect" not in text
    assert "ignored unless --collect" in text


@pytest.mark.realgame
def test_real_install_solve_runs_end_to_end(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    game = os.environ.get("LOMAX_GAME_DIR")
    if not game:
        pytest.skip("LOMAX_GAME_DIR not set")
    code = main(
        [
            "solve",
            game,
            "--section",
            "0",
            "--sublevel",
            "0",
            "--enemies",
            "off",
            "--node-limit",
            "200",
            "--time-limit",
            "30",
            "--out",
            str(tmp_path / "w.json"),
        ]
    )
    text = capsys.readouterr().out
    assert code in (0, 1)
    assert "route found" in text or "no route:" in text
