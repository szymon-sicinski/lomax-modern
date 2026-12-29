"""Headless frame-time benchmark of the level map's loop on a real installation (read-only).

Runs ``run_map`` without pacing or music, with the miniature gliding about, and presents through
SDL's dummy video driver.  Prints ms per frame for each view width and sprite scale.  The output
holds timings only, no game data.
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from lomax_modern.engine import mapscreen_loop as loop
from lomax_modern.engine import progress as rules
from lomax_modern.engine.entry import FADE_TICKS
from lomax_modern.input import SDLK_LEFT, SDLK_RIGHT
from lomax_modern.sdl_window import Window

VIEW_H = 240
#: One RIGHT or LEFT every this many frames: part of the run glides, part stands still.
PRESS_EVERY = 90


class _NoWait:
    def wait(self) -> None:
        pass


class _Timed:
    """``run_map``'s window: injects the keys and times each frame from poll to present."""

    close_requested = esc_pressed = False
    focus_events: tuple = ()

    def __init__(self, window: Window, frames: int) -> None:
        self.window, self.frames = window, frames
        self.polls = 0
        self.ms: dict[str, list[float]] = {"draw": [], "present": [], "frame": []}

    def set_source_size(self, size) -> None:
        self.window.set_source_size(size)

    def poll_input(self):
        self.window.poll_input()
        self.polls += 1
        self.close_requested = self.polls > self.frames
        pressed = frozenset()
        if self.polls % PRESS_EVERY == 0:
            # five steps left from the last section, then five right, and again
            left = (self.polls // PRESS_EVERY - 1) % 10 < 5
            pressed = frozenset({SDLK_LEFT if left else SDLK_RIGHT})
        self.started = time.perf_counter()
        return pressed, pressed, False

    def present(self, frame) -> None:
        drawn = time.perf_counter()
        self.window.present(frame)
        done = time.perf_counter()
        self.ms["draw"].append((drawn - self.started) * 1000)
        self.ms["present"].append((done - drawn) * 1000)
        self.ms["frame"].append((done - self.started) * 1000)


def _row(name: str, values: list[float]) -> str:
    ordered = sorted(values)
    p99 = ordered[min(len(ordered) - 1, int(len(ordered) * 0.99))]
    return (
        f"  {name:<9}{sum(ordered) / len(ordered):>7.2f}{ordered[len(ordered) // 2]:>7.2f}"
        f"{p99:>7.2f}{ordered[-1]:>7.2f}"
    )


def bench(game_dir: str, view_w: int, scale: int, frames: int) -> None:
    started = time.perf_counter()
    assets = loop.load_map_assets(game_dir, view_w)
    load_ms = (time.perf_counter() - started) * 1000
    source = (view_w * scale, VIEW_H * scale)
    window = Window(source, (max(1280, source[0]), max(960, source[1])))
    timed = _Timed(window, frames)
    try:
        loop.run_map(
            timed,
            assets,
            rules.Progress(furthest=5),
            rules.MapEvent(rules.Outcome.START),
            sprite_scale=scale,
            pacer=_NoWait(),
        )
    finally:
        window.close()
    print(
        f"view {view_w}, sprite scale {scale}: {len(timed.ms['frame'])} frames, "
        f"assets loaded in {load_ms:.0f} ms"
    )
    print(f"  {'ms/frame':<9}{'mean':>7}{'p50':>7}{'p99':>7}{'max':>7}")
    for name in ("draw", "present", "frame"):
        print(_row(name, timed.ms[name][FADE_TICKS:]))
    print(_row("fade-in", timed.ms["frame"][:FADE_TICKS]))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("game_dir")
    parser.add_argument("--frames", type=int, default=900)
    parser.add_argument("--view-w", type=int, nargs="+", default=[320, 426])
    parser.add_argument("--sprite-scale", type=int, nargs="+", default=[1, 2, 4])
    args = parser.parse_args()
    if args.frames <= FADE_TICKS:
        parser.error(f"--frames must be more than the {FADE_TICKS} fade-in frames")
    os.environ["SDL_VIDEODRIVER"] = "dummy"  # never opens a real window
    for view_w in args.view_w:
        for scale in args.sprite_scale:
            bench(args.game_dir, view_w, scale, args.frames)


if __name__ == "__main__":
    main()
