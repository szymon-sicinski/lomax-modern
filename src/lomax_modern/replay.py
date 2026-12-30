"""The ``replay`` command: play a ``DEMOS`` recording through the engine, headless.

The recording format and reader are :mod:`lomax_modern.engine.demo`.  The output is
integers about the run; the game folder is only read.  ``DEMOS/`` is optional.
"""

from __future__ import annotations

import argparse
import logging
import os
import re
import sys
from dataclasses import dataclass
from pathlib import Path

from . import gif
from .art import ArtError, refuse_into_game_folder
from .engine.backdrop_geom import variant_key
from .engine.demo import (
    DemoError,
    Recording,
    demo_script,
    find_recordings,
    parse_recording,
)
from .engine.level import load_level
from .engine.render import render_tiles
from .engine.sections import ResolvedLevel, resolve_level
from .engine.state import GameState, _feet, new_game_state
from .exe_tables import ExeLayoutError, read_section_table
from .install import _child, is_inside_tree
from .presenter import image_from_frame, image_to_rgba
from .wld import WLDError

log = logging.getLogger("lomax_modern.replay")

NO_DEMOS = "no DEMOS folder in this install (recordings are optional)"

#: Weapon selection of the original's demo playlist, by (section, sub-level) (§2.70.f).
#: A recording of a level that is not in the list keeps the engine's default.
PLAYLIST_SELECTION = {
    (10, 0): 1,
    (2, 1): 0,
    (11, 0): 1,
    (3, 0): 0,
    (14, 0): 1,
    (5, 0): 1,
    (7, 0): 1,
    (16, 0): 1,
}

_NAME = re.compile(r"DEMO(\d\d)N(\d)(\.DAT)?", re.IGNORECASE)
TICKS_PER_SECOND = 60
#: The GIF keeps at most this many frames, at least this many ticks apart.
GIF_MAX_FRAMES = 300
GIF_MIN_STEP = 6


class ReplayError(ValueError):
    """The request cannot be run as asked (exit code 2)."""


@dataclass(frozen=True)
class ReplaySummary:
    ticks: int  # ticks run
    alive_until: int  # the last tick the hero was alive
    furthest_x: int  # largest x of the feet while alive
    final: tuple[int, int]  # feet at the last tick alive
    result: str  # "died", "level complete" or "alive at the end"

    def format(self, plane: int) -> str:
        return "\n".join(
            (
                f"ticks run: {self.ticks}",
                f"alive until tick: {self.alive_until}",
                f"furthest x: {self.furthest_x}",
                f"final: x {self.final[0]} y {self.final[1]} plane {plane}",
                f"result: {self.result}",
            )
        )


def resolve_recording(game_dir: Path, demo: str) -> Path:
    """``demo`` as a name in the install's ``DEMOS/`` (``.DAT`` optional) or as a file path."""
    wanted = demo.upper()
    if not wanted.endswith(".DAT"):
        wanted += ".DAT"
    for path in find_recordings(game_dir):
        if path.name.upper() == wanted:
            return path
    direct = Path(demo).expanduser()
    if direct.is_file():
        return direct
    if _child(game_dir, "DEMOS") is None:
        raise ReplayError(NO_DEMOS)
    raise ReplayError(f"no recording {demo!r} in DEMOS/ (see --list)")


def level_of(name: str) -> tuple[int, int]:
    """``(section, sub-level)`` from a ``DEMOxxNy`` file name (§2.10.b)."""
    match = _NAME.fullmatch(name)
    if match is None or int(match[1]) == 0 or int(match[2]) == 0:
        raise ReplayError(f"{name}: not a DEMOxxNy name; pass --section (and --sublevel)")
    return int(match[1]) - 1, int(match[2]) - 1


def replay(
    state: GameState, recording: Recording, max_ticks: int, on_tick=None
) -> ReplaySummary:
    """Run ``recording`` on a fresh ``state`` until ``max_ticks``, death or the level's end.

    ``on_tick(tick_number)`` is called after each tick.
    """
    script = demo_script(recording)
    final = _feet(state.player)
    furthest = final[0]
    ticks = alive = 0
    result = "alive at the end"
    for tick in range(max_ticks):
        state.tick(script(tick, state))
        state.sounds.clear()
        ticks += 1
        if on_tick is not None:
            on_tick(ticks)
        if state.death_timer > 0:  # the original's demo ends here (§2.70.f)
            result = "died"
            break
        alive = ticks
        final = _feet(state.player)
        furthest = max(furthest, final[0])
        if state.level_over:
            result = "level complete"
            break
    return ReplaySummary(ticks, alive, int(furthest), (int(final[0]), int(final[1])), result)


def _load_state(root: Path, resolved: ResolvedLevel) -> GameState:
    worlds = _child(root, "WORLDS") or root / "WORLDS"
    level = load_level(
        _child(worlds, resolved.world_file) or worlds / resolved.world_file,
        playfield=resolved.playfield,
        backdrop_planes=resolved.backdrop,
        variant_key=variant_key(resolved.section, resolved.sublevel),
    )
    # A demo is a fresh start (the trapdoor entry), for a sub-level above 0 too (§2.70.f).
    state = new_game_state(level, entry=True)
    key = (resolved.section, resolved.sublevel)
    state.weapon_select = PLAYLIST_SELECTION.get(key, state.weapon_select)
    return state


def _check_gif(out: Path, root: Path) -> None:
    if is_inside_tree(out, root):
        raise ReplayError("--gif must not be written inside the game folder")
    try:
        refuse_into_game_folder(out.parent)
    except ArtError as exc:
        raise ReplayError(str(exc)) from exc


def _replay_command(args: argparse.Namespace, root: Path) -> None:
    if args.sublevel is not None and args.section is None:
        raise ReplayError("--sublevel needs --section")
    path = resolve_recording(root, args.demo)
    if args.section is None:
        section, sublevel = level_of(path.name)
    else:
        section, sublevel = args.section, args.sublevel or 0
    out = Path(args.gif).expanduser() if args.gif else None
    if out is not None:
        _check_gif(out, root)
    try:
        recording = parse_recording(path.read_bytes())
        exe = _child(root, "LOMAX.EXE")
        if exe is None:
            raise ReplayError("LOMAX.EXE not found in the game folder")
        resolved = resolve_level(read_section_table(exe), section, sublevel)
    except (DemoError, ExeLayoutError, IndexError) as exc:
        raise ReplayError(str(exc)) from exc
    state = _load_state(root, resolved)

    max_ticks = recording.ticks
    if args.max_ticks is not None:
        max_ticks = args.max_ticks
    elif args.seconds is not None:
        max_ticks = args.seconds * TICKS_PER_SECOND

    step = max(GIF_MIN_STEP, -(-max_ticks // GIF_MAX_FRAMES))
    frames: list[bytes] = []
    size = [0, 0]

    def capture(tick: int) -> None:
        if tick % step == 0:
            image = image_from_frame(render_tiles(state.level, state))
            size[:] = image.width, image.height
            frames.append(image_to_rgba(image))

    summary = replay(state, recording, max_ticks, capture if out is not None else None)
    log.info(
        "replay %s: %d ticks, alive until %d, %s",
        path.name,
        summary.ticks,
        summary.alive_until,
        summary.result,
    )
    print(f"demo: {path.name} ({recording.ticks} ticks recorded)")
    print(
        f"level: section {resolved.section} sub-level {resolved.sublevel} = "
        f"{resolved.world}, playfield plane {resolved.playfield}"
    )
    print(summary.format(resolved.playfield))
    if out is None:
        return
    if not frames:
        raise ReplayError(f"no GIF: the run is shorter than {step} ticks")
    gif.write(out, size[0], size[1], frames, fps=TICKS_PER_SECOND / step)
    print(f"gif written: {out} ({len(frames)} frames)")


def _diag(line: str) -> None:
    """A diagnostic line: into the run log and onto stderr, as ``cli``'s."""
    log.error("%s", line)
    print(line, file=sys.stderr)


def run(args: argparse.Namespace) -> int:
    game_dir = args.game_dir or os.environ.get("LOMAX_GAME_DIR")
    if not game_dir:
        _diag("error: pass GAME_DIR or set LOMAX_GAME_DIR to a Lomax installation")
        return 2
    root = Path(game_dir)
    if not root.is_dir():
        _diag(f"error: not a directory: {game_dir}")
        return 2
    try:
        if args.list:
            found = find_recordings(root)
            if not found:
                empty = _child(root, "DEMOS") is not None
                print("no recordings in DEMOS/" if empty else NO_DEMOS)
            for path in found:
                print(path.name)
        else:
            _replay_command(args, root)
    except ReplayError as exc:
        _diag(f"error: {exc}")
        return 2
    except (WLDError, OSError, ValueError) as exc:
        _diag(f"error: {exc}")
        return 1
    return 0


def _positive(text: str) -> int:
    value = int(text)
    if value < 1:
        raise argparse.ArgumentTypeError(f"must be 1 or more, got {value}")
    return value


def add_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument(
        "game_dir", nargs="?", default=None, help="game folder (default: $LOMAX_GAME_DIR)"
    )
    what = parser.add_mutually_exclusive_group(required=True)
    what.add_argument(
        "--demo", metavar="NAME|PATH", help="a name in DEMOS/ (DEMO04N1) or a recording file"
    )
    what.add_argument("--list", action="store_true", help="print the recordings in DEMOS/")
    length = parser.add_mutually_exclusive_group()
    length.add_argument(
        "--seconds", type=_positive, metavar="N", help="run N*60 ticks (default: all recorded)"
    )
    length.add_argument("--max-ticks", type=_positive, metavar="N", help="run at most N ticks")
    parser.add_argument(
        "--section", type=int, metavar="N", help="level, when the file name does not give it"
    )
    parser.add_argument("--sublevel", type=int, metavar="N", help="with --section (default: 0)")
    parser.add_argument("--gif", metavar="PATH", help="also write the run as a GIF (e.g. in /tmp)")
