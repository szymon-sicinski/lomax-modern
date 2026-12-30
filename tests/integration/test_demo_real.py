"""The install's own ``DEMOS`` recordings (``file-formats.md`` §2.70.f, roadmap 62 §5.3).

Set ``LOMAX_GAME_DIR`` to a game folder with ``DEMOS/`` to run these.  The files are only
read; the output is integers.
"""

from __future__ import annotations

import os

import pytest

from lomax_modern.engine.demo import (
    find_recordings,
    input_from_word,
    parse_recording,
    recording_name,
)

GAME_DIR = os.environ.get("LOMAX_GAME_DIR")
RECORDINGS = find_recordings(GAME_DIR) if GAME_DIR else ()

pytestmark = [
    pytest.mark.realgame,
    pytest.mark.skipif(
        not RECORDINGS, reason="set LOMAX_GAME_DIR to a Lomax installation with DEMOS/ to run"
    ),
]

#: (section, sub-level) of the 14 files, the table of roadmap 62 §5.3 ((23, 0) and (23, 1)
#: are the language menu and the title).
LEVELS = (
    (2, 1), (3, 0), (5, 0), (7, 0), (8, 0), (9, 0), (10, 0),
    (11, 0), (13, 1), (14, 0), (16, 0), (19, 0), (23, 0), (23, 1),
)  # fmt: skip

#: Way-out tick of the eight playlist demos (§2.70.f), by (section, sub-level).
WAY_OUT_TICK = {
    (10, 0): 2585,
    (2, 1): 2765,
    (11, 0): 2464,
    (3, 0): 2166,
    (14, 0): 3077,
    (5, 0): 1864,
    (7, 0): 2944,
    (16, 0): 9669,
}

#: Held bits with no ``Input`` field: look down/up, pause, and the two unbound ones.
UNMAPPED_BITS = 0x0001 | 0x0004 | 0x0200 | 0x0400 | 0x0800


def _recording(level: tuple[int, int]):
    by_name = {path.name.upper(): path for path in RECORDINGS}
    return parse_recording(by_name[recording_name(*level)].read_bytes())


def test_the_file_list_is_the_roadmap_table() -> None:
    assert [p.name.upper() for p in RECORDINGS] == [recording_name(*lv) for lv in LEVELS]


def test_every_recording_parses_into_mapped_input() -> None:
    for level in LEVELS:
        got = _recording(level)
        print(len(got.records), got.ticks)
        assert got.records
        words = [record.held for record in got.records]
        assert not any(word & UNMAPPED_BITS for word in words)
        for word in words:
            move = input_from_word(word)
            assert not (move.left and move.right)
            assert not (move.up and move.down)
        assert got.ticks >= WAY_OUT_TICK.get(level, 1)


def test_the_ending_recording_is_about_155_seconds() -> None:
    # The original's clock is 155 s x 60; the recording also covers the weapon-wheel time
    # the clock does not count (§2.70.f) and runs on past the way out [derived].
    ticks = _recording((16, 0)).ticks
    assert 155 * 60 <= ticks <= 155 * 60 * 11 // 10
