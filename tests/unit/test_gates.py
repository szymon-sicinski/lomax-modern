"""The table, verdict and skip logic of ``scripts/gates.py``, on fake gate results (no game data)."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from lomax_modern.engine import demo_gate

ROOT = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location("gates", ROOT / "scripts" / "gates.py")
gates = importlib.util.module_from_spec(_spec)
sys.modules["gates"] = gates
_spec.loader.exec_module(gates)


def _runner(verdict: str, detail: str = "d"):
    return lambda level: gates.Outcome(verdict, detail)


def test_one_table_row_per_level_and_gate_in_order() -> None:
    runners = {"G1": _runner("PASS"), "G3": _runner("SKIP", "no tape yet")}
    results = gates.run_gates([(2, 1), (3, 0)], ["G1", "G3"], runners)
    assert [(r.level, r.gate, r.verdict) for r in results] == [
        ("2.1", "G1", "PASS"),
        ("2.1", "G3", "SKIP"),
        ("3.0", "G1", "PASS"),
        ("3.0", "G3", "SKIP"),
    ]
    table = gates.format_table(results).splitlines()
    assert table[0].split() == ["level", "gate", "verdict", "detail"]
    assert table[2] == "2.1    G3    SKIP     no tape yet"
    assert table[-1] == "gates PASS: 2 PASS, 0 FAIL, 2 SKIP"


@pytest.mark.parametrize(
    ("verdicts", "code"),
    [(("PASS",), 0), (("SKIP",), 0), (("PASS", "FAIL", "SKIP"), 1), ((), 1)],
)
def test_the_exit_code(verdicts, code) -> None:
    results = [gates.Result("2.1", "G1", v, "", {}) for v in verdicts]
    assert gates.exit_code(results) == code


def test_a_gate_that_raises_is_a_fail_and_the_run_goes_on() -> None:
    def broken(level):
        raise ValueError("boom")

    results = gates.run_gates(
        [(2, 1)], ["G1", "G2"], {"G1": broken, "G2": _runner("PASS")}
    )
    assert results[0][:4] == ("2.1", "G1", "FAIL", "error: ValueError: boom")
    assert results[1].verdict == "PASS"
    assert gates.summary_line(results).startswith("gates FAIL")


def test_the_gate_subset() -> None:
    assert gates.parse_gates("g3,G1") == ["G1", "G3"]
    with pytest.raises(Exception, match="invalid gates"):
        gates.parse_gates("G6")


ROW = {
    "section": 2,
    "sublevel": 1,
    "world": "MEDIEVAL",
    "placements": 5,
    "drawn": 3,
    "hidden": 2,
    "missing": 0,
    "missing_names": "",
}
COMMITTED = {key: str(value) for key, value in ROW.items()}


def test_census_row() -> None:
    assert gates.census_verdict(ROW, COMMITTED).verdict == "PASS"
    stale = gates.census_verdict(ROW, {**COMMITTED, "drawn": "4"})
    assert stale.verdict == "FAIL" and "stale" in stale.detail
    assert gates.census_verdict(ROW, None).verdict == "FAIL"
    row = {**ROW, "missing": 1, "missing_names": "Bats=1"}
    missing = gates.census_verdict(row, {k: str(v) for k, v in row.items()})
    assert missing.verdict == "FAIL" and "Bats=1" in missing.detail
    screen = gates.census_verdict({**row, "world": "MAP"}, None)
    assert screen.verdict == "SKIP" and screen.detail


def _audit(*statuses):
    placements = [
        SimpleNamespace(status=s, plane=7, name="Coin", x=1, y=2) for s in statuses
    ]
    failures = [p for p in placements if p.status in ("fail", "missing")]
    return SimpleNamespace(placements=placements, failures=failures)


def test_draw_audit() -> None:
    good = gates.audit_verdict(_audit("pass", "allowed"))
    assert good.verdict == "PASS"
    assert good.detail == "2 placements, 1 seen, 1 allowed, 0 failed"
    bad = gates.audit_verdict(_audit("pass", "fail"))
    assert bad.verdict == "FAIL" and "plane 7 Coin at (1, 2)" in bad.detail
    assert gates.audit_verdict(_audit()).verdict == "FAIL"


def _tape(passed: bool, ticks: int = 10):
    return SimpleNamespace(passed=passed, ticks=ticks, reason="" if passed else "died")


def test_tape_set() -> None:
    assert gates.tape_verdict([])[:2] == ("SKIP", "no tape yet")
    good = gates.tape_verdict([("route-2.1", True, _tape(True, 3101))])
    assert good.verdict == "PASS" and "route-2.1 3101" in good.detail
    bad = gates.tape_verdict(
        [("route-2.0", True, _tape(True)), ("bridge-2.0", False, _tape(False))]
    )
    assert bad.verdict == "FAIL" and "bridge-2.0: tick 10, died" in bad.detail
    no_end = gates.tape_verdict([("bridge-2.0", False, _tape(True))])
    assert no_end.verdict == "SKIP" and "level end" in no_end.detail


def test_demo_checks() -> None:
    ok = demo_gate.Check("death", True, "death fine")
    off = demo_gate.Check("end", False, "end off 170 px")
    assert gates.demo_verdict([ok]).verdict == "PASS"
    assert gates.demo_verdict([ok, off])[:2] == ("FAIL", "end off 170 px")
    assert gates.demo_verdict([]).verdict == "FAIL"


def test_the_demo_tolerances_are_inclusive_and_fixed() -> None:
    original = demo_gate.Original(0, 3, None, (100, 100), (100, 100, 100, 100))

    def replay(x: int, death=None, lives_lost=0):
        return demo_gate.Replay(((x, 100),), death, lives_lost, {})

    assert all(c.ok for c in demo_gate.checks(replay(116), original))
    assert [c.ok for c in demo_gate.checks(replay(117), original)] == [
        True,
        False,
        False,
    ]
    assert not demo_gate.check_death(replay(100, lives_lost=1), original).ok
    died = demo_gate.Original(0, 3, 100, (0, 0), (0, 0, 0, 0))
    assert demo_gate.check_death(replay(0, death=106), died).ok
    assert not demo_gate.check_death(replay(0, death=107), died).ok
    assert not demo_gate.check_death(replay(0), died).ok


@pytest.mark.parametrize(
    ("level", "recording", "reason"),
    [((0, 0), False, "no recording"), ((7, 0), True, "not yet measured")],
)
def test_g4_skips_with_the_reason(tmp_path, level, recording, reason) -> None:
    if recording:
        demos = tmp_path / "DEMOS"
        demos.mkdir()
        (demos / "DEMO08N1.DAT").write_bytes(b"")
    outcome = gates.make_runners(tmp_path)["G4"](level)
    assert outcome.verdict == "SKIP" and reason in outcome.detail


def test_g3_skips_a_level_without_a_tape(tmp_path) -> None:
    runners = gates.make_runners(tmp_path, tape_dir=tmp_path)
    assert runners["G3"]((6, 0))[:2] == ("SKIP", "no tape yet")


def _bench(*cells):
    rows = [
        {"width": w, "sprite_scale": k, "mean": mean, "p99": p99, "verdict": v}
        for w, k, mean, p99, v in cells
    ]
    return {"rows": rows, "thresholds_ms": {"mean": 14.0, "p99": 20.0}}


def test_frame_rate() -> None:
    good = gates.bench_verdict(_bench((320, 1, 5.0, 9.0, "PASS")))
    assert good.verdict == "PASS"
    assert (
        good.detail == "1 of 1 cells, worst mean 5.00 ms (<= 14), p99 9.00 ms (<= 20)"
    )
    bad = gates.bench_verdict(
        _bench((320, 1, 5.0, 9.0, "PASS"), (426, 2, 15.0, 21.0, "FAIL"))
    )
    assert bad.verdict == "FAIL" and "FAIL at 426 px upscaling 2x" in bad.detail
    crashed = {
        "rows": [{"width": 320, "sprite_scale": 1, "verdict": "ERROR"}],
        "thresholds_ms": {"mean": 14.0, "p99": 20.0},
    }
    assert gates.bench_verdict(crashed).verdict == "FAIL"
    assert gates.bench_verdict(_bench()).verdict == "FAIL"  # nothing was measured


@pytest.fixture
def fake_install(tmp_path, monkeypatch):
    """``main`` with the install checks and the gates themselves faked."""
    game = tmp_path / "game"
    game.mkdir()
    monkeypatch.setattr(
        gates, "check_install", lambda path: SimpleNamespace(ok=True, root=path)
    )
    monkeypatch.setattr(gates.exe_tables, "read_section_table", lambda path: None)
    monkeypatch.setattr(gates, "resolve_level", lambda table, s, k: None)
    verdicts = {"G1": "PASS", "G2": "PASS", "G3": "FAIL", "G4": "SKIP", "G5": "PASS"}
    monkeypatch.setattr(
        gates,
        "make_runners",
        lambda root, ticks: {g: _runner(v) for g, v in verdicts.items()},
    )
    return game


def test_the_command(fake_install, tmp_path, capsys) -> None:
    out = tmp_path / "gates.json"
    base = ["--game-dir", str(fake_install), "--levels", "2.1", "3.0,2.1"]
    assert gates.main([*base, "--json", str(out)]) == 1
    printed = capsys.readouterr().out
    assert "gates FAIL: 6 PASS, 2 FAIL, 2 SKIP" in printed
    report = json.loads(out.read_text("utf-8"))
    assert report["levels"] == ["2.1", "3.0"] and report["exit_code"] == 1
    assert len(report["results"]) == 10
    assert set(report["results"][0]) == {"level", "gate", "verdict", "detail", "data"}
    assert gates.main([*base, "--gates", "G1,G4"]) == 0


def test_json_is_never_written_into_the_game_folder(fake_install) -> None:
    out = fake_install / "gates.json"
    with pytest.raises(SystemExit) as stop:
        gates.main(
            ["--game-dir", str(fake_install), "--levels", "2.1", "--json", str(out)]
        )
    assert stop.value.code == 2 and not out.exists()
