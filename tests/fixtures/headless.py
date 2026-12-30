"""Test-run environment for a Linux machine with no desktop session (sandbox, CI).

Only what is unset is filled in, so a developer's own settings and a real display win.
"""

from __future__ import annotations

import sys
import tempfile
from collections.abc import MutableMapping


def apply_headless_defaults(
    environ: MutableMapping[str, str], platform: str = sys.platform
) -> str | None:
    """Fill in SDL's needs; return the runtime folder this call created, if any.

    ``SDL_VIDEODRIVER=dummy`` only when there is no display, so tests that open a real
    window keep doing so.  Windows and macOS always have a native driver: untouched.
    """
    if not platform.startswith("linux"):
        return None
    chosen = ("DISPLAY", "WAYLAND_DISPLAY", "SDL_VIDEODRIVER", "SDL_VIDEO_DRIVER")
    if not any(environ.get(name) for name in chosen):
        environ["SDL_VIDEODRIVER"] = "dummy"
    if environ.get("XDG_RUNTIME_DIR"):
        return None
    created = tempfile.mkdtemp(prefix="lomax-xdg-")  # mode 0700, as the spec asks
    environ["XDG_RUNTIME_DIR"] = created
    return created
