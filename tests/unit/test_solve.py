"""FL16: the witness solver and the full ``slice --input`` replay.  Synthetic only."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from lomax_modern.cli import main
from lomax_modern.engine import Input, load_level, new_game_state, run_slice
from lomax_modern.engine.run import parse_input_script
from lomax_modern.engine.solve import reach, solve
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
NAMES = ("Start", "Exit", "Moneybag", "Henchlemming", "Rope")
START, EXIT, MONEYBAG, HENCH, ROPE = range(5)
START_ENTRY = (START, 64, FLOOR_Y - 24 + 40, 0x4000, (1,), None)
EXIT_ENTRY = (EXIT, W * 16 - 8, FLOOR_Y, 0, (1,), None)


def _world(entries, *, gap=(), wall=(), lid=(), roof=()) -> bytes:
    """A floor on row 10; optional gap columns, full-height walls, a lid on row 6 and a
    tunnel roof (16 px of headroom) on row 8."""
    cells = []
    for row in range(H):
        for col in range(W):
            walled = (
                col in wall
                or (row == FLOOR_ROW - 4 and col in lid)
                or (row == FLOOR_ROW - 2 and col in roof)
            )
            floor = row == FLOOR_ROW and col not in gap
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
    }


def test_moneybag_is_collected_before_the_exit(tmp_path: Path) -> None:
    # The Moneybag sits behind the Start, off the walk-right path.
    bag = (MONEYBAG, 40, FLOOR_Y - 4, 0, (1,), None)
    level, path = _level(tmp_path, [START_ENTRY, EXIT_ENTRY, bag])
    plain = solve(level, enemies=False, collect=False, node_limit=5_000, time_limit=30)
    assert plain.found and plain.collected == ()
    result = solve(level, enemies=False, collect=True, node_limit=20_000, time_limit=60)
    assert result.found, result.cause
    assert result.collected == (0,)
    report = _replay(path, result.inputs)
    assert report.complete and report.collected == 1
    assert result.ticks > plain.ticks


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
    assert "(R1)" in result.cause
    assert result.landing_states > 0
    assert result.furthest_x < 6 * 16  # never past the wall


def test_exhaustion_with_enemies_on_skips_the_enemy_search(tmp_path: Path) -> None:
    level, _path = _level(tmp_path, [START_ENTRY, EXIT_ENTRY], **SEALED)
    result = solve(level, enemies=True, collect=False, node_limit=20_000, time_limit=60)
    assert not result.found and result.exhausted
    assert result.cause.startswith("without enemies already: the reachable space")
    assert result.nodes == result.landing_states  # no A* nodes were spent


def test_the_cause_names_a_rope_placement(tmp_path: Path) -> None:
    rope = (ROPE, 100, FLOOR_Y - 90, 0, (1,), None)
    far = (ROPE, 900, FLOOR_Y - 90, 0, (1,), None)
    level, _path = _level(tmp_path, [START_ENTRY, EXIT_ENTRY, rope, far], **SEALED)
    result = solve(
        level, enemies=False, collect=False, node_limit=20_000, time_limit=60
    )
    assert result.exhausted
    assert f"Rope at (100,{FLOOR_Y - 90})" in result.cause
    assert "(900," not in result.cause  # too far to matter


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
            "--no-collect",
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
    ticks = len(json.loads(out.read_text()))
    code = main(["slice", str(game), "--world", "TEST", "--input", str(out)])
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
    assert main(["slice", str(game), "--world", "TEST", "--input", str(script)]) == 0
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
            "--no-collect",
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
