"""CD-audio music for ``play`` (FL54): one looped track on its own mixer channel.

The track's raw PCM is already in the mixer's format (44,100 Hz S16LSB stereo), so it is
queued as is on :data:`~lomax_modern.audio.MUSIC_CHANNEL`, outside the 16 effect voices
(``docs/music.md``).  A failure prints ONE ``music: disabled (...)`` line.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from . import audio, cdaudio
from .audio import MUSIC_CHANNEL, AudioError, MixerBackend, Warn, _stderr

NO_IMAGE = "no Lomax.cue found; pass --cd-image PATH or set LOMAX_CD_IMAGE"


class MusicPlayer:
    """Plays one disc track at a time through a :class:`MixerBackend` (already open)."""

    def __init__(
        self,
        backend: MixerBackend,
        disc: cdaudio.Disc,
        *,
        volume: int = 128,
        warn: Warn = _stderr,
        owns_backend: bool = False,
    ) -> None:
        self.backend = backend
        self.disc = disc
        self.volume = max(0, min(128, volume))
        self.warn = warn
        self.owns_backend = owns_backend
        self._active = False
        self._disabled = False
        self._closed = False

    def _disable(self, reason: object) -> bool:
        self._disabled = True
        self.warn(f"music: disabled ({reason})")
        return False

    def play(self, track_number: int, loop: bool = True) -> bool:
        if self._disabled or self._closed:
            return False
        self.stop()
        try:
            pcm = cdaudio.read_track_pcm(
                self.disc.bin_path, self.disc.tracks, track_number
            )
        except (OSError, cdaudio.CdAudioError) as exc:
            return self._disable(exc)
        if not self.backend.play_raw(MUSIC_CHANNEL, pcm, loop=loop, volume=self.volume):
            return self._disable(f"the mixer refused track {track_number}")
        self._active = True
        return True

    @property
    def playing(self) -> bool:
        return self._active and self.backend.playing(MUSIC_CHANNEL)

    def stop(self) -> None:
        if self._active:
            self.backend.halt(MUSIC_CHANNEL)
            self._active = False

    def set_volume(self, volume: int) -> None:
        self.volume = max(0, min(128, volume))
        if self._active:
            self.backend.set_volume(MUSIC_CHANNEL, self.volume)

    def close(self) -> None:
        if self._closed:
            return
        self.stop()
        if self.owns_backend:
            self.backend.close()
        self._closed = True


def open_music(
    install_dir: Path,
    *,
    cd_image: Path | str | None = None,
    track: int,
    volume: int = 128,
    loop: bool = True,
    backend: MixerBackend | None = None,
    finder: Callable[[], str | None] | None = None,
    warn: Warn = _stderr,
) -> MusicPlayer | None:
    """A playing :class:`MusicPlayer`, or ``None`` after one ``music: disabled`` line.

    A passed ``backend`` is shared (with sound effects): the caller closes it.
    """
    cue = cdaudio.find_cd_image(install_dir, cd_image)
    if cue is None:
        warn(f"music: disabled ({NO_IMAGE})")
        return None
    try:
        disc = cdaudio.load_disc(cue)
    except cdaudio.CdAudioError as exc:
        warn(f"music: disabled ({exc})")
        return None
    if not any(t.number == track and t.is_audio for t in disc.tracks):
        warn(f"music: disabled (track {track} is not an audio track on this disc)")
        return None
    own: MixerBackend | None = None
    try:
        if backend is None:
            backend = own = audio.new_backend(finder)
        backend.open(0)  # a no-op when the effects opened it already
        player = MusicPlayer(
            backend, disc, volume=volume, warn=warn, owns_backend=own is not None
        )
        if player.play(track, loop=loop):
            return player
        player.close()
    except (AudioError, OSError, AttributeError) as exc:
        if own is not None:
            own.close()
        warn(f"music: disabled ({exc})")
    return None
