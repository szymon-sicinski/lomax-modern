"""Read a ``DEMOS/DEMOxxNy.DAT`` recording and play it as an input script.

The format is ``docs/file-formats.md`` §2.70.f: 4-byte records of two little-endian
``u16`` (held-key word, count n); the word is held for n + 1 ticks, and the word
``0x7FFF`` ends the list.  The original's poll puts that word in place of the game's held
word (§2.70.f), so its bits are the keyboard's bits (§2.28.a).  The newly-pressed edges
are not recorded; the engine derives them from the previous tick, as for a keyboard.

Script tick 0 is the recording's tick 1, the first tick after the level is built.  The
recordings are read from the user's own install and are optional: without ``DEMOS/``
there are none.
"""

from __future__ import annotations

import bisect
import itertools
import struct
from dataclasses import dataclass
from pathlib import Path

from .entities import Input
from .run import InputScript
from .state import GameState

#: The held word that ends a recording (§2.70.f).
END_MARK = 0x7FFF
_RECORD = struct.Struct("<HH")

#: ``Input`` field -> held-word mask (§2.28.a).  ``run`` tests both of 0x000A (§2.17.d).
#: Look down/up (0x0001, 0x0004) and Pause (0x0800) have no ``Input`` field and are dropped.
HELD_MASKS = {
    "left": 0x8000,
    "right": 0x2000,
    "up": 0x1000,
    "down": 0x4000,
    "jump": 0x0040,
    "throw": 0x0020,
    "weapon": 0x0080,
    "select": 0x0100,
    "run": 0x000A,
    "spare": 0x0010,
}


class DemoError(ValueError):
    """The bytes are not a whole recording."""


@dataclass(frozen=True)
class DemoRecord:
    """One held-key word and the number of ticks (n + 1) it is held."""

    held: int
    ticks: int


@dataclass(frozen=True)
class Recording:
    records: tuple[DemoRecord, ...]

    @property
    def ticks(self) -> int:
        """The recording's length."""
        return sum(record.ticks for record in self.records)


def parse_recording(data: bytes) -> Recording:
    """Decode ``data`` up to the end mark; what follows the mark is padding.

    Empty data is a recording of no ticks.  Raises :class:`DemoError` when the length is
    not a whole number of records or the end mark is missing.
    """
    if len(data) % _RECORD.size:
        raise DemoError(f"recording is {len(data)} bytes, not a multiple of {_RECORD.size}")
    records: list[DemoRecord] = []
    for held, count in _RECORD.iter_unpack(data):
        if held == END_MARK:
            break
        records.append(DemoRecord(held, count + 1))
    else:
        if data:
            raise DemoError(f"recording of {len(data)} bytes has no end mark")
    return Recording(tuple(records))


def input_from_word(word: int) -> Input:
    """The :class:`Input` of one held-key word, bit for bit (no left/right priority)."""
    return Input(**{name: bool(word & mask) for name, mask in HELD_MASKS.items()})


def demo_script(recording: Recording) -> InputScript:
    """A script that replays ``recording``; nothing is held after it ends."""
    ends = list(itertools.accumulate(record.ticks for record in recording.records))
    inputs = [input_from_word(record.held) for record in recording.records]

    def script(tick: int, _state: GameState) -> Input:
        index = bisect.bisect_right(ends, tick)
        if tick >= 0 and index < len(inputs):
            return inputs[index]
        return Input()

    return script


def recording_name(section: int, sublevel: int) -> str:
    """The file name for a level (§2.10.b): both numbers plus one."""
    return f"DEMO{section + 1:02d}N{sublevel + 1}.DAT"


def find_recordings(game_dir: str | Path) -> tuple[Path, ...]:
    """The install's recordings in name order; empty when there is no ``DEMOS/`` folder."""
    root = Path(game_dir)
    if not root.is_dir():
        return ()
    for folder in root.iterdir():
        if folder.name.upper() == "DEMOS" and folder.is_dir():
            files = (p for p in folder.iterdir() if p.name.upper().endswith(".DAT"))
            return tuple(sorted(files, key=lambda p: p.name.upper()))
    return ()
