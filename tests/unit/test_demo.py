"""The ``DEMOS`` recording reader (``file-formats.md`` §2.70.f), synthetic bytes only."""

from __future__ import annotations

import struct

import pytest

from lomax_modern.engine.demo import (
    END_MARK,
    DemoError,
    DemoRecord,
    demo_script,
    find_recordings,
    input_from_word,
    parse_recording,
    recording_name,
)
from lomax_modern.engine.entities import Input


def recording(*records: tuple[int, int], end: bool = True, padding: bytes = b"") -> bytes:
    """Hand-built ``(held word, count n)`` pairs, then the end mark."""
    data = b"".join(struct.pack("<HH", word, n) for word, n in records)
    if end:
        data += struct.pack("<HH", END_MARK, 0)
    return data + padding


def test_records_are_little_endian_word_and_count_held_one_tick_more() -> None:
    # Spelled out: word 0x2040 (Right + Jump) for n = 2, then nothing held for n = 0.
    got = parse_recording(b"\x40\x20\x02\x00\x00\x00\x00\x00\xff\x7f\x00\x00")
    assert got.records == (DemoRecord(0x2040, 3), DemoRecord(0, 1))
    assert got.ticks == 4


def test_a_large_count_is_unsigned() -> None:
    assert parse_recording(recording((0x2000, 0xFFFF))).ticks == 0x10000


def test_end_mark_stops_reading_and_ignores_the_padding() -> None:
    data = recording((0x8000, 4), padding=struct.pack("<HH", 0x2000, 9) * 3)
    got = parse_recording(data)
    assert got.records == (DemoRecord(0x8000, 5),)
    assert got.ticks == 5


def test_empty_data_and_a_lone_end_mark_are_zero_ticks() -> None:
    for data in (b"", recording()):
        got = parse_recording(data)
        assert got.records == ()
        assert got.ticks == 0
        assert demo_script(got)(0, None) == Input()


@pytest.mark.parametrize(
    "data",
    [
        b"\x00",  # half a word
        b"\x00\x20\x05",  # half a record
        recording((0x2000, 1))[:-1],  # odd length, cut inside the end record
        recording((0x2000, 1))[:-2],  # not a whole number of records
        recording((0x2000, 1), end=False),  # whole records, no end mark
    ],
)
def test_malformed_data_is_a_demo_error(data: bytes) -> None:
    with pytest.raises(DemoError):
        parse_recording(data)


def test_script_holds_each_word_for_n_plus_one_ticks_then_nothing() -> None:
    n = 3
    script = demo_script(parse_recording(recording((0x2000, n), (0x8040, 1))))
    right, left_jump = Input(right=True), Input(left=True, jump=True)
    got = [script(tick, None) for tick in range(8)]
    assert got == [right, right, right, right, left_jump, left_jump, Input(), Input()]
    assert script(0, None) == right
    assert script(n, None) == right
    assert script(n + 1, None) == left_jump
    assert script(10_000, None) == Input()
    assert script(-1, None) == Input()


@pytest.mark.parametrize(
    ("bit", "field"),
    [
        (0x8000, "left"),
        (0x2000, "right"),
        (0x1000, "up"),
        (0x4000, "down"),
        (0x0040, "jump"),
        (0x0020, "throw"),
        (0x0080, "weapon"),
        (0x0100, "select"),
        (0x0008, "run"),
        (0x0002, "run"),  # no keyboard source, but part of the run mask 0x000A
        (0x0010, "spare"),
    ],
)
def test_each_held_bit_drives_its_input_field_only(bit: int, field: str) -> None:
    assert input_from_word(bit) == Input(**{field: True})


@pytest.mark.parametrize("bit", [0x0001, 0x0004, 0x0800, 0x0200, 0x0400])
def test_bits_the_engine_has_no_input_for_are_dropped(bit: int) -> None:
    assert input_from_word(bit) == Input()


def test_recording_name_is_section_and_sublevel_plus_one() -> None:
    assert recording_name(2, 1) == "DEMO03N2.DAT"
    assert recording_name(16, 0) == "DEMO17N1.DAT"


def test_a_missing_demos_folder_means_no_recordings(tmp_path) -> None:
    assert find_recordings(tmp_path) == ()
    assert find_recordings(tmp_path / "nowhere") == ()


def test_recordings_are_found_in_name_order_whatever_the_case(tmp_path) -> None:
    folder = tmp_path / "Demos"
    folder.mkdir()
    for name in ("DEMO04N1.DAT", "demo03n2.dat", "notes.txt"):
        (folder / name).write_bytes(recording())
    assert [p.name for p in find_recordings(tmp_path)] == ["demo03n2.dat", "DEMO04N1.DAT"]
