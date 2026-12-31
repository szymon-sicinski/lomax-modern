#!/usr/bin/env python3
"""Gates G1-G5 of docs/roadmap/62 §5 for a list of levels, as one table (read-only).

    PYTHONPATH=src python3 scripts/gates.py --levels 2.1 3.0 5.0      # $LOMAX_GAME_DIR

G1 census row, G2 draw audit, G3 the committed tapes, G4 the demo recording, G5 the frame-rate
matrix (320 and 426 px, sprite upscaling off and 2x).  Each prints PASS, FAIL or SKIP with the
reason.  Exit status 0 with no FAIL, 1 with a FAIL, 2 when the gates could not be run.  G6 is CI
and G7 is hand-play.  Names and integers only; nothing is written to the game folder.
"""

from __future__ import annotations

import argparse
import csv
import importlib.util
import json
import os
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import NamedTuple

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from lomax_modern import exe_tables
from lomax_modern.engine import demo_gate
from lomax_modern.engine import tape as tapes
from lomax_modern.engine.drawaudit import audit_level
from lomax_modern.engine.sections import resolve_level
from lomax_modern.install import check_install, is_inside_tree


def _script(name: str):
    """A sibling script as a module."""
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules.setdefault(name, module)
    spec.loader.exec_module(module)
    return module


census_all = _script("census_all")
bench_play = _script("bench_play")

GATES = ("G1", "G2", "G3", "G4", "G5")
PASS, FAIL, SKIP = "PASS", "FAIL", "SKIP"
TAPE_DIR = ROOT / "tests" / "data" / "tapes"
#: The ticks of the recorded baseline, docs/research/data/bench-play-baseline.md.
BENCH_TICKS = 900

Level = tuple[int, int]


class Outcome(NamedTuple):
    verdict: str
    detail: str
    data: dict | None = None


class Result(NamedTuple):
    level: str
    gate: str
    verdict: str
    detail: str
    data: dict


# --- verdicts: what a gate measured -> PASS / FAIL / SKIP ------------------------------------


def census_verdict(
    row: Mapping[str, object], committed: Mapping[str, str] | None
) -> Outcome:
    """G1: no placement without a handler, and the committed census row is current."""
    if row["world"] in census_all.SCREEN_WORLDS:
        return Outcome(SKIP, census_all.SCREEN_NOTE)
    data = {key: row[key] for key in ("placements", "drawn", "hidden", "missing")}
    counts = f"{row['placements']} placements, {row['missing']} missing"
    if row["missing"]:
        return Outcome(FAIL, f"{counts}: {row['missing_names']}", data)
    if committed != {key: str(value) for key, value in row.items()}:
        return Outcome(
            FAIL, f"{counts}; the CSV row is stale: run scripts/census_all.py", data
        )
    return Outcome(PASS, f"{counts}, CSV row current", data)


def audit_verdict(audit) -> Outcome:
    """G2: every placement is seen or allowed (a :class:`~...drawaudit.DrawAudit`)."""
    statuses = [p.status for p in audit.placements]
    data = {
        "placements": len(statuses),
        "seen": statuses.count("pass"),
        "allowed": statuses.count("allowed"),
        "failed": len(audit.failures),
    }
    detail = "{placements} placements, {seen} seen, {allowed} allowed, {failed} failed"
    detail = detail.format(**data)
    if audit.failures:
        first = audit.failures[0]
        detail += f"; first: plane {first.plane} {first.name} at ({first.x}, {first.y})"
    ok = statuses and not audit.failures
    return Outcome(PASS if ok else FAIL, detail, data)


def tape_verdict(results: Sequence[tuple[str, bool, object]]) -> Outcome:
    """G3 from ``(tape name, reaches the level end, TapeResult)`` of the level's tapes."""
    if not results:
        return Outcome(SKIP, "no tape yet")
    failed = [(name, result) for name, _, result in results if not result.passed]
    data = {
        "tapes": {name: result.ticks for name, _, result in results},
        "failed": [name for name, _ in failed],
    }
    if failed:
        name, result = failed[0]
        detail = f"{len(failed)} of {len(results)} tapes fail; {name}: "
        return Outcome(FAIL, f"{detail}tick {result.ticks}, {result.reason}", data)
    if not any(end for _, end, _ in results):
        return Outcome(
            SKIP, f"no tape to the level end yet ({len(results)} others pass)", data
        )
    ran = ", ".join(f"{name} {result.ticks}" for name, _, result in results)
    return Outcome(PASS, f"{len(results)} of {len(results)} tapes pass ({ran})", data)


def demo_verdict(checks: Sequence[demo_gate.Check]) -> Outcome:
    """G4 from the three checks of a replayed recording."""
    ok = bool(checks) and all(check.ok for check in checks)
    failed = [check for check in checks if not check.ok]
    detail = "; ".join(check.detail for check in (failed or checks))
    return Outcome(PASS if ok else FAIL, detail, {c.name: c.ok for c in checks})


def bench_verdict(report: Mapping) -> Outcome:
    """G5 from the report of ``bench_play.run_matrix`` for one level."""
    rows = report["rows"]
    limits = report["thresholds_ms"]
    failed = [row for row in rows if row["verdict"] != "PASS"]
    timed = [row for row in rows if "mean" in row]
    detail = f"{len(rows) - len(failed)} of {len(rows)} cells"
    if timed:
        detail += (
            f", worst mean {max(row['mean'] for row in timed):.2f} ms"
            f" (<= {limits['mean']:g}), p99 {max(row['p99'] for row in timed):.2f} ms"
            f" (<= {limits['p99']:g})"
        )
    for row in failed:
        upscale = "off" if row["sprite_scale"] == 1 else f"{row['sprite_scale']}x"
        detail += f"; {row['verdict']} at {row['width']} px upscaling {upscale}"
    if any(row.get("sdl") is False for row in rows):
        detail += "; no SDL2, present not measured"
    return Outcome(PASS if rows and not failed else FAIL, detail, dict(report))


# --- the gates on a real install --------------------------------------------------------------


def make_runners(
    game_dir: Path, ticks: int = BENCH_TICKS, tape_dir: Path = TAPE_DIR
) -> dict[str, Callable[[Level], Outcome]]:
    """One function per gate, each taking ``(section, sub-level)``."""
    levels: dict[Level, object] = {}

    def load(level: Level):
        if level not in levels:
            levels[level] = tapes.load_tape_level(game_dir, f"{level[0]}.{level[1]}")
        return levels[level]

    def g1(level: Level) -> Outcome:
        (row,) = census_all.census(game_dir, only={level})
        with census_all.DEFAULT_OUT.open(newline="", encoding="utf-8") as handle:
            committed = next(
                (
                    r
                    for r in csv.DictReader(handle)
                    if (int(r["section"]), int(r["sublevel"])) == level
                ),
                None,
            )
        return census_verdict(row, committed)

    def g2(level: Level) -> Outcome:
        return audit_verdict(audit_level(load(level)))

    def g3(level: Level) -> Outcome:
        results = []
        for path in sorted(tape_dir.glob("*.json")):
            tape = tapes.parse_tape(path.read_text(encoding="utf-8"))
            if tape.level == f"{level[0]}.{level[1]}":
                result = tapes.run_tape(tape, load(level))
                results.append((path.stem, tape.goal.level_end, result))
        return tape_verdict(results)

    def g4(level: Level) -> Outcome:
        if demo_gate.recording_path(game_dir, level) is None:
            return Outcome(SKIP, "no recording")
        if level not in demo_gate.ORIGINAL:
            return Outcome(
                SKIP,
                "recording not yet measured in the original (docs/demo-replay.md)",
            )
        got = demo_gate.replay(game_dir, level)
        return demo_verdict(demo_gate.checks(got, demo_gate.ORIGINAL[level]))

    def g5(level: Level) -> Outcome:
        report = bench_play.run_matrix(
            bench_play.expand_matrix([level]),
            lambda cell: bench_play._run_cell(game_dir, cell, ticks),
            emit=lambda line: print(line, file=sys.stderr, flush=True),
        )
        return bench_verdict({**report, "ticks": ticks})

    return {"G1": g1, "G2": g2, "G3": g3, "G4": g4, "G5": g5}


# --- the run, the table -------------------------------------------------------------------------


def run_gates(
    levels: Sequence[Level],
    gates: Sequence[str],
    runners: Mapping[str, Callable[[Level], Outcome]],
    progress: Callable[[str], None] = lambda line: None,
) -> list[Result]:
    """Every gate on every level.  A gate that raises is a FAIL, and the run goes on."""
    results = []
    for level in levels:
        name = f"{level[0]}.{level[1]}"
        for gate in gates:
            progress(f"running {gate} on {name}")
            try:
                outcome = runners[gate](level)
            except Exception as exc:  # noqa: BLE001 - any error is that gate's FAIL
                outcome = Outcome(FAIL, f"error: {type(exc).__name__}: {exc}")
            verdict, detail, data = outcome
            results.append(Result(name, gate, verdict, detail, data or {}))
    return results


def summary_line(results: Sequence[Result]) -> str:
    counts = {v: sum(r.verdict == v for r in results) for v in (PASS, FAIL, SKIP)}
    state = FAIL if exit_code(results) else PASS
    return f"gates {state}: " + ", ".join(f"{n} {v}" for v, n in counts.items())


def format_table(results: Sequence[Result]) -> str:
    lines = [f"{'level':<7}{'gate':<6}{'verdict':<9}detail"]
    lines += [f"{r.level:<7}{r.gate:<6}{r.verdict:<9}{r.detail}" for r in results]
    return "\n".join([*lines, summary_line(results)])


def exit_code(results: Sequence[Result]) -> int:
    """1 when a gate failed or nothing ran; a SKIP alone does not fail the run."""
    return 1 if not results or any(r.verdict == FAIL for r in results) else 0


def parse_gates(text: str) -> list[str]:
    """``"g2,G1"`` -> ``["G1", "G2"]``."""
    wanted = {item.strip().upper() for item in text.split(",")}
    if not wanted <= set(GATES):
        raise argparse.ArgumentTypeError(
            f"invalid gates {text!r}: choose from {', '.join(GATES)}"
        )
    return [gate for gate in GATES if gate in wanted]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--levels",
        nargs="+",
        required=True,
        type=bench_play.parse_levels,
        metavar="S.K",
        help="levels, e.g. 2.1 3.0 5.0 (or 2.1,3.0)",
    )
    parser.add_argument(
        "--gates",
        type=parse_gates,
        default=list(GATES),
        metavar="G1,...",
        help="a subset of G1-G5 (default: all)",
    )
    parser.add_argument(
        "--game-dir",
        type=Path,
        default=os.environ.get("LOMAX_GAME_DIR"),
        help="default: $LOMAX_GAME_DIR",
    )
    parser.add_argument(
        "--ticks",
        type=int,
        default=BENCH_TICKS,
        help=f"G5 ticks per cell (default {BENCH_TICKS})",
    )
    parser.add_argument(
        "--json", type=Path, metavar="FILE", help="also write JSON here"
    )
    args = parser.parse_args(argv)
    if args.ticks < 1:
        parser.error("--ticks must be at least 1")
    if args.game_dir is None or not args.game_dir.is_dir():
        parser.error("no game folder: pass --game-dir or set LOMAX_GAME_DIR")
    manifest = check_install(args.game_dir)
    if not manifest.ok:
        parser.error("the game folder is not a complete install")
    if args.json and is_inside_tree(args.json.expanduser(), manifest.root):
        parser.error("--json must not be written inside the game folder")
    levels = list(dict.fromkeys(level for group in args.levels for level in group))
    try:
        table = exe_tables.read_section_table(manifest.root / "LOMAX.EXE")
        for level in levels:
            resolve_level(table, *level)
    except (OSError, ValueError, IndexError, exe_tables.ExeLayoutError) as exc:
        parser.error(str(exc))

    started = time.monotonic()
    results = run_gates(
        levels,
        args.gates,
        make_runners(manifest.root, args.ticks),
        progress=lambda line: print(line, file=sys.stderr, flush=True),
    )
    elapsed = time.monotonic() - started
    print(format_table(results))
    print(f"gate time: {elapsed:.0f} s")
    if args.json:
        report = {
            "levels": [f"{s}.{k}" for s, k in levels],
            "gates": args.gates,
            "results": [result._asdict() for result in results],
            "exit_code": exit_code(results),
            "elapsed_s": round(elapsed, 1),
        }
        args.json.expanduser().write_text(json.dumps(report, indent=2) + "\n", "utf-8")
    return exit_code(results)


if __name__ == "__main__":
    sys.exit(main())
