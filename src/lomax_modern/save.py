"""MAP-03: the save file -- one versioned JSON document per installation.

``docs/roadmap/57-map-and-autosave-milestone.md`` (D6; Q20-Q24, R5, R9).  The file holds the
carried state and the furthest section reached; there are no per-section snapshots (Q6) and no
checksum or obfuscation (Q24).  It lives in the per-user **data** directory, not next to the
config by intent, although on macOS both conventions name the same folder.

AGENTS rule 6: this module owns the operation.  It refuses to write, move or create anything
inside the game folder, and writes atomically.  A file this build does not understand is moved
aside, never rewritten.

Nothing here depends on the engine's progress model: :class:`SaveData` is the file's own shape,
and MAP-04 maps between the two.
"""

from __future__ import annotations

import json
import logging
import os
import sys
import tempfile
from collections.abc import Mapping
from dataclasses import dataclass, fields
from pathlib import Path

from .engine.bonus import BONUS_LEVELS
from .engine.entities import COINS_PER_LIFE, MAX_LIVES, STARTING_LIVES
from .engine.hits import FREED_BONUS_AT
from .install import is_inside_tree

__all__ = [
    "SAVE_VERSION",
    "SaveData",
    "SaveError",
    "default_save_path",
    "load_save",
    "reset_save",
    "write_save",
]

log = logging.getLogger(__name__)

#: Schema version of the save file, written by every save.  A version bump needs a migration
#: in :data:`_MIGRATIONS`, or the player's save is set aside as damaged.
SAVE_VERSION = 2

#: ``old version -> the values of the fields it did not have``.  Any other old version is unknown.
#: Version 1 (the first released format) had no ``bonus_cursor``.
_MIGRATIONS = {1: {"bonus_cursor": 0}}

WEAPON_SLOTS = 6
#: The largest count the engine sets (pots and the debug grant).
MAX_WEAPON_COUNT = 99
#: The story has 21 sections (§2.66.b).  The cap to the modelled ones is not applied here (Q26).
LAST_STORY_SECTION = 20

#: ``field -> (lowest, highest)``; a value outside is clamped, not rejected.
_RANGES = {
    "lives": (0, MAX_LIVES),
    "coins": (0, COINS_PER_LIFE - 1),  # 100 coins become a life
    "freed_lemmings": (0, FREED_BONUS_AT - 1),  # the counter restarts at 50
    "weapon_select": (0, WEAPON_SLOTS - 1),
    "furthest_section": (0, LAST_STORY_SECTION),
    "bonus_cursor": (0, BONUS_LEVELS - 1),
}


class SaveError(Exception):
    """A save value has the wrong type, or the file may not or could not be written."""


def _clamped(name: str, value: object, low: int, high: int) -> int:
    if not isinstance(value, int) or isinstance(value, bool):
        raise SaveError(f"{name} must be an integer")
    return min(max(value, low), high)


@dataclass(frozen=True)
class SaveData:
    """What is saved (Q20).  The defaults are a new game's.

    Wrong types raise :class:`SaveError`; integers out of range are clamped.
    """

    lives: int = STARTING_LIVES
    coins: int = 0
    freed_lemmings: int = 0
    helmet: bool = False
    spare_helmet: bool = False
    weapon_select: int = 1
    weapon_counts: tuple[int, ...] = (0,) * WEAPON_SLOTS
    furthest_section: int = 0
    bonus_cursor: int = 0  # the next bonus level (roadmap 58, D4)

    def __post_init__(self) -> None:
        for name, (low, high) in _RANGES.items():
            object.__setattr__(self, name, _clamped(name, getattr(self, name), low, high))
        for name in ("helmet", "spare_helmet"):
            if not isinstance(getattr(self, name), bool):
                raise SaveError(f"{name} must be true or false")
        counts = self.weapon_counts
        if not isinstance(counts, (list, tuple)) or len(counts) != WEAPON_SLOTS:
            raise SaveError(f"weapon_counts must be a list of {WEAPON_SLOTS} integers")
        object.__setattr__(
            self,
            "weapon_counts",
            tuple(_clamped("weapon_counts", n, 0, MAX_WEAPON_COUNT) for n in counts),
        )


def default_save_path(
    env: Mapping[str, str] | None = None, platform: str | None = None
) -> Path:
    """Where the save lives: ``<per-user data dir>/lomax-modern/save.json`` (Q23).

    Windows: ``%LOCALAPPDATA%``, else ``%APPDATA%``, else ``~/AppData/Local``.  macOS:
    ``~/Library/Application Support``.  Elsewhere: ``$XDG_DATA_HOME`` if it is absolute (the XDG
    rule), else ``~/.local/share``.  ``env`` and ``platform`` default to this process's.
    """
    env = os.environ if env is None else env
    platform = sys.platform if platform is None else platform
    home_key = "USERPROFILE" if platform == "win32" else "HOME"

    def home() -> Path:
        value = env.get(home_key)
        return Path(value) if value else Path.home()

    if platform == "win32":
        appdata = env.get("LOCALAPPDATA") or env.get("APPDATA")
        base = Path(appdata) if appdata else home() / "AppData" / "Local"
    elif platform == "darwin":
        base = home() / "Library" / "Application Support"
    else:
        xdg = env.get("XDG_DATA_HOME")
        base = Path(xdg) if xdg and Path(xdg).is_absolute() else home() / ".local" / "share"
    return base / "lomax-modern" / "save.json"


def _inside(path: Path, game_dir: str | Path) -> bool:
    if is_inside_tree(path, game_dir):
        return True
    # A case-insensitive filesystem or a bind mount can name the folder in another way.
    target = path.resolve()
    root = Path(game_dir).expanduser()
    return root.exists() and any(
        node.exists() and os.path.samefile(node, root) for node in (target, *target.parents)
    )


def _refuse_game_folder(path: Path, game_dir: str | Path) -> None:
    """Refuse ``path`` if it, or the directory it is written in, is inside ``game_dir``.

    Both matter: a link outside can point into the game, and replacing a link that sits inside
    the game writes there although its target is outside.
    """
    try:
        refused = _inside(path, game_dir) or _inside(path.parent, game_dir)
    except (OSError, RuntimeError) as exc:  # RuntimeError: a link loop before Python 3.13
        raise SaveError(f"{path}: cannot check the save location ({exc})") from None
    if refused:
        raise SaveError(f"{path}: refusing to write the save inside the game folder")


def write_save(path: str | Path, data: SaveData, game_dir: str | Path) -> None:
    """Write ``data`` atomically: a temporary file next to ``path``, fsync, then replace.

    Raises :class:`SaveError`; a failed or interrupted write leaves the old file as it was.
    """
    path = Path(path).expanduser()
    try:
        _write_save(path, data, game_dir)
    except SaveError as exc:
        log.warning("save refused: write: %s", exc)
        raise
    log.info("save written: slot=%s furthest_section=%d", path.name, data.furthest_section)


def _write_save(path: Path, data: SaveData, game_dir: str | Path) -> None:
    _refuse_game_folder(path, game_dir)
    mapping = {"version": SAVE_VERSION}
    mapping.update({item.name: getattr(data, item.name) for item in fields(SaveData)})
    payload = json.dumps(mapping, indent=2) + "\n"
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        fd, staged = tempfile.mkstemp(prefix=f".{path.name}.", suffix=".tmp", dir=path.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(payload)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(staged, path)
        except BaseException:  # also Ctrl-C: never leave the temporary file behind
            Path(staged).unlink(missing_ok=True)
            raise
    except OSError as exc:
        raise SaveError(f"{path}: cannot write the save ({exc})") from None


def _move_aside(path: Path) -> Path:
    """Rename ``path`` to the first free ``<name>.bad-<n>``; an earlier one is never replaced."""
    number = 1
    while True:
        target = path.with_name(f"{path.name}.bad-{number}")
        try:
            target.open("x").close()  # reserves the name
        except FileExistsError:
            number += 1
            continue
        try:
            os.replace(path, target)
        except OSError:
            target.unlink(missing_ok=True)
            raise
        return target


def _parse(raw: bytes) -> tuple[SaveData | None, str]:
    """``(data, "")``, or ``(None, why the file cannot be used)``."""
    try:
        mapping = json.loads(raw.decode("utf-8"))
    except (ValueError, RecursionError):
        return None, "is damaged (not readable JSON)"
    if not isinstance(mapping, dict):
        return None, "is damaged (not a JSON object)"
    version = mapping.get("version")
    if not isinstance(version, int) or isinstance(version, bool):
        return None, "is damaged (no version number)"
    if version > SAVE_VERSION:
        return None, "was written by a newer version of lomax-modern"
    if version != SAVE_VERSION:
        added = _MIGRATIONS.get(version)
        if added is None:
            return None, "has an unknown version"
        mapping.update(added)  # in memory only: reading never rewrites the file
        log.debug("save read: version %d migrated to %d in memory", version, SAVE_VERSION)
    names = [item.name for item in fields(SaveData)]
    missing = [name for name in names if name not in mapping]
    if missing:
        return None, f"is damaged (missing {missing[0]})"
    try:
        return SaveData(**{name: mapping[name] for name in names}), ""
    except SaveError as exc:
        return None, f"is damaged ({exc})"


def load_save(
    path: str | Path, game_dir: str | Path | None = None, *, move_bad: bool = True
) -> tuple[SaveData | None, str | None]:
    """Read the save: ``(data, notice)``; ``data`` is ``None`` for a new game.  Never raises.

    A missing file gives no notice.  A damaged, unknown or newer file is renamed aside and a
    one-line notice says so.  A file that cannot be read at all is left where it is.  With
    ``game_dir``, a file inside the game folder is not renamed.  With ``move_bad=False`` nothing
    on disk is changed at all (a debug run).
    """
    path = Path(path).expanduser()
    try:
        if not path.exists():
            log.debug("save read: no file %s, new game", path.name)
            return None, None
        if not path.is_file():  # a directory, or a pipe that would block the read
            log.warning("save refused: load: %s is not a regular file", path.name)
            return None, f"Save file {path} is not a regular file; starting a new game."
        raw = path.read_bytes()
    except OSError as exc:
        log.warning("save refused: load: %s cannot be read (%s)", path.name, exc.strerror)
        return None, f"Save file {path} cannot be read ({exc.strerror}); starting a new game."

    data, problem = _parse(raw)
    if data is not None:
        log.info("save load: slot=%s furthest_section=%d", path.name, data.furthest_section)
        return data, None
    log.warning("save refused: load: %s %s", path.name, problem)
    if not move_bad:
        log.debug("save read: %s left as it is", path.name)
        return None, f"Save file {path} {problem}; left as it is, starting a new game."
    try:
        if game_dir is not None:
            _refuse_game_folder(path, game_dir)
        aside = _move_aside(path)
    except (OSError, SaveError) as exc:
        log.debug("save read: %s could not be moved aside (%s)", path.name, exc)
        return None, f"Save file {path} {problem} and could not be moved; starting a new game."
    log.debug("save read: %s kept as %s", path.name, aside.name)
    return None, f"Save file {path} {problem}; kept as {aside.name}, starting a new game."


def reset_save(path: str | Path, game_dir: str | Path) -> str | None:
    """``--new-game`` (Q22): replace the save with a new game's.

    A file this build cannot use is moved aside first and its notice returned; if it cannot be
    moved, nothing is overwritten and :class:`SaveError` is raised.
    """
    path = Path(path).expanduser()
    _refuse_game_folder(path, game_dir)
    data, notice = load_save(path, game_dir)
    if data is None and notice is not None and os.path.lexists(path):
        log.warning("save refused: reset: %s was not overwritten", path.name)
        raise SaveError(notice.replace("starting a new game", "not overwriting it"))
    log.info("save reset: new game")
    write_save(path, SaveData(), game_dir)
    return notice
