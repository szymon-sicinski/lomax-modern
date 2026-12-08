"""FL54: the music player (fake backend), ``play``'s audio wiring and, when SDL2_mixer is
installed, the dummy-driver device.  Synthetic discs and WAVs only.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from lomax_modern import audio, cdaudio, cli, music
from lomax_modern.audio import MUSIC_CHANNEL, VOICES, SoundMixer, open_sound
from lomax_modern.cli import build_parser
from lomax_modern.music import MusicPlayer, open_music
from tests.unit.test_audio import FakeBackend, _ev, _sfx, _write_wav
from tests.unit.test_cdaudio import FREQS, make_disc, tone

_MIXER = audio._find_sdl2_mixer() is not None


class MusicFake(FakeBackend):
    def __init__(self) -> None:
        super().__init__()
        self.raw: list[tuple[int, bytes, bool, int]] = []
        self.closes = 0

    def play_raw(self, channel, pcm, *, loop, volume) -> bool:
        self.raw.append((channel, pcm, loop, volume))
        self.busy.add(channel)
        return True

    def close(self) -> None:
        super().close()
        self.closes += 1


@pytest.fixture(autouse=True)
def _no_env(monkeypatch):
    monkeypatch.delenv("LOMAX_CD_IMAGE", raising=False)


def _install(tmp_path: Path) -> Path:
    root = tmp_path / "Lomax"
    make_disc(root)
    return root


def test_play_stop_volume_loop_on_the_music_channel(tmp_path: Path) -> None:
    backend = MusicFake()
    disc = cdaudio.load_disc(make_disc(tmp_path))
    player = MusicPlayer(backend, disc, volume=90)
    assert player.playing is False
    assert player.play(3) is True
    assert MUSIC_CHANNEL == VOICES == 16
    assert backend.raw == [(16, tone(FREQS[3], 4), True, 90)]
    assert player.playing
    player.set_volume(500)
    assert backend.volumes == [(16, 128)]
    player.stop()
    assert backend.halts == [16] and not player.playing
    assert player.play(2, loop=False)
    assert backend.raw[-1][2:] == (False, 128)
    player.close()
    player.close()
    assert backend.halts == [16, 16] and backend.closes == 0  # shared: not closed


def test_music_leaves_all_16_effect_voices(tmp_path: Path) -> None:
    backend = MusicFake()
    mixer = SoundMixer(backend, _sfx(tmp_path), owns_backend=False)
    player = open_music(_install(tmp_path), track=2, backend=backend)
    assert player is not None
    channels = [mixer.play_event(_ev(0x16)) for _ in range(17)]
    assert channels == [*range(16), None]
    # The 8-voice mix limit counts effects only.
    assert [p["volume"] for p in backend.plays] == [100] * 8 + [0] * 8
    assert player.playing
    player.close()
    mixer.close()
    assert backend.closes == 0
    assert sorted(backend.halts) == list(range(17))


def _one_line(lines: list[str], start: str) -> None:
    assert len(lines) == 1, lines
    assert lines[0].startswith(f"music: disabled ({start}"), lines


def test_disabled_lines(tmp_path: Path) -> None:
    empty = tmp_path / "empty" / "game"
    empty.mkdir(parents=True)
    lines: list[str] = []
    assert open_music(empty, track=2, warn=lines.append) is None
    assert lines == [f"music: disabled ({music.NO_IMAGE})"]

    root = _install(tmp_path)
    for track in (1, 9):
        lines = []
        assert open_music(root, track=track, warn=lines.append) is None
        _one_line(lines, f"track {track} is not an audio track")

    lines = []
    assert open_music(root, track=2, finder=lambda: None, warn=lines.append) is None
    assert lines == ["music: disabled (SDL2_mixer not found)"]

    data = tmp_path / "data.cue"
    data.write_text('FILE "d.bin" BINARY\nTRACK 01 MODE2/2352\nINDEX 01 00:00:00\n')
    lines = []
    assert open_music(root, cd_image=data, track=2, warn=lines.append) is None
    _one_line(lines, "no audio tracks")

    (root / "Lomax.bin").unlink()
    lines = []
    assert open_music(root, track=2, warn=lines.append) is None
    _one_line(lines, "missing Lomax.bin")


def test_device_failure_is_one_line(tmp_path: Path) -> None:
    class Broken(MusicFake):
        def open(self, voices: int) -> None:
            raise audio.AudioError("cannot open the audio device: nope")

    lines: list[str] = []
    root = _install(tmp_path)
    assert open_music(root, track=2, backend=Broken(), warn=lines.append) is None
    assert lines == ["music: disabled (cannot open the audio device: nope)"]


def test_read_error_warns_once_then_stays_silent(tmp_path: Path) -> None:
    lines: list[str] = []
    disc = cdaudio.load_disc(make_disc(tmp_path))
    player = MusicPlayer(MusicFake(), disc, warn=lines.append)
    disc.bin_path.unlink()
    assert player.play(2) is False
    assert player.play(3) is False
    _one_line(lines, "")


def _play_args(*extra: str):
    return build_parser().parse_args(["play", "x", *extra])


def test_play_wiring_shares_one_backend_and_closes_it_once(
    tmp_path: Path, monkeypatch
) -> None:
    made: list[MusicFake] = []

    def new_backend(finder=None):
        made.append(MusicFake())
        return made[-1]

    monkeypatch.setattr(audio, "new_backend", new_backend)
    root = _install(tmp_path)
    _write_wav(root / "SFX" / "HUP.WAV")
    sound, _, close = cli._open_play_audio(_play_args("--music-track", "2"), root)
    assert sound is not None and len(made) == 1
    assert made[0].raw[0][0] == MUSIC_CHANNEL
    close()
    assert made[0].closes == 1 and MUSIC_CHANNEL in made[0].halts

    made.clear()
    args = _play_args("--music-track", "2", "--no-sound")
    sound, _, close = cli._open_play_audio(args, root)
    assert sound is None and len(made) == 1
    close()
    assert made[0].closes == 1


def test_default_without_an_image_is_one_line(tmp_path: Path, capsys) -> None:
    root = tmp_path / "empty" / "game"
    root.mkdir(parents=True)
    sound, director, close = cli._open_play_audio(_play_args("--no-sound"), root)
    close()
    assert sound is None and director is None
    assert capsys.readouterr().err == f"music: disabled ({music.NO_IMAGE})\n"


def test_no_music_skips_the_lookup(tmp_path: Path, monkeypatch, capsys) -> None:
    monkeypatch.setattr(cdaudio, "find_cd_image", lambda *a, **k: pytest.fail("looked"))
    args = _play_args("--no-sound", "--no-music", "--debug-input")
    sound, director, close = cli._open_play_audio(args, tmp_path)
    close()
    assert sound is None and director is None and capsys.readouterr().err == ""


# -- the real device (skipped without SDL2_mixer) -------------------------------


@pytest.mark.skipif(not _MIXER, reason="SDL2_mixer not installed")
def test_real_music_on_the_dummy_driver(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("SDL_AUDIODRIVER", "dummy")
    lines: list[str] = []
    player = open_music(_install(tmp_path), track=2, warn=lines.append)
    assert player is not None, lines
    try:
        assert player.playing
        assert player.backend.spec() == (audio.MIXER_RATE, audio.AUDIO_S16LSB, 2)
        player.stop()
        assert not player.playing
    finally:
        player.close()
    assert lines == []


@pytest.mark.skipif(not _MIXER, reason="SDL2_mixer not installed")
def test_real_shared_backend(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("SDL_AUDIODRIVER", "dummy")
    root = _install(tmp_path)
    _write_wav(root / "SFX" / "HUP.WAV", 2205, tone=True)
    lines: list[str] = []
    backend = audio.new_backend()
    mixer = open_sound(root, backend=backend, warn=lines.append)
    player = open_music(root, track=3, backend=backend, warn=lines.append)
    try:
        assert mixer is not None and player is not None, lines
        assert [mixer.play_event(_ev(0x16)) for _ in range(17)] == [*range(16), None]
        assert player.playing and backend.playing(0)
        player.close()
        assert backend.playing(0) and not backend.playing(MUSIC_CHANNEL)
        mixer.close()
    finally:
        backend.close()
    assert lines == []
