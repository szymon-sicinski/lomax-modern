"""CD-DA tracks from the user's own cue/bin disc image (FL54).  Pure stdlib, read-only.

CD audio is 16-bit little-endian stereo at 44,100 Hz, 2,352 bytes per sector, 75 sectors
per second.

Cue addressing rule used here:

* ``INDEX 01 MM:SS:FF`` is a sector offset into the ``.bin`` exactly as written:
  ``MM*60*75 + SS*75 + FF``.
* ``PREGAP`` is **not** added: it is virtual silence that is not stored in the file.
* ``INDEX 00`` is ignored.  A track runs to the next track's ``INDEX 01`` (in the same
  file); the last one runs to the end of the file.

The cue and the ``.bin`` are only ever opened ``'rb'``.  Data tracks are never read
(:func:`read_track_pcm` refuses them) and no audio data is stored in this repository.
"""

from __future__ import annotations

import os
import re
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from .install import _child

SECTOR = 2352
FRAMES_PER_SECOND = 75
ENV_CD_IMAGE = "LOMAX_CD_IMAGE"
#: A real cue sheet is a few KiB; this stops a ``.bin`` passed by mistake being read.
MAX_CUE_BYTES = 1 << 20

_MSF = re.compile(r"(\d+):(\d{1,2}):(\d{1,2})")
_FILE = re.compile(r'FILE\s+(?:"([^"]*)"|(.*?))\s+(\S+)', re.IGNORECASE)


class CdAudioError(Exception):
    """The disc image cannot be used (the message is meant for the user)."""


class CueError(CdAudioError, ValueError):
    """A malformed cue sheet, or a track that does not fit its file."""


@dataclass(frozen=True)
class Track:
    number: int
    mode: str  # e.g. "MODE2/2352", "AUDIO"
    index01: int  # sector offset into ``file``
    pregap: int  # frames from PREGAP (virtual, not in the file)
    file: str  # the FILE name as written in the cue

    @property
    def is_audio(self) -> bool:
        return self.mode == "AUDIO"


@dataclass(frozen=True)
class Disc:
    cue: Path
    tracks: tuple[Track, ...]
    bin_path: Path
    file_size: int


def msf_to_sectors(text: str) -> int:
    """``MM:SS:FF`` -> sectors."""
    match = _MSF.fullmatch(text)
    if match is None:
        raise CueError(f"bad MM:SS:FF value {text!r}")
    minutes, seconds, frames = (int(part) for part in match.groups())
    if seconds > 59 or frames >= FRAMES_PER_SECOND:
        raise CueError(f"bad MM:SS:FF value {text!r}")
    return (minutes * 60 + seconds) * FRAMES_PER_SECOND + frames


def format_msf(sectors: int) -> str:
    """A length or position as ``MM:SS`` (whole seconds, rounded down)."""
    minutes, seconds = divmod(sectors // FRAMES_PER_SECOND, 60)
    return f"{minutes:02d}:{seconds:02d}"


def format_msff(sectors: int) -> str:
    """``MM:SS:FF``, the cue sheet's own notation."""
    return f"{format_msf(sectors)}:{sectors % FRAMES_PER_SECOND:02d}"


def parse_cue(path: Path | str) -> list[Track]:
    """The tracks of a cue sheet, in file order.  Raises :class:`CueError`."""
    with open(path, "rb") as handle:
        raw = handle.read(MAX_CUE_BYTES + 1)
    if len(raw) > MAX_CUE_BYTES:
        raise CueError("not a cue sheet (too large)")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("latin-1")

    tracks: list[Track] = []
    file: str | None = None
    current: dict | None = None

    def finish() -> None:
        if current is None:
            return
        if current["index01"] is None:
            raise CueError(f"track {current['number']:02d} has no INDEX 01")
        tracks.append(Track(**current))

    for line in text.splitlines():
        line = line.strip()
        words = line.split()
        if not words:
            continue
        keyword = words[0].upper()
        if keyword == "FILE":
            match = _FILE.fullmatch(line)
            if match is None:
                raise CueError(f"bad FILE line {line!r}")
            if match.group(3).upper() != "BINARY":
                raise CueError(f"unsupported FILE type {match.group(3)!r}")
            finish()
            current = None
            file = match.group(1) if match.group(1) is not None else match.group(2)
        elif keyword == "TRACK":
            finish()
            if file is None or len(words) != 3 or not words[1].isdecimal():
                raise CueError(f"bad TRACK line {line!r}")
            number = int(words[1])
            if any(track.number == number for track in tracks):
                raise CueError(f"track {number:02d} listed twice")
            current = {
                "number": number,
                "mode": words[2].upper(),
                "index01": None,
                "pregap": 0,
                "file": file,
            }
        elif keyword == "INDEX":
            if current is None or len(words) != 3 or not words[1].isdecimal():
                raise CueError(f"bad INDEX line {line!r}")
            sectors = msf_to_sectors(words[2])
            if int(words[1]) == 1:
                current["index01"] = sectors
        elif keyword == "PREGAP":
            if current is None or len(words) != 2:
                raise CueError(f"bad PREGAP line {line!r}")
            current["pregap"] = msf_to_sectors(words[1])
    finish()
    if not tracks:
        raise CueError("no tracks in the cue sheet")
    return tracks


def track_range(
    tracks: list[Track] | tuple[Track, ...], number: int, file_size: int
) -> tuple[int, int]:
    """``(start_sector, end_sector_exclusive)`` of track ``number`` in its file."""
    for position, track in enumerate(tracks):
        if track.number == number:
            break
    else:
        raise CueError(f"no track {number} in the cue sheet")
    total = file_size // SECTOR
    end = next(
        (t.index01 for t in tracks[position + 1 :] if t.file == track.file), total
    )
    if end > total or end <= track.index01:
        raise CueError(
            f"track {number} (sectors {track.index01}..{end}) does not fit the "
            f"{total}-sector file"
        )
    return track.index01, end


def track_seconds(sector_range: tuple[int, int]) -> float:
    start, end = sector_range
    return (end - start) / FRAMES_PER_SECOND


def read_track_pcm(
    bin_path: Path | str,
    tracks: list[Track] | tuple[Track, ...],
    number: int,
    max_bytes: int | None = None,
) -> bytes:
    """One audio track's PCM (seek + read), or only its first ``max_bytes``."""
    start, end = track_range(tracks, number, os.path.getsize(bin_path))
    if not next(t for t in tracks if t.number == number).is_audio:
        raise CdAudioError(f"track {number} is not an audio track")
    size = (end - start) * SECTOR
    if max_bytes is not None:
        size = min(size, max(0, max_bytes))
    with open(bin_path, "rb") as handle:
        handle.seek(start * SECTOR)
        data = handle.read(size)
    if len(data) != size:
        raise CdAudioError(f"short read of track {number}")
    return data


def resolve_bin(cue_path: Path | str, track: Track) -> Path | None:
    """The track's FILE beside the cue (case-insensitive), or ``None``."""
    folder = Path(cue_path).parent
    parts = [p for p in re.split(r"[\\/]", track.file) if p not in ("", ".")]
    if not parts:
        return None
    # The path as written, then its bare name (cues often carry the ripper's folders).
    for candidate in (parts, parts[-1:]):
        found: Path | None = folder
        for part in candidate:
            found = _child(found, part) if found.is_dir() else None
            if found is None:
                break
        if found is not None and found.is_file():
            return found
    return None


def _cues_in(folder: Path) -> list[Path]:
    try:
        found = [
            p for p in folder.iterdir() if p.suffix.lower() == ".cue" and p.is_file()
        ]
    except OSError:
        return []
    # "lomax*" first: a parent folder may hold other games' images.
    return sorted(
        found, key=lambda p: (not p.name.lower().startswith("lomax"), p.name.lower())
    )


def find_cd_image(
    install_dir: Path | str | None,
    explicit: Path | str | None = None,
    env: Mapping[str, str] | None = None,
) -> Path | None:
    """The cue sheet to use, or ``None``.

    ``explicit``, then ``$LOMAX_CD_IMAGE`` (either one is final, even when missing), then
    ``*.cue`` in ``install_dir``, its parent and the sibling folder ``Game files``.  The
    first cue with audio tracks wins; failing that, the first parsable one.
    """
    env = os.environ if env is None else env
    chosen = explicit or env.get(ENV_CD_IMAGE)
    if chosen:
        path = Path(chosen).expanduser()
        return path if path.is_file() else None
    if install_dir is None:
        return None
    root = Path(os.path.abspath(Path(install_dir).expanduser()))
    folders = [root, root.parent]
    try:
        folders += [
            p
            for p in sorted(root.parent.iterdir())
            if p.name.lower() == "game files" and p.is_dir() and p != root
        ]
    except OSError:
        pass
    fallback: Path | None = None
    for folder in folders:
        for cue in _cues_in(folder):
            try:
                tracks = parse_cue(cue)
            except (OSError, CueError):
                continue
            if any(t.is_audio for t in tracks):
                return cue
            fallback = fallback or cue
    return fallback


def load_disc(cue_path: Path | str) -> Disc:
    """Parse the cue and locate its ``.bin``.  Raises :class:`CdAudioError`."""
    cue = Path(cue_path)
    try:
        tracks = tuple(parse_cue(cue))
        if not any(t.is_audio for t in tracks):
            raise CdAudioError(f"no audio tracks in {cue.name}")
        if len({t.file for t in tracks}) > 1:
            raise CdAudioError("cue sheets with several FILEs are not supported")
        if any(not t.is_audio and not t.mode.endswith("/2352") for t in tracks):
            raise CdAudioError("only 2352-byte-sector images are supported")
        bin_path = resolve_bin(cue, tracks[0])
        if bin_path is None:
            raise CdAudioError(f"missing {tracks[0].file} beside {cue.name}")
        return Disc(cue, tracks, bin_path, os.path.getsize(bin_path))
    except OSError as exc:
        raise CdAudioError(f"cannot read the disc image: {exc}") from exc
