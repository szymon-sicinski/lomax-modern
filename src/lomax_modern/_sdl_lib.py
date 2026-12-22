"""Locate the SDL2 / SDL2_mixer shared libraries (FL62).

Search order, first hit wins:

1. a frozen (PyInstaller) bundle: ``sys._MEIPASS``, then the executable's folder;
2. ``ctypes.util.find_library``;
3. the platform's default file name (optional, see ``fallback``).

Everything is injectable so the order can be tested without SDL2 or Windows.
Run from source on Linux with ``fallback=None`` this is exactly
``ctypes.util.find_library(kind)``.
"""

from __future__ import annotations

import ctypes
import ctypes.util
import os
import sys
from collections.abc import Callable
from typing import Any

__all__ = ["default_name", "find_library_path"]

_NAMES = {
    "win32": {"SDL2": "SDL2.dll", "SDL2_mixer": "SDL2_mixer.dll"},
    "darwin": {
        "SDL2": "libSDL2-2.0.0.dylib",
        "SDL2_mixer": "libSDL2_mixer-2.0.0.dylib",
    },
    "linux": {
        "SDL2": "libSDL2-2.0.so.0",
        "SDL2_mixer": "libSDL2_mixer-2.0.so.0",
    },
}

#: Folders already handed to ``os.add_dll_directory`` (it is idempotent for us).
_DLL_DIRS_ADDED: set[str] = set()


def _names(platform: str) -> dict[str, str]:
    return _NAMES.get(platform, _NAMES["linux"])


def default_name(kind: str, platform: str | None = None) -> str:
    """The platform's usual file name for ``kind`` (``SDL2`` or ``SDL2_mixer``)."""
    return _names(sys.platform if platform is None else platform)[kind]


def find_library_path(
    kind: str,
    *,
    platform: str | None = None,
    frozen: bool | None = None,
    meipass: str | None = None,
    exe_dir: str | None = None,
    finder: Callable[[str], str | None] | None = None,
    exists: Callable[[str], bool] = os.path.exists,
    probe: Callable[[str], Any] | None = None,
    fallback: str | None = None,
    add_dll_directory: Callable[[str], Any] | None = None,
) -> str | None:
    """A name or path ``ctypes.CDLL`` can load for ``kind``, or ``None``.

    ``fallback``: ``None`` returns nothing when ``finder`` fails; ``"name"``
    returns the default file name unchecked; ``"probe"`` returns it only if
    ``probe(name)`` (default ``ctypes.CDLL``) does not raise ``OSError``.
    On Windows, a frozen hit also registers its folder with
    ``os.add_dll_directory`` so SDL2_mixer.dll finds SDL2.dll beside it.
    """
    platform = sys.platform if platform is None else platform
    frozen = bool(getattr(sys, "frozen", False)) if frozen is None else frozen
    if frozen:
        meipass = getattr(sys, "_MEIPASS", None) if meipass is None else meipass
        if exe_dir is None:
            exe_dir = os.path.dirname(sys.executable) if sys.executable else None
        file_name = default_name(kind, platform)
        for folder in (meipass, exe_dir):
            if not folder:
                continue
            candidate = os.path.join(folder, file_name)
            if exists(candidate):
                if platform == "win32":
                    _register_dll_directory(folder, add_dll_directory)
                return candidate

    name = (finder or ctypes.util.find_library)(kind)
    if name:
        return name

    if fallback is None:
        return None
    default = default_name(kind, platform)
    if fallback == "name":
        return default
    try:
        (probe or ctypes.CDLL)(default)
    except OSError:
        return None
    return default


def _register_dll_directory(
    folder: str, add: Callable[[str], Any] | None = None
) -> None:
    add = add or getattr(os, "add_dll_directory", None)
    if add is None or folder in _DLL_DIRS_ADDED:
        return
    try:
        add(folder)
    except OSError:
        return
    _DLL_DIRS_ADDED.add(folder)
