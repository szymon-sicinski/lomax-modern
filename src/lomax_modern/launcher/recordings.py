"""E2E-2: the launcher's recordings, without a toolkit: list, coverage, verify, delete, export.

Writes only into the recordings folder (verify results, deletions), a temporary folder (the
verify job's files) and the zip the user asks for, never inside the game folder.
"""

from __future__ import annotations

import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile
import zlib
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from .. import __version__
from ..engine import recording as rec
from ..engine.tape import TapeError, rle_decode, rle_encode
from ..runlog import commit_id, in_game_folder

#: The verify results, beside the recordings (not ``*.json``: ``engine.tape`` runs those).
CACHE_NAME = "verify-results.cache"
SAVE_NOTE = (
    "Recording does not change saving. Play and Start over save progress as usual (unless a "
    "debug option above turns the save off). A level started with Record or Start level never "
    "reads or writes the save."
)
RECORD_NOTE = (
    "Record starts that level with recording on: the save is not read or written. Finish the "
    "level, then press Esc. A red REC mark shows while recording."
)

COVERED, UNCHECKED, FAILED, NONE = "covered", "unchecked", "failed", "none"
STATUS_TEXT = {
    COVERED: "covered",
    UNCHECKED: "completed, not checked yet",
    FAILED: "only failed or outdated recordings",
    NONE: "no recording",
}

_NAME = re.compile(r"-(\d{8}-\d{6})-(?:completed|died|quit)(?:-\d+)?\.json$")
_LEVEL_ID = re.compile(r"\d{1,3}\.\d{1,3}|[A-Za-z0-9]{1,16}:\d{1,3}")


def build_key() -> str:
    """What a verify result is valid for."""
    return f"{__version__}+{commit_id()}"


def _game_key(game_dir: str | None) -> int:
    return zlib.crc32(str(game_dir or "").encode("utf-8", "backslashreplace"))


@dataclass(frozen=True)
class Entry:
    path: Path
    level_id: str
    outcome: str
    ticks: int
    commit: str
    debug: tuple[str, ...]
    #: ``YYYY-MM-DD HH:MM``, from the file name, else the file's time.
    date: str
    size: int
    mtime_ns: int
    #: A playthrough shipped with the repository or bundle, not one of the user's files.
    committed: bool = False

    @property
    def key(self) -> str:
        return ("committed/" if self.committed else "") + self.path.name

    @property
    def completed(self) -> bool:
        return self.outcome == "completed"

    @property
    def length(self) -> str:
        seconds = round(self.ticks / 60)
        return f"{seconds // 60}:{seconds % 60:02d}"


_cache: dict[tuple[Path, int, int, bool], Entry | None] = {}


def _read_entry(path: Path, committed: bool) -> Entry | None:
    try:
        stat = path.stat()
    except OSError:
        return None
    key = (path, stat.st_size, stat.st_mtime_ns, committed)
    if key not in _cache:
        try:
            data = rec.parse_recording(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, ValueError):
            _cache[key] = None
        else:
            found = _NAME.search(path.name)
            when = time.localtime(stat.st_mtime)
            if found:
                try:
                    when = time.strptime(found[1], "%Y%m%d-%H%M%S")
                except ValueError:
                    pass
            build = data.get("build")
            commit = build.get("commit", "unknown") if isinstance(build, dict) else "unknown"
            _cache[key] = Entry(
                path,
                data["level"],
                data["outcome"],
                len(data["hero"]),
                str(commit),
                tuple(sorted(data["debug"])),
                time.strftime("%Y-%m-%d %H:%M", when),
                stat.st_size,
                stat.st_mtime_ns,
                committed,
            )
    return _cache[key]


def scan(folder: Path | None, *, committed: bool = False) -> list[Entry]:
    """The readable recordings of ``folder``, newest first."""
    if folder is None:
        return []
    try:
        paths = list(folder.glob("*.json"))
    except OSError:
        return []
    found = [entry for path in paths if (entry := _read_entry(path, committed))]
    return sorted(found, key=lambda e: (e.date, e.path.name), reverse=True)


# -- levels and coverage ---------------------------------------------------------------------


@dataclass(frozen=True)
class Level:
    level: rec.PlayableLevel
    name: str

    @property
    def level_id(self) -> str:
        return self.level.level_id


def levels(table) -> list[Level]:
    """Every level ``play`` can start, named as the map names it (``LEVEL N``) plus the part."""
    from ..engine.mapscreen import label_text
    from ..engine.sections import resolve_level

    playable = rec.playable_levels(table)
    named = []
    for level in playable:
        if level.kind == "bonus":
            name = f"Bonus level {level.sublevel + 1}"
        else:
            name = label_text(level.section)
            parts = sum(other.section == level.section for other in playable)
            if level.kind == "boss":
                name += ", boss"
            elif parts > 1:
                name += f", part {level.sublevel + 1}"
            name += f" ({resolve_level(table, level.section, level.sublevel).world})"
        named.append(Level(level, name))
    return named


@dataclass(frozen=True)
class Row:
    level: Level
    status: str

    @property
    def covered(self) -> bool:
        return self.status == COVERED


def coverage(
    playable: Sequence[Level], entries: Iterable[Entry], verdicts: Mapping[str, Verdict]
) -> list[Row]:
    """Covered = a recording completes the level **and** replays on this build."""
    by_level: dict[str, list[Entry]] = {}
    for entry in entries:
        by_level.setdefault(entry.level_id, []).append(entry)
    rows = []
    for level in playable:
        mine = by_level.get(level.level_id, [])
        results = [verdicts.get(e.key) for e in mine if e.completed]
        if any(v is not None and v.passed for v in results):
            status = COVERED
        elif None in results:
            status = UNCHECKED
        else:
            status = FAILED if mine else NONE
        rows.append(Row(level, status))
    return rows


def summary(rows: Sequence[Row]) -> str:
    missing = [row.level.name for row in rows if not row.covered]
    text = f"{len(rows) - len(missing)} of {len(rows)} levels covered"
    return f"{text}, missing: {'; '.join(missing)}" if missing else f"{text}."


# -- verify results ---------------------------------------------------------------------------


@dataclass(frozen=True)
class Verdict:
    #: ``None``: the replay could not run (no level data, a damaged file).
    passed: bool | None
    failed_tick: int | None = None
    reason: str = ""

    @property
    def text(self) -> str:
        if self.passed is None:
            return "cannot check"
        if self.passed:
            return "pass"
        return f"FAIL at tick {self.failed_tick}"


class Verdicts:
    """The results for one build and game folder, kept in the recordings folder."""

    def __init__(self, folder: Path | None, game_dir: str | None) -> None:
        self.path = None if folder is None else folder / CACHE_NAME
        self.stamp = {"build": build_key(), "game": _game_key(game_dir)}
        self._data: dict = {}
        #: Results that could not run: kept for this window only.
        self._errors: dict[tuple, Verdict] = {}
        if self.path is not None:
            try:
                data = json.loads(self.path.read_text(encoding="utf-8"))
                self._data = data if isinstance(data, dict) else {}
            except (OSError, UnicodeError, ValueError, RecursionError):
                pass

    def _stamp_of(self, entry: Entry) -> dict:
        return {**self.stamp, "size": entry.size, "mtime_ns": entry.mtime_ns}

    def get(self, entry: Entry) -> Verdict | None:
        error = self._errors.get((entry.key, entry.mtime_ns))
        if error is not None:
            return error
        found = self._data.get(entry.key)
        if not isinstance(found, dict):
            return None
        if any(found.get(k) != v for k, v in self._stamp_of(entry).items()):
            return None
        return Verdict(
            found.get("passed") is True, found.get("failed_tick"), str(found.get("reason", ""))
        )

    def of(self, entries: Iterable[Entry]) -> dict[str, Verdict]:
        return {e.key: v for e in entries if (v := self.get(e)) is not None}

    def put(self, entry: Entry, verdict: Verdict) -> None:
        if verdict.passed is None:
            self._errors[entry.key, entry.mtime_ns] = verdict
            return
        self._errors.pop((entry.key, entry.mtime_ns), None)
        self._data[entry.key] = {
            **self._stamp_of(entry),
            "passed": verdict.passed,
            "failed_tick": verdict.failed_tick,
            "reason": verdict.reason,
        }
        self._write()

    def forget(self, entry: Entry) -> None:
        self._errors.pop((entry.key, entry.mtime_ns), None)
        if self._data.pop(entry.key, None) is not None:
            self._write()

    def _write(self) -> None:
        if self.path is None or not self.path.parent.is_dir():
            return
        try:
            temp = self.path.with_name(self.path.name + ".tmp")
            temp.write_text(json.dumps(self._data) + "\n", encoding="utf-8")
            temp.replace(self.path)
        except OSError:
            pass  # only the memory of a check is lost


# -- the verify job ---------------------------------------------------------------------------


def verify_argv(
    game_dir: str,
    list_file: Path,
    out_file: Path,
    *,
    frozen: bool | None = None,
    executable: str | None = None,
) -> list[str]:
    frozen = bool(getattr(sys, "frozen", False)) if frozen is None else frozen
    argv = [executable or sys.executable]
    if not frozen:
        argv += ["-m", "lomax_modern"]
    return [
        *argv,
        "verify-recordings",
        f"--game-dir={game_dir}",
        f"--list={list_file}",
        f"--out={out_file}",
        "--no-log",  # a check must not push game run logs out
    ]


class VerifyJob:
    """Replays ``entries`` headless in another process, so the window stays responsive.

    Results come back through a file: a windowed Windows exe may have no usable stdout.
    """

    def __init__(self, game_dir: str, entries: Sequence[Entry]) -> None:
        self.entries = list(entries)
        self._reported = 0
        self._folder = Path(tempfile.mkdtemp(prefix="lomax-verify-"))
        self._out = self._folder / "results.jsonl"
        try:
            listing = self._folder / "files.txt"
            listing.write_text(
                "".join(f"{e.path}\n" for e in self.entries), encoding="utf-8"
            )
            self.process = subprocess.Popen(
                verify_argv(game_dir, listing, self._out),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        except OSError:
            self._clean()
            raise

    @property
    def pending(self) -> list[Entry]:
        return self.entries[self._reported :]

    def poll(self) -> tuple[list[tuple[Entry, Verdict]], bool]:
        """The new results and whether the job is over."""
        code = self.process.poll()  # before reading: nothing written after it is missed
        try:
            text = self._out.read_text(encoding="utf-8")
        except OSError:
            text = ""
        results = []
        for line in text.split("\n")[:-1][self._reported :]:  # whole lines only
            data = json.loads(line)
            entry = self.entries[self._reported]
            self._reported += 1
            results.append(
                (entry, Verdict(data["passed"], data["failed_tick"], data["reason"]))
            )
        if code is None:
            return results, False
        for entry in self.pending:
            results.append((entry, Verdict(None, reason=f"the check stopped (exit {code})")))
        self._reported = len(self.entries)
        self._clean()
        return results, True

    def stop(self) -> None:
        if self.process.poll() is None:
            self.process.kill()
            self.process.wait()
        self._clean()

    def _clean(self) -> None:
        shutil.rmtree(self._folder, ignore_errors=True)


# -- delete and export ------------------------------------------------------------------------


def delete(entries: Iterable[Entry], verdicts: Verdicts) -> list[str]:
    """Delete the user's recordings; the names that could not be removed."""
    failed = []
    for entry in entries:
        if entry.committed:
            continue
        try:
            entry.path.unlink(missing_ok=True)
        except OSError:
            failed.append(entry.path.name)
            continue
        verdicts.forget(entry)
    return failed


def _word(value: object, pattern: str) -> str:
    text = str(value)
    return text if re.fullmatch(pattern, text) else "unknown"


def _numbers(value: object) -> object:
    """``value`` if it is a number, flag or list of numbers, else 0."""
    if isinstance(value, list):
        return [v if isinstance(v, int) else 0 for v in value]
    return value if isinstance(value, int) else 0


def clean_recording(data: dict) -> dict:
    """Only the fields the format has: numbers, flags, level/world names and the build."""
    if not _LEVEL_ID.fullmatch(data["level"]) or len(data["load"]["world"]) > 16:
        raise TapeError("recording: unexpected level or world name")
    build = data.get("build")
    build = build if isinstance(build, dict) else {}
    carried_names = (*rec._CARRIED_INTS, *rec._CARRIED_FLAGS, "weapon_counts")
    out = {
        key: data[key]
        for key in (
            "format", "version", "level", "bonus", "has_next", "has_next_section", "debug",
            "seed", "view_w", "check_every", "start_check", "hero", "world", "outcome",
            "completed_tick", "deaths", "end_check",
        )
    }  # fmt: skip
    out["build"] = {
        "version": _word(build.get("version"), r"\d{1,3}(\.\d{1,3}){1,3}[a-z0-9]{0,6}"),
        "commit": _word(build.get("commit"), r"[0-9a-f]{4,40}"),
    }
    out["platform"] = _word(data.get("platform"), r"win32|linux|darwin")
    out["profile"] = _word(data.get("profile"), r"modern|authentic")
    out["sprite_scale"] = _numbers(data.get("sprite_scale", 1))
    out["load"] = {k: data["load"][k] for k in ("world", "playfield", "backdrop", "variant")}
    out["entry"] = {k: data["entry"][k] for k in ("kind", "skip_entry")}
    for key in ("carried", "result"):
        out[key] = {n: _numbers(data[key][n]) for n in carried_names if n in data[key]}
    out["keys"] = rle_encode(list(rle_decode(data["keys"])))
    return out


def export_zip(
    entries: Sequence[Entry], folder: str | Path, game_dir: str | None
) -> tuple[Path, int]:
    """One zip of ``entries`` in ``folder``; ``(path, files written)``.

    Each file is rebuilt from the known fields and renamed from them, so nothing the user (or
    an editor) added to a file or its name goes out.  Raises ``OSError`` or ``ValueError``.
    """
    folder = Path(folder)
    if in_game_folder(folder, (game_dir,)):
        raise ValueError("choose a folder outside the game folder")
    members: dict[str, str] = {}
    for entry in entries:
        data = clean_recording(rec.parse_recording(entry.path.read_text(encoding="utf-8")))
        when = re.sub(r"\D", "", entry.date)
        stem = f"{data['level'].replace(':', '-')}-{when[:8]}-{when[8:]}-{data['outcome']}"
        name, number = f"{stem}.json", 1
        while name in members:
            number += 1
            name = f"{stem}-{number}.json"
        members[name] = json.dumps(data, separators=(",", ":")) + "\n"
    if not members:
        raise ValueError("nothing selected")
    stem = f"lomax-recordings-{time.strftime('%Y%m%d-%H%M%S')}"
    path, number = folder / f"{stem}.zip", 1
    while path.exists():
        number += 1
        path = folder / f"{stem}-{number}.zip"
    with zipfile.ZipFile(path, "x", zipfile.ZIP_DEFLATED) as out:
        for name, text in members.items():
            out.writestr(name, text)
    return path, len(members)


def run_report(new: Sequence[Entry], names: Mapping[str, str], target: str | None) -> str:
    """What a finished run recorded; with ``target``, whether it counted."""
    done = ", ".join(
        f"{names.get(e.level_id, e.level_id)}: {e.outcome}" for e in reversed(new)
    )
    if target is None:
        return f"Recorded {done}." if new else "Nothing was recorded."
    name = names.get(target, target)
    if any(e.level_id == target and e.completed for e in new):
        return f"{name}: completed. Checking that it replays..."
    if any(e.level_id == target for e in new):
        return f"{name}: did NOT count, the level was not completed."
    return f"{name}: did NOT count, nothing was recorded for it."
