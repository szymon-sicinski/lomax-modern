"""The frame-rate gate of ``scripts/bench_play.py`` on synthetic frame times."""

from __future__ import annotations

import argparse
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from lomax_modern.cli import parse_widescreen
from lomax_modern.perf import summarise

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "bench_play.py"


@pytest.fixture(scope="module")
def bench():
    spec = importlib.util.spec_from_file_location("bench_play_gate", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _result(frame_ms: list[float], sdl: bool = True) -> dict:
    """The single-run summary of frames that cost ``frame_ms`` each."""
    return {**summarise([{"draw": ms / 1000.0} for ms in frame_ms]), "sdl": sdl}


def test_the_thresholds_are_d6s(bench) -> None:
    assert (bench.MAX_MEAN_MS, bench.MAX_P99_MS) == (14.0, 20.0)


@pytest.mark.parametrize(
    ("mean", "p99", "expected"),
    [
        (14.0, 20.0, "PASS"),
        (14.01, 20.0, "FAIL"),
        (14.0, 20.01, "FAIL"),
        (30.0, 40.0, "FAIL"),
    ],
)
def test_verdict_needs_both_limits_inclusive(bench, mean, p99, expected) -> None:
    assert bench.verdict(mean, p99) == expected


def test_verdict_limits_can_be_overridden(bench) -> None:
    assert bench.verdict(15.0, 25.0, max_mean_ms=16.0, max_p99_ms=30.0) == "PASS"
    assert bench.verdict(8.0, 9.0, max_mean_ms=7.0) == "FAIL"


def test_a_slow_tail_fails_on_p99_and_a_single_spike_does_not(bench) -> None:
    cell = bench.Cell(2, 1, 426, 2)
    # nearest rank: the p99 of 100 frames is the second largest
    one_spike = bench.matrix_row(cell, _result([5.0] * 99 + [90.0]))
    two_spikes = bench.matrix_row(cell, _result([5.0] * 98 + [90.0, 90.0]))
    assert one_spike["verdict"] == "PASS" and one_spike["max"] == pytest.approx(90.0)
    assert two_spikes["verdict"] == "FAIL" and two_spikes["p99"] == pytest.approx(90.0)
    assert two_spikes["mean"] < bench.MAX_MEAN_MS


def test_expand_matrix_is_four_configurations_per_level(bench) -> None:
    cells = bench.expand_matrix([(0, 0), (5, 1)])
    assert [tuple(c) for c in cells] == [
        (0, 0, 320, 1), (0, 0, 320, 2), (0, 0, 426, 1), (0, 0, 426, 2),
        (5, 1, 320, 1), (5, 1, 320, 2), (5, 1, 426, 1), (5, 1, 426, 2),
    ]  # fmt: skip


def test_the_default_levels_are_the_14_finished_ones(bench) -> None:
    levels = bench.parse_levels(bench.DONE_LEVELS)
    assert len(set(levels)) == 14 and levels[0] == (0, 0) and levels[-1] == (5, 1)


@pytest.mark.parametrize("text", ["", "1", "1.", "a.b", "-1.0", "1.2,"])
def test_parse_levels_rejects_anything_else(bench, text) -> None:
    with pytest.raises(argparse.ArgumentTypeError):
        bench.parse_levels(text)


def test_the_table_has_one_row_per_cell(bench) -> None:
    rows = [
        bench.matrix_row(bench.Cell(0, 0, 320, 1), _result([4.0, 6.0])),
        bench.matrix_row(bench.Cell(1, 2, 426, 2), _result([30.0, 30.0])),
        bench.matrix_row(bench.Cell(3, 0, 320, 2), None),
    ]
    header, first, second, third = bench.format_matrix(rows).splitlines()
    assert header.split() == [
        "level",
        "width",
        "upscale",
        "mean",
        "p50",
        "p99",
        "max",
        "verdict",
    ]
    assert first.split() == [
        "0.0",
        "320",
        "off",
        "5.00",
        "4.00",
        "6.00",
        "6.00",
        "PASS",
    ]
    assert second.split() == [
        "1.2",
        "426",
        "2x",
        "30.00",
        "30.00",
        "30.00",
        "30.00",
        "FAIL",
    ]
    assert third.split() == ["3.0", "320", "2x", "-", "-", "-", "-", "ERROR"]
    assert bench.gate_line(rows, 14.0, 20.0).startswith("gate FAIL: 1 of 3 cells")
    assert bench.gate_line(rows[:1], 14.0, 20.0).startswith("gate PASS: 1 of 1 cells")
    assert bench.gate_line([], 14.0, 20.0).startswith("gate FAIL")


def test_the_report_has_the_host_line_and_applies_the_overrides(bench) -> None:
    lines: list[str] = []
    cells = bench.expand_matrix([(0, 0)])
    report = bench.run_matrix(
        cells, lambda cell: _result([10.0] * 10, sdl=False), 9.0, 18.0, lines.append
    )
    assert [row["verdict"] for row in report["rows"]] == ["FAIL"] * 4  # passes at 14 ms
    assert report["thresholds_ms"] == {"mean": 9.0, "p99": 18.0}
    assert report["host"]["cpu_count"] >= 1 and "load_avg_end" in report["host"]
    assert sum(line.startswith("host: ") for line in lines) == 1
    assert lines[-1].startswith("present: SDL2 not available")
    json.dumps(report)


def test_the_cgroup_quota_is_part_of_the_host_line(bench) -> None:
    assert bench.parse_cpu_quota("600000 100000\n") == 6.0
    assert bench.parse_cpu_quota("max 100000\n") is None
    host = {"cpu_count": 16, "cpus_usable": 16, "cpu_quota": 6.0, "python": "3.14.0"}
    assert "(16 usable, cgroup quota 6)" in bench.format_host(host)


def test_format_host_without_a_load_average(bench) -> None:
    line = bench.format_host(
        {"cpu_count": 4, "cpus_usable": 2, "load_avg": None, "python": "3.14.0"}
    )
    assert line.startswith("host: 4 CPUs (2 usable), load n/a at start")


@pytest.mark.parametrize(
    "argv",
    [
        ["--matrix", "--section", "0"],
        ["--matrix", "--sprite-scale", "none"],
        ["--matrix", "--widescreen", "426"],
        ["--matrix", "--levels", "1"],
        ["--levels", "0.0"],
        ["--max-mean-ms", "10"],
    ],
)
def test_conflicting_options_are_usage_errors(bench, argv, capsys) -> None:
    with pytest.raises(SystemExit) as error:
        bench.main(argv)
    assert error.value.code == 2


def test_a_cell_runs_in_a_child_with_its_configuration(
    bench, monkeypatch, tmp_path
) -> None:
    seen: list[list[str]] = []

    def run(command, **_kwargs):
        seen.append(command)
        Path(command[command.index("--json") + 1]).write_text('{"frames": 1}', "utf-8")
        return SimpleNamespace(returncode=0, stderr="")

    monkeypatch.setattr(bench.subprocess, "run", run)
    for cell in bench.expand_matrix([(3, 2)]):
        assert bench._run_cell(tmp_path, cell, 77) == {"frames": 1}
    options = [dict(zip(c[3::2], c[4::2], strict=True)) for c in seen]
    assert [(parse_widescreen(o["--widescreen"]), o["--sprite-scale"]) for o in options] == [
        (320, "none"), (320, "2"), (426, "none"), (426, "2"),
    ]  # fmt: skip
    assert {(o["--section"], o["--sublevel"], o["--ticks"]) for o in options} == {
        ("3", "2", "77")
    }


def test_a_failed_child_gives_no_result(bench, monkeypatch, tmp_path, capsys) -> None:
    monkeypatch.setattr(
        bench.subprocess,
        "run",
        lambda *a, **k: SimpleNamespace(returncode=2, stderr="boom"),
    )
    assert bench._run_cell(tmp_path, bench.Cell(0, 0, 320, 1), 1) is None
    assert "boom" in capsys.readouterr().err
