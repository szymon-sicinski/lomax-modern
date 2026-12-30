"""Traversal tapes (roadmap 62 §5, gate G3): play our own key words through ``GameState.tick``.

A tape is a JSON file of integers and names, never game data::

    {"format": "lomax-tape", "version": 1,
     "level": "0.0",                        # section.sublevel, or WORLD:PLANE
     "enemies": false,                      # optional, default true
     "start": {"kind": "entry"},            # or "walk-in", or a recorded save
     "keys": [[2, 40], [6, 12]],            # [key word, ticks held], run-length encoded
     "assert": {"within": 52, "plane": 0, "x": [300, 340], "y": [40, 48],
                "level_end": true, "never_died": true}}

``x``/``y`` are the hero's feet in level pixels, ranges inclusive.  The tape passes on the first
tick where every given goal holds.

**No teleport.**  A tape cannot place the hero.  ``entry`` is the trapdoor entry with control at
tick 0 (the start of ``solve`` witnesses), ``walk-in`` the arrival by an ``Exit``.  A save is the
keys that lead there from one of those two, ``{"kind": "save", "from": "entry", "keys": [...],
"at": [x, y, plane]}``: the runner replays them and refuses the tape when the hero does not end
at ``at``.

Run files or folders with ``python -m lomax_modern.engine.tape PATH... [--game-dir DIR]``.
The same command runs and lists the recordings of ``play --record-tape``
(:mod:`~lomax_modern.engine.recording`, ``docs/recordings.md``); with no ``PATH`` it takes the
recordings folder.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from dataclasses import dataclass
from pathlib import Path

from ..exe_tables import ExeLayoutError, read_section_table
from ..install import _child
from ..wld import WLDError
from .backdrop_geom import variant_key
from .entities import Input
from .level import Level, load_level
from .sections import resolve_level
from .sequence import begin_walk_in
from .solve import SolveResult, fresh_state, input_to_names, names_to_input, solve
from .state import GameState, _feet

FORMAT = "lomax-tape"
VERSION = 1
#: Bit ``i`` of a key word is ``KEY_NAMES[i]``.  Part of the file format: only append.
KEY_NAMES = (
    "left",
    "right",
    "jump",
    "down",
    "throw",
    "up",
    "run",
    "spare",
    "select",
    "weapon",
)
#: Longest key list a tape may hold (over 55 minutes at 60 Hz).
MAX_TICKS = 200_000
ENTRY_KINDS = ("entry", "walk-in")


class TapeError(ValueError):
    """A tape that cannot be run: malformed, unknown level, or a start the runner refuses."""


@dataclass(frozen=True)
class Start:
    kind: str = "entry"  # "entry", "walk-in" or "save"
    #: A save only: how its own keys start, the keys, and the ``(x, y, plane)`` they end at.
    origin: str = "entry"
    keys: tuple[int, ...] = ()
    at: tuple[int, int, int] | None = None


@dataclass(frozen=True)
class Goal:
    within: int
    plane: int | None = None
    x: tuple[int, int] | None = None
    y: tuple[int, int] | None = None
    level_end: bool = False
    never_died: bool = False


@dataclass(frozen=True)
class Tape:
    level: str
    keys: tuple[int, ...]  # one word per tick
    goal: Goal
    start: Start = Start()
    enemies: bool = True


@dataclass(frozen=True)
class TapeResult:
    passed: bool
    #: Ticks played; the tick that met the goal when ``passed``.
    ticks: int
    x: int
    y: int
    plane: int
    #: The first tick that failed (``None`` when passed).
    failed_tick: int | None = None
    reason: str = ""


# --- key words ------------------------------------------------------------------------------


def word_from_names(names: list[str]) -> int:
    unknown = sorted(set(names) - set(KEY_NAMES))
    if unknown:
        raise TapeError(f"unknown key(s) {unknown}")
    return sum(1 << KEY_NAMES.index(n) for n in set(names))


def input_from_word(word: int) -> Input:
    return names_to_input([n for i, n in enumerate(KEY_NAMES) if word >> i & 1])


def rle_encode(words: tuple[int, ...] | list[int]) -> list[list[int]]:
    runs: list[list[int]] = []
    for word in words:
        if runs and runs[-1][0] == word:
            runs[-1][1] += 1
        else:
            runs.append([word, 1])
    return runs


def rle_decode(runs: object, where: str = "keys") -> tuple[int, ...]:
    if not isinstance(runs, list):
        raise TapeError(f"{where}: expected a list of [word, ticks] pairs")
    words: list[int] = []
    for i, run in enumerate(runs):
        if not isinstance(run, list) or len(run) != 2 or not all(map(_is_int, run)):
            raise TapeError(f"{where}[{i}]: expected [word, ticks] as two integers")
        word, count = run
        if not 0 <= word < 1 << len(KEY_NAMES):
            raise TapeError(
                f"{where}[{i}]: key word {word} is outside 0..{(1 << len(KEY_NAMES)) - 1}"
            )
        if count < 1 or len(words) + count > MAX_TICKS:
            raise TapeError(
                f"{where}[{i}]: ticks must be >= 1 and at most {MAX_TICKS} in all"
            )
        words.extend([word] * count)
    return tuple(words)


# --- the file format ------------------------------------------------------------------------


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _object(value: object, where: str, required: tuple[str, ...], optional=()) -> dict:
    if not isinstance(value, dict):
        raise TapeError(f"{where}: expected a JSON object")
    missing = [k for k in required if k not in value]
    if missing:
        raise TapeError(f"{where}: missing {missing}")
    unknown = sorted(set(value) - set(required) - set(optional))
    if unknown:
        raise TapeError(f"{where}: unknown field(s) {unknown}")
    return value


def _flag(data: dict, name: str, default: bool, where: str) -> bool:
    value = data.get(name, default)
    if not isinstance(value, bool):
        raise TapeError(f"{where}.{name}: expected true or false")
    return value


def _range(data: dict, name: str) -> tuple[int, int] | None:
    if name not in data:
        return None
    value = data[name]
    if (
        not isinstance(value, list)
        or len(value) != 2
        or not all(map(_is_int, value))
        or value[0] > value[1]
    ):
        raise TapeError(f"assert.{name}: expected [low, high] integers")
    return value[0], value[1]


def _parse_start(value: object) -> Start:
    kind = value.get("kind") if isinstance(value, dict) else None
    if kind in ENTRY_KINDS:
        extra = sorted(set(value) - {"kind"})
        if extra:
            raise TapeError(f"start: refused {extra}: a tape cannot place the hero")
        return Start(kind)
    if kind != "save":
        raise TapeError(
            f"start: refused kind {kind!r}: a tape starts at a level entry "
            f"({' or '.join(ENTRY_KINDS)}) or a recorded save"
        )
    data = _object(value, "start", ("kind", "from", "keys", "at"))
    if data["from"] not in ENTRY_KINDS:
        raise TapeError(f"start.from: expected one of {list(ENTRY_KINDS)}")
    at = data["at"]
    if not isinstance(at, list) or len(at) != 3 or not all(map(_is_int, at)):
        raise TapeError("start.at: expected [x, y, plane] integers")
    return Start(
        "save", data["from"], rle_decode(data["keys"], "start.keys"), tuple(at)
    )


def parse_tape(text: str) -> Tape:
    """The :class:`Tape` of a JSON text; :class:`TapeError` names what is wrong."""
    try:
        data = json.loads(text)
    except (json.JSONDecodeError, RecursionError) as exc:
        raise TapeError(f"not valid JSON: {exc}") from exc
    data = _object(
        data,
        "tape",
        ("format", "version", "level", "start", "keys", "assert"),
        ("enemies",),
    )
    if data["format"] != FORMAT or data["version"] != VERSION:
        raise TapeError(f"tape: expected format {FORMAT!r} version {VERSION}")
    if not isinstance(data["level"], str):
        raise TapeError('tape.level: expected a string such as "0.0"')
    goals = _object(
        data["assert"],
        "assert",
        ("within",),
        ("plane", "x", "y", "level_end", "never_died"),
    )
    if not _is_int(goals["within"]) or goals["within"] < 1:
        raise TapeError("assert.within: expected a tick count >= 1")
    if "plane" in goals and not _is_int(goals["plane"]):
        raise TapeError("assert.plane: expected an integer")
    goal = Goal(
        within=goals["within"],
        plane=goals.get("plane"),
        x=_range(goals, "x"),
        y=_range(goals, "y"),
        level_end=_flag(goals, "level_end", False, "assert"),
        never_died=_flag(goals, "never_died", False, "assert"),
    )
    if goal.plane is None and goal.x is None and goal.y is None and not goal.level_end:
        raise TapeError("assert: give at least one goal: plane, x, y or level_end")
    keys = rle_decode(data["keys"])
    if not keys:
        raise TapeError("keys: the tape holds no tick")
    return Tape(
        level=data["level"],
        keys=keys,
        goal=goal,
        start=_parse_start(data["start"]),
        enemies=_flag(data, "enemies", True, "tape"),
    )


def dump_tape(tape: Tape) -> str:
    start: dict = {"kind": tape.start.kind}
    if tape.start.kind == "save":
        start |= {
            "from": tape.start.origin,
            "keys": rle_encode(tape.start.keys),
            "at": list(tape.start.at or ()),
        }
    goal = tape.goal
    goals: dict = {"within": goal.within}
    if goal.plane is not None:
        goals["plane"] = goal.plane
    for name in ("x", "y"):
        if (value := getattr(goal, name)) is not None:
            goals[name] = list(value)
    goals |= {name: True for name in ("level_end", "never_died") if getattr(goal, name)}
    data = {
        "format": FORMAT,
        "version": VERSION,
        "level": tape.level,
        "enemies": tape.enemies,
        "start": start,
        "keys": rle_encode(tape.keys),
        "assert": goals,
    }
    return json.dumps(data, separators=(",", ":")) + "\n"


# --- running --------------------------------------------------------------------------------


def _where(state: GameState) -> tuple[int, int, int]:
    x, y = _feet(state.player)
    plane = state.player.plane
    return x, y, state.level.playfield if plane is None else plane


def _died(state: GameState, lives: int) -> bool:
    return state.lives < lives or state.death_timer > 0 or state.game_over


def _entry_state(level: Level, kind: str, enemies: bool) -> GameState:
    if level.spawn is None:
        raise TapeError("start: the level has no Start placement, so it has no entry")
    if kind == "entry":
        return fresh_state(level, enemies=enemies, entry=True)
    state = fresh_state(level, enemies=enemies)
    begin_walk_in(state)
    return state


def _tick(state: GameState, word: int) -> None:
    state.tick(input_from_word(word))
    state.sounds.clear()  # output only


def _start_state(level: Level, start: Start, enemies: bool) -> GameState:
    if start.kind != "save":
        return _entry_state(level, start.kind, enemies)
    state = _entry_state(level, start.origin, enemies)
    for word in start.keys:
        _tick(state, word)
        if state.complete or state.game_over:
            raise TapeError(
                "start: the recorded save runs past the end of the level or game"
            )
    if _where(state) != start.at:
        raise TapeError(
            f"start: refused: the save records (x, y, plane) = {start.at}, "
            f"its keys end at {_where(state)}"
        )
    return state


def record_save(
    level: Level, keys: tuple[int, ...], *, origin: str = "entry", enemies: bool = True
) -> Start:
    """The save :class:`Start` reached by playing ``keys`` from the ``origin`` entry."""
    state = _entry_state(level, origin, enemies)
    for word in keys:
        _tick(state, word)
    return Start("save", origin, tuple(keys), _where(state))


def _missed(state: GameState, goal: Goal) -> str:
    """The goals that do not hold now, ``""`` when all do."""
    x, y, plane = _where(state)
    missed = []
    if goal.plane is not None and plane != goal.plane:
        missed.append(f"plane {plane} != {goal.plane}")
    for name, value, bounds in (("x", x, goal.x), ("y", y, goal.y)):
        if bounds is not None and not bounds[0] <= value <= bounds[1]:
            missed.append(f"{name} {value} not in {bounds[0]}..{bounds[1]}")
    if goal.level_end and not state.complete:
        missed.append("level_end not reached")
    return ", ".join(missed)


def run_tape(tape: Tape, level: Level) -> TapeResult:
    """Play ``tape`` on ``level``; :class:`TapeError` when its start is refused.

    At most ``within`` ticks of the tape's own keys run: nothing is held for it afterwards.
    """
    state = _start_state(level, tape.start, tape.enemies)
    goal, lives, tick = tape.goal, state.lives, 0

    def result(reason: str = "") -> TapeResult:
        x, y, plane = _where(state)
        return TapeResult(
            not reason, tick, x, y, plane, tick if reason else None, reason
        )

    if not _missed(state, goal):
        return result(
            "the goal already holds at the start, so the tape would cross nothing"
        )
    for word in tape.keys[: goal.within]:
        _tick(state, word)
        tick += 1
        if goal.never_died and _died(state, lives):
            return result("the hero died")
        missed = _missed(state, goal)
        if not missed:
            return result()
        if state.game_over:
            return result(f"game over; {missed}")
        if state.level_over:
            return result(f"the level ended; {missed}")
    if tick < goal.within:
        return result(f"the keys ended before within = {goal.within}; {missed}")
    return result(f"not reached within {goal.within} ticks; {missed}")


# --- the solve adapter ----------------------------------------------------------------------


def _exit_tape(level_id: str, names: list[list[str]], enemies: bool) -> Tape:
    keys = tuple(word_from_names(held) for held in names)
    if not keys:
        raise TapeError("the witness holds no tick")
    goal = Goal(within=len(keys), level_end=True, never_died=True)
    return Tape(level=level_id, keys=keys, goal=goal, enemies=enemies)


def tape_from_solve(level_id: str, result: SolveResult) -> Tape:
    """The tape of a route ``solve`` found with ``entry=True`` (and ``skip_entry``, the default)."""
    if not result.found:
        raise TapeError(f"solve found no route: {result.cause}")
    return _exit_tape(level_id, result.inputs, result.enemies)


def solve_tape(level: Level, level_id: str, **limits) -> Tape:
    """Search an ``Exit``/``Finish`` route from the entry, enemies off, and return its tape.

    ``limits`` go to :func:`~lomax_modern.engine.solve.solve` (``node_limit``, ``time_limit``, ...).
    """
    return tape_from_solve(level_id, solve(level, enemies=False, entry=True, **limits))


def tape_from_witness(level_id: str, text: str, *, enemies: bool = False) -> Tape:
    """The tape of a ``solve --out`` witness file recorded with the entry skipped.

    The file does not say whether enemies were on: pass what ``solve --enemies`` was given.
    """
    from .run import parse_witness

    mode, ticks = parse_witness(text)
    if mode == "entry":
        raise TapeError(
            "the witness includes the entry; solve with --skip-entry (the default)"
        )
    return _exit_tape(level_id, [input_to_names(t) for t in ticks], enemies)


# --- levels and the command -----------------------------------------------------------------


def load_tape_level(game_dir: str | Path, level_id: str) -> Level:
    """Load ``"S.K"`` (through ``LOMAX.EXE``'s section table) or ``"WORLD:PLANE"``; read-only."""
    root = Path(game_dir)
    worlds = _child(root, "WORLDS") or root / "WORLDS"
    name, colon, plane = level_id.partition(":")
    section, dot, sublevel = level_id.partition(".")
    try:
        if colon and plane.isdecimal() and name.isalnum():
            path = _child(worlds, f"{name}.WLD") or worlds / f"{name}.WLD"
            return load_level(path, playfield=int(plane))
        if dot and section.isdecimal() and sublevel.isdecimal():
            table = read_section_table(_child(root, "LOMAX.EXE") or root / "LOMAX.EXE")
            found = resolve_level(table, int(section), int(sublevel))
            return load_level(
                _child(worlds, found.world_file) or worlds / found.world_file,
                playfield=found.playfield,
                backdrop_planes=found.backdrop,
                variant_key=variant_key(found.section, found.sublevel),
            )
    except (OSError, ValueError, IndexError, ExeLayoutError, WLDError) as exc:
        raise TapeError(f"level {level_id}: {exc.__class__.__name__}: {exc}") from exc
    raise TapeError(f'level {level_id!r}: expected "section.sublevel" or "WORLD:plane"')


def tape_files(paths: list[str]) -> list[Path]:
    """The files named, a folder standing for its ``*.json`` files (not its subfolders)."""
    files: list[Path] = []
    for path in map(Path, paths):
        found = sorted(path.glob("*.json")) if path.is_dir() else [path]
        if not found:
            raise TapeError(f"no *.json tape in {path}")
        files.extend(found)
    return files


def run_files(files: list[Path], game_dir: str | Path) -> tuple[str, int]:
    """Run each file; ``(table, exit code)``: 0 all passed, 1 a tape failed, 2 one cannot run."""
    from . import recording  # it imports this module

    levels: dict[str, Level] = {}
    rows = [("tape", "level", "result", "ticks", "x", "y", "plane", "detail")]
    code = 0
    for path in files:
        level_id = "-"
        try:
            text = path.read_text(encoding="utf-8")
            if recording.is_recording(text):
                data = recording.parse_recording(text)
                level_id = data["level"]
                # A fresh level each time, as the recorded run loaded its own.
                r = recording.replay(data, recording.load_recording_level(game_dir, data))
            else:
                tape = parse_tape(text)
                level_id = tape.level
                if level_id not in levels:
                    levels[level_id] = load_tape_level(game_dir, level_id)
                r = run_tape(tape, levels[level_id])
        except (OSError, UnicodeError, TapeError) as exc:
            rows.append((path.name, level_id, "ERROR", "-", "-", "-", "-", str(exc)))
            code = 2
            continue
        status = "pass" if r.passed else "FAIL"
        rows.append(
            (
                path.name,
                level_id,
                status,
                str(r.ticks),
                str(r.x),
                str(r.y),
                str(r.plane),
                r.reason,
            )
        )
        code = max(code, 0 if r.passed else 1)
    widths = [max(len(row[i]) for row in rows) for i in range(len(rows[0]) - 1)]
    lines = [
        "  ".join([*(c.ljust(w) for c, w in zip(row, widths)), row[-1]]).rstrip()
        for row in rows
    ]
    passed = sum(row[2] == "pass" for row in rows[1:])
    return "\n".join([*lines, f"{passed}/{len(files)} tapes passed"]), code


def list_table(files: list[Path]) -> str:
    """One row per file: what it is, without running it."""
    from . import recording

    rows = [("file", "level", "kind", "outcome", "ticks", "build")]
    for path in files:
        try:
            text = path.read_text(encoding="utf-8")
            if recording.is_recording(text):
                data = recording.parse_recording(text)
                build = str(data.get("build", {}).get("commit", "unknown"))
                ticks = str(len(data["hero"]))
                rows.append((path.name, data["level"], "recording", data["outcome"], ticks, build))
            else:
                tape = parse_tape(text)
                rows.append((path.name, tape.level, "tape", "-", str(len(tape.keys)), "-"))
        except (OSError, UnicodeError, ValueError) as exc:
            rows.append((path.name, "-", "ERROR", "-", "-", str(exc)))
    widths = [max(len(row[i]) for row in rows) for i in range(len(rows[0]) - 1)]
    return "\n".join(
        "  ".join([*(c.ljust(w) for c, w in zip(row, widths)), row[-1]]).rstrip() for row in rows
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m lomax_modern.engine.tape",
        description="Run tapes and recordings, print a table (read-only on the game folder).",
    )
    parser.add_argument(
        "paths",
        nargs="*",
        metavar="PATH",
        help="tape or recording file, or folder of *.json (default: the recordings folder)",
    )
    parser.add_argument(
        "--list", action="store_true", help="list the files without running them"
    )
    parser.add_argument(
        "--game-dir", help="Lomax installation (default: $LOMAX_GAME_DIR)"
    )
    args = parser.parse_args(argv)
    paths = args.paths
    if not paths:
        from .recording import recordings_dir

        folder = recordings_dir()
        if folder is None or not any(folder.glob("*.json")):
            print(f"no recordings in {folder}")
            return 0 if args.list else 2
        paths = [str(folder)]
    if args.list:
        try:
            print(list_table(tape_files(paths)))
        except ValueError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
        return 0
    game_dir = args.game_dir or os.environ.get("LOMAX_GAME_DIR")
    if not game_dir or not Path(game_dir).is_dir():
        print(
            "error: pass --game-dir or set LOMAX_GAME_DIR to a Lomax folder",
            file=sys.stderr,
        )
        return 2
    try:
        files = tape_files(paths)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    table, code = run_files(files, game_dir)
    print(table)
    return code


if __name__ == "__main__":
    # Through the imported module: ``recording`` raises its TapeError, not ``__main__``'s.
    from lomax_modern.engine.tape import main as _main  # noqa: PLW0406

    raise SystemExit(_main())
