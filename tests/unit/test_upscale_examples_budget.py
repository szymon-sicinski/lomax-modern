"""Budget for the committed screenshots: sprite-scaling examples and README pictures.

Reads only file names, sizes and the 24-byte PNG header; never any pixels.
"""

from __future__ import annotations

import struct
from pathlib import Path

import pytest

import lomax_modern

FOLDER = Path(lomax_modern.__file__).parent / "assets" / "upscale-examples"
README_FOLDER = Path(__file__).resolve().parents[2] / "docs" / "screenshots"
README_NAMES = {
    "original-view.png",
    "widescreen.png",
    "title-menu.png",
    "level-map.png",
    "launcher.png",
}
MAX_FILE = 400 * 1024
MAX_TOTAL = 1024 * 1024
#: folder, allowed names, largest width, largest height
FOLDERS = {
    "examples": (FOLDER, {"none.png", "x2.png", "x4.png"}, 1280, 960),
    # The launcher window is taller than a game frame.
    "readme": (README_FOLDER, README_NAMES, 1280, 1600),
}


def _entries(folder: Path) -> list[Path]:
    return sorted(folder.iterdir()) if folder.is_dir() else []


@pytest.mark.parametrize("which", FOLDERS)
def test_only_the_named_files(which: str) -> None:
    folder, allowed, _width, _height = FOLDERS[which]
    for entry in _entries(folder):
        assert entry.is_file(), f"unexpected entry {entry.name}"
        assert entry.name in allowed, f"unexpected file {entry.name}"


@pytest.mark.parametrize("which", FOLDERS)
def test_sizes_within_budget(which: str) -> None:
    sizes = [e.stat().st_size for e in _entries(FOLDERS[which][0])]
    assert all(size <= MAX_FILE for size in sizes)
    assert sum(sizes) <= MAX_TOTAL


@pytest.mark.parametrize("which", FOLDERS)
def test_header_dimensions_within_budget(which: str) -> None:
    folder, _allowed, max_width, max_height = FOLDERS[which]
    for entry in _entries(folder):
        with entry.open("rb") as handle:
            head = handle.read(24)
        assert head[:8] == b"\x89PNG\r\n\x1a\n", entry.name
        width, height = struct.unpack(">II", head[16:24])
        assert width <= max_width and height <= max_height, entry.name
