"""Synthetic fixtures for the bundle smoke test (FL62).

``python build/smoke_fixtures.py <outdir>`` writes, under ``<outdir>``:

* ``disc/synth.cue`` + ``disc/synth.bin``: a data track (MODE1/2352 sectors with the
  sync pattern and header, zero payload) and one short audio track of a generated
  sine tone; and
* ``game/``: the same synthetic install the unit tests use (a stub ``LOMAX.EXE``,
  generated ``.WLD`` container, silent ``.WAV`` stubs).

It prints ``cue: <path>`` and ``game: <path>``.  No game bytes: every value is
computed here or in ``tests/fixtures``.
"""

from __future__ import annotations

import math
import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SECTOR = 2352
SYNC = b"\x00" + b"\xff" * 10 + b"\x00"
DATA_SECTORS = 2
AUDIO_SECTORS = 4


def _msf(sector: int) -> str:
    return f"{sector // 4500:02d}:{sector // 75 % 60:02d}:{sector % 75:02d}"


def _data_sector(index: int) -> bytes:
    minutes, seconds, frames = index // 4500, index // 75 % 60, index % 75
    bcd = bytes(((v // 10) << 4) | (v % 10) for v in (minutes, seconds, frames))
    return (SYNC + bcd + b"\x01").ljust(SECTOR, b"\x00")


def _tone(sectors: int, freq: int = 440) -> bytes:
    out = bytearray()
    for i in range(sectors * SECTOR // 4):
        v = int(8000 * math.sin(2 * math.pi * freq * i / 44100))
        out += struct.pack("<hh", v, -v)
    return bytes(out)


def write_disc(folder: Path) -> Path:
    """Write the synthetic disc under ``folder``; return the ``.cue`` path."""
    folder.mkdir(parents=True, exist_ok=True)
    payload = b"".join(_data_sector(i) for i in range(DATA_SECTORS))
    (folder / "synth.bin").write_bytes(payload + _tone(AUDIO_SECTORS))
    cue = folder / "synth.cue"
    cue.write_text(
        'FILE "synth.bin" BINARY\n'
        "  TRACK 01 MODE1/2352\n"
        "    INDEX 01 00:00:00\n"
        "  TRACK 02 AUDIO\n"
        f"    INDEX 01 {_msf(DATA_SECTORS)}\n",
        encoding="utf-8",
    )
    return cue


def write_install(folder: Path) -> Path:
    """Write the synthetic install (the unit tests' builder) and return it."""
    sys.path.insert(0, str(ROOT))
    try:
        from tests.fixtures.install import build_install
    finally:
        sys.path.remove(str(ROOT))
    # MEDIEVAL.WLD is the world the launcher's install check requires.
    return build_install(folder, worlds=("MEDIEVAL", "VILLAGE"))


def main(argv: list[str] | None = None) -> int:
    args = sys.argv[1:] if argv is None else argv
    if len(args) != 1:
        print("usage: smoke_fixtures.py <outdir>", file=sys.stderr)
        return 2
    out = Path(args[0])
    print(f"cue: {write_disc(out / 'disc')}")
    print(f"game: {write_install(out / 'game')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
