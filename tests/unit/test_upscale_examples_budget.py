"""Budget for the shipped sprite-scaling example screenshots (UPS-5).

Reads only file names, sizes and the 24-byte PNG header; never any pixels.
"""

from __future__ import annotations

import struct
from pathlib import Path

import lomax_modern

FOLDER = Path(lomax_modern.__file__).parent / "assets" / "upscale-examples"
ALLOWED = {"none.png", "x2.png", "x4.png"}
MAX_FILE = 400 * 1024
MAX_TOTAL = 1024 * 1024


def _entries() -> list[Path]:
    return sorted(FOLDER.iterdir()) if FOLDER.is_dir() else []


def test_only_the_three_named_files() -> None:
    entries = _entries()
    assert len(entries) <= 3
    for entry in entries:
        assert entry.is_file(), f"unexpected entry {entry.name}"
        assert entry.name in ALLOWED, f"unexpected file {entry.name}"


def test_sizes_within_budget() -> None:
    entries = _entries()
    sizes = [e.stat().st_size for e in entries]
    assert all(size <= MAX_FILE for size in sizes)
    assert sum(sizes) <= MAX_TOTAL


def test_header_dimensions_within_budget() -> None:
    for entry in _entries():
        with entry.open("rb") as handle:
            head = handle.read(24)
        assert head[:8] == b"\x89PNG\r\n\x1a\n", entry.name
        width, height = struct.unpack(">II", head[16:24])
        assert width <= 1280 and height <= 960, entry.name
