"""Launcher logic without a toolkit (FL61): settings, detection, report, ``play`` argv.

Read-only on the install and the disc image.  The only writes are the shared config file,
the launcher's session log in the log folder and a log bundle the user asks for, all
refused inside the game folder.  Nothing here imports :mod:`tkinter`.
"""

from __future__ import annotations

import ctypes.util
import os
import re
import subprocess
import sys
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any, NamedTuple

from .. import __version__, audio, cdaudio, runlog
from .. import config as _config
from ..config import ConfigError, load_launcher
from ..install import _child, check_install, is_inside_tree
from ..redact import Redactor
from ..rumble import DEFAULT_INTENSITY, INTENSITY, SdlRumbleSink, play_test
from ..sdl_window import SDL2MissingError, open_pads
from ..worldcaps import MODELLED_LIMIT

__all__ = [
    "DEBUG_OPTIONS",
    "DEMO_LEVELS",
    "EXPECTED_SFX",
    "FILTER_FLAG_AVAILABLE",
    "FULLSCREEN_FLAG_AVAILABLE",
    "KEY_HELP",
    "MODELLED_SECTIONS",
    "RUMBLE_LEVELS",
    "SPRITE_SCALES",
    "SPRITE_SCALE_FLAG_AVAILABLE",
    "START_FLAGS",
    "START_FLAG_AVAILABLE",
    "START_OVER_QUESTION",
    "START_OVER_QUESTION_NO_TITLE",
    "START_OVER_TITLE",
    "VIA_CHOSEN",
    "VIA_ENV",
    "VIA_FLAG",
    "VIA_NONE",
    "VIA_PLACE",
    "VIA_SAVED",
    "WIDESCREEN_FLAG_AVAILABLE",
    "ConfigError",
    "InstallStatus",
    "LauncherSettings",
    "LibraryReport",
    "MusicReport",
    "Report",
    "SfxReport",
    "StartLevel",
    "autodetect_game_dir",
    "build_report",
    "bundle_text",
    "candidate_dirs",
    "copy_latest_log",
    "copy_text",
    "crashed_run",
    "describe_via",
    "detect_game_dir",
    "exit_summary",
    "install_hint",
    "latest_log",
    "launcher_log_dir",
    "load_launcher",
    "log_status",
    "log_tail_text",
    "music_report",
    "open_folder",
    "open_session_log",
    "play_argv",
    "play_blocker",
    "read_start_levels",
    "save_bundle",
    "save_launcher",
    "sdl_libraries",
    "sfx_report",
    "start_levels",
    "start_over_argv",
    "startup_detection",
    "startup_settings",
    "test_vibration",
    "validate_install",
]

EXPECTED_SFX = 67

# `play` already has these flags; the launcher puts them in argv when set.
# (`--textbox` has no switch: it always exists and is always passed in the modern
# profile, a test compares the launcher's list with `play --help`.)
WIDESCREEN_FLAG_AVAILABLE = True
FULLSCREEN_FLAG_AVAILABLE = True
FILTER_FLAG_AVAILABLE = True
# UPS-4: `play --sprite-scale none|2|4` exists (UPS-1..3); passed only when not "none".
SPRITE_SCALE_FLAG_AVAILABLE = True
# FL98: the starting level. `play` has had --section/--sublevel since S0-02; they are passed
# in both profiles (starting elsewhere is not a modernisation). MAP-11: only for
# "Debug: start at a level"; Play passes no level option, so `play` opens the map.
START_FLAG_AVAILABLE = True
START_FLAGS = ("--section", "--sublevel")
#: BON-B6: the sub-levels of the bonus section get their own picker rows and `play --bonus N`.
BONUS_FLAG = "--bonus"
#: MAP-11: the confirmation "Start over" asks before `play --new-game` resets the save.
START_OVER_TITLE = "Start over"
START_OVER_QUESTION = (
    "Start a new game?\n\nThe saved progress will be reset and the game will open "
    "on the title screen. This cannot be undone."
)
#: TTL-T5: the same question when "Skip the title" is on.
START_OVER_QUESTION_NO_TITLE = START_OVER_QUESTION.replace("the title screen", "the level map")
#: TTL-T5: "Skip the title" (Play and Start over); a level start never shows the title.
NO_TITLE_FLAG = "--no-title"

# DBG-1: `play`'s QA options.  Off by default, written to the config only when on, never passed
# in the authentic profile.  Every flag exists in `play`, so all four are on.
DEBUG_LIVES_FLAG_AVAILABLE = True
DEBUG_HELMET_FLAG_AVAILABLE = True
DEBUG_SPARE_FLAG_AVAILABLE = True
DEBUG_WEAPONS_FLAG_AVAILABLE = True

#: ``(setting, plain label the GUI shows, play flag)`` in the order of ``play --help``.
DEBUG_OPTIONS: tuple[tuple[str, str, str], ...] = (
    ("debug_lives", "Infinite lives", "--debug-lives"),
    ("debug_helmet", "Start with helmet", "--debug-helmet"),
    ("debug_spare", "Start with a spare helmet", "--debug-spare"),
    ("debug_weapons", "All weapons", "--debug-weapons"),
)
#: MAP-11b: the fifth debug checkbox. Not in ``DEBUG_OPTIONS``: it keeps the map (those skip it).
UNLOCK_MAP_LABEL = "Unlock full map (save not written)"
UNLOCK_MAP_FLAG = "--unlock-map"
DEBUG_HELP = (
    "Modern profile only, and the window title says DEBUG. \"Unlock full map\": Play opens the "
    "map with every modelled section and never writes the save (the other options then apply in "
    "its levels). Without it, while any other option is on, Play skips the map and the save."
)

# Keys an earlier build wrote under `launcher` and the launcher no longer has.
# `scanlines` was removed in FL80 (scanlines are `play --scanlines` only): an old
# config that still has it is accepted and the value ignored. It is never mapped
# to a flag and never written back. The same holds for `fps` (the 60/120/auto
# Frame rate control of the removed, never-released 120 fps feature, REVERT-FPS).
_LEGACY_KEYS = frozenset({"scanlines", "fps"})

#: ``(label, section, sub-level)`` rows offered by the level picker.
DEMO_LEVELS: tuple[tuple[str, int, int], ...] = (("MEDIEVAL level 1", 0, 0),)

#: Sections a debug start reaches (up to ``worldcaps.MODELLED_LIMIT``). The picker lists
#: the other sections the executable's table has too, marked "not modelled yet": they load,
#: but placements and rules there are incomplete.
MODELLED_SECTIONS = frozenset(range(MODELLED_LIMIT[0] + 1))

#: World the demo level needs.
DEMO_WORLD_FILE = "MEDIEVAL.WLD"

KEY_LAYOUTS = ("default", "original")
#: The "Vibration" row: ``play --rumble``'s values.
RUMBLE_LEVELS = tuple(INTENSITY)
NO_VIBRATION = "this controller reports no vibration"
#: The looks the modern profile offers. `original` is not one of them: the old
#: build wrote it for default settings, so a stored value cannot be told from a
#: choice; the original box is the authentic profile (`play --authentic`).
TEXTBOX_STYLES = ("shadow", "readable", "spaced", "plain", "large")
#: Plain words the GUI shows for each look (same keys as ``TEXTBOX_STYLES``).
TEXTBOX_LABELS = {
    "shadow": "Shadow (default)",
    "readable": "Readable",
    "spaced": "Spaced out",
    "plain": "Plain font",
    "large": "Large",
}
WIDESCREEN_MODES = ("off", "16:9", "16:10")
FILTERS = ("nearest", "sharp")
#: Sprite scaling choices, stored as text so the file reads ``"2"``; ``none`` is the default.
SPRITE_SCALES = ("none", "2", "4")
#: Window source width per widescreen mode (height is always 240).
_SOURCE_WIDTH = {"off": 320, "16:9": 426, "16:10": 384}

#: Same wording as ``play --keys`` help (a test keeps them equal).
KEY_HELP = (
    "key layout: default (arrows/AD, Space jump) or original (arrows, W jump). "
    "E throws in both; the throw needs a worn helmet (from a Pots pot)"
)
_KEY_SUMMARY = {"default": "arrows/AD, Space jump", "original": "arrows, W jump"}

MUSIC_OK = "music: OK"
MUSIC_MISSING = "music: not found, the game will run without music"

GAME_DIR_ENV = "LOMAX_GAME_DIR"
_GAME_NAMES = ("LOMAX", "Lomax", "The Adventures of Lomax")
_WINDOWS_LIBRARIES = (
    "C:/Program Files (x86)/Steam/steamapps/common",
    "C:/GOG Games",
    "C:/Program Files (x86)/GOG Galaxy/Games",
)

LevelTrack = Callable[[Path, "tuple[int, int]"], "int | None"]


# -- settings ----------------------------------------------------------------


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


@dataclass(frozen=True)
class LauncherSettings:
    """What the launcher remembers; stored under the config file's ``launcher`` key."""

    game_dir: str | None = None
    modern: bool = True
    keys: str = "default"
    sound: bool = True
    four_channels: bool = False
    music: bool = True
    music_volume: int = 128
    cd_image: str | None = None
    level: tuple[int, int] = (0, 0)
    textbox: str = "shadow"
    widescreen: str = "off"
    fullscreen: bool = False
    filter: str = "nearest"
    sprite_scale: str = "none"
    debug_lives: bool = False
    debug_helmet: bool = False
    debug_spare: bool = False
    debug_weapons: bool = False
    unlock_map: bool = False
    skip_title: bool = False
    rumble: str = DEFAULT_INTENSITY
    debug_log: bool = False
    record_play: bool = False

    def __post_init__(self) -> None:
        for name in ("game_dir", "cd_image"):
            value = getattr(self, name)
            if value is not None and (not isinstance(value, str) or not value):
                raise ConfigError(
                    f"{name} must be null or a non-empty string, got {value!r}"
                )
        for name in (
            "modern",
            "sound",
            "four_channels",
            "music",
            "fullscreen",
            *(key for key, _label, _flag in DEBUG_OPTIONS),
            "unlock_map",
            "skip_title",
            "debug_log",
            "record_play",
        ):
            value = getattr(self, name)
            if not isinstance(value, bool):
                raise ConfigError(f"{name} must be true or false, got {value!r}")
        for name, choices in (
            ("keys", KEY_LAYOUTS),
            ("textbox", TEXTBOX_STYLES),
            ("widescreen", WIDESCREEN_MODES),
            ("filter", FILTERS),
            ("sprite_scale", SPRITE_SCALES),
            ("rumble", RUMBLE_LEVELS),
        ):
            value = getattr(self, name)
            if value not in choices:
                raise ConfigError(
                    f"{name} must be one of {', '.join(choices)}, got {value!r}"
                )
        if not _is_int(self.music_volume) or not 0 <= self.music_volume <= 128:
            raise ConfigError(
                f"music_volume must be an int 0..128, got {self.music_volume!r}"
            )
        level = self.level
        if (
            not isinstance(level, (tuple, list))
            or len(level) != 2
            or not all(_is_int(part) and part >= 0 for part in level)
        ):
            raise ConfigError(
                f"level must be [section, sublevel] (ints >= 0), got {level!r}"
            )
        object.__setattr__(self, "level", tuple(level))

    def to_mapping(self) -> dict[str, Any]:
        data = asdict(self)
        data["level"] = list(self.level)
        # The textbox and display keys are written only when changed from their
        # default, so default settings carry none of them.
        for name in (
            "textbox",
            "widescreen",
            "fullscreen",
            "filter",
            "sprite_scale",
            *(key for key, _label, _flag in DEBUG_OPTIONS),
            "unlock_map",
            "skip_title",
            "rumble",
            "debug_log",
            "record_play",
        ):
            if data[name] == self.__dataclass_fields__[name].default:
                del data[name]
        return data

    @classmethod
    def from_mapping(cls, data: Any) -> LauncherSettings:
        if not isinstance(data, Mapping):
            raise ConfigError(f"launcher must be a JSON object, got {data!r}")
        known = set(cls.__dataclass_fields__)
        data = {k: v for k, v in data.items() if k not in _LEGACY_KEYS}
        # The FL61/FL77 build wrote `"textbox": "original"` for default settings and
        # never applied it, and `original` is not a modern-profile look, so a
        # stored `original` loads as the default look. Other values keep meaning.
        if data.get("textbox") == "original":
            del data["textbox"]
        unknown = sorted(set(data) - known)
        if unknown:
            raise ConfigError(
                f"unknown launcher key(s): {', '.join(unknown)}; "
                f"known keys are {', '.join(sorted(known))}"
            )
        return cls(**data)


def _game_root(game_dir: str | None) -> Path | None:
    """The folder to protect from writes, or ``None`` when it is not game-like."""
    root = validate_install(game_dir).root
    if root is None:
        return None
    try:
        game_like = _child(root, "WORLDS") or _child(root, "LOMAX.EXE")
    except OSError:
        return None
    return root if game_like else None


def save_launcher(path: str | Path, settings: LauncherSettings) -> None:
    """Save into the shared config; refuses a config path inside the game folder."""
    root = _game_root(settings.game_dir)
    if root is not None and is_inside_tree(path, root):
        raise ConfigError(
            f"refusing to write the config inside the game folder ({root}); "
            "pass --config elsewhere"
        )
    _config.save_launcher(path, settings)


# -- logs --------------------------------------------------------------------

BUNDLE_NAME = "lomax-log-bundle.txt"
#: **Copy latest log** keeps the header and this many of the newest lines.
TAIL_LINES = 2000
_SESSION_FILE = re.compile(r"launcher-\d{8}-\d{6}-\d+\.log")
_FLAGS_LINE = re.compile(r" lomax_modern: flags: (.*)")


def launcher_log_dir(game_dir: str | None) -> Path | None:
    """:func:`runlog.log_dir`, or ``None`` if that is not a safe place."""
    root = _game_root(game_dir)
    try:
        return runlog.log_dir(game_dirs=(None if root is None else str(root),))
    except (OSError, RuntimeError, ValueError):
        return None


def _session_logs(folder: Path) -> list[Path]:
    """The launcher session logs, oldest first (the name starts with the time)."""
    try:
        return sorted(p for p in folder.iterdir() if _SESSION_FILE.fullmatch(p.name))
    except OSError:
        return []


class SessionLog:
    """The launcher's own log: the game's output, redacted, appended, capped in size."""

    def __init__(self, path: Path, redactor: Redactor, cap: int = runlog.RUN_BYTES) -> None:
        self.path = path
        self.redact = redactor
        self.cap = cap
        self._stream = open(path, "a", encoding="utf-8", errors="backslashreplace")  # noqa: SIM115
        self._size = path.stat().st_size

    def write(self, line: str) -> None:
        if self._size >= self.cap:
            return
        text = self.redact(line.rstrip("\r\n")) + "\n"
        self._size += len(text.encode("utf-8", "backslashreplace"))
        if self._size >= self.cap:
            text = f"log truncated (cap {self.cap} bytes)\n"
        self._stream.write(text)
        self._stream.flush()

    def close(self) -> None:
        self._stream.close()


def open_session_log(folder: Path, game_dir: str | None, name: str | None = None) -> SessionLog:
    """Open ``folder``'s launcher log for appending; ``name`` reopens this session's file.

    A new file first sweeps old ones (same limits as the run logs).
    """
    folder.mkdir(parents=True, exist_ok=True)
    if name is None:
        name = f"launcher-{time.strftime('%Y%m%d-%H%M%S')}-{os.getpid()}.log"
        runlog.sweep(
            folder,
            runlog.KEEP_RUNS - 1,
            runlog.KEEP_BYTES - runlog.RUN_BYTES,
            _session_logs(folder),
        )
    return SessionLog(folder / name, Redactor(game_dirs=(game_dir,)))


def _is_launcher_run(path: Path) -> bool:
    """Whether a run log is a launcher's own run, not a game or tool run."""
    try:
        with path.open("rb") as stream:
            head = stream.read(8192).decode("utf-8", "replace")
    except OSError:
        return False
    match = _FLAGS_LINE.search(head)
    if match is None:
        return False
    flags = match.group(1).strip()
    return flags == "(none)" or flags.split()[:1] == ["launcher"]


def latest_log(folder: Path | None) -> Path | None:
    """The newest run log, leaving out launcher runs (their own log is not the game's)."""
    if folder is None:
        return None
    for path in reversed(runlog.run_logs(folder)):
        if not _is_launcher_run(path):
            return path
    return None


def log_tail_text(path: Path, max_lines: int = TAIL_LINES) -> str:
    """The log; if long, its header, an omission note and the last ``max_lines`` lines."""
    lines = path.read_text(encoding="utf-8", errors="replace").split("\n")
    if lines and not lines[-1]:
        lines.pop()
    # the header block of `runlog` ends with its "env:" line
    header = next(
        (i + 1 for i, line in enumerate(lines[:40]) if " lomax_modern: env: " in line), 0
    )
    omitted = len(lines) - header - max_lines
    if omitted > 0:
        note = f"[... {omitted} earlier lines omitted]"
        lines = [*lines[:header], note, *lines[-max_lines:]]
    return "".join(line + "\n" for line in lines)


def copy_latest_log(folder: Path | None, clipboard: Any) -> str:
    """Put the newest run log on the clipboard (a ``tk`` widget); returns the status text."""
    if folder is None:
        return "No log: the log folder is inside a game folder."
    runlog.recover_faults(folder)
    path = latest_log(folder)
    if path is None:
        return "No game log yet."
    try:
        text = log_tail_text(path)
    except OSError as exc:
        return f"Cannot read the log: {exc}"
    clipboard.clipboard_clear()
    clipboard.clipboard_append(text)
    return f"Copied {text.count(chr(10))} lines"


def bundle_text(
    report: str,
    folder: Path | None,
    *,
    game_dir: str | None = None,
    redactor: Redactor | None = None,
) -> str:
    """Report, newest run log and newest launcher log in one text, redacted again."""
    redact = redactor or Redactor(game_dirs=(game_dir,))
    run_log = session = None
    if folder is not None:
        runlog.recover_faults(folder, redact)
        run_log = latest_log(folder)
        sessions = _session_logs(folder)
        session = sessions[-1] if sessions else None
    parts = ["=== report ===", report.rstrip("\n")]
    for title, path in (("run log", run_log), ("launcher log", session)):
        if path is None:
            parts += [f"=== {title} ===", "(none)"]
            continue
        try:
            text = path.read_text(encoding="utf-8", errors="replace").rstrip("\n")
        except OSError as exc:
            text = f"(cannot be read: {exc.strerror})"
        parts += [f"=== {title}: {path.name} ===", text]
    return redact("\n".join(parts) + "\n")


def save_bundle(path: str | Path, text: str, game_dir: str | None) -> None:
    """Write the bundle; refuses a place inside a game folder."""
    path = Path(path)
    root = _game_root(game_dir)
    if runlog.in_game_folder(path, (None if root is None else str(root),)):
        raise ConfigError("refusing to write the log bundle inside the game folder")
    path.write_text(text, encoding="utf-8", errors="backslashreplace")


def open_folder(
    folder: Path,
    *,
    platform: str | None = None,
    startfile: Callable[[str], Any] | None = None,
    spawn: Callable[[list[str]], Any] = subprocess.Popen,
) -> None:
    """Create ``folder`` and show it in the file manager.  Raises ``OSError``."""
    platform = sys.platform if platform is None else platform
    folder.mkdir(parents=True, exist_ok=True)
    if platform == "win32":
        (startfile or os.startfile)(str(folder))
    else:
        spawn(["open" if platform == "darwin" else "xdg-open", str(folder)])


def crashed_run(folder: Path | None) -> Path | None:
    """The log a new run would report as ``PREVIOUS RUN ... without RUN END``, or ``None``."""
    if folder is None:
        return None
    return runlog.crashed_previous_run(folder, include_own=False)


def log_status(folder: Path | None, crashed: Path | None) -> str:
    """The launcher's line about logs."""
    if folder is None:
        return "Logs: not written (the log folder is inside a game folder)."
    text = f"Logs: {folder}"
    if crashed is not None:
        text += (
            f"\n\u26a0 PREVIOUS RUN ended without RUN END (crash or kill): {crashed.name}"
        )
    return text


# -- install -----------------------------------------------------------------


@dataclass(frozen=True)
class InstallStatus:
    ok: bool
    root: Path | None
    problems: tuple[str, ...] = ()
    warnings: tuple[str, ...] = ()

    def summary(self) -> str:
        if not self.ok:
            return "Not usable: " + "; ".join(self.problems)
        if self.warnings:
            return f"OK (warning: {'; '.join(self.warnings)})"
        return "OK"


def validate_install(path: str | Path | None) -> InstallStatus:
    """:func:`check_install` in plain words, plus the demo level's world."""
    if path is None or not str(path).strip():
        return InstallStatus(False, None, ("no folder chosen",))
    try:
        manifest = check_install(path)
        if not manifest.entries:
            return InstallStatus(False, None, ("folder not found",))
        missing = set(manifest.missing_required)
        problems: list[str] = []
        if "WORLDS/" in missing:
            problems.append("WORLDS folder not found")
        elif not any(
            world.name.casefold() == DEMO_WORLD_FILE.casefold()
            for world in manifest.world_files
        ):
            problems.append(f"{DEMO_WORLD_FILE} not found")
        if "LOMAX.EXE" in missing:
            problems.append("LOMAX.EXE not found")
        if problems and any(note.startswith("ambiguous") for note in manifest.notes):
            problems.append("several folders inside look like the game; choose one")
        warnings = (
            ("SFX folder not found",) if "SFX/" in manifest.missing_expected else ()
        )
    except (OSError, RuntimeError, ValueError):
        return InstallStatus(False, None, ("folder cannot be read",))
    return InstallStatus(not problems, manifest.root, tuple(problems), warnings)


def candidate_dirs(
    env: Mapping[str, str], home: str | Path, platform: str
) -> tuple[Path, ...]:
    """``$LOMAX_GAME_DIR`` then the fixed places to look.  Pure data: no disk access."""
    found: list[Path] = []
    if env.get(GAME_DIR_ENV):
        found.append(Path(env[GAME_DIR_ENV]))
    bases = [Path(home) / "Games", Path(home)]
    if platform == "win32":
        bases += [Path(base) for base in _WINDOWS_LIBRARIES]
    found += [base / name for base in bases for name in _GAME_NAMES]
    return tuple(found)


VIA_SAVED = "saved"
VIA_ENV = "env"
VIA_PLACE = "place"
VIA_NONE = "none"
VIA_FLAG = "flag"
VIA_CHOSEN = "chosen"

_VIA_TEXT = {
    VIA_SAVED: "found via the saved setting",
    VIA_ENV: f"found via ${GAME_DIR_ENV}",
    VIA_PLACE: "found in one of the usual places",
    VIA_FLAG: "set with --game-dir",
    VIA_CHOSEN: "chosen in this window",
    VIA_NONE: (
        f"no usable folder in the saved setting, ${GAME_DIR_ENV} or the usual places"
    ),
}


def describe_via(via: str) -> str:
    """Plain words for how the game folder was found; ``""`` for no suffix."""
    return _VIA_TEXT.get(via, "")


def detect_game_dir(
    saved: str | None,
    env: Mapping[str, str],
    home: str | Path,
    platform: str,
    validator: Callable[[Path], InstallStatus] = validate_install,
    exists: Callable[[Path], bool] = Path.is_dir,
) -> tuple[Path | None, str]:
    """The first candidate that validates and which rule found it.

    Order: saved, ``$LOMAX_GAME_DIR``, fixed places.  ``via`` is one of the ``VIA_*``
    constants (``saved``, ``env``, ``place``, ``none``).
    """
    tagged: list[tuple[Path, str]] = []
    if saved:
        tagged.append((Path(saved), VIA_SAVED))
    candidates = candidate_dirs(env, home, platform)
    for index, candidate in enumerate(candidates):
        is_env = index == 0 and bool(env.get(GAME_DIR_ENV))
        tagged.append((candidate, VIA_ENV if is_env else VIA_PLACE))
    for candidate, via in tagged:
        try:
            candidate = candidate.expanduser()
            if exists(candidate) and validator(candidate).ok:
                return candidate, via
        except (OSError, RuntimeError):
            continue
    return None, VIA_NONE


def autodetect_game_dir(
    saved: str | None,
    env: Mapping[str, str],
    home: str | Path,
    platform: str,
    validator: Callable[[Path], InstallStatus] = validate_install,
    exists: Callable[[Path], bool] = Path.is_dir,
) -> Path | None:
    """The first candidate that validates: saved, environment, fixed places."""
    return detect_game_dir(saved, env, home, platform, validator, exists)[0]


def startup_detection(
    settings: LauncherSettings,
    *,
    game_dir: str | None = None,
    cd_image: str | None = None,
    env: Mapping[str, str] | None = None,
    home: str | Path | None = None,
    platform: str | None = None,
) -> tuple[LauncherSettings, str]:
    """Apply the command-line flags; without ``game_dir``, autodetect one.

    Returns the settings and how the folder was found (``flag`` for ``--game-dir``).
    When nothing validates, the saved (else environment) folder is kept so the report
    can say what is wrong with it.
    """
    env = os.environ if env is None else env
    via = VIA_FLAG
    if not game_dir:
        found, via = detect_game_dir(
            settings.game_dir,
            env,
            Path.home() if home is None else home,
            sys.platform if platform is None else platform,
        )
        game_dir = str(found) if found else settings.game_dir or env.get(GAME_DIR_ENV)
    return (
        replace(
            settings,
            game_dir=game_dir or None,
            cd_image=cd_image or settings.cd_image,
        ),
        via,
    )


def startup_settings(
    settings: LauncherSettings,
    *,
    game_dir: str | None = None,
    cd_image: str | None = None,
    env: Mapping[str, str] | None = None,
    home: str | Path | None = None,
    platform: str | None = None,
) -> LauncherSettings:
    """:func:`startup_detection` without the ``via``."""
    return startup_detection(
        settings,
        game_dir=game_dir,
        cd_image=cd_image,
        env=env,
        home=home,
        platform=platform,
    )[0]


# -- libraries ---------------------------------------------------------------


@dataclass(frozen=True)
class LibraryReport:
    sdl2_found: bool
    mixer_found: bool


def sdl_libraries(
    finder: Callable[[str], str | None] = ctypes.util.find_library,
) -> LibraryReport:
    mixer = bool(finder("SDL2_mixer"))
    if not mixer and finder is ctypes.util.find_library:
        mixer = bool(audio._find_sdl2_mixer())  # the same fallback `play` uses
    return LibraryReport(bool(finder("SDL2")), mixer)


def install_hint(os_release_text: str | None, platform: str, frozen: bool) -> str:
    if frozen:
        return "bundled"
    if platform == "win32":
        return "SDL2.dll / SDL2_mixer.dll must sit next to the program"
    ids: set[str] = set()
    for line in (os_release_text or "").splitlines():
        key, _, value = line.strip().partition("=")
        if key in ("ID", "ID_LIKE"):
            ids.update(value.strip("\"'").lower().split())
    if ids & {"fedora", "rhel"}:
        return "sudo dnf install SDL2 SDL2_mixer"
    if ids & {"debian", "ubuntu"}:
        return "sudo apt install libsdl2-2.0-0 libsdl2-mixer-2.0-0"
    return "install SDL2 and SDL2_mixer with your system's package manager"


def _read_os_release() -> str | None:
    try:
        return Path("/etc/os-release").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None


# -- sound effects and music ---------------------------------------------------


class SfxReport(NamedTuple):
    present: int
    readable: int
    total: int = EXPECTED_SFX


def sfx_report(root: str | Path | None) -> SfxReport:
    """``*.WAV`` files in ``SFX/`` and how many the engine can read.  Never raises."""
    files: list[Path] = []
    try:
        folder = None if root is None else audio.find_sfx_dir(Path(root))
        if folder is not None:
            files = [
                p
                for p in folder.iterdir()
                if p.suffix.lower() == ".wav" and p.is_file()
            ]
    except OSError:
        files = []
    readable = 0
    for path in files:
        try:
            audio.read_wav(path)
        except Exception:  # a damaged file must only lower the count
            continue
        readable += 1
    return SfxReport(len(files), readable)


@dataclass(frozen=True)
class MusicReport:
    found: bool
    cue: Path | None
    audio_tracks: int
    size_ok: bool
    level_track: int | None
    verdict: str
    reason: str | None = None


def default_level_track(root: Path, level: tuple[int, int]) -> int | None:
    """The disc track of a level's ``Music`` placement (what ``play`` would request)."""
    from .. import cli  # lazy: cli imports this package
    from ..engine.level import disc_track, plane_music_cues

    resolved = cli.resolve_level(cli._read_exe_table(root), *level)
    cues = plane_music_cues(cli._section_world_path(root, resolved))
    cue = cues[resolved.playfield]
    return None if cue is None or cue.p1 <= 0 else disc_track(cue.p1)


def music_report(
    root: str | Path | None,
    cd_image_explicit: str | None,
    env: Mapping[str, str],
    level: tuple[int, int],
    music_enabled: bool,
    level_track: LevelTrack = default_level_track,
) -> MusicReport:
    track = None
    if root is not None:
        try:
            track = level_track(Path(root), level)
        except Exception:  # an unreadable install only leaves the track unknown
            track = None

    cue: Path | None = None
    audio_tracks = 0
    size_ok = False

    def report(reason: str | None) -> MusicReport:
        if not music_enabled:
            reason = "music disabled in settings"
        return MusicReport(
            found=cue is not None,
            cue=cue,
            audio_tracks=audio_tracks,
            size_ok=size_ok,
            level_track=track,
            verdict=MUSIC_OK if reason is None else MUSIC_MISSING,
            reason=reason,
        )

    try:
        cue = cdaudio.find_cd_image(root, cd_image_explicit, env)
    except (OSError, RuntimeError):
        cue = None
    if cue is None:
        return report("no cue found")
    try:
        tracks = cdaudio.parse_cue(cue)
    except (OSError, cdaudio.CueError):
        return report("cue unreadable")
    audio_list = [t for t in tracks if t.is_audio]
    audio_tracks = len(audio_list)
    if not audio_list:
        return report("no audio tracks")
    last = audio_list[-1]
    try:
        bin_path = cdaudio.resolve_bin(cue, last)
        if bin_path is None:
            return report("missing .bin beside the cue")
        size = os.path.getsize(bin_path)
        _, end = cdaudio.track_range(tracks, last.number, size)
        size_ok = end == size // cdaudio.SECTOR
    except (OSError, cdaudio.CueError):
        size_ok = False
    if not size_ok:
        return report("track range does not fit")
    try:
        cdaudio.load_disc(cue)  # whatever else `play` would refuse
    except cdaudio.CdAudioError as exc:
        return report(str(exc))
    return report(None)


# -- report ------------------------------------------------------------------


class StartLevel(NamedTuple):
    """One row of the 'Start at' picker."""

    label: str
    section: int
    sublevel: int
    modelled: bool


def bonus_number(level: tuple[int, int]) -> int | None:
    """``N`` of ``play --bonus N`` when ``level`` is a bonus level, else ``None``."""
    from ..engine.bonus import BONUS_LEVELS
    from ..engine.bonus_play import BONUS_SECTION

    section, sublevel = level
    return sublevel + 1 if section == BONUS_SECTION and sublevel < BONUS_LEVELS else None


def start_levels(
    table: Any, modelled_sections: frozenset[int] = MODELLED_SECTIONS
) -> tuple[StartLevel, ...]:
    """Every ``(section, sub-level)`` of the executable's table, in table order.

    The bonus levels are labelled ``Bonus level N`` (BON-B6).
    """
    from ..engine.sections import resolve_level

    rows: list[StartLevel] = []
    for section, entry in enumerate(table.entries):
        for sublevel in range(len(entry.sublevels)):
            world = resolve_level(table, section, sublevel).world
            modelled = section in modelled_sections
            label = f"{section}.{sublevel}  {world}"
            number = bonus_number((section, sublevel))
            if number is not None:
                label, modelled = f"Bonus level {number}", True
            elif not modelled:
                label += " (not modelled yet)"
            rows.append(StartLevel(label, section, sublevel, modelled))
    return tuple(rows)


def read_start_levels(game_dir: str | None) -> tuple[StartLevel, ...]:
    """:func:`start_levels` of the install's ``LOMAX.EXE``; the first level alone if unreadable."""
    fallback = tuple(
        StartLevel(label, section, sublevel, True)
        for label, section, sublevel in DEMO_LEVELS
    )
    if not game_dir:
        return fallback
    try:
        from .. import cli  # lazy: cli imports this package

        rows = start_levels(cli._read_exe_table(Path(game_dir)))
    except (OSError, ValueError, IndexError):
        return fallback
    return rows or fallback


def _level_label(level: tuple[int, int]) -> str:
    for label, section, sublevel in DEMO_LEVELS:
        if (section, sublevel) == level:
            return label
    return f"section {level[0]} sub-level {level[1]}"


@dataclass(frozen=True)
class Report:
    install: InstallStatus
    sfx_folder: bool
    sfx: SfxReport
    libraries: LibraryReport
    hint: str
    music: MusicReport
    keys: str
    level: tuple[int, int]
    start: str = ""
    output: str = ""
    text_box: str = ""
    debug: str = "none"
    found_via: str = ""
    title: str = ""

    def format(self) -> str:
        """Names and numbers only: no file contents, no digests."""
        install = self.install.summary()
        if self.install.root is not None:
            install += f" [{self.install.root}]"
        if describe_via(self.found_via):
            install += f" ({describe_via(self.found_via)})"
        bundled = self.hint == "bundled"  # frozen build: SDL2 ships inside it
        mixer = "yes" if self.libraries.mixer_found else f"no ({self.hint})"
        sdl = "yes" if self.libraries.sdl2_found else f"no ({self.hint})"
        if bundled:
            mixer = sdl = "bundled"
        music = self.music
        track = "unknown" if music.level_track is None else music.level_track
        sfx_folder = "found" if self.sfx_folder else "not found"
        sfx = (
            f"Sound effects: SFX folder {sfx_folder}, "
            f"{self.sfx.readable} of {self.sfx.total} readable, SDL2_mixer {mixer}"
        )
        size = "OK" if music.size_ok else "not passed"
        lines = [
            f"Install: {install}",
            sfx,
            f"Music: cue {'not found' if music.cue is None else music.cue}",
            f"  {music.audio_tracks} audio tracks, size check {size}",
            f"  {_level_label(self.level)} -> disc track {track}",
            f"  {music.verdict}",
        ]
        if music.reason:
            lines.append(f"  reason: {music.reason}")
        lines.append(f"Display: SDL2 {sdl}")
        lines.append(f"Keys: {self.keys} ({_KEY_SUMMARY[self.keys]})")
        if self.start:
            lines.append(f"Start: {self.start}")
        if self.title:
            lines.append(f"Title: {self.title}")
        if self.output:
            lines.append(f"Output: {self.output}")
        if self.text_box:
            lines.append(f"Text box: {self.text_box}")
        lines.append(f"Debug: {self.debug}")
        return "\n".join(lines)


def _start_summary(settings: LauncherSettings) -> str:
    level = settings.level
    text = f"section {level[0]} sub-level {level[1]}"
    for label, section, sublevel in DEMO_LEVELS:
        if (section, sublevel) == level:
            text += f" ({label})"
    play = "Play opens the level map"
    if settings.modern and settings.unlock_map:
        play = "Play opens the unlocked level map, the save is not written"
    elif settings.modern and _active_debug(settings):
        play = "Play skips the map and the save (debug options on)"
    return f"{play}; debug start level {text}"


def _title_summary(settings: LauncherSettings) -> str:
    """Whether Play shows the title: the box, or a debug option (modern profile), skips it."""
    debug = settings.unlock_map or _active_debug(settings)
    if settings.skip_title or (settings.modern and debug):
        return "skipped"
    return "shown before the level map"


def _output_summary(settings: LauncherSettings) -> str:
    mode = settings.widescreen if settings.modern else "off"
    text = f"{_SOURCE_WIDTH[mode]}x240 source"
    if mode != "off":
        text += f" ({mode})"
    parts = [text]
    if settings.modern and settings.filter == "sharp":
        parts.append("filter sharp")
    if settings.modern and settings.sprite_scale != "none":
        text = f"sprite scaling x{settings.sprite_scale}"
        if settings.sprite_scale == "4":
            text += " (may not reach 60 fps on slower machines)"
        parts.append(text)
    if settings.fullscreen:
        parts.append("fullscreen")
    return ", ".join(parts)


def _active_debug(settings: LauncherSettings) -> tuple[str, ...]:
    return tuple(
        flag.removeprefix("--debug-")
        for key, _label, flag in DEBUG_OPTIONS
        if getattr(settings, key)
    )


def _debug_summary(settings: LauncherSettings) -> str:
    unlock = ("unlock-map",) if settings.unlock_map else ()
    active = " ".join(_active_debug(settings) + unlock)
    if not active:
        return "none"
    if not settings.modern:
        return f"none (the authentic profile ignores: {active})"
    return active


def build_report(
    settings: LauncherSettings,
    env: Mapping[str, str],
    *,
    platform: str | None = None,
    frozen: bool | None = None,
    os_release_text: str | None = None,
    finder: Callable[[str], str | None] = ctypes.util.find_library,
    level_track: LevelTrack = default_level_track,
    found_via: str = "",
) -> Report:
    platform = sys.platform if platform is None else platform
    frozen = getattr(sys, "frozen", False) if frozen is None else frozen
    if os_release_text is None and platform.startswith("linux"):
        os_release_text = _read_os_release()
    status = validate_install(settings.game_dir)
    root = status.root
    try:
        sfx_folder = root is not None and audio.find_sfx_dir(root) is not None
    except OSError:
        sfx_folder = False
    return Report(
        install=status,
        sfx_folder=sfx_folder,
        sfx=sfx_report(root),
        libraries=sdl_libraries(finder),
        hint=install_hint(os_release_text, platform, frozen),
        music=music_report(
            root,
            settings.cd_image,
            env,
            settings.level,
            settings.music,
            level_track,
        ),
        keys=settings.keys,
        level=settings.level,
        start=_start_summary(settings),
        title=_title_summary(settings),
        output=_output_summary(settings),
        text_box=settings.textbox if settings.modern else "original (authentic)",
        debug=_debug_summary(settings),
        found_via=found_via,
    )


def copy_text(
    report: Report, version: str = __version__, platform_string: str = ""
) -> str:
    return (
        f"lomax-modern {version}\nPlatform: {platform_string or sys.platform}\n"
        f"{report.format()}"
    )


# -- play --------------------------------------------------------------------


def play_blocker(settings: LauncherSettings) -> str | None:
    """Why Play cannot start, or ``None``."""
    status = validate_install(settings.game_dir)
    return None if status.ok else status.summary()


def _path_arg(value: str) -> str:
    """Keep a path that starts with ``-`` from being read as a flag."""
    return os.path.join(".", value) if value.startswith("-") else value


def play_argv(
    settings: LauncherSettings,
    *,
    start_at_level: bool = False,
    new_game: bool = False,
    frozen: bool | None = None,
    executable: str | None = None,
) -> list[str]:
    """The ``play`` subprocess command line.

    With neither keyword (the Play button) no level option is passed, so ``play`` opens
    the title screen and then the level map with the save. ``start_at_level``
    ("Debug: start at a level") passes ``settings.level`` (a bonus level as
    ``--bonus N``); ``play`` then neither reads nor writes the save. ``new_game``
    ("Start over") passes ``--new-game`` and drops the debug options, which ``play``
    refuses with it. The other debug options make ``play`` skip the map and the save, unless
    ``unlock_map`` is on: that passes ``--unlock-map`` (Play only; modern profile).
    ``skip_title`` passes ``--no-title``, except for a level start, which has no title.

    A frozen (PyInstaller) build re-executes itself without ``-m lomax_modern``: its own
    entry point dispatches to the CLI.
    """
    if not settings.game_dir:
        raise ConfigError("no game folder chosen")
    if new_game and start_at_level:
        raise ConfigError("start over cannot be combined with a level start")
    frozen = getattr(sys, "frozen", False) if frozen is None else frozen
    argv = [executable or sys.executable]
    if not frozen:
        argv += ["-m", "lomax_modern"]
    section, sublevel = settings.level
    argv += ["play", _path_arg(settings.game_dir)]
    if new_game:
        argv.append("--new-game")
    if start_at_level and START_FLAG_AVAILABLE:
        number = bonus_number(settings.level)
        if number is None:
            argv += [START_FLAGS[0], str(section), START_FLAGS[1], str(sublevel)]
        else:
            argv += [BONUS_FLAG, str(number)]
    argv.append("--modern" if settings.modern else "--authentic")
    argv += ["--keys", settings.keys]
    if not settings.sound:
        argv.append("--no-sound")
    elif settings.four_channels:
        argv.append("--4channels")
    if not settings.music:
        argv.append("--no-music")
    else:
        if settings.cd_image:
            argv += ["--cd-image", _path_arg(settings.cd_image)]
        argv += ["--music-volume", str(settings.music_volume)]
    # `play --authentic` refuses --widescreen and --filter sharp, so only
    # --fullscreen is emitted in authentic mode. The launcher never passes
    # --scanlines (it is a `play` command-line option only).
    if settings.modern:
        if WIDESCREEN_FLAG_AVAILABLE and settings.widescreen != "off":
            argv += ["--widescreen", settings.widescreen]
        if FILTER_FLAG_AVAILABLE and settings.filter == "sharp":
            argv += ["--filter", "sharp"]
        # `play --authentic` (untouched art) refuses --sprite-scale, so only the modern
        # profile passes it.
        if SPRITE_SCALE_FLAG_AVAILABLE and settings.sprite_scale != "none":
            argv += ["--sprite-scale", settings.sprite_scale]
    if FULLSCREEN_FLAG_AVAILABLE and settings.fullscreen:
        argv.append("--fullscreen")
    # `play --authentic` means the original box; the look is passed only in the
    # modern profile, and always explicitly so a later default change cannot
    # silently alter a saved choice.
    if settings.modern:
        argv += ["--textbox", settings.textbox]
    # CTL-C4: medium is `play`'s own default; `play --authentic` has vibration off.
    if settings.modern and settings.rumble != DEFAULT_INTENSITY:
        argv += ["--rumble", settings.rumble]
    # DBG-1: QA options; `play --authentic` refuses them, so the authentic profile drops all four.
    if settings.modern and not new_game:
        for (key, _label, flag), available in zip(
            DEBUG_OPTIONS,
            (
                DEBUG_LIVES_FLAG_AVAILABLE,
                DEBUG_HELMET_FLAG_AVAILABLE,
                DEBUG_SPARE_FLAG_AVAILABLE,
                DEBUG_WEAPONS_FLAG_AVAILABLE,
            ),
            strict=True,
        ):
            if available and getattr(settings, key):
                argv.append(flag)
    # MAP-11b: only Play has a map to unlock.
    if settings.modern and settings.unlock_map and not (new_game or start_at_level):
        argv.append(UNLOCK_MAP_FLAG)
    if settings.skip_title and not start_at_level:
        argv.append(NO_TITLE_FLAG)
    if settings.debug_log:  # both profiles: it changes the log, not the game
        argv += ["--log-level", "debug"]
    # E2E-2: both profiles; recording changes neither the game nor what is saved.
    if settings.record_play:
        argv.append("--record-tape")
    return argv


def start_over_argv(
    settings: LauncherSettings,
    confirm: Callable[[str, str], bool],
    *,
    frozen: bool | None = None,
    executable: str | None = None,
) -> list[str] | None:
    """The "Start over" command line, or ``None`` unless ``confirm(title, question)``."""
    question = START_OVER_QUESTION_NO_TITLE if settings.skip_title else START_OVER_QUESTION
    if not confirm(START_OVER_TITLE, question):
        return None
    return play_argv(settings, new_game=True, frozen=frozen, executable=executable)


def test_vibration(
    intensity: str,
    *,
    opener: Callable[[], Any] = open_pads,
    sleep: Callable[[float], None] = time.sleep,
) -> str:
    """The "Test vibration" button: the Magic-box pattern once; returns the status text."""
    if intensity == "off":
        return "Vibration is off."
    try:
        with opener() as pads:
            if not pads.infos():
                return "No controller found."
            if not play_test(SdlRumbleSink(pads), intensity, sleep):
                return f"Not tested: {NO_VIBRATION}."
    except SDL2MissingError:
        return "Cannot test vibration: SDL2 is not installed."
    except Exception as exc:  # noqa: BLE001 - a broken SDL must not close the launcher
        return f"Cannot test vibration: {exc}"
    return "Vibration test sent."


test_vibration.__test__ = False  # the name starts like a pytest test; it is not one


def exit_summary(code: int, lines: Sequence[str], keep: int = 5) -> str:
    """Status text after the game process ends."""
    if code == 0:
        return "Game closed."
    tail = [line.rstrip() for line in lines if line.strip()][-keep:]
    return "\n".join([f"Game exited with code {code}.", *tail])


_EXAMPLE_FILES = {"none": "none.png", "2": "x2.png", "4": "x4.png"}


def examples_dir() -> Path:
    """The package folder holding the sprite-scaling example screenshots (UPS-5)."""
    return Path(__file__).resolve().parent.parent / "assets" / "upscale-examples"


def example_image(choice: str, base: Path | None = None) -> Path | None:
    """Example PNG for a ``sprite_scale`` value, or None if unknown or missing."""
    name = _EXAMPLE_FILES.get(choice)
    if name is None:
        return None
    path = (examples_dir() if base is None else Path(base)) / name
    return path if path.is_file() else None
