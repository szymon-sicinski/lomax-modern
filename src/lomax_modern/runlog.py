"""One log file per run, outside the game folder (docs/roadmap/61-logging-plan.md).

``cli.main`` hands every command to :func:`run`.  Records of the ``lomax_modern``
logger (and its children) go through a bounded queue to a listener thread, which
formats and writes them: the calling thread only enqueues.  Use lazy ``%``-args
and do not mutate them afterwards.

A log starts with ``RUN START <id>`` and a clean exit ends with ``RUN END``.  A
log without ``RUN END`` was a crash or a kill, and the next run says so.
Logging never makes a command fail: if no log can be written, it runs without.

The writer thread passes every record through :mod:`.redact`.  ``faulthandler``
cannot: it writes a native crash dump from C.  It goes to a ``.fault`` file beside
the log, and :func:`recover_faults` redacts it into the log.
"""

from __future__ import annotations

import copy
import faulthandler
import logging
import logging.handlers
import os
import platform
import queue
import re
import shlex
import subprocess
import sys
import threading
import time
from collections.abc import Callable, Iterable, Mapping, Sequence
from pathlib import Path

from . import __version__
from ._console import user_data_dir
from .install import is_inside_tree
from .redact import Redactor, allowed_env

LOGGER_NAME = "lomax_modern"
KEEP_RUNS = 10
KEEP_BYTES = 20 * 1024 * 1024
RUN_BYTES = 5 * 1024 * 1024
#: Part of :data:`RUN_BYTES` held back for ``RUN END`` / ``RUN CRASH``.
RESERVE_BYTES = 128 * 1024
LINE_CHARS = 2000
QUEUE_SIZE = 10000
LEVELS = {"info": logging.INFO, "debug": logging.DEBUG}
LATEST_NAME = "latest.log"
BUILD_ID_NAME = "_build_id.txt"

_RUN_FILE = re.compile(r"lomax-(\d{8}-\d{6})-(\d+)(?:-\d+)?\.log")
_END_LINE = re.compile(rb"^\S+ \S+ INFO lomax_modern: RUN END ", re.MULTILINE)
_FAULT_FILE = re.compile(r"lomax-\d{8}-\d{6}-(\d+)(?:-\d+)?\.fault")
_START_LINE = re.compile(rb"^\S+ \S+ INFO lomax_modern: RUN START ", re.MULTILINE)
#: ``extra`` of a record that may use the reserve and is never dropped.
_ESSENTIAL = {"runlog_essential": True}

log = logging.getLogger(LOGGER_NAME)
# Without an open run log (library use) warnings are not echoed to stderr: the
# callers already print what the user has to see.
log.addHandler(logging.NullHandler())
_active: RunLog | None = None


# -- where -------------------------------------------------------------------


def in_game_folder(folder: Path, game_dirs: Iterable[str | None]) -> bool:
    for game_dir in game_dirs:
        if game_dir and is_inside_tree(folder, game_dir):
            return True
    # A game folder nobody named on this command line still has its executable.
    resolved = folder.expanduser().resolve()
    return any(
        (parent / name).is_file()
        for parent in (resolved, *resolved.parents)
        for name in ("LOMAX.EXE", "lomax.exe", "Lomax.exe")
    )


def log_dir(
    env: Mapping[str, str] | None = None,
    platform_name: str | None = None,
    game_dirs: Iterable[str | None] = (),
) -> Path | None:
    """``LOMAX_LOG_DIR``, else ``<user_data_dir>/logs``; ``None`` inside a game folder."""
    env = os.environ if env is None else env
    override = env.get("LOMAX_LOG_DIR")
    folder = (
        Path(override).expanduser()
        if override
        else user_data_dir(env, platform_name) / "logs"
    )
    return None if in_game_folder(folder, game_dirs) else folder


# -- build id ----------------------------------------------------------------


def _git_commit(root: Path) -> str | None:
    if not (root / ".git").exists():
        return None
    try:
        result = subprocess.run(
            ["git", "-C", str(root), "rev-parse", "--short", "HEAD"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return result.stdout.strip() or None if result.returncode == 0 else None


def commit_id(*, frozen: bool | None = None) -> str:
    """The git commit: asked from git in a checkout, read from the bundle if frozen."""
    frozen = bool(getattr(sys, "frozen", False)) if frozen is None else frozen
    if not frozen:
        return _git_commit(Path(__file__).resolve().parents[2]) or "unknown"
    bundle = getattr(sys, "_MEIPASS", None)
    folder = Path(bundle) / "lomax_modern" if bundle else Path(__file__).parent
    try:
        return (folder / BUILD_ID_NAME).read_text(encoding="utf-8").strip() or "unknown"
    except OSError:
        return "unknown"


def write_build_id(folder: str | Path, root: str | Path) -> Path:
    """Write the commit of checkout ``root`` for the PyInstaller spec to bundle."""
    path = Path(folder) / BUILD_ID_NAME
    path.write_text((_git_commit(Path(root)) or "unknown") + "\n", encoding="utf-8")
    return path


# -- files -------------------------------------------------------------------


def run_logs(folder: Path) -> list[Path]:
    """The run logs in ``folder``, oldest first (other files are not ours)."""
    found = []
    try:
        for path in folder.iterdir():
            match = _RUN_FILE.fullmatch(path.name)
            if match:
                try:
                    found.append((match.group(1), path.stat().st_mtime_ns, path.name, path))
                except OSError:
                    continue
    except OSError:
        return []
    return [entry[-1] for entry in sorted(found)]


def sweep(
    folder: Path, keep_runs: int, keep_bytes: int, paths: Sequence[Path] | None = None
) -> None:
    """Delete the oldest logs (the run logs, else ``paths``) until both limits hold."""
    logs = []
    for path in run_logs(folder) if paths is None else paths:
        try:
            logs.append((path, path.stat().st_size))
        except OSError:
            continue
    count, total = len(logs), sum(size for _, size in logs)
    for path, size in logs:
        if count <= keep_runs and total <= keep_bytes:
            break
        try:
            path.unlink()
        except OSError:  # in use (Windows) or not ours to delete
            continue
        count, total = count - 1, total - size


def _pid_alive(pid: int) -> bool:
    if sys.platform == "win32":  # os.kill(pid, 0) would send CTRL_C_EVENT here
        import ctypes

        kernel32 = ctypes.windll.kernel32
        handle = kernel32.OpenProcess(0x1000, False, pid)  # QUERY_LIMITED_INFORMATION
        if not handle:
            return False
        code = ctypes.c_ulong()
        ok = kernel32.GetExitCodeProcess(handle, ctypes.byref(code))
        kernel32.CloseHandle(handle)
        return bool(ok) and code.value == 259  # STILL_ACTIVE
    try:
        os.kill(pid, 0)
    except PermissionError:
        return True
    except (OSError, OverflowError):
        return False
    return True


def crashed_previous_run(folder: Path, *, include_own: bool = True) -> Path | None:
    """The newest finished process's log, if it has ``RUN START`` and no ``RUN END``."""
    for path in reversed(run_logs(folder)):
        pid = int(_RUN_FILE.fullmatch(path.name).group(2))
        if pid == os.getpid():
            if not include_own:
                continue  # asked from inside a run: its own log has no end yet
        elif _pid_alive(pid):
            continue  # still running: not a crash
        try:
            data = path.read_bytes()
        except OSError:
            return None
        return path if _START_LINE.search(data) and not _END_LINE.search(data) else None
    return None


def _create(folder: Path) -> tuple[Path, int]:
    stem = f"lomax-{time.strftime('%Y%m%d-%H%M%S')}-{os.getpid()}"
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_APPEND | getattr(os, "O_BINARY", 0)
    for number in range(100):
        path = folder / (f"{stem}-{number}.log" if number else f"{stem}.log")
        try:
            return path, os.open(path, flags, 0o600)
        except FileExistsError:
            continue
    raise FileExistsError(f"no free log name for {stem} in {folder}")


def _point_latest(folder: Path, name: str) -> None:
    temporary = folder / f"{LATEST_NAME}.{os.getpid()}"
    try:
        temporary.write_text(name + "\n", encoding="utf-8")
        os.replace(temporary, folder / LATEST_NAME)
    except OSError:
        temporary.unlink(missing_ok=True)


# -- native crash dumps ------------------------------------------------------


def recover_faults(folder: Path, redactor: Redactor | None = None) -> None:
    """Redact each finished run's ``.fault`` file into its log and delete it.

    Call it before a log is read for sharing: a native crash leaves only that file.
    """
    try:
        found = sorted(folder.glob("lomax-*.fault"))
    except OSError:
        return
    for path in found:
        match = _FAULT_FILE.fullmatch(path.name)
        if not match:
            continue
        pid = int(match.group(1))
        if pid != os.getpid() and _pid_alive(pid):
            continue
        if _active is not None and path == _active.path.with_suffix(".fault"):
            continue  # faulthandler still writes to it
        _merge_fault(path, redactor or Redactor())


def _merge_fault(path: Path, redactor: Redactor) -> None:
    target = path.with_suffix(".log")
    try:
        dump = path.read_bytes().decode("utf-8", "replace")
        if dump and target.is_file():
            stat = target.stat()
            text = "native crash dump (faulthandler):\n" + redactor(dump)
            data = text.encode("utf-8", "backslashreplace")
            with target.open("ab") as stream:
                stream.write(data[: max(0, RUN_BYTES - stat.st_size)])
            os.utime(target, ns=(stat.st_atime_ns, stat.st_mtime_ns))  # keep the order
        path.unlink()
    except OSError:
        pass


# -- handlers ----------------------------------------------------------------


class _Enqueue(logging.handlers.QueueHandler):
    """Never blocks and never formats: a full queue drops the record and counts it."""

    def __init__(self, records: queue.Queue) -> None:
        super().__init__(records)
        self.dropped = 0

    def prepare(self, record: logging.LogRecord) -> logging.LogRecord:
        return record  # the stock method would format on the calling thread

    def enqueue(self, record: logging.LogRecord) -> None:
        try:
            if getattr(record, "runlog_essential", False):
                self.queue.put(record, timeout=2.0)
            else:
                self.queue.put_nowait(record)
        except queue.Full:
            self.dropped += 1


class _Listener(logging.handlers.QueueListener):
    def enqueue_sentinel(self) -> None:
        # the stock put_nowait raises on a full queue
        self.queue.put(self._sentinel, timeout=10.0)


class _Writer(logging.Handler):
    """Writes to the run's file descriptor: redaction, line cap, run cap, dropped count."""

    def __init__(
        self, fd: int, source: _Enqueue, cap: int, reserve: int, redactor: Redactor
    ) -> None:
        super().__init__()
        self.redact = redactor
        self.setFormatter(
            logging.Formatter(
                "%(asctime)s.%(msecs)03d %(levelname)s %(name)s: %(message)s",
                "%Y-%m-%d %H:%M:%S",
            )
        )
        self.stream = os.fdopen(fd, "ab")
        self.source = source
        self.cap = cap
        self.reserve = reserve
        self.size = 0
        self.truncated = False
        self.reported = 0

    def _redacted(self, record: logging.LogRecord) -> logging.LogRecord:
        """A copy whose message, traceback and stack are safe to write."""
        safe = copy.copy(record)
        if getattr(record, "runlog_essential", False):
            # our own marker text stays whole (a user called "run" must not
            # break "RUN END"): only what is put into it is redacted
            args = tuple(
                self.redact(arg) if isinstance(arg, str) else arg for arg in record.args
            )
            safe.msg = record.msg % args if args else record.msg
        else:
            safe.msg = self.redact(record.getMessage())
        safe.args = None
        if record.exc_info:
            safe.exc_text = self.redact(self.formatter.formatException(record.exc_info))
            safe.exc_info = None
        if record.stack_info:
            safe.stack_info = self.redact(record.stack_info)
        return safe

    def _encode(self, record: logging.LogRecord) -> bytes:
        # redact before the line cap: a cut secret would no longer be recognised
        lines = self.format(self._redacted(record)).split("\n")
        text = "\n".join(
            line if len(line) <= LINE_CHARS else line[: LINE_CHARS - 1] + "…"
            for line in lines
        )
        return (text + "\n").encode("utf-8", "backslashreplace")

    def _write(self, data: bytes) -> None:
        self.stream.write(data)
        self.stream.flush()
        self.size += len(data)

    def _put(self, record: logging.LogRecord) -> None:
        data = self._encode(record)
        if getattr(record, "runlog_essential", False):
            room = self.cap - self.size
            if room > 0:
                self._write(data[-room:])
            return
        if self.truncated:
            return
        if self.size + len(data) > self.cap - self.reserve:
            self.truncated = True
            data = self._encode(_note("log truncated (cap %d bytes)", self.cap))
        self._write(data)

    def report_dropped(self) -> None:
        dropped = self.source.dropped
        if dropped > self.reported:
            count, self.reported = dropped - self.reported, dropped
            self._put(_note("dropped %d log lines", count))

    def emit(self, record: logging.LogRecord) -> None:
        try:
            self.report_dropped()
            self._put(record)
        except Exception:  # noqa: BLE001 - a full disk must not end the listener
            self.handleError(record)

    def handleError(self, record: logging.LogRecord) -> None:
        pass

    def close(self) -> None:
        try:
            self.stream.close()
        except OSError:
            pass
        super().close()


def _note(message: str, *args: object) -> logging.LogRecord:
    return logging.LogRecord(LOGGER_NAME, logging.WARNING, __file__, 0, message, args, None)


# -- one run -----------------------------------------------------------------


class RunLog:
    """The open log of one run: handlers, crash hooks and the start/end markers."""

    def __init__(
        self,
        folder: Path,
        level: int,
        *,
        cap: int = RUN_BYTES,
        reserve: int = RESERVE_BYTES,
        queue_size: int = QUEUE_SIZE,
        game_dirs: Iterable[str | None] = (),
    ) -> None:
        folder.mkdir(parents=True, exist_ok=True)
        self.redact = Redactor(game_dirs=game_dirs)
        recover_faults(folder, self.redact)
        previous = crashed_previous_run(folder)
        # leave room for this run within both limits
        sweep(folder, KEEP_RUNS - 1, KEEP_BYTES - cap)
        self.path, self._fd = _create(folder)
        _point_latest(folder, self.path.name)
        self.handler = _Enqueue(queue.Queue(queue_size))
        self.writer = _Writer(self._fd, self.handler, cap, reserve, self.redact)
        self.listener = _Listener(self.handler.queue, self.writer)
        self.listener.start()
        self.started = time.monotonic()
        self._closed = False
        self._previous_state = (log.level, log.propagate)
        log.setLevel(level)
        log.propagate = False
        log.addHandler(self.handler)
        self._install_hooks()
        log.info("RUN START %s", self.path.stem, extra=_ESSENTIAL)
        if previous is not None:
            log.warning(
                "PREVIOUS RUN %s ended without RUN END (crash or kill)",
                previous.name,
                extra=_ESSENTIAL,
            )

    def _install_hooks(self) -> None:
        self._excepthook = sys.excepthook
        self._threading_excepthook = threading.excepthook

        def on_exception(kind, value, trace) -> None:
            self.crash((kind, value, trace))
            self.close()  # flush: the interpreter is on its way out
            self._excepthook(kind, value, trace)

        def on_thread_exception(args) -> None:
            if args.exc_type is not SystemExit:
                name = args.thread.name if args.thread else "?"
                self.crash(
                    (args.exc_type, args.exc_value, args.exc_traceback),
                    f"thread {name}",
                )
            self._threading_excepthook(args)

        sys.excepthook = on_exception
        threading.excepthook = on_thread_exception
        self._faulthandler_was_on = faulthandler.is_enabled()
        self._fault_fd = None
        try:
            self._fault_fd = os.open(
                self.path.with_suffix(".fault"), os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600
            )
            faulthandler.enable(file=self._fault_fd)
        except (OSError, RuntimeError, ValueError):
            pass

    def crash(self, exc_info, where: str = "main") -> None:
        log.critical("RUN CRASH (%s)", where, exc_info=exc_info, extra=_ESSENTIAL)

    def end(self, code: int, word: str | None = None) -> None:
        word = word or ("ok" if code == 0 else "failed")
        log.info(
            "RUN END %s exit=%d duration=%.3fs",
            word,
            code,
            time.monotonic() - self.started,
            extra=_ESSENTIAL,
        )

    def close(self) -> None:
        """Flush and detach everything; safe to call twice."""
        if self._closed:
            return
        self._closed = True
        sys.excepthook = self._excepthook
        threading.excepthook = self._threading_excepthook
        faulthandler.disable()  # before the descriptor closes
        if self._faulthandler_was_on and sys.__stderr__ is not None:
            try:
                faulthandler.enable(file=sys.__stderr__)
            except (OSError, RuntimeError, ValueError):
                pass
        log.removeHandler(self.handler)
        log.setLevel(self._previous_state[0])
        log.propagate = self._previous_state[1]
        try:
            self.listener.stop()
            self.writer.report_dropped()
        except (OSError, queue.Full):
            pass
        self.writer.close()
        if self._fault_fd is not None:
            os.close(self._fault_fd)
            _merge_fault(self.path.with_suffix(".fault"), self.redact)


class _Flags:
    """``argv`` for the header: redacted before quoting can split up a name."""

    def __init__(self, argv: Sequence[str], redactor: Redactor) -> None:
        self.argv, self.redact = tuple(argv), redactor

    def __str__(self) -> str:
        return shlex.join(self.redact(arg) for arg in self.argv) or "(none)"


def _header(
    argv: Sequence[str],
    level: int,
    config_path: str | Path | None,
    redactor: Redactor,
) -> None:
    log.info("lomax-modern %s commit %s", __version__, commit_id())
    log.info("os: %s %s (%s)", platform.system(), platform.release(), sys.platform)
    log.info(
        "python: %s %s, arch %s%s",
        platform.python_implementation(),
        platform.python_version(),
        platform.machine(),
        ", frozen" if getattr(sys, "frozen", False) else "",
    )
    log.info("log level: %s", logging.getLevelName(level).lower())
    log.info("flags: %s", _Flags(argv, redactor))
    log.info("config: %s", config_path)
    shown = " ".join(f"{name}={value}" for name, value in allowed_env())
    log.info("env: %s", shown or "(none)")


def level_from(flag: str | None, env: Mapping[str, str] | None = None) -> int:
    """``--log-level``, else ``LOMAX_LOG_LEVEL``, else INFO."""
    env = os.environ if env is None else env
    name = flag or env.get("LOMAX_LOG_LEVEL", "")
    return LEVELS.get(name.strip().lower(), logging.INFO)


def run(
    command: Callable[[], int],
    argv: Sequence[str],
    *,
    level: str | None = None,
    enabled: bool = True,
    config_path: str | Path | None = None,
    game_dirs: Iterable[str | None] = (),
) -> int:
    """Call ``command`` with this run's log open; return its exit code."""
    global _active
    if _active is not None:  # a nested cli.main shares the outer log
        return command()
    if not enabled:
        quiet, propagate = logging.NullHandler(), log.propagate
        log.addHandler(quiet)  # no "last resort" warnings on stderr either
        log.propagate = False
        try:
            return command()
        finally:
            log.removeHandler(quiet)
            log.propagate = propagate
    record = None
    number = level_from(level)
    game_dirs = [*game_dirs, os.environ.get("LOMAX_GAME_DIR")]
    try:
        folder = log_dir(game_dirs=game_dirs)
        if folder is None:
            print(
                "note: no log written: the log folder is inside a game folder",
                file=sys.stderr,
            )
        else:
            record = RunLog(folder, number, game_dirs=game_dirs)
    except (OSError, RuntimeError, ValueError) as exc:
        print(f"note: no log written: {exc}", file=sys.stderr)
    if record is None:
        return command()
    _active = record
    try:
        _header(argv, number, config_path, record.redact)
        try:
            code = command()
        except SystemExit as exc:
            status = exc.code
            record.end(status if isinstance(status, int) else int(status is not None))
            raise
        except KeyboardInterrupt:
            record.end(130, "interrupted")
            raise
        except BaseException:
            record.crash(sys.exc_info())
            raise
        record.end(code)
        return code
    finally:
        _active = None
        record.close()
