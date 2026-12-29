"""Sound effects for ``play``: SDL2_mixer through ctypes (``docs/file-formats.md`` §2.21.g).

The engine only logs :class:`~lomax_modern.engine.sound.SoundEvent` records; this module
turns them into voices.  :class:`SoundMixer` holds the rules (volume/pan, 16 voices with no
stealing, loops, the mixed-voice limit, lazy loading and the ``0x4382D0`` header check) and
talks to a small backend interface, so the logic is testable with a fake backend and no
audio library.  :class:`SDLMixerBackend` is the real one.

FL54: the device opens at :data:`MIXER_RATE` (CD-DA) so that music can be queued raw on the
extra channel :data:`MUSIC_CHANNEL` (``music.py``); ``Mix_LoadWAV_RW`` converts each
22,050 Hz mono effect once, at load.

Read-only: ``SFX/<STEM>.WAV`` files are opened for reading on the first request of each
stem and never written, copied or hashed.  No sample data is in this repository.

[H] parts (§2.21.d leaves them open): the pan law (linear, below), the volume curve
(linear 0..255 -> 0..128) and the voices beyond the mixed-voice limit (all 16 play,
only the oldest N active ones are audible; the others are muted, not stopped).
"""

from __future__ import annotations

import array
import ctypes
import ctypes.util
import io
import logging
import sys
import wave
from collections.abc import Callable
from pathlib import Path
from typing import Protocol

from . import _sdl_lib
from .engine import zoomplane
from .engine.sound import (
    DEPTH_FULL,
    JINGLES,
    LOOP_HELI,
    LOOP_HELMET,
    PAN_CENTRE,
    SOUND_TABLE,
    STOP_LOOP,
    SoundEvent,
    sound_record,
    sound_volume_pan,
)
from .install import _child

#: §2.21.b: the only accepted sample format [V].
WAV_RATE = 22050
WAV_CHANNELS = 1
WAV_SAMPWIDTH = 2

#: FL54: the device rate (CD-DA); the effects stay :data:`WAV_RATE` files.
MIXER_RATE = 44100

#: §2.21.d: 16 voice slots [V]; mixed-voice limit 8, or 4 with ``4Channels`` [V].
VOICES = 16
#: FL54: the channel after the 16 voices, reserved for music.
MUSIC_CHANNEL = VOICES
MIX_LIMIT_DEFAULT = 8
MIX_LIMIT_4CHANNELS = 4

#: §2.21.d: the voice rate field is clamped to 16..1024 (256 = as recorded) [V].
RATE_MIN, RATE_MAX = 16, 1024

#: §2.11.a: plane depths in load order (no zoom) [V table; derived per level].
PLANE_DEPTHS = (144, 64, 32, 16)

#: The loop key of each looped record when an event carries none (§2.21.g.4).
_DEFAULT_LOOP_KEY = {0x13: LOOP_HELMET, 0x42: LOOP_HELI}

AUDIO_S16LSB = 0x8010
SDL_INIT_AUDIO = 0x00000010

Warn = Callable[[str], None]

log = logging.getLogger(__name__)


def _stderr(line: str) -> None:
    log.warning("%s", line)
    print(line, file=sys.stderr)


class AudioError(RuntimeError):
    """The mixer library is missing or the audio device cannot open."""


class WavFormatError(ValueError):
    """A file that ``0x4382D0`` would refuse (not RIFF/WAVE mono 22,050 Hz 16-bit PCM)."""


# -- pure helpers ------------------------------------------------------------


def read_wav(path: Path) -> bytes:
    """Read a ``SFX`` file read-only and return its 16-bit mono PCM frames.

    The same fields as ``0x4382D0`` (§2.21.b): RIFF/WAVE, 1 channel, 22,050 Hz, 16 bits;
    plus PCM (``wave`` reads only uncompressed PCM).
    """
    try:
        with wave.open(str(path), "rb") as wav:
            if wav.getnchannels() != WAV_CHANNELS:
                raise WavFormatError(f"{wav.getnchannels()} channels, expected 1")
            if wav.getframerate() != WAV_RATE:
                raise WavFormatError(f"{wav.getframerate()} Hz, expected {WAV_RATE}")
            if wav.getsampwidth() != WAV_SAMPWIDTH:
                raise WavFormatError(f"{wav.getsampwidth() * 8}-bit, expected 16-bit")
            return wav.readframes(wav.getnframes())
    except (wave.Error, EOFError) as exc:
        raise WavFormatError(f"not a RIFF/WAVE PCM file ({exc})") from exc


def resample(pcm: bytes, rate: int) -> bytes:
    """Play ``pcm`` (16-bit mono, native order) at ``rate``/256 speed: linear interpolation.

    ``rate`` is clamped to 16..1024; 256 returns the input unchanged; 512 halves the length.
    Output sample ``i`` reads position ``i * rate / 256`` of the input (integer math).
    """
    rate = max(RATE_MIN, min(RATE_MAX, rate))
    if rate == 256:
        return pcm
    src = array.array("h")
    src.frombytes(pcm)
    if sys.byteorder == "big":
        src.byteswap()
    n = len(src)
    length = n * 256 // rate
    src.append(src[-1] if n else 0)  # the last sample has no right neighbour
    out = array.array(
        "h",
        [
            (a := src[pos >> 8]) + ((src[(pos >> 8) + 1] - a) * (pos & 0xFF) >> 8)
            for pos in range(0, length * rate, rate)
        ],
    )
    if sys.byteorder == "big":
        out.byteswap()
    return out.tobytes()


def to_mixer_volume(v: int) -> int:
    """Volume 0..255 -> SDL_mixer 0..128, linear [H: the original's curve is open]."""
    return max(0, min(255, v)) * 128 // 255


def pan_gains(pan: int) -> tuple[int, int]:
    """Pan 0..30 (15 = centre) -> ``(left, right)`` 0..255, linear [H: the pan law is open].

    left = 255·(30 − p)/15, right = 255·p/15, each clipped to 255: centre = full both sides.
    """
    p = max(0, min(30, pan))
    return min(255, 255 * (30 - p) // 15), min(255, 255 * p // 15)


def wav_bytes(pcm: bytes) -> bytes:
    """Wrap 16-bit mono 22,050 Hz PCM in a WAV header (in memory, for ``Mix_LoadWAV_RW``)."""
    buf = io.BytesIO()
    with wave.open(buf, "wb") as wav:
        wav.setnchannels(WAV_CHANNELS)
        wav.setsampwidth(WAV_SAMPWIDTH)
        wav.setframerate(WAV_RATE)
        wav.writeframes(pcm)
    return buf.getvalue()


def find_sfx_dir(root: Path) -> Path | None:
    """``SFX`` beside ``LOMAX.EXE`` in the resolved install root (case-insensitive)."""
    found = _child(Path(root), "SFX")
    return found if found is not None and found.is_dir() else None


# -- backend interface -------------------------------------------------------


class MixerBackend(Protocol):
    """What :class:`SoundMixer` needs from an audio library."""

    def open(self, voices: int) -> None: ...

    def load(self, sound_id: int, pcm: bytes) -> object | None: ...

    def play(
        self,
        channel: int,
        chunk: object,
        *,
        loop: bool,
        volume: int,
        left: int,
        right: int,
    ) -> bool: ...

    def play_raw(
        self, channel: int, pcm: bytes, *, loop: bool, volume: int
    ) -> bool: ...

    def playing(self, channel: int) -> bool: ...

    def set_volume(self, channel: int, volume: int) -> None: ...

    def halt(self, channel: int) -> None: ...

    def pause(self, channel: int) -> None: ...

    def resume(self, channel: int) -> None: ...

    def close(self) -> None: ...


# -- the mixer logic ---------------------------------------------------------


class SoundMixer:
    """Plays a tick's :class:`SoundEvent` list through a :class:`MixerBackend`.

    ``mixed_limit`` is 8 (4 with ``--4channels``).  ``master`` is ``Effects-Volume`` 0..100.
    """

    def __init__(
        self,
        backend: MixerBackend,
        sfx_dir: Path,
        *,
        mixed_limit: int = MIX_LIMIT_DEFAULT,
        master: int = 100,
        warn: Warn = _stderr,
        owns_backend: bool = True,
    ) -> None:
        self.backend = backend
        self.owns_backend = owns_backend
        self.sfx_dir = Path(sfx_dir)
        self.mixed_limit = mixed_limit
        self.master = master
        self.warn = warn
        self._pcm: dict[str, bytes | None] = {}  # stem -> frames, None = refused
        #: (id, rate) -> backend chunk
        self._chunks: dict[tuple[int, int], object | None] = {}
        #: channel -> [start order, target volume 0..128, applied volume]
        self._voices: dict[int, list[int]] = {}
        self._loops: dict[str, int] = {}  # loop key -> channel
        self._seq = 0
        self._ticks = 0
        backend.open(VOICES)

    # -- loading ------------------------------------------------------------

    def _stem_pcm(self, stem: str) -> bytes | None:
        if stem not in self._pcm:
            folder, name = self.sfx_dir, "SFX"
            if any(stem == jingle.stem for jingle in JINGLES.values()):
                name = "JINGLES"  # beside SFX
                folder = _child(self.sfx_dir.parent, name)
            path = None if folder is None else _child(folder, f"{stem}.WAV")
            try:
                if path is None:
                    raise WavFormatError("missing")
                self._pcm[stem] = read_wav(path)
            except (OSError, WavFormatError) as exc:
                self.warn(f"sound: skipped {name}/{stem}.WAV ({exc})")
                self._pcm[stem] = None
        return self._pcm[stem]

    def chunk(self, sound_id: int, rate: int | None = None) -> object | None:
        """The id's chunk: its stem read on first use, resampled to ``rate`` (default: the
        table's), cached."""
        rec = sound_record(sound_id)
        key = (sound_id, rec.rate if rate is None else rate)
        if key not in self._chunks:
            pcm = self._stem_pcm(rec.stem)
            self._chunks[key] = (
                None if pcm is None else self.backend.load(sound_id, resample(pcm, key[1]))
            )
        return self._chunks[key]

    def preload(self) -> None:
        """Read, resample and load every id whose file exists, so none does it mid-game.

        A missing file stays silent here; it is reported if it is ever requested.
        """
        jingles = _child(self.sfx_dir.parent, "JINGLES")
        for rec in (*SOUND_TABLE, *JINGLES.values()):
            folder = jingles if rec.id in JINGLES else self.sfx_dir
            if folder is not None and _child(folder, f"{rec.stem}.WAV") is not None:
                self.chunk(rec.id)

    # -- voices -------------------------------------------------------------

    def _reap(self) -> None:
        for channel in [c for c in self._voices if not self.backend.playing(c)]:
            del self._voices[channel]
        for key in [k for k, c in self._loops.items() if c not in self._voices]:
            del self._loops[key]

    def _free_channel(self) -> int | None:
        for channel in range(VOICES):
            if channel not in self._voices:
                return channel
        return None  # §2.21.d: all 16 busy -> nothing plays, no stealing [V]

    def _start(
        self, sound_id: int, volume: int, pan: int, loop: bool, rate: int | None = None
    ) -> int | None:
        chunk = self.chunk(sound_id, rate)
        if chunk is None:
            return None
        channel = self._free_channel()
        if channel is None:
            return None
        target = to_mixer_volume(volume)
        # [H] beyond the mixed-voice limit a voice plays muted.
        applied = target if len(self._voices) < self.mixed_limit else 0
        left, right = pan_gains(pan)
        if not self.backend.play(
            channel, chunk, loop=loop, volume=applied, left=left, right=right
        ):
            return None
        self._voices[channel] = [self._seq, target, applied]
        self._seq += 1
        return channel

    def _apply_mix_limit(self) -> None:
        """[H] only the oldest ``mixed_limit`` active voices are audible."""
        ordered = sorted(self._voices.items(), key=lambda item: item[1][0])
        for rank, (channel, voice) in enumerate(ordered):
            want = voice[1] if rank < self.mixed_limit else 0
            if voice[2] != want:
                self.backend.set_volume(channel, want)
                voice[2] = want

    # -- events -------------------------------------------------------------

    def play_event(
        self,
        event: SoundEvent,
        *,
        plane_depth: int = DEPTH_FULL,
        scroll: tuple[int, int] = (0, 0),
        hero_x: int = 0,
        fade: int = 0,
        view_w: int = 320,
    ) -> int | None:
        """Play one event; the channel used, or ``None`` when nothing plays."""
        rec = sound_record(event.id)
        key = event.key or _DEFAULT_LOOP_KEY.get(event.id)
        if event.action == STOP_LOOP:
            channel = self._loops.pop(key, None) if key else None
            if channel is not None:
                self.backend.halt(channel)
                self._voices.pop(channel, None)
            return None
        xy = None if event.x is None or event.y is None else (event.x, event.y)
        result = sound_volume_pan(
            event.id,
            xy,
            plane_depth,
            scroll,
            hero_x,
            fade,
            self.master,
            view_w,
            event.own,
        )
        if result is None:
            return None
        volume, pan, _rate = result
        if rec.loop:
            # §2.21.d: one voice per loop key; afterwards the table volume, centred, not
            # positioned (the per-tick 0x40DAF0 reset).
            if key in self._loops:
                return None
            channel = self._start(
                event.id, rec.volume * self.master // 100, PAN_CENTRE, True
            )
            if channel is not None and key:
                self._loops[key] = channel
            return channel
        return self._start(event.id, volume, pan, False, event.rate)

    def update(self, state: object) -> None:
        """Read and clear ``state.sounds`` (one tick), play them, then apply the mix limit."""
        self._reap()
        events = list(state.sounds)  # type: ignore[attr-defined]
        state.sounds.clear()  # type: ignore[attr-defined]
        context = playback_context(state)
        for event in events:
            depth = _plane_depth(state, event.plane)
            self.play_event(event, plane_depth=depth, **context)
        self._apply_mix_limit()
        self._ticks += 1
        if self._ticks % 60 == 0 and log.isEnabledFor(logging.DEBUG):  # once a second
            log.debug(
                "audio queue: voices=%d/%d loops=%d started=%d",
                len(self._voices),
                VOICES,
                len(self._loops),
                self._seq,
            )

    def stop_loops(self) -> None:
        """Halt the looping voices: their level was left for the map (MAP-09)."""
        for channel in self._loops.values():
            self.backend.halt(channel)
            self._voices.pop(channel, None)
        self._loops.clear()

    def close(self) -> None:
        """Close an owned backend; on a shared one only halt this mixer's voices."""
        if self.owns_backend:
            self.backend.close()
            return
        for channel in self._voices:
            self.backend.halt(channel)
        self._voices.clear()
        self._loops.clear()


def _plane_depth(state: object, plane: int | None) -> int:
    """The depth of ``plane``: §2.11.a's table in load order (file order of loaded planes)."""
    level = state.level  # type: ignore[attr-defined]
    if plane is None:
        return DEPTH_FULL
    zoom_planes = getattr(level, "zoom_planes", ())
    if plane in zoom_planes:  # [V] 0x40D684: the plane's live depth word (zoom sections, §2.69)
        n = zoom_planes.index(plane)
        return zoomplane.plane_depth(zoomplane.DEPTH_STEP * n, state.zoom_offset)  # type: ignore[attr-defined]
    loaded = sorted({level.playfield, *(b.plane for b in level.backdrops)})
    try:
        index = loaded.index(plane)
    except ValueError:
        return DEPTH_FULL
    return PLANE_DEPTHS[index] if index < len(PLANE_DEPTHS) else 0


def playback_context(state: object) -> dict:
    """Scroll, hero x and fade for :func:`sound_volume_pan` from a live ``GameState``."""
    camera = getattr(state, "camera", None)
    scroll = (camera.cam_x, camera.cam_y) if camera is not None else (0, 0)
    player = state.player  # type: ignore[attr-defined]
    hero_x = int(player.x + player.width / 2)
    entry = getattr(state, "entry", None)
    fade = entry.fade if entry is not None else 0
    view_w = getattr(state, "view_w", 320)
    return {"scroll": scroll, "hero_x": hero_x, "fade": fade, "view_w": view_w}


# -- SDL2_mixer through ctypes ----------------------------------------------


def _find_sdl2_mixer() -> str | None:
    """The SDL2_mixer library name or path, or ``None`` when it is not installed."""
    return _sdl_lib.find_library_path("SDL2_mixer", fallback="probe")


def _find_sdl2() -> str | None:
    return _sdl_lib.find_library_path("SDL2", fallback="name")


class SDLMixerBackend:
    """:class:`MixerBackend` over SDL2_mixer; honours ``SDL_AUDIODRIVER`` (e.g. ``dummy``)."""

    def __init__(self, finder: Callable[[], str | None] = _find_sdl2_mixer) -> None:
        name = finder()
        if not name:
            raise AudioError("SDL2_mixer not found")
        try:
            self._mix = ctypes.CDLL(name)
            self._sdl = ctypes.CDLL(_find_sdl2() or "libSDL2-2.0.so.0")
        except OSError as exc:
            raise AudioError(f"cannot load SDL2_mixer: {exc}") from exc
        self._chunks: list[int] = []
        #: channel -> (chunk, buffer); SDL does not own a ``QuickLoad_RAW`` buffer.
        self._raw: dict[int, tuple[int, ctypes.Array]] = {}
        self._opened = False
        self._bind()

    def _bind(self) -> None:
        sdl, mix = self._sdl, self._mix
        c_int, c_void_p = ctypes.c_int, ctypes.c_void_p
        sdl.SDL_InitSubSystem.argtypes = [ctypes.c_uint32]
        sdl.SDL_InitSubSystem.restype = c_int
        sdl.SDL_QuitSubSystem.argtypes = [ctypes.c_uint32]
        sdl.SDL_QuitSubSystem.restype = None
        sdl.SDL_GetError.restype = ctypes.c_char_p
        sdl.SDL_RWFromConstMem.argtypes = [c_void_p, c_int]
        sdl.SDL_RWFromConstMem.restype = c_void_p
        mix.Mix_OpenAudio.argtypes = [c_int, ctypes.c_uint16, c_int, c_int]
        mix.Mix_OpenAudio.restype = c_int
        mix.Mix_OpenAudioDevice.argtypes = [
            c_int, ctypes.c_uint16, c_int, c_int, ctypes.c_char_p, c_int,
        ]  # fmt: skip
        mix.Mix_OpenAudioDevice.restype = c_int
        mix.Mix_QuerySpec.argtypes = [
            ctypes.POINTER(c_int),
            ctypes.POINTER(ctypes.c_uint16),
            ctypes.POINTER(c_int),
        ]
        mix.Mix_QuerySpec.restype = c_int
        mix.Mix_QuickLoad_RAW.argtypes = [c_void_p, ctypes.c_uint32]
        mix.Mix_QuickLoad_RAW.restype = c_void_p
        mix.Mix_AllocateChannels.argtypes = [c_int]
        mix.Mix_AllocateChannels.restype = c_int
        mix.Mix_LoadWAV_RW.argtypes = [c_void_p, c_int]
        mix.Mix_LoadWAV_RW.restype = c_void_p
        mix.Mix_FreeChunk.argtypes = [c_void_p]
        mix.Mix_FreeChunk.restype = None
        mix.Mix_PlayChannelTimed.argtypes = [c_int, c_void_p, c_int, c_int]
        mix.Mix_PlayChannelTimed.restype = c_int
        mix.Mix_Volume.argtypes = [c_int, c_int]
        mix.Mix_Volume.restype = c_int
        mix.Mix_SetPanning.argtypes = [c_int, ctypes.c_uint8, ctypes.c_uint8]
        mix.Mix_SetPanning.restype = c_int
        mix.Mix_Playing.argtypes = [c_int]
        mix.Mix_Playing.restype = c_int
        mix.Mix_HaltChannel.argtypes = [c_int]
        mix.Mix_HaltChannel.restype = c_int
        mix.Mix_Pause.argtypes = [c_int]
        mix.Mix_Pause.restype = None
        mix.Mix_Resume.argtypes = [c_int]
        mix.Mix_Resume.restype = None
        mix.Mix_CloseAudio.restype = None
        mix.Mix_Quit.restype = None

    def _error(self) -> str:
        raw = self._sdl.SDL_GetError()
        return raw.decode("utf-8", "replace") if raw else "unknown error"

    def open(self, voices: int) -> None:
        """Open the device once (later calls do nothing), music channel included."""
        if self._opened:
            return
        if self._sdl.SDL_InitSubSystem(SDL_INIT_AUDIO) != 0:
            raise AudioError(f"SDL audio init failed: {self._error()}")
        failed = self._mix.Mix_OpenAudio(MIXER_RATE, AUDIO_S16LSB, 2, 512) != 0
        if not failed and self.spec() != (MIXER_RATE, AUDIO_S16LSB, 2):
            # Mix_OpenAudio lets the device pick another rate or channel count; raw CD
            # PCM would then play wrong, so reopen and let SDL do the conversion.
            self._mix.Mix_CloseAudio()
            failed = (
                self._mix.Mix_OpenAudioDevice(MIXER_RATE, AUDIO_S16LSB, 2, 512, None, 0)
                != 0
            )
        if failed:
            error = self._error()
            self._sdl.SDL_QuitSubSystem(SDL_INIT_AUDIO)
            raise AudioError(f"cannot open the audio device: {error}")
        self._opened = True
        self._mix.Mix_AllocateChannels(max(voices, VOICES) + 1)
        self._log_device()

    def _log_device(self) -> None:
        """One ``audio:`` line for the run log; never fails the device.

        No ``device`` in the text: the redactor hides a user called ``dev`` inside it.
        """
        try:
            driver = getattr(self._sdl, "SDL_GetCurrentAudioDriver", None)
            if driver is not None:
                driver.argtypes, driver.restype = [], ctypes.c_char_p
                driver = driver()
            linked = getattr(self._mix, "Mix_Linked_Version", None)
            version = "unknown"
            if linked is not None:
                linked.argtypes, linked.restype = [], ctypes.POINTER(ctypes.c_uint8 * 3)
                version = ".".join(str(part) for part in linked().contents)
            rate, fmt, channels = self.spec() or (0, 0, 0)
            log.info(
                "audio: output=system-default driver=%s rate=%d channels=%d format=0x%04x sdl2_mixer=%s",
                driver.decode("utf-8", "replace") if isinstance(driver, bytes) else "unknown",
                rate,
                channels,
                fmt,
                version,
            )
        except Exception as exc:  # noqa: BLE001 - facts for the log only
            log.info("audio: output=system-default (details unavailable: %s)", exc)

    def spec(self) -> tuple[int, int, int] | None:
        """The mixer's ``(rate, format, channels)``, or ``None`` when it is not open."""
        rate, fmt, channels = ctypes.c_int(), ctypes.c_uint16(), ctypes.c_int()
        if not self._mix.Mix_QuerySpec(
            ctypes.byref(rate), ctypes.byref(fmt), ctypes.byref(channels)
        ):
            return None
        return rate.value, fmt.value, channels.value

    def load(self, sound_id: int, pcm: bytes) -> object | None:
        data = wav_bytes(pcm)
        buf = ctypes.create_string_buffer(data, len(data))
        rw = self._sdl.SDL_RWFromConstMem(buf, len(data))
        if not rw:
            return None
        chunk = self._mix.Mix_LoadWAV_RW(rw, 1)  # decodes into its own buffer
        if not chunk:
            return None
        self._chunks.append(chunk)
        return chunk

    def play(
        self,
        channel: int,
        chunk: object,
        *,
        loop: bool,
        volume: int,
        left: int,
        right: int,
    ) -> bool:
        self._mix.Mix_Volume(channel, volume)
        self._mix.Mix_SetPanning(channel, left, right)
        return (
            self._mix.Mix_PlayChannelTimed(channel, chunk, -1 if loop else 0, -1) >= 0
        )

    def play_raw(self, channel: int, pcm: bytes, *, loop: bool, volume: int) -> bool:
        """Play device-format PCM (44,100 Hz S16LSB stereo) with no conversion."""
        self.halt(channel)
        buf = ctypes.create_string_buffer(pcm, len(pcm))
        chunk = self._mix.Mix_QuickLoad_RAW(buf, len(pcm))
        if not chunk:
            return False
        self._raw[channel] = (chunk, buf)
        self._mix.Mix_Volume(channel, volume)
        if self._mix.Mix_PlayChannelTimed(channel, chunk, -1 if loop else 0, -1) < 0:
            self.halt(channel)
            return False
        return True

    def _free_raw(self, channel: int) -> None:
        held = self._raw.pop(channel, None)
        if held is not None:
            self._mix.Mix_FreeChunk(held[0])

    def playing(self, channel: int) -> bool:
        return bool(self._mix.Mix_Playing(channel))

    def set_volume(self, channel: int, volume: int) -> None:
        self._mix.Mix_Volume(channel, volume)

    def halt(self, channel: int) -> None:
        self._mix.Mix_HaltChannel(channel)
        self._free_raw(channel)

    def pause(self, channel: int) -> None:
        self._mix.Mix_Pause(channel)  # SDL_mixer keeps the position

    def resume(self, channel: int) -> None:
        self._mix.Mix_Resume(channel)

    def close(self) -> None:
        if not self._opened:
            return
        self._mix.Mix_HaltChannel(-1)
        for chunk in self._chunks:
            self._mix.Mix_FreeChunk(chunk)
        self._chunks.clear()
        for channel in list(self._raw):
            self._free_raw(channel)
        self._mix.Mix_CloseAudio()
        self._mix.Mix_Quit()
        self._sdl.SDL_QuitSubSystem(SDL_INIT_AUDIO)
        self._opened = False


def new_backend(finder: Callable[[], str | None] | None = None) -> SDLMixerBackend:
    """An unopened :class:`SDLMixerBackend` (raises :class:`AudioError`)."""
    return SDLMixerBackend(finder or _find_sdl2_mixer)


def open_sound(
    root: Path,
    *,
    mixed_limit: int = MIX_LIMIT_DEFAULT,
    finder: Callable[[], str | None] | None = None,
    warn: Warn = _stderr,
    backend: MixerBackend | None = None,
) -> SoundMixer | None:
    """The ``play`` mixer, or ``None`` (silent) after ONE ``sound: disabled (...)`` line.

    A passed ``backend`` is shared (with music): the caller closes it.
    """
    sfx_dir = find_sfx_dir(root)
    if sfx_dir is None:
        warn(f"sound: disabled (no SFX folder under {root})")
        return None
    own: MixerBackend | None = None
    try:
        if backend is None:
            backend = own = new_backend(finder)
        return SoundMixer(
            backend,
            sfx_dir,
            mixed_limit=mixed_limit,
            warn=warn,
            owns_backend=own is not None,
        )
    except (AudioError, OSError, AttributeError) as exc:
        if own is not None:
            own.close()
        warn(f"sound: disabled ({exc})")
        return None
