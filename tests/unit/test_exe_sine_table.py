"""``read_sine_table``: the Mega platform's path table, read from a synthetic PE."""

from __future__ import annotations

import struct

import pytest

from lomax_modern.exe_tables import (
    SINE_TABLE_COUNT,
    SINE_TABLE_VA,
    ExeLayoutError,
    read_sine_table,
)
from tests.fixtures.pe import IMAGE_BASE, SectionSpec, build_pe


def _values() -> list[int]:
    return [((i * 37) % 65536) - 32768 for i in range(SINE_TABLE_COUNT)]  # invented


def _exe(tmp_path, data: bytes, va: int = SINE_TABLE_VA, raw: int = 0x800):
    path = tmp_path / "LOMAX.EXE"
    path.write_bytes(build_pe([SectionSpec(".data", va - IMAGE_BASE, raw, data)]))
    return path


def test_reads_1024_s16_through_the_section_mapping(tmp_path) -> None:
    vals = _values()
    path = _exe(tmp_path, struct.pack("<1024h", *vals))
    assert read_sine_table(path) == tuple(vals)


def test_table_inside_a_larger_section_uses_the_offset(tmp_path) -> None:
    vals = _values()
    lead = 0x100
    data = b"\xaa" * lead + struct.pack("<1024h", *vals) + b"\x55" * 8
    path = _exe(tmp_path, data, va=SINE_TABLE_VA - lead)
    assert read_sine_table(path) == tuple(vals)


def test_out_of_range_raises(tmp_path) -> None:
    path = _exe(tmp_path, struct.pack("<512h", *_values()[:512]))  # table cut short
    with pytest.raises(ExeLayoutError):
        read_sine_table(path)
    path = _exe(tmp_path, b"\0" * 4096, va=SINE_TABLE_VA + 0x10000)
    with pytest.raises(ExeLayoutError):
        read_sine_table(path)


def test_not_a_pe_raises(tmp_path) -> None:
    path = tmp_path / "LOMAX.EXE"
    path.write_bytes(b"not an exe")
    with pytest.raises(ExeLayoutError):
        read_sine_table(path)
