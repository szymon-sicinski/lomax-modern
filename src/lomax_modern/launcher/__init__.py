"""GUI launcher entry point (FL61).

Importing this package must never import :mod:`tkinter`: the CLI imports it, and the
view (:mod:`lomax_modern.launcher.gui`) is loaded only when a window is really wanted.
Every decision lives in :mod:`lomax_modern.launcher.core`.
"""

from __future__ import annotations

import argparse
import os
import platform
import sys
from collections.abc import Mapping
from pathlib import Path

__all__ = ["add_arguments", "gui_available", "main", "run"]

TKINTER_MISSING_MESSAGE = (
    "launcher: tkinter is not installed; install it (Fedora: sudo dnf install "
    "python3-tkinter, Debian/Ubuntu: sudo apt install python3-tk) or use the command "
    "line (lomax-modern --help)"
)


def add_arguments(parser: argparse.ArgumentParser) -> None:
    """The launcher's flags, shared by ``lomax-modern launcher`` and the script."""
    parser.add_argument(
        "--report",
        action="store_true",
        help="print the detection report and exit (no window; exit 1 if the install is not OK)",
    )
    parser.add_argument("--game-dir", metavar="PATH", help="unpacked game folder")
    parser.add_argument("--cd-image", metavar="PATH", help="the disc image's .cue")
    parser.add_argument(
        "--config",
        metavar="PATH",
        help="config file (default: $LOMAX_CONFIG or the platform location)",
    )


def _import_gui():
    from . import gui

    return gui


def gui_available(
    env: Mapping[str, str] | None = None, platform_name: str | None = None
) -> bool:
    """True when a display exists and tkinter imports (used by the no-argument CLI)."""
    env = os.environ if env is None else env
    platform_name = sys.platform if platform_name is None else platform_name
    has_display = env.get("DISPLAY") or env.get("WAYLAND_DISPLAY")
    if platform_name not in ("win32", "darwin") and not has_display:
        return False
    try:
        import tkinter  # noqa: F401
    except ImportError:
        return False
    return True


def run(args: argparse.Namespace) -> int:
    """Run the parsed launcher command."""
    from ..config import ConfigError, default_config_path

    config_path = (
        Path(args.config).expanduser() if args.config else default_config_path()
    )
    if args.report:
        from . import core

        try:
            settings, via = core.startup_detection(
                core.load_launcher(config_path),
                game_dir=args.game_dir,
                cd_image=args.cd_image,
            )
        except ConfigError as exc:
            print(f"launcher: {exc}", file=sys.stderr)
            return 2
        report = core.build_report(settings, os.environ, found_via=via)
        print(core.copy_text(report, platform_string=platform.platform()))
        return 0 if report.install.ok else 1

    try:
        gui = _import_gui()
    except ImportError as exc:
        if exc.name not in ("tkinter", "_tkinter"):
            raise
        print(TKINTER_MISSING_MESSAGE, file=sys.stderr)
        return 2
    return gui.run(config_path, game_dir=args.game_dir, cd_image=args.cd_image)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="lomax-modern-launcher",
        description="Launcher for lomax-modern. You need your own copy of the game.",
    )
    add_arguments(parser)
    return run(parser.parse_args(argv))
