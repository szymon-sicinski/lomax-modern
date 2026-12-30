"""E2E-1: record real play, one file per level attempt, and replay it as a test.

``play --record-tape`` hands a :class:`Recorder` to :func:`~lomax_modern.engine.run.run_slice`,
which gives it every tick's :class:`~.entities.Input` (keyboard and pad, after mapping).  A
recording is JSON holding integers, level/world names, flags and the build id: no game data, no
path, no user name.  :func:`replay` builds the same start state, plays the same words with the
enemies on and compares a per-tick check of the hero, a periodic check of the world, the deaths,
the completion tick and what the hero ends with.  The recorder only reads the state.

Format and workflow: ``docs/recordings.md``.
"""

from __future__ import annotations

import json
import logging
import os
import sys
import time
import zlib
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from .. import __version__
from .._console import user_data_dir
from ..exe_tables import ExeLayoutError, SectionTable
from ..install import _child
from ..runlog import commit_id, in_game_folder
from ..wld import WLDError
from .debug import DebugOptions
from .entities import Input
from .entry import fast_forward_entry
from .level import Level, load_level
from .sequence import begin_walk_in
from .state import IDLE_DEFAULT_SEED, GameState, new_game_state
from .tape import (
    KEY_NAMES,
    MAX_TICKS,
    TapeError,
    input_from_word,
    rle_decode,
    rle_encode,
)

log = logging.getLogger(__name__)

FORMAT = "lomax-recording"
VERSION = 1
#: A world check (enemies, camera, inventory) every this many ticks.
CHECK_EVERY = 60
#: ``entry`` = trapdoor, ``walk-in`` = arrival by an ``Exit`` (also a direct start of a later
#: sub-level), ``finish`` = the hand-over after a ``Finish``, ``plain`` = no entry.
ENTRY_KINDS = ("entry", "walk-in", "finish", "plain")
OUTCOMES = ("completed", "died", "quit")
ENV_DIR = "LOMAX_RECORDINGS_DIR"
BONUS_SECTION = 21
#: The sections whose last sub-level is a boss / end-of-world level (file-formats §2.34.b-c).
BOSS_SECTIONS = (5, 12, 17, 20)
_CARRIED_INTS = ("lives", "coins", "freed_lemmings", "bonus_cursor", "weapon_select", "flash_timer")
_CARRIED_FLAGS = ("bonus_flag", "helmet", "spare_helmet")


@dataclass(frozen=True)
class LevelStart:
    """Which level an attempt is on, how to load it and how it was entered."""

    level_id: str
    world: str
    playfield: int
    backdrop: tuple[int, ...] = ()
    variant: int | None = None
    kind: str = "entry"
    skip_entry: bool = False


# --- checks ---------------------------------------------------------------------------------


def _fixed(value: float) -> int:
    return round(value * 65536)


def _hero(state: GameState) -> tuple[int, ...]:
    p = state.player
    return (
        _fixed(p.x), _fixed(p.y), _fixed(p.vx), _fixed(p.vy),
        -1 if p.plane is None else p.plane,
        state.lives, state.coins, state.death_timer, state.hurt_timer,
    )  # fmt: skip


def hero_check(state: GameState) -> int:
    """16 bits of the hero's position, speed, plane, lives, coins and hurt/death timers."""
    return zlib.crc32(repr(_hero(state)).encode()) & 0xFFFF


def world_check(state: GameState) -> int:
    """32 bits of the hero, the camera, the inventory and the enemies.

    Only fields named here, so a new engine field does not break a committed recording.
    """
    values = (
        _hero(state),
        state.camera.cam_x, state.camera.cam_y,
        state.freed_lemmings, int(state.helmet), int(state.spare_helmet),
        state.weapon_select, tuple(state.weapon_counts), state.airship_hits,
        len(state.rebuilds),
        tuple((e.x16, e.y16) for e in state.entities.enemies),
    )  # fmt: skip
    return zlib.crc32(repr(values).encode())


def _carried(state: GameState) -> dict:
    data: dict = {name: getattr(state, name) for name in _CARRIED_INTS}
    data |= {name: bool(getattr(state, name)) for name in _CARRIED_FLAGS}
    data["weapon_counts"] = list(state.weapon_counts)
    return data


class Attempt:
    """One level attempt as it is played: what the recorder writes and the replay compares."""

    def __init__(self, state: GameState) -> None:
        self.carried = _carried(state)
        self.start_check = world_check(state)
        self.keys: list[int] = []
        self.hero: list[int] = []
        self.world: list[int] = []
        self.deaths: list[int] = []
        #: Ticks played when the level was completed, ``None`` before.
        self.completed_tick: int | None = None
        self.done = False
        self._dying = False
        self.state = state

    def tick(self, word: int, state: GameState) -> None:
        """Look at ``state`` after it ticked with ``word``; read-only."""
        self.state = state
        self.keys.append(word)
        ticks = len(self.keys)
        self.hero.append(hero_check(state))
        if ticks % CHECK_EVERY == 0:
            self.world.append(world_check(state))
        dying = state.death_timer > 0 or state.drowned
        if dying and not self._dying:
            self.deaths.append(ticks)
        self._dying = dying
        completed = state.bonus_end == "lift" if state.in_bonus else state.complete
        if completed and self.completed_tick is None:
            self.completed_tick = ticks
        if state.in_bonus:
            ended = bool(state.bonus_end)
        else:  # an Exit with a next sub-level is over at the swap, after the exit run
            ended = state.complete and (
                state.section_end or not state.has_next or state.advance_due
            )
        self.done = ended or state.game_over or ticks >= MAX_TICKS

    @property
    def outcome(self) -> str:
        if self.completed_tick is not None:
            return "completed"
        if self.state.game_over or self.state.bonus_end:  # a bonus lost to a pit or the clock
            return "died"
        return "quit"

    def summary(self) -> dict:
        """What the attempt came to: the replay must reproduce every entry."""
        state = self.state
        return {
            "outcome": self.outcome,
            "completed_tick": self.completed_tick,
            "deaths": self.deaths,
            "result": _carried(state),
            "end_check": world_check(state),
        }


# --- the recordings folder ------------------------------------------------------------------


def recordings_dir(
    env: Mapping[str, str] | None = None,
    platform_name: str | None = None,
    game_dirs: tuple[str | None, ...] = (),
) -> Path | None:
    """``LOMAX_RECORDINGS_DIR``, else ``<user_data_dir>/recordings``; ``None`` inside a game folder."""
    env = os.environ if env is None else env
    override = env.get(ENV_DIR)
    folder = (
        Path(override).expanduser()
        if override
        else user_data_dir(env, platform_name) / "recordings"
    )
    return None if in_game_folder(folder, game_dirs) else folder


class Recorder:
    """Writes one file per level attempt into ``folder``; a failed write never stops the game."""

    def __init__(
        self,
        folder: str | Path,
        *,
        view_w: int = 320,
        sprite_scale: int = 1,
        profile: str = "modern",
    ) -> None:
        self.folder = Path(folder)
        self.settings = {"view_w": view_w, "sprite_scale": sprite_scale, "profile": profile}
        self.build = {"version": __version__, "commit": commit_id()}
        #: The files written this session, oldest first.
        self.saved: list[Path] = []
        self._attempt: Attempt | None = None
        self._head: dict = {}

    @property
    def active(self) -> bool:
        """An attempt is being recorded now (the REC mark)."""
        return self._attempt is not None

    def begin(self, state: GameState, start: LevelStart) -> None:
        """A new attempt on the fresh ``state``, before its first tick."""
        self.close()
        self._head = {
            "format": FORMAT,
            "version": VERSION,
            "build": self.build,
            "platform": sys.platform,
            "level": start.level_id,
            "load": {
                "world": start.world,
                "playfield": start.playfield,
                "backdrop": list(start.backdrop),
                "variant": start.variant,
            },
            "entry": {"kind": start.kind, "skip_entry": start.skip_entry},
            "bonus": state.in_bonus,
            "has_next": state.has_next,
            "has_next_section": state.has_next_section,
            "debug": list(state.debug.names()),
            "seed": IDLE_DEFAULT_SEED,
            **self.settings,
        }
        self._head["view_w"] = state.requested_view_w
        self._attempt = Attempt(state)

    def tick(self, inp: Input, state: GameState) -> None:
        attempt = self._attempt
        if attempt is None:
            return
        word = 0
        for bit, name in enumerate(KEY_NAMES):
            if getattr(inp, name):
                word |= 1 << bit
        attempt.tick(word, state)
        if attempt.done:
            self.close()

    def close(self) -> Path | None:
        """Write the attempt in progress (``quit`` unless it was decided); its path."""
        attempt, self._attempt = self._attempt, None
        if attempt is None or not attempt.keys:
            return None
        data = self._head | {
            "carried": attempt.carried,
            "check_every": CHECK_EVERY,
            "start_check": attempt.start_check,
            "keys": rle_encode(attempt.keys),
            "hero": attempt.hero,
            "world": attempt.world,
            **attempt.summary(),
        }
        stem = f"{data['level'].replace(':', '-')}-{time.strftime('%Y%m%d-%H%M%S')}-{data['outcome']}"
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
            path = self.folder / f"{stem}.json"
            number = 1
            while path.exists():
                number += 1
                path = self.folder / f"{stem}-{number}.json"
            temp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
            temp.write_text(json.dumps(data, separators=(",", ":")) + "\n", encoding="utf-8")
            os.replace(temp, path)
        except OSError as exc:
            log.warning("recording not saved: %s", exc.__class__.__name__)
            print(f"recording not saved: {exc}", file=sys.stderr)
            return None
        self.saved.append(path)
        log.info("recording saved: level=%s outcome=%s", data["level"], data["outcome"])
        print(f"recording: {data['level']} {data['outcome']} -> {path.name}")
        return path


# --- reading --------------------------------------------------------------------------------


def _expect(ok: bool, what: str) -> None:
    if not ok:
        raise TapeError(f"recording: bad {what}")


def _int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _ints(value: object) -> bool:
    return isinstance(value, list) and all(map(_int, value))


def parse_recording(text: str) -> dict:
    """The recording of a JSON text, checked; :class:`TapeError` names what is wrong."""
    try:
        data = json.loads(text)
    except (json.JSONDecodeError, RecursionError) as exc:
        raise TapeError(f"not valid JSON: {exc}") from exc
    _expect(isinstance(data, dict), "file: expected a JSON object")
    if data.get("format") != FORMAT or data.get("version") != VERSION:
        raise TapeError(f"recording: expected format {FORMAT!r} version {VERSION}")
    try:
        load, entry, carried = data["load"], data["entry"], data["carried"]
        _expect(isinstance(data["level"], str), "level")
        _expect(isinstance(load["world"], str) and load["world"].isalnum(), "load.world")
        _expect(_int(load["playfield"]) and _ints(load["backdrop"]), "load planes")
        _expect(load["variant"] is None or _int(load["variant"]), "load.variant")
        _expect(entry["kind"] in ENTRY_KINDS, "entry.kind")
        for name in ("bonus", "has_next", "has_next_section"):
            _expect(isinstance(data[name], bool), name)
        _expect(isinstance(entry["skip_entry"], bool), "entry.skip_entry")
        _expect(
            set(data["debug"]) <= set(DebugOptions.__dataclass_fields__), "debug"
        )
        for name in ("view_w", "seed", "start_check", "end_check", "check_every"):
            _expect(_int(data[name]), name)
        _expect(data["view_w"] > 0 and data["check_every"] == CHECK_EVERY, "view_w/check_every")
        _expect(all(_int(carried[n]) for n in _CARRIED_INTS), "carried")
        _expect(all(isinstance(carried[n], bool) for n in _CARRIED_FLAGS), "carried")
        _expect(_ints(carried["weapon_counts"]), "carried.weapon_counts")
        _expect(_ints(data["hero"]) and _ints(data["world"]) and _ints(data["deaths"]), "checks")
        _expect(data["outcome"] in OUTCOMES, "outcome")
        _expect(data["completed_tick"] is None or _int(data["completed_tick"]), "completed_tick")
        _expect(isinstance(data["result"], dict), "result")
        ticks = len(rle_decode(data["keys"]))
        _expect(ticks > 0 and len(data["hero"]) == ticks, "keys: tick count")
        _expect(len(data["world"]) == ticks // CHECK_EVERY, "world: check count")
    except (KeyError, TypeError) as exc:
        raise TapeError(f"recording: missing or malformed field {exc}") from exc
    return data


def is_recording(text: str) -> bool:
    try:
        data = json.loads(text)
    except (json.JSONDecodeError, RecursionError):
        return False
    return isinstance(data, dict) and data.get("format") == FORMAT


# --- replay ---------------------------------------------------------------------------------


def load_recording_level(game_dir: str | Path, data: dict) -> Level:
    """Load the level as the recorded run did; read-only."""
    root = Path(game_dir)
    worlds = _child(root, "WORLDS") or root / "WORLDS"
    load = data["load"]
    name = f"{load['world']}.WLD"
    try:
        return load_level(
            _child(worlds, name) or worlds / name,
            playfield=load["playfield"],
            backdrop_planes=tuple(load["backdrop"]),
            variant_key=load["variant"],
        )
    except (OSError, ValueError, IndexError, ExeLayoutError, WLDError) as exc:
        raise TapeError(f"level {data['level']}: {exc.__class__.__name__}: {exc}") from exc


def start_state(level: Level, data: dict) -> GameState:
    """The state the recording's first tick ran on, built in the order ``run_slice`` builds it."""
    kind, skip = data["entry"]["kind"], data["entry"]["skip_entry"]
    state = new_game_state(level, entry=kind in ("entry", "finish"), view_w=data["view_w"])
    if kind == "walk-in":
        begin_walk_in(state)
    elif kind == "entry" and skip:
        fast_forward_entry(state)
    state.debug = DebugOptions(**dict.fromkeys(data["debug"], True))
    state.in_bonus = data["bonus"]
    if state.in_bonus and level.hud is not None:
        level.hud.bonus_level = False
    state.has_next = data["has_next"]
    state.has_next_section = data["has_next_section"]
    carried = data["carried"]
    for name in (*_CARRIED_INTS, *_CARRIED_FLAGS):
        setattr(state, name, carried[name])
    state.weapon_counts = list(carried["weapon_counts"])
    state.helmet_flying = False
    if kind == "finish" and skip:
        fast_forward_entry(state)
    state.apply_debug_start()
    state.sounds.clear()
    return state


@dataclass(frozen=True)
class ReplayResult:
    passed: bool
    ticks: int
    x: int
    y: int
    plane: int
    #: The first tick found to differ (0 = the start; ``None`` when passed).
    failed_tick: int | None = None
    reason: str = ""


def replay(data: dict, level: Level) -> ReplayResult:
    """Play a parsed recording on ``level`` and compare it with what was recorded."""
    state = start_state(level, data)
    attempt = Attempt(state)

    def result(tick: int, reason: str = "") -> ReplayResult:
        p = state.player
        return ReplayResult(
            not reason,
            len(attempt.keys),
            int(p.x + p.width / 2),
            int(p.y + p.height),
            state.level.playfield if p.plane is None else p.plane,
            tick if reason else None,
            reason,
        )

    if attempt.start_check != data["start_check"]:
        return result(0, "the start state differs (other level data or another engine)")
    for word in rle_decode(data["keys"]):
        state.tick(input_from_word(word))
        state.sounds.clear()
        attempt.tick(word, state)
        tick = len(attempt.keys)
        if attempt.hero[-1] != data["hero"][tick - 1]:
            return result(tick, f"the hero differs from tick {tick}")
        checks = len(attempt.world)
        if tick % CHECK_EVERY == 0 and attempt.world[-1] != data["world"][checks - 1]:
            return result(
                tick, f"the world differs in ticks {tick - CHECK_EVERY + 1}..{tick}"
            )
    for name, value in attempt.summary().items():
        if value != data[name]:
            return result(len(attempt.keys), f"{name}: recorded {data[name]}, replayed {value}")
    return result(len(attempt.keys))


def replay_file(path: str | Path, game_dir: str | Path) -> ReplayResult:
    data = parse_recording(Path(path).read_text(encoding="utf-8"))
    return replay(data, load_recording_level(game_dir, data))


def verify_files(paths: list[str], game_dir: str | Path):
    """``{"passed", "failed_tick", "reason"}`` per file, in order, as each replay ends.

    ``passed`` is ``None`` when the replay cannot run; one bad file does not stop the rest.
    """
    for path in paths:
        try:
            result = replay_file(path, game_dir)
        except Exception as exc:  # noqa: BLE001 - reported per file
            yield {"passed": None, "failed_tick": None, "reason": f"{exc.__class__.__name__}: {exc}"}
        else:
            yield {
                "passed": result.passed,
                "failed_tick": result.failed_tick,
                "reason": result.reason,
            }


# --- the launcher's view (E2E-2) ------------------------------------------------------------


@dataclass(frozen=True)
class RecordingInfo:
    path: Path
    level_id: str
    outcome: str
    ticks: int
    commit: str

    @property
    def completed(self) -> bool:
        return self.outcome == "completed"


def list_recordings(folder: str | Path) -> list[RecordingInfo]:
    """The readable recordings of ``folder`` by name; other files are skipped."""
    found = []
    for path in sorted(Path(folder).glob("*.json")):
        try:
            data = parse_recording(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, TapeError):
            continue
        ticks = len(data["hero"])
        commit = str(data.get("build", {}).get("commit", "unknown"))
        found.append(RecordingInfo(path, data["level"], data["outcome"], ticks, commit))
    return found


@dataclass(frozen=True)
class PlayableLevel:
    level_id: str
    section: int
    sublevel: int
    #: ``"story"``, ``"boss"`` or ``"bonus"``.
    kind: str

    @property
    def play_args(self) -> tuple[str, ...]:
        """The ``play`` arguments that start this level with recording on (no save)."""
        if self.kind == "bonus":
            return ("--bonus", str(self.sublevel + 1), "--record-tape")
        return ("--section", str(self.section), "--sublevel", str(self.sublevel), "--record-tape")


def playable_levels(table: SectionTable) -> list[PlayableLevel]:
    """Every level ``play`` can start: the modelled sections of the table, then the bonus levels."""
    from .bonus import BONUS_LEVELS
    from .sequence import MODELLED_THROUGH

    levels = []
    for section, entry in enumerate(table.entries[: MODELLED_THROUGH[0] + 1]):
        count = len(entry.sublevels)
        for sublevel in range(count):
            if (section, sublevel) > MODELLED_THROUGH:
                break
            boss = section in BOSS_SECTIONS and sublevel == count - 1
            levels.append(
                PlayableLevel(
                    f"{section}.{sublevel}", section, sublevel, "boss" if boss else "story"
                )
            )
    if len(table.entries) > BONUS_SECTION:
        for sublevel in range(min(BONUS_LEVELS, len(table.entries[BONUS_SECTION].sublevels))):
            levels.append(
                PlayableLevel(f"{BONUS_SECTION}.{sublevel}", BONUS_SECTION, sublevel, "bonus")
            )
    return levels


def committed_dir() -> Path | None:
    """The committed playthroughs: a checkout's or the bundle's; else ``None``."""
    bundle = getattr(sys, "_MEIPASS", None)
    if bundle:
        folder = Path(bundle) / "lomax_modern" / "playthroughs"
    else:
        root = Path(__file__).resolve().parents[3]
        folder = root / "tests" / "data" / "tapes" / "playthroughs"
    return folder if folder.is_dir() else None


@dataclass(frozen=True)
class Coverage:
    level: PlayableLevel
    #: Local recordings of the level, and how many of them completed it.
    local: int
    local_completed: int
    #: Committed playthrough tapes that complete it.
    committed: int

    @property
    def covered(self) -> bool:
        return self.local_completed + self.committed > 0


def level_coverage(
    table: SectionTable,
    local: str | Path | None = None,
    committed: str | Path | None = None,
) -> list[Coverage]:
    """Each playable level with its recordings; the folders default to the usual two."""
    local = recordings_dir() if local is None else local
    committed = committed_dir() if committed is None else committed
    mine = [] if local is None else list_recordings(local)
    theirs = [] if committed is None else list_recordings(committed)
    return [
        Coverage(
            level,
            sum(r.level_id == level.level_id for r in mine),
            sum(r.level_id == level.level_id and r.completed for r in mine),
            sum(r.level_id == level.level_id and r.completed for r in theirs),
        )
        for level in playable_levels(table)
    ]
