"""FL34: the ``play`` audio layer (§2.21.g) — mixer logic with a fake backend, the resampler,
an optional real SDL2_mixer device test, and the ``play`` switches.

Synthetic WAVs only (silence or a generated ramp/tone, written to ``tmp_path``); no game bytes.
"""

from __future__ import annotations

import array
import ctypes.util
import math
import struct
import sys
import wave
from pathlib import Path
from types import SimpleNamespace

import pytest

from lomax_modern import audio, cli
from lomax_modern.audio import (
    SoundMixer,
    open_sound,
    pan_gains,
    resample,
    to_mixer_volume,
)
from lomax_modern.cli import build_parser, main
from lomax_modern.engine.sound import (
    LOOP_HELMET,
    PLAY,
    START_LOOP,
    STOP_LOOP,
    SoundEvent,
)
from tests.fixtures.install import build_install

_MIXER = ctypes.util.find_library("SDL2_mixer") is not None


def _write_wav(
    path: Path,
    frames: int = 100,
    *,
    rate: int = 22050,
    channels: int = 1,
    width: int = 2,
    tone: bool = False,
) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    if tone:
        samples = [
            int(8000 * math.sin(2 * math.pi * 440 * i / rate)) for i in range(frames)
        ]
        data = struct.pack(f"<{frames}h", *samples)
    else:
        data = bytes(frames * channels * width)
    with wave.open(str(path), "wb") as wav:
        wav.setnchannels(channels)
        wav.setsampwidth(width)
        wav.setframerate(rate)
        wav.writeframes(data)
    return path


class FakeBackend:
    """Records every call; channels stay busy until ``finish`` is called."""

    def __init__(self) -> None:
        self.opened: int | None = None
        self.loads: list[tuple[int, int]] = []  # (id, frames)
        self.plays: list[dict] = []
        self.volumes: list[tuple[int, int]] = []
        self.halts: list[int] = []
        self.busy: set[int] = set()
        self.closed = False

    def open(self, voices: int) -> None:
        self.opened = voices

    def load(self, sound_id: int, pcm: bytes) -> object:
        self.loads.append((sound_id, len(pcm) // 2))
        return ("chunk", sound_id)

    def play(self, channel, chunk, *, loop, volume, left, right) -> bool:
        self.plays.append(
            {"channel": channel, "id": chunk[1], "loop": loop, "volume": volume,
             "left": left, "right": right}
        )  # fmt: skip
        self.busy.add(channel)
        return True

    def playing(self, channel: int) -> bool:
        return channel in self.busy

    def set_volume(self, channel: int, volume: int) -> None:
        self.volumes.append((channel, volume))

    def halt(self, channel: int) -> None:
        self.halts.append(channel)
        self.busy.discard(channel)

    def pause(self, channel: int) -> None:
        pass

    def resume(self, channel: int) -> None:
        pass

    def close(self) -> None:
        self.closed = True


STEMS = ("HUP", "LOROKZIP", "HELMRETN", "HELMSPN2", "HELILOOP", "COINS", "OHNO")


def _sfx(tmp_path: Path, frames: int = 300) -> Path:
    sfx = tmp_path / "SFX"
    for stem in STEMS:
        _write_wav(sfx / f"{stem}.WAV", frames)
    return sfx


def _mixer(tmp_path: Path, **kw) -> tuple[SoundMixer, FakeBackend, list[str]]:
    backend, warnings = FakeBackend(), []
    mixer = SoundMixer(backend, _sfx(tmp_path), warn=warnings.append, **kw)
    return mixer, backend, warnings


def _ev(sound_id: int, x=None, y=None, action=PLAY, key=None) -> SoundEvent:
    return SoundEvent(0, sound_id, x, y, None if x is None else 0, key, action)


def test_an_event_can_carry_its_own_rate(tmp_path: Path) -> None:
    mixer, backend, _ = _mixer(tmp_path)  # HUP: 300 frames, table rate 256
    for rate in (None, 128, 128, 256):
        mixer.play_event(SoundEvent(0, 0x16, None, None, None, rate=rate))
    assert backend.loads == [(0x16, 300), (0x16, 600)]  # cached per id and rate
    assert len(backend.plays) == 4


# -- pure helpers --------------------------------------------------------------


def test_resample_256_is_identity_and_512_halves_a_ramp() -> None:
    ramp = array.array("h", range(100))
    if sys.byteorder == "big":
        ramp.byteswap()
    pcm = ramp.tobytes()
    assert resample(pcm, 256) == pcm
    half = array.array("h")
    half.frombytes(resample(pcm, 512))
    if sys.byteorder == "big":
        half.byteswap()
    assert list(half) == list(range(0, 100, 2))


def test_resample_128_interpolates_and_rate_is_clamped() -> None:
    pcm = array.array("h", [0, 100, 200, 300]).tobytes()
    out = array.array("h")
    out.frombytes(resample(pcm, 128))
    assert list(out) == [0, 50, 100, 150, 200, 250, 300, 300]
    # 4096 clamps to 1024 (four times as fast); 1 clamps to 16.
    assert len(resample(bytes(2 * 1024), 4096)) == 2 * 256
    assert len(resample(bytes(2 * 16), 1)) == 2 * 256


def test_volume_and_pan_mapping() -> None:
    assert to_mixer_volume(255) == 128
    assert to_mixer_volume(200) == 100
    assert to_mixer_volume(0) == 0
    assert pan_gains(15) == (255, 255)
    assert pan_gains(0) == (255, 0)
    assert pan_gains(30) == (0, 255)
    assert pan_gains(23) == (119, 255)


# -- mixer logic with a fake backend --------------------------------------------


def test_event_plays_right_id_volume_pan(tmp_path: Path) -> None:
    mixer, backend, warnings = _mixer(tmp_path)
    assert backend.opened == 16
    mixer.play_event(_ev(0x16))  # HUP, unpositioned: 200, centre
    # LOROKZIP 0x1B (vol 200) at dx = 20 to the right of the hero: v 93, pan 23.
    mixer.play_event(_ev(0x1B, 160 + 160, 120), hero_x=0)
    assert backend.plays == [
        {
            "channel": 0,
            "id": 0x16,
            "loop": False,
            "volume": 100,
            "left": 255,
            "right": 255,
        },
        {
            "channel": 1,
            "id": 0x1B,
            "loop": False,
            "volume": 46,
            "left": 119,
            "right": 255,
        },
    ]
    # Rates: HUP 256 keeps 300 frames; LOROKZIP 300 -> 300*256//300 = 256 frames.
    assert backend.loads == [(0x16, 300), (0x1B, 256)]
    assert warnings == []


def test_seventeenth_sound_is_dropped_no_stealing(tmp_path: Path) -> None:
    mixer, backend, _ = _mixer(tmp_path)
    channels = [mixer.play_event(_ev(0x16)) for _ in range(17)]
    assert channels[:16] == list(range(16))
    assert channels[16] is None
    assert len(backend.plays) == 16
    assert backend.halts == []
    backend.busy.discard(3)  # a voice ends: the next request takes it
    mixer._reap()
    assert mixer.play_event(_ev(0x16)) == 3


def test_mixed_voice_limit_mutes_voices_beyond_the_oldest_n(tmp_path: Path) -> None:
    mixer, backend, _ = _mixer(tmp_path, mixed_limit=4)
    for _ in range(6):
        mixer.play_event(_ev(0x16))
    assert [p["volume"] for p in backend.plays] == [100] * 4 + [0, 0]
    backend.busy -= {0, 1}  # two old voices end
    mixer.update(SimpleNamespace(sounds=[], **_state_bits()))
    assert sorted(backend.volumes) == [(4, 100), (5, 100)]


def test_loops_only_for_0x13_and_0x42_and_stop_loop_halts(tmp_path: Path) -> None:
    mixer, backend, _ = _mixer(tmp_path)
    ch = mixer.play_event(_ev(0x13, action=START_LOOP, key=LOOP_HELMET))
    assert backend.plays[-1]["loop"] is True
    assert backend.plays[-1]["volume"] == to_mixer_volume(60)  # table volume, centred
    assert mixer.play_event(_ev(0x13, action=START_LOOP, key=LOOP_HELMET)) is None
    mixer.play_event(_ev(0x42, action=START_LOOP, key="heli"))
    assert backend.plays[-1]["loop"] is True
    mixer.play_event(
        _ev(0x05, action=START_LOOP, key="x")
    )  # COINS is not a looped record
    assert backend.plays[-1]["loop"] is False
    mixer.play_event(_ev(0x13, action=STOP_LOOP, key=LOOP_HELMET))
    assert backend.halts == [ch]
    mixer.play_event(_ev(0x13, action=STOP_LOOP, key=LOOP_HELMET))  # already stopped
    assert backend.halts == [ch]


def test_back_plane_event_plays_nothing(tmp_path: Path) -> None:
    mixer, backend, _ = _mixer(tmp_path)
    assert mixer.play_event(_ev(0x16, 160, 120), plane_depth=64) is None
    assert backend.plays == [] and backend.loads == []


def _state_bits(backdrop_planes=()) -> dict:
    level = SimpleNamespace(
        playfield=0, backdrops=tuple(SimpleNamespace(plane=p) for p in backdrop_planes)
    )
    player = SimpleNamespace(x=150.0, y=100.0, width=20, height=30)
    return {"level": level, "player": player, "camera": None, "entry": None}


def test_update_reads_and_clears_and_filters_back_planes(tmp_path: Path) -> None:
    mixer, backend, _ = _mixer(tmp_path)
    sounds = [
        SoundEvent(5, 0x16, 160, 120, 0),  # playfield, depth 144
        SoundEvent(5, 0x05, 160, 120, 11),  # plane 11 = depth 64 in L1 -> dropped
    ]
    state = SimpleNamespace(sounds=sounds, **_state_bits((11, 12, 13)))
    mixer.update(state)
    assert state.sounds == []
    assert [p["id"] for p in backend.plays] == [0x16]


def test_bad_wav_is_skipped_with_exactly_one_warning(tmp_path: Path) -> None:
    mixer, backend, warnings = _mixer(tmp_path)
    _write_wav(mixer.sfx_dir / "HUP.WAV", rate=11025)
    _write_wav(mixer.sfx_dir / "COINS.WAV", channels=2)
    _write_wav(mixer.sfx_dir / "OHNO.WAV", width=1)
    for _ in range(3):
        for sid in (0x16, 0x05, 0x20):
            assert mixer.play_event(_ev(sid)) is None
    assert len(warnings) == 3
    assert "HUP.WAV" in warnings[0] and "11025 Hz" in warnings[0]
    assert "COINS.WAV" in warnings[1] and "channels" in warnings[1]
    assert "OHNO.WAV" in warnings[2] and "8-bit" in warnings[2]
    assert backend.plays == []


def test_not_a_wav_is_skipped_once(tmp_path: Path) -> None:
    mixer, _backend, warnings = _mixer(tmp_path)
    (mixer.sfx_dir / "HUP.WAV").write_bytes(b"not a riff file at all")
    mixer.play_event(_ev(0x16))
    mixer.play_event(_ev(0x16))
    assert len(warnings) == 1 and "RIFF/WAVE" in warnings[0]


def test_lazy_loading_reads_a_stem_only_on_first_request(tmp_path: Path) -> None:
    mixer, backend, warnings = _mixer(tmp_path)
    (mixer.sfx_dir / "COINS.WAV").write_bytes(b"broken")  # never requested: no warning
    assert backend.loads == []
    mixer.play_event(_ev(0x16))
    (mixer.sfx_dir / "HUP.WAV").unlink()  # cached: the second request does not read it
    backend.busy.clear()
    mixer._reap()
    assert mixer.play_event(_ev(0x16)) == 0
    assert backend.loads == [(0x16, 300)]
    assert warnings == []


def test_case_insensitive_sfx_names(tmp_path: Path) -> None:
    backend, warnings = FakeBackend(), []
    sfx = tmp_path / "sfx"
    _write_wav(sfx / "hup.wav")
    mixer = SoundMixer(backend, sfx, warn=warnings.append)
    assert mixer.play_event(_ev(0x16)) == 0
    assert warnings == []


def test_missing_sfx_folder_is_one_line_and_silent(tmp_path: Path) -> None:
    lines: list[str] = []
    assert open_sound(tmp_path, warn=lines.append) is None
    assert len(lines) == 1 and lines[0].startswith("sound: disabled (no SFX folder")


def test_missing_library_is_one_line(tmp_path: Path) -> None:
    (tmp_path / "SFX").mkdir()
    lines: list[str] = []
    assert open_sound(tmp_path, finder=lambda: None, warn=lines.append) is None
    assert lines == ["sound: disabled (SDL2_mixer not found)"]


# -- the real device (skipped without SDL2_mixer) -------------------------------


@pytest.mark.skipif(not _MIXER, reason="SDL2_mixer not installed")
def test_real_mixer_plays_a_generated_tone(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setenv("SDL_AUDIODRIVER", "dummy")
    _write_wav(tmp_path / "SFX" / "HUP.WAV", 2205, tone=True)
    _write_wav(tmp_path / "SFX" / "LOROKZIP.WAV", 2205, tone=True)
    lines: list[str] = []
    mixer = open_sound(tmp_path, warn=lines.append)
    assert mixer is not None, lines
    try:
        assert mixer.play_event(_ev(0x16)) == 0
        assert mixer.play_event(_ev(0x1B)) == 1  # resampled at rate 300
        assert mixer.backend.playing(0)
    finally:
        mixer.close()
    assert lines == []


# -- CLI -------------------------------------------------------------------------


def test_play_accepts_no_sound_and_4channels() -> None:
    args = build_parser().parse_args(["play", "x", "--no-sound", "--4channels"])
    assert args.no_sound is True and args.four_channels is True
    args = build_parser().parse_args(["play", "x"])
    assert args.no_sound is False and args.four_channels is False


def test_play_help_labels_the_hypotheses(capsys) -> None:
    with pytest.raises(SystemExit):
        build_parser().parse_args(["play", "--help"])
    out = capsys.readouterr().out
    assert "--no-sound" in out and "--4channels" in out
    assert "[H]" in out and "pan law" in out and "volume" in out


class _Window:
    def __init__(self, source_size, surface_size, **_window_kwargs):
        from lomax_modern import sdl_window

        self.source_size = source_size
        self.layout = sdl_window.plan_layout(source_size, surface_size)

    def present(self, frame):
        pass

    def poll_input(self):
        return frozenset(), frozenset(), False

    def set_title(self, title):
        pass

    def close(self):
        pass


def test_play_no_sound_opens_no_mixer(tmp_path: Path, monkeypatch, capsys) -> None:
    root = build_install(tmp_path / "game")
    monkeypatch.setattr(cli, "Window", _Window)
    monkeypatch.setattr(cli.time, "sleep", lambda *_: None)
    monkeypatch.setattr(audio, "open_sound", lambda *a, **k: pytest.fail("opened"))
    assert main(["play", str(root), "--seconds", "1", "--no-sound"]) == 0
    assert "sound:" not in capsys.readouterr().err


def test_play_missing_library_prints_one_line_and_keeps_playing(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    root = build_install(tmp_path / "game")
    monkeypatch.setattr(cli, "Window", _Window)
    monkeypatch.setattr(cli.time, "sleep", lambda *_: None)
    monkeypatch.setattr(audio, "_find_sdl2_mixer", lambda: None)
    assert main(["play", str(root), "--seconds", "1"]) == 0
    captured = capsys.readouterr()
    sound_lines = [
        line for line in captured.err.splitlines() if line.startswith("sound:")
    ]
    assert sound_lines == ["sound: disabled (SDL2_mixer not found)"]
    assert "play: 60 frames" in captured.out
