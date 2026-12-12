"""Standard streams for windowed (no console) frozen executables (FL62).

A PyInstaller ``--windowed`` Windows exe starts with ``sys.stdin``, ``sys.stdout``
and ``sys.stderr`` set to ``None``; every ``print`` would then raise.  This module
gives them a harmless replacement and, for a frozen exe, a log file.
"""

from __future__ import annotations

import os
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import TextIO

LOG_NAME = "launcher.log"


def user_data_dir(
    env: Mapping[str, str] | None = None, platform: str | None = None
) -> Path:
    """Per-user state folder: ``%LOCALAPPDATA%`` on Windows, else ``$XDG_STATE_HOME``."""
    env = os.environ if env is None else env
    platform = sys.platform if platform is None else platform
    if platform == "win32":
        local = env.get("LOCALAPPDATA")
        base = Path(local) if local else Path.home() / "AppData" / "Local"
    else:
        xdg = env.get("XDG_STATE_HOME")
        base = Path(xdg) if xdg else Path.home() / ".local" / "state"
    return base / "lomax-modern"


def _devnull(mode: str) -> TextIO:
    return open(os.devnull, mode, encoding="utf-8")


def ensure_std_streams(
    *, frozen: bool | None = None, log_dir: Path | None = None
) -> None:
    """Replace ``None`` standard streams.

    stdin becomes an empty ``os.devnull`` reader.  When stdout/stderr are ``None``
    they append (UTF-8) to ``launcher.log`` in ``log_dir`` (default
    :func:`user_data_dir`) if the program is frozen and that file can be opened,
    otherwise they write to ``os.devnull``.
    """
    frozen = bool(getattr(sys, "frozen", False)) if frozen is None else frozen
    if sys.stdin is None:
        sys.stdin = _devnull("r")
    if sys.stdout is not None and sys.stderr is not None:
        return
    log: TextIO | None = None
    if frozen:
        try:
            folder = user_data_dir() if log_dir is None else log_dir
            folder.mkdir(parents=True, exist_ok=True)
            log = open(folder / LOG_NAME, "a", encoding="utf-8", buffering=1)  # noqa: SIM115 - lives for the process
        except OSError:
            log = None
    if sys.stdout is None:
        sys.stdout = log or _devnull("w")
    if sys.stderr is None:
        sys.stderr = log or _devnull("w")
