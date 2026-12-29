"""FL54: the cue/bin reader, ``cdinfo`` and the ``play`` music switches.

Everything is synthetic: the ``.bin`` files are generated sine tones and filler in
``tmp_path`` (sparse where large); no disc bytes.

Which assertion kills which mutation:

* index conversion off by one sector (``start = msf + 1`` or ``- 1``):
  ``test_pcm_of_each_track_is_exactly_its_tone`` and
  ``test_sparse_pcm_starts_exactly_at_index01`` compare the PCM with the regenerated tone;
* PREGAP added to INDEX 01: ``test_pregap_is_recorded_but_not_added``;
* minute, second or frame arithmetic wrong: ``test_msf_conversions``;
* a track ending anywhere but at the next INDEX 01 / the file end:
  ``test_ranges_and_lengths``.
"""

from __future__ import annotations

import math
import struct
from pathlib import Path

import pytest

from lomax_modern import cdaudio
from lomax_modern.cdaudio import (
    SECTOR,
    CdAudioError,
    CueError,
    Track,
    find_cd_image,
    load_disc,
    msf_to_sectors,
    parse_cue,
    read_track_pcm,
    track_range,
)
from lomax_modern.cli import build_parser, main

FREQS = {2: 440, 3: 880, 4: 1320}


def tone(freq: int, sectors: int) -> bytes:
    """``sectors`` of a 16-bit LE stereo 44,100 Hz sine, phase 0 at the first sample."""
    out = bytearray()
    for i in range(sectors * SECTOR // 4):
        v = int(8000 * math.sin(2 * math.pi * freq * i / 44100))
        out += struct.pack("<hh", v, -v)
    return bytes(out)


def _msf(sectors: int) -> str:
    return f"{sectors // 4500:02d}:{sectors // 75 % 60:02d}:{sectors % 75:02d}"


def make_disc(
    folder: Path,
    starts: tuple[int, int, int] = (2, 5, 9),
    total: int = 14,
    tone_sectors: tuple[int, int, int] = (3, 4, 5),
    name: str = "Lomax",
) -> Path:
    """A data track (filler) and three audio tracks; returns the cue path (CRLF)."""
    folder.mkdir(parents=True, exist_ok=True)
    with open(folder / f"{name}.bin", "wb") as handle:
        handle.write(b"\x5a" * (2 * SECTOR))
        for number, start, length in zip(FREQS, starts, tone_sectors):
            handle.seek(start * SECTOR)
            handle.write(tone(FREQS[number], length))
        handle.truncate(total * SECTOR)
    lines = [
        f'FILE "{name}.bin" BINARY',
        "  TRACK 01 MODE2/2352",
        "    INDEX 01 00:00:00",
    ]
    for number, start in zip(FREQS, starts):
        lines.append(f"  TRACK {number:02d} AUDIO")
        if number == 2:
            lines.append("    PREGAP 00:02:00")
        lines.append(f"    INDEX 01 {_msf(start)}")
    cue = folder / f"{name}.cue"
    cue.write_bytes(("\r\n".join(lines) + "\r\n").encode())
    return cue


#: Starts 01:02:03, 01:10:20, 01:30:74; end 01:35:00 (a sparse ~17 MB bin).
SPARSE = {"starts": (4653, 5270, 6824), "total": 7125, "tone_sectors": (2, 2, 2)}


def test_msf_conversions() -> None:
    assert msf_to_sectors("00:00:00") == 0
    assert msf_to_sectors("00:00:74") == 74
    assert msf_to_sectors("00:01:00") == 75
    assert msf_to_sectors("01:00:00") == 4500
    assert msf_to_sectors("01:02:03") == 4653
    assert msf_to_sectors("03:14:13") == 14_563
    assert msf_to_sectors("62:12:71") == 279_971
    assert cdaudio.format_msf(14_563) == "03:14"
    assert cdaudio.format_msff(279_971) == "62:12:71"


@pytest.mark.parametrize("bad", ["00:00:75", "00:60:00", "1:2", "aa:00:00", "-1:00:00"])
def test_bad_msf(bad: str, tmp_path: Path) -> None:
    cue = tmp_path / "x.cue"
    cue.write_text(f'FILE "x.bin" BINARY\nTRACK 01 AUDIO\nINDEX 01 {bad}\n')
    with pytest.raises(CueError):
        parse_cue(cue)


def test_parse_is_tolerant(tmp_path: Path) -> None:
    cue = tmp_path / "x.cue"
    cue.write_bytes(
        b'rem hi\r\n\tfile "My Disc (Track).bin" binary\r\n track 01 audio\r\n'
        b"   index 00 00:00:00\r\n   index 01 00:02:00\r\n"
    )
    assert parse_cue(cue) == [Track(1, "AUDIO", 150, 0, "My Disc (Track).bin")]


@pytest.mark.parametrize(
    "text",
    [
        "",
        'FILE "x.bin" BINARY\n',
        'FILE "x.bin" BINARY\nTRACK 01 AUDIO\nINDEX 00 00:00:00\n',
        "TRACK 01 AUDIO\nINDEX 01 00:00:00\n",
        'FILE "x.wav" WAVE\nTRACK 01 AUDIO\nINDEX 01 00:00:00\n',
    ],
)
def test_unusable_cues(text: str, tmp_path: Path) -> None:
    cue = tmp_path / "x.cue"
    cue.write_text(text)
    with pytest.raises(CueError):
        parse_cue(cue)


def test_a_huge_file_is_not_read_as_a_cue(tmp_path: Path) -> None:
    path = tmp_path / "x.bin"
    with open(path, "wb") as handle:
        handle.truncate(cdaudio.MAX_CUE_BYTES + 1)
    with pytest.raises(CueError, match="too large"):
        parse_cue(path)


def test_pregap_is_recorded_but_not_added(tmp_path: Path) -> None:
    tracks = parse_cue(make_disc(tmp_path, **SPARSE))
    assert [t.index01 for t in tracks] == [0, 4653, 5270, 6824]
    assert [t.pregap for t in tracks] == [0, 150, 0, 0]
    assert [t.is_audio for t in tracks] == [False, True, True, True]


def test_ranges_and_lengths(tmp_path: Path) -> None:
    disc = load_disc(make_disc(tmp_path, **SPARSE))
    ranges = [track_range(disc.tracks, n, disc.file_size) for n in (1, 2, 3, 4)]
    assert ranges == [(0, 4653), (4653, 5270), (5270, 6824), (6824, 7125)]
    assert ranges[-1][1] * SECTOR == disc.file_size
    assert cdaudio.track_seconds(ranges[1]) == 617 / 75
    with pytest.raises(CueError):
        track_range(disc.tracks, 9, disc.file_size)
    with pytest.raises(CueError):  # truncated: the next start is past the end
        track_range(disc.tracks, 3, 6000 * SECTOR)
    with pytest.raises(CueError):  # last track empty
        track_range(disc.tracks, 4, 6824 * SECTOR)


def test_pcm_of_each_track_is_exactly_its_tone(tmp_path: Path) -> None:
    disc = load_disc(make_disc(tmp_path))
    for number, length in ((2, 3), (3, 4), (4, 5)):
        pcm = read_track_pcm(disc.bin_path, disc.tracks, number)
        assert len(pcm) == length * SECTOR
        assert pcm == tone(FREQS[number], length)


def test_sparse_pcm_starts_exactly_at_index01(tmp_path: Path) -> None:
    disc = load_disc(make_disc(tmp_path, **SPARSE))
    for number, sectors in ((2, 617), (3, 1554), (4, 301)):
        head = read_track_pcm(disc.bin_path, disc.tracks, number, max_bytes=2 * SECTOR)
        assert head == tone(FREQS[number], 2)
        whole = read_track_pcm(disc.bin_path, disc.tracks, number)
        assert len(whole) == sectors * SECTOR


def test_data_track_is_refused(tmp_path: Path) -> None:
    disc = load_disc(make_disc(tmp_path))
    with pytest.raises(CdAudioError, match="not an audio track"):
        read_track_pcm(disc.bin_path, disc.tracks, 1)


def test_missing_bin_and_no_audio(tmp_path: Path) -> None:
    cue = make_disc(tmp_path)
    (tmp_path / "Lomax.bin").unlink()
    with pytest.raises(CdAudioError, match="missing Lomax.bin"):
        load_disc(cue)
    data = tmp_path / "data.cue"
    data.write_text('FILE "d.bin" BINARY\nTRACK 01 MODE2/2352\nINDEX 01 00:00:00\n')
    with pytest.raises(CdAudioError, match="no audio tracks"):
        load_disc(data)


def test_bin_name_is_case_insensitive(tmp_path: Path) -> None:
    cue = make_disc(tmp_path)
    (tmp_path / "Lomax.bin").rename(tmp_path / "LOMAX.BIN")
    assert load_disc(cue).bin_path.name == "LOMAX.BIN"


def test_find_order(tmp_path: Path) -> None:
    install = tmp_path / "games" / "Lomax"
    install.mkdir(parents=True)
    assert find_cd_image(install, env={}) is None
    sibling = make_disc(tmp_path / "games" / "GAME FILES")
    assert find_cd_image(install, env={}) == sibling
    made = make_disc(tmp_path / "games", name="LOMAX")
    parent = made.rename(made.with_name("LOMAX.CUE"))
    assert find_cd_image(install, env={}) == parent
    beside = make_disc(install)
    assert find_cd_image(install, env={}) == beside
    env = {"LOMAX_CD_IMAGE": str(parent)}
    assert find_cd_image(install, env=env) == parent
    assert find_cd_image(install, explicit=sibling, env=env) == sibling
    assert find_cd_image(install, explicit=tmp_path / "no.cue", env=env) is None
    assert find_cd_image(install, env={"LOMAX_CD_IMAGE": "/no/such.cue"}) is None
    assert find_cd_image(None, env={}) is None


def test_find_does_not_search_the_grandparent(tmp_path: Path) -> None:
    make_disc(tmp_path)
    (tmp_path / "a" / "b").mkdir(parents=True)
    assert find_cd_image(tmp_path / "a" / "b", env={}) is None


def test_find_prefers_a_cue_with_audio_and_skips_unparsable(tmp_path: Path) -> None:
    install = tmp_path / "Lomax"
    install.mkdir()
    (install / "a-broken.cue").write_text("nothing here")
    data = install / "lomax-data.cue"
    data.write_text('FILE "d.bin" BINARY\nTRACK 01 MODE2/2352\nINDEX 01 00:00:00\n')
    assert find_cd_image(install, env={}) == data
    audio_cue = make_disc(tmp_path, name="other")
    assert find_cd_image(install, env={}) == audio_cue


def test_cdinfo_prints_the_table(tmp_path: Path, capsys) -> None:
    cue = make_disc(tmp_path, **SPARSE)
    assert main(["cdinfo", "--cd-image", str(cue)]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert lines[0].split() == [
        "track", "type", "start(sector)", "start(mm:ss:ff)", "length(mm:ss)",
    ]  # fmt: skip
    assert lines[1].split() == ["01", "MODE2/2352", "0", "00:00:00", "01:02"]
    assert lines[2].split() == ["02", "AUDIO", "4653", "01:02:03", "00:08"]
    assert lines[-1] == (
        f"total: 4 tracks, 3 audio, {7125 * SECTOR} bytes; ends at file end: yes "
        "(0 sectors unaccounted)"
    )


def test_cdinfo_without_an_image(tmp_path: Path, capsys, monkeypatch) -> None:
    monkeypatch.delenv("LOMAX_CD_IMAGE", raising=False)
    (tmp_path / "game").mkdir()
    assert main(["cdinfo", str(tmp_path / "game")]) == 1
    assert capsys.readouterr().err == (
        "cdinfo: no CD image found (pass --cd-image PATH or set LOMAX_CD_IMAGE)\n"
    )


def test_play_parser_music_flags() -> None:
    parser = build_parser()
    args = parser.parse_args(["play", "x"])
    assert args.music_track is None and args.no_music is False
    assert args.cd_image is None and args.music_volume == 128
    args = parser.parse_args(
        ["play", "x", "--music-track", "3", "--cd-image", "c", "--music-volume", "0"]
    )
    assert (args.music_track, args.cd_image, args.music_volume) == (3, "c", 0)
    for bad in (
        ["--music-volume", "200"],
        ["--music-volume", "-1"],
        ["--music-track", "0"],
        ["--music-track", "2", "--no-music"],
    ):
        with pytest.raises(SystemExit):
            parser.parse_args(["play", "x", *bad])
