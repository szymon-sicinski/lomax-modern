"""CD-audio music for ``play``: the FL54 player and the FL57 policy (§2.34).

:class:`MusicPlayer` plays one looped track on its own mixer channel;
:class:`MusicDirector` decides which one, when, and how loud.

The track's raw PCM is already in the mixer's format (44,100 Hz S16LSB stereo), so it is
queued as is on :data:`~lomax_modern.audio.MUSIC_CHANNEL`, outside the 16 effect voices
(``docs/music.md``).  A failure prints ONE ``music: disabled (...)`` line.
"""

from __future__ import annotations

import logging
import math
from collections.abc import Callable
from pathlib import Path

from . import audio, cdaudio
from .audio import MUSIC_CHANNEL, AudioError, MixerBackend, Warn, _stderr
from .engine.level import Level, disc_track
from .engine.sound import (
    SND_JINGLE_GAMEOVER,
    SND_JINGLE_LEVELEND,
    SND_JINGLE_WORLDEND,
)

NO_IMAGE = "no Lomax.cue found; pass --cd-image PATH or set LOMAX_CD_IMAGE"


#: §2.34.f: the duck counter each jingle starts with.
JINGLE_DUCK_TICKS = {
    SND_JINGLE_GAMEOVER: 1,
    SND_JINGLE_LEVELEND: 32,
    SND_JINGLE_WORLDEND: 32,
}
EXIT_FADE_TICKS = 64
#: The restore at transition counter 60 of a start that counts down from 64.
RESTORE_AFTER_TICKS = EXIT_FADE_TICKS - 60
#: §2.34.d: silence on the title screen, then this cue (``engine.titlescreen.run_title``;
#: ``play`` does not call it yet).
TITLE_MUSIC_DELAY_TICKS = 240
TITLE_CUE = 20


log = logging.getLogger(__name__)


def volume_byte(percent: int) -> int:
    """``CD-Volume`` 0..100 -> the byte 0..255 (``0x40E07B``)."""
    return (percent * 256 - percent) // 100


def aux_control(byte: int) -> int:
    """The byte -> the 16-bit aux volume control (``0x438460``)."""
    return int(65535 * math.log2(1 + byte / 255))


def mixer_volume(byte: int, user: int = 128) -> int:
    """The mixer's 0..128: ``user`` (``--music-volume``) scaled by the aux control.

    That the device is linear in the control is [H] (§2.34.a).
    """
    return user * aux_control(max(0, min(255, byte))) // 65535


def play_command(cue: int) -> str:
    """The original's MCI command for ``cue`` (documentation and tests only)."""
    return f"play cdaudio from {disc_track(cue)} to {disc_track(cue) + 1} notify"


def resume_command(cue: int, position: str) -> str:
    return f"play cdaudio from {position} to {disc_track(cue) + 1} notify"


class TitleDelay:
    """The title entity's countdown: :meth:`tick` returns the cue once, at tick 240."""

    def __init__(self) -> None:
        self.ticks = 0
        self.muted = True

    def tick(self) -> int | None:
        now = self.ticks
        self.ticks += 1
        if now != TITLE_MUSIC_DELAY_TICKS:
            return None
        self.muted = False
        return TITLE_CUE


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
        self.level_byte = 255  # the fade level, 0..255; ``volume`` is the user's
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
        level = mixer_volume(self.level_byte, self.volume)
        if not self.backend.play_raw(MUSIC_CHANNEL, pcm, loop=loop, volume=level):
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
        self._apply_volume()

    def set_level(self, byte: int) -> None:
        self.level_byte = byte
        self._apply_volume()

    def _apply_volume(self) -> None:
        if self._active:
            level = mixer_volume(self.level_byte, self.volume)
            self.backend.set_volume(MUSIC_CHANNEL, level)

    def pause(self) -> None:
        if self._active:
            self.backend.pause(MUSIC_CHANNEL)

    def resume(self) -> None:
        if self._active:
            self.backend.resume(MUSIC_CHANNEL)

    def close(self) -> None:
        if self._closed:
            return
        self.stop()
        if self.owns_backend:
            self.backend.close()
        self._closed = True


class MusicDirector:
    """§2.34's policy over a :class:`MusicPlayer` (``None`` = no disc: silent).

    The engine has no transition counter and no banners, so fades are driven by its
    events: a jingle in ``state.sounds``, level complete, the rebuild after a death.
    """

    def __init__(
        self,
        player: MusicPlayer | None,
        *,
        cd_volume: int = 100,
        forced_track: int | None = None,
        enabled: bool = True,
    ) -> None:
        self.player = player
        self.cd_volume = cd_volume
        #: ``--music-track``: every request becomes this track.
        self.forced_track = forced_track
        self.enabled = enabled  # UseCD
        self.cue: int | None = None  # now playing (``0x52C518``)
        self.last_cue: int | None = None  # ``0x461CFC``
        self.fade_flag = False  # ``0x59E75C``
        self.duck = 0  # ``0x52C594``
        self.exit_counter = 0  # -64..0
        self._exit_bit = False
        self._jingled = False
        self._ended = False
        self._stopped = False
        self._restore_in = 0
        self._rebuilds = 0
        self._level: Level | None = None
        self._p_paused = False
        self._focused = True
        self._wheel_paused = False  # BON-B4: the weapon wheel of a bonus level

    # -- cues ----------------------------------------------------------------

    def request(self, cue: int) -> None:
        if self.forced_track is not None:
            cue = self.forced_track - 1
        self.last_cue = cue
        if self.player is None or not self.enabled or cue == self.cue:
            return
        self._start(cue)

    def _start(self, cue: int) -> None:
        assert self.player is not None
        self.player.level_byte = volume_byte(self.cd_volume)
        self.cue = cue if self.player.play(disc_track(cue)) else None
        if self.cue is not None:
            log.info("music: track %d (cue %d)", disc_track(cue), cue)
        if self.paused:
            self.player.pause()

    def notify(self, successful: bool) -> None:
        """``MM_MCINOTIFY``: a successful end restarts the cue (the mixer itself loops)."""
        if successful and self.cue is not None:
            self._start(self.cue)

    def stop(self) -> None:
        if self.player is not None:
            self.player.stop()
        if self.cue is not None:
            log.info("music: stopped")
        self.cue = None

    def set_enabled(self, enabled: bool) -> None:
        self.enabled = enabled
        if not enabled:
            self.stop()
        elif self.last_cue is not None:
            self.request(self.last_cue)

    # -- level life ----------------------------------------------------------

    def load_section(self, level: Level) -> None:
        """The section selector: stop, then the new level's cue."""
        self.stop()
        self.build(level)

    def build(self, level: Level) -> None:
        """A level build, also a sub-level advance: no stop."""
        self._level = level
        self._rebuilds = 0
        self._set_wheel_pause(False)
        self._level_init()

    def _level_init(self) -> None:
        music = self._level.music_cue if self._level is not None else None
        self._exit_bit = music is not None and music.fade_on_exit
        self.fade_flag = self._jingled = self._ended = self._stopped = False
        self.duck = self.exit_counter = 0
        self._restore_in = RESTORE_AFTER_TICKS
        if music is not None and music.requested is not None:
            self.request(music.requested)

    def _exit_fade_step(self) -> None:
        """``0x40F530``: evaluate the counter, then increment it (-64 ... -1, §2.38.g).

        The argument of ``0x438460`` is a byte: 256 at ``CD-Volume`` 100 and counter -64 wraps to 0.
        """
        self._set_byte((self.cd_volume * self.exit_counter * 4 // -100) & 0xFF)
        self.exit_counter += 1

    def _set_byte(self, byte: int) -> None:
        if self.player is not None:
            self.player.set_level(max(0, min(255, byte)))

    def update(self, state: object) -> None:
        """One tick: the running fade, then this tick's events."""
        # §2.67.f: the original pauses the CD under the wheel in the BONUS world only.
        self._set_wheel_pause(
            getattr(state, "in_bonus", False) and getattr(state, "wheel", None) is not None
        )
        if getattr(state, "in_bonus", False) and (
            state.bonus_pit_tick >= 0 or state.timed_out  # type: ignore[attr-defined]
        ):
            self.fade_flag = True  # §2.67.c: a pit and a time-out raise it themselves
        if self._restore_in:
            self._restore_in -= 1
            if not self._restore_in:
                self._set_byte(volume_byte(self.cd_volume))
        if self.duck:
            self.duck -= 1
            self._set_byte(self.cd_volume * self.duck * 8 // 100)
        elif self.exit_counter:
            self._exit_fade_step()
        if len(state.rebuilds) > self._rebuilds:  # type: ignore[attr-defined]
            self._rebuilds = len(state.rebuilds)  # type: ignore[attr-defined]
            self._level_init()
        if state.lives <= 0:  # type: ignore[attr-defined]
            self.fade_flag = True  # the last life only
        for event in state.sounds:  # type: ignore[attr-defined]
            if event.id in JINGLE_DUCK_TICKS:
                self.duck = JINGLE_DUCK_TICKS[event.id]
                self._jingled = True
                self.exit_counter = self._restore_in = 0
        # ``ending``: the original's counter reaching -64 (tick F + 30, §2.38.b); test doubles
        # without it use ``complete`` (single-level runs: the old trigger).
        ending = getattr(state, "ending", None)
        if ending is None:
            ending = state.complete  # type: ignore[attr-defined]
        if getattr(state, "section_end", False) and not self._stopped:
            # §2.38.g: the selector (``0x417CFD``) stops the CD when the section ends; the
            # Finish dissolve itself uses no exit fade (the jingle ran), only the duck.
            self._stopped = True
            self.stop()
        if ending and not self._ended:
            self._ended = True
            self.fade_flag = self.fade_flag or self._exit_bit
            if self.fade_flag and not self._jingled:
                self.exit_counter = -EXIT_FADE_TICKS
                self._exit_fade_step()  # the first evaluation is in this very tick (§2.38.g)

    # -- pause ---------------------------------------------------------------

    @property
    def paused(self) -> bool:
        return self._p_paused or self._wheel_paused or not self._focused

    def toggle_pause(self) -> None:
        """The ``P`` key (music only; the simulation keeps running)."""
        was = self.paused
        self._p_paused = not self._p_paused
        self._sync_pause(was)

    def _set_wheel_pause(self, on: bool) -> None:
        was = self.paused
        self._wheel_paused = on
        self._sync_pause(was)

    def set_focus(self, focused: bool) -> None:
        was = self.paused
        self._focused = focused
        self._sync_pause(was)

    def _sync_pause(self, was: bool) -> None:
        if self.player is not None and self.paused != was:
            log.info("music: %s", "paused" if self.paused else "resumed")
            if self.paused:
                self.player.pause()
            else:
                self.player.resume()

    def close(self) -> None:
        self.cue = None
        if self.player is not None:
            self.player.close()


def open_director(
    install_dir: Path,
    *,
    cd_image: Path | str | None = None,
    forced_track: int | None = None,
    volume: int = 128,
    backend: MixerBackend | None = None,
    finder: Callable[[], str | None] | None = None,
    warn: Warn = _stderr,
) -> MusicDirector | None:
    """``play``'s director, or ``None`` after one ``music: disabled`` line.

    A forced track starts at once; otherwise the level build requests the first cue.
    """
    player = _open_player(
        install_dir, cd_image, forced_track, volume, backend, finder, warn
    )
    if player is None:
        return None
    director = MusicDirector(player, forced_track=forced_track)
    if forced_track is not None:
        director.request(forced_track - 1)
        if director.cue is None:
            director.close()
            return None
    return director


def _open_player(
    install_dir: Path,
    cd_image: Path | str | None,
    track: int | None,
    volume: int,
    backend: MixerBackend | None,
    finder: Callable[[], str | None] | None,
    warn: Warn,
) -> MusicPlayer | None:
    """The disc and the mixer, nothing playing yet; ``track`` is checked when given."""
    cue = cdaudio.find_cd_image(install_dir, cd_image)
    if cue is None:
        warn(f"music: disabled ({NO_IMAGE})")
        return None
    try:
        disc = cdaudio.load_disc(cue)
    except cdaudio.CdAudioError as exc:
        warn(f"music: disabled ({exc})")
        return None
    if track is not None and not any(
        t.number == track and t.is_audio for t in disc.tracks
    ):
        warn(f"music: disabled (track {track} is not an audio track on this disc)")
        return None
    own: MixerBackend | None = None
    try:
        if backend is None:
            backend = own = audio.new_backend(finder)
        backend.open(0)  # a no-op when the effects opened it already
    except (AudioError, OSError, AttributeError) as exc:
        if own is not None:
            own.close()
        warn(f"music: disabled ({exc})")
        return None
    return MusicPlayer(
        backend, disc, volume=volume, warn=warn, owns_backend=own is not None
    )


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
    player = _open_player(install_dir, cd_image, track, volume, backend, finder, warn)
    if player is None:
        return None
    if player.play(track, loop=loop):
        return player
    player.close()
    return None
