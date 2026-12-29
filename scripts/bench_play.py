"""Headless frame-time benchmark of ``play``'s loop on a real level (read-only).

Runs the engine like ``play`` does (level entry, warm-up frame) without pacing or
audio and prints ms per frame for each phase.  With SDL2 the frame is also
presented through the dummy video driver; without it only the byte conversion is
timed.  The output holds timings only, no game data.
"""

from __future__ import annotations

import argparse
import ctypes
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from lomax_modern.cli import _planes_present, _resolve_section_arg, parse_widescreen
from lomax_modern.engine.backdrop_geom import variant_key
from lomax_modern.engine.render import VIEWPORT_HEIGHT, VIEWPORT_WIDTH
from lomax_modern.engine.run import run_slice
from lomax_modern.install import check_install, is_inside_tree, resolve_world
from lomax_modern.perf import FRAME_PHASES, PerfClock, summarise
from lomax_modern.sdl_window import SDL2Error, SDL2MissingError, Window, _frame_bytes

WARMUP_FRAMES = 120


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
    parser.add_argument("--section", type=int, default=0)
    parser.add_argument("--sublevel", type=int, default=0)
    parser.add_argument("--ticks", type=int, default=600)
    parser.add_argument(
        "--sprite-scale",
        choices=("none", "2", "4"),
        default="none",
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
    args = parser.parse_args(argv)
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
