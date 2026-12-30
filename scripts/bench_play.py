"""Headless frame-time benchmark of ``play``'s loop on a real level (read-only).

Runs the engine like ``play`` does (level entry, warm-up frame) without pacing or
audio and prints ms per frame for each phase.  With SDL2 the frame is also
presented through the dummy video driver; without it only the byte conversion is
timed.  The output holds timings only, no game data.

``--matrix`` is the frame-rate gate (G5, D6): every level of ``--levels`` at
320 and 426 px, each with sprite upscaling off and 2x, one process per cell, with
a PASS/FAIL per cell.  It exits 1 when a cell does not pass.
"""

from __future__ import annotations

import argparse
import ctypes
import json
import os
import platform
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable, Iterable, Sequence
from pathlib import Path
from typing import NamedTuple

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from lomax_modern.cli import _planes_present, _resolve_section_arg, parse_widescreen
from lomax_modern.engine.backdrop_geom import variant_key
from lomax_modern.engine.render import VIEWPORT_HEIGHT, VIEWPORT_WIDTH
from lomax_modern.engine.run import run_slice
from lomax_modern.install import check_install, is_inside_tree, resolve_world
from lomax_modern.perf import FRAME_PHASES, PerfClock, summarise
from lomax_modern.sdl_window import SDL2Error, SDL2MissingError, Window, _frame_bytes

WARMUP_FRAMES = 120

# D6 (docs/roadmap/62-release-1.0-all-levels-plan.md): the whole-frame limits, in ms.
MAX_MEAN_MS = 14.0
MAX_P99_MS = 20.0
#: The 14 finished levels, ``section.sublevel``.
DONE_LEVELS = "0.0,0.1,0.2,1.0,1.1,1.2,2.0,2.1,3.0,3.1,3.2,4.0,5.0,5.1"
MATRIX_WIDTHS = (320, 426)
MATRIX_SCALES = (1, 2)  # 1 is sprite upscaling off


class Cell(NamedTuple):
    section: int
    sublevel: int
    width: int
    scale: int


def parse_levels(text: str) -> list[tuple[int, int]]:
    """``"0.0,1.2"`` -> ``[(0, 0), (1, 2)]``; an error for anything else."""
    levels = []
    for item in text.split(","):
        section, dot, sublevel = item.strip().partition(".")
        if not (dot and section.isdecimal() and sublevel.isdecimal()):
            raise argparse.ArgumentTypeError(
                f"invalid level {item.strip()!r}: use SECTION.SUBLEVEL, e.g. 1.2"
            )
        levels.append((int(section), int(sublevel)))
    return levels


def expand_matrix(levels: Iterable[tuple[int, int]]) -> list[Cell]:
    """Every level x width x scale, in table order."""
    return [
        Cell(section, sublevel, width, scale)
        for section, sublevel in levels
        for width in MATRIX_WIDTHS
        for scale in MATRIX_SCALES
    ]


def verdict(
    mean_ms: float,
    p99_ms: float,
    max_mean_ms: float = MAX_MEAN_MS,
    max_p99_ms: float = MAX_P99_MS,
) -> str:
    """``PASS`` when both the mean and the p99 are within their limits (inclusive)."""
    return "PASS" if mean_ms <= max_mean_ms and p99_ms <= max_p99_ms else "FAIL"


def matrix_row(
    cell: Cell,
    result: dict | None,
    max_mean_ms: float = MAX_MEAN_MS,
    max_p99_ms: float = MAX_P99_MS,
) -> dict:
    """One gate row from a run's summary; ``None`` (the run failed) is ``ERROR``."""
    row = {
        "level": f"{cell.section}.{cell.sublevel}",
        "width": cell.width,
        "sprite_scale": cell.scale,
    }
    if result is None:
        return {**row, "verdict": "ERROR"}
    frame = result["phases_ms"]["frame"]
    row.update({key: frame[key] for key in ("mean", "p50", "p99", "max")})
    row.update(frames=result["frames"], sdl=result["sdl"])
    row["verdict"] = verdict(frame["mean"], frame["p99"], max_mean_ms, max_p99_ms)
    return row


def format_matrix_header() -> str:
    return (
        f"{'level':<6}{'width':>6}{'upscale':>8}"
        f"{'mean':>8}{'p50':>8}{'p99':>8}{'max':>8}  verdict"
    )


def format_matrix_row(row: dict) -> str:
    upscale = "off" if row["sprite_scale"] == 1 else f"{row['sprite_scale']}x"
    numbers = "".join(
        f"{row[key]:>8.2f}" if key in row else f"{'-':>8}"
        for key in ("mean", "p50", "p99", "max")
    )
    return f"{row['level']:<6}{row['width']:>6}{upscale:>8}{numbers}  {row['verdict']}"


def format_matrix(rows: Sequence[dict]) -> str:
    return "\n".join([format_matrix_header(), *map(format_matrix_row, rows)])


def gate_line(rows: Sequence[dict], max_mean_ms: float, max_p99_ms: float) -> str:
    passed = sum(row["verdict"] == "PASS" for row in rows)
    state = "PASS" if rows and passed == len(rows) else "FAIL"
    return (
        f"gate {state}: {passed} of {len(rows)} cells within mean <= {max_mean_ms:g} ms "
        f"and p99 <= {max_p99_ms:g} ms"
    )


def _load_average() -> list[float] | None:
    try:
        return [round(value, 2) for value in os.getloadavg()]
    except (AttributeError, OSError):  # Windows
        return None


def parse_cpu_quota(text: str) -> float | None:
    """CPUs allowed by a cgroup v2 ``cpu.max`` line; ``None`` for no limit."""
    try:
        quota, period = text.split()
        return int(quota) / int(period)
    except (ValueError, ZeroDivisionError):  # "max 100000"
        return None


def _cpu_quota() -> float | None:
    try:
        return parse_cpu_quota(Path("/sys/fs/cgroup/cpu.max").read_text("ascii"))
    except OSError:
        return None


def host_info() -> dict:
    """What the timings depend on; no host or user name."""
    affinity = getattr(os, "sched_getaffinity", None)
    return {
        "cpu_count": os.cpu_count(),
        "cpus_usable": len(affinity(0)) if affinity else os.cpu_count(),
        "cpu_quota": _cpu_quota(),
        "load_avg": _load_average(),
        "python": platform.python_version(),
    }


def format_host(host: dict) -> str:
    def load(key: str) -> str:
        values = host.get(key)
        return "n/a" if values is None else " ".join(f"{value:.2f}" for value in values)

    quota = host.get("cpu_quota")
    limit = "" if quota is None else f", cgroup quota {quota:g}"
    return (
        f"host: {host['cpu_count']} CPUs ({host['cpus_usable']} usable{limit}), "
        f"load {load('load_avg')} at start, {load('load_avg_end')} at end, "
        f"Python {host['python']}"
    )


def _run_cell(game_dir: Path, cell: Cell, ticks: int) -> dict | None:
    """One configuration in a fresh process (no cache carried over); ``None`` on failure."""
    with tempfile.TemporaryDirectory(prefix="bench_play-") as scratch:
        out = Path(scratch) / "cell.json"
        command = [
            sys.executable, str(Path(__file__).resolve()), str(game_dir),
            "--section", str(cell.section), "--sublevel", str(cell.sublevel),
            "--widescreen", "16:9" if cell.width == 426 else str(cell.width),
            "--sprite-scale", "none" if cell.scale == 1 else str(cell.scale),
            "--ticks", str(ticks), "--json", str(out),
        ]  # fmt: skip
        done = subprocess.run(command, capture_output=True, text=True, check=False)
        if done.returncode != 0:
            print(
                f"bench_play: {cell.section}.{cell.sublevel} width {cell.width} "
                f"scale {cell.scale} exited {done.returncode}\n{done.stderr.rstrip()}",
                file=sys.stderr,
            )
            return None
        return json.loads(out.read_text("utf-8"))


def run_matrix(
    cells: Sequence[Cell],
    run_cell: Callable[[Cell], dict | None],
    max_mean_ms: float = MAX_MEAN_MS,
    max_p99_ms: float = MAX_P99_MS,
    emit: Callable[[str], None] = print,
) -> dict:
    """Run every cell, emitting the table as it goes; returns the JSON report."""
    host = host_info()
    started = time.monotonic()
    rows = []
    emit(format_matrix_header())
    for cell in cells:
        rows.append(matrix_row(cell, run_cell(cell), max_mean_ms, max_p99_ms))
        emit(format_matrix_row(rows[-1]))
    host["load_avg_end"] = _load_average()
    elapsed = time.monotonic() - started
    emit(format_host(host))
    emit(f"bench time: {elapsed:.0f} s")
    emit(gate_line(rows, max_mean_ms, max_p99_ms))
    if any(row.get("sdl") is False for row in rows):
        emit("present: SDL2 not available, upload/flip not measured")
    return {
        "host": host,
        "thresholds_ms": {"mean": max_mean_ms, "p99": max_p99_ms},
        "elapsed_s": round(elapsed, 1),
        "rows": rows,
    }


def format_table(result: dict) -> str:
    lines = [f"{'phase (ms/frame)':<17}{'mean':>8}{'p50':>8}{'p99':>8}{'max':>8}"]
    for name in (*FRAME_PHASES, "frame"):
        s = result["phases_ms"][name]
        lines.append(
            f"{name:<17}{s['mean']:>8.2f}{s['p50']:>8.2f}{s['p99']:>8.2f}{s['max']:>8.2f}"
        )
    lines.append(
        f"frames {result['frames']}, fps equivalent {result['fps_equivalent']:.1f}"
    )
    warm = result["warmup"]
    if warm["penalty_ms"] is None:
        lines.append(f"warm-up: first {warm['frames']} frames {warm['mean_ms']:.2f} ms")
    else:
        lines.append(
            f"warm-up: first {warm['frames']} frames {warm['mean_ms']:.2f} ms, rest "
            f"{warm['rest_mean_ms']:.2f} ms, penalty {warm['penalty_ms']:+.2f} ms"
        )
    return "\n".join(lines)


def _open_window(k: int = 1, view_w: int = VIEWPORT_WIDTH) -> Window | None:
    os.environ["SDL_VIDEODRIVER"] = "dummy"  # never opens a real window
    try:
        source = (view_w * k, VIEWPORT_HEIGHT * k)
        return Window(source, (max(1280, source[0]), max(960, source[1])))
    except (SDL2MissingError, SDL2Error):
        return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("game_dir", nargs="?", default=os.environ.get("LOMAX_GAME_DIR"))
    parser.add_argument("--section", type=int, help="default 0")
    parser.add_argument("--sublevel", type=int, help="default 0")
    parser.add_argument("--ticks", type=int, default=600)
    parser.add_argument(
        "--sprite-scale",
        choices=("none", "2", "4"),
        help="compose the frame at k x resolution (timings only; default none)",
    )
    parser.add_argument(
        "--widescreen",
        type=parse_widescreen,
        default=None,
        metavar="W",
        help="widen the view like play --widescreen (16:9, 16:10 or a width; default 320)",
    )
    parser.add_argument("--json", metavar="FILE", help="also write the numbers here")
    gate = parser.add_argument_group("frame-rate gate")
    gate.add_argument(
        "--matrix",
        action="store_true",
        help="run 320/426 px x upscaling off/2x per level, with PASS/FAIL (exit 1 on FAIL)",
    )
    gate.add_argument(
        "--levels",
        type=parse_levels,
        metavar="S.K,...",
        help="levels of --matrix (default: the 14 finished ones, 0.0-5.1)",
    )
    gate.add_argument("--max-mean-ms", type=float, help=f"default {MAX_MEAN_MS:g}")
    gate.add_argument("--max-p99-ms", type=float, help=f"default {MAX_P99_MS:g}")
    args = parser.parse_args(argv)
    single = (args.section, args.sublevel, args.sprite_scale, args.widescreen)
    matrix_only = (args.levels, args.max_mean_ms, args.max_p99_ms)
    if args.matrix and any(value is not None for value in single):
        parser.error("--matrix sets the level, width and scale itself (use --levels)")
    if not args.matrix and any(value is not None for value in matrix_only):
        parser.error("--levels, --max-mean-ms and --max-p99-ms need --matrix")
    args.section = args.section or 0
    args.sublevel = args.sublevel or 0
    args.sprite_scale = args.sprite_scale or "none"
    if args.ticks < 1:
        parser.error("--ticks must be at least 1")

    root = Path(args.game_dir).expanduser() if args.game_dir else None
    manifest = check_install(root) if root is not None and root.is_dir() else None
    if manifest is None or not manifest.ok:
        print(
            "bench_play: no game folder (pass game_dir or set LOMAX_GAME_DIR)",
            file=sys.stderr,
        )
        return 2
    if args.json and is_inside_tree(Path(args.json).expanduser(), manifest.root):
        print(
            "bench_play: --json must not be written inside the game folder",
            file=sys.stderr,
        )
        return 2
    if args.matrix:
        max_mean = MAX_MEAN_MS if args.max_mean_ms is None else args.max_mean_ms
        max_p99 = MAX_P99_MS if args.max_p99_ms is None else args.max_p99_ms
        report = run_matrix(
            expand_matrix(args.levels or parse_levels(DONE_LEVELS)),
            lambda cell: _run_cell(manifest.root, cell, args.ticks),
            max_mean,
            max_p99,
            emit=lambda line: print(line, flush=True),
        )
        report["ticks"] = args.ticks
        if args.json:
            Path(args.json).expanduser().write_text(
                json.dumps(report, indent=2) + "\n", "utf-8"
            )
        return 0 if all(row["verdict"] == "PASS" for row in report["rows"]) else 1
    resolved = _resolve_section_arg(manifest.root, args)
    if resolved is None:
        return 2
    try:
        world_path = resolve_world(manifest, resolved.world)
    except LookupError as exc:
        print(f"bench_play: {exc}", file=sys.stderr)
        return 2
    if not _planes_present(world_path, resolved):
        return 2

    perf = PerfClock(keep=True)
    k = 1 if args.sprite_scale == "none" else int(args.sprite_scale)
    view_w = args.widescreen if args.widescreen is not None else VIEWPORT_WIDTH
    window = _open_window(k, view_w)
    if window is not None:
        window.perf = perf
    size = view_w * k * VIEWPORT_HEIGHT * k * 2
    pixels = ctypes.create_string_buffer(size)

    def on_frame(_tick: int, frame) -> None:
        perf.lap("other")
        if window is not None:
            window.present(frame)
            window.poll_quit()  # drain the event queue
        else:
            ctypes.memmove(pixels, _frame_bytes(frame, size), size)
            perf.lap("convert")
        perf.end_frame()

    try:
        run_slice(
            manifest.root,
            worlds=(world_path.stem,),
            world_path=world_path,
            max_ticks=args.ticks,
            stop_on_end=False,
            playfield=resolved.playfield,
            backdrop_planes=resolved.backdrop,
            variant_key=variant_key(resolved.section, resolved.sublevel),
            on_frame=on_frame,
            entry=True,
            perf=perf,
            warm_up=True,
            sprite_scale=k,
            view_w=view_w,
        )
    finally:
        if window is not None:
            window.close()

    result = summarise(perf.frames, WARMUP_FRAMES)
    result.update(section=args.section, sublevel=args.sublevel, sdl=window is not None)
    print(format_table(result))
    frame_ms = result["phases_ms"]["frame"]
    print(
        f"sprite scale {k}: frame mean {frame_ms['mean']:.2f} ms, p99 {frame_ms['p99']:.2f} ms"
    )
    if window is None:
        print("present: SDL2 not available, upload/flip not measured")
    if args.json:
        Path(args.json).expanduser().write_text(
            json.dumps(result, indent=2) + "\n", "utf-8"
        )
    return 0


if __name__ == "__main__":
    sys.exit(main())
