"""FL57: per-level CD music (``docs/file-formats.md`` §2.34.i tests 3-14).

Synthetic worlds, a synthetic cue/bin whose audio sectors hold only their track number,
and a fake mixer.  Nothing reads a game installation, except the ``realgame`` test.
"""

from __future__ import annotations

import os
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from lomax_modern import audio, cli, music
from lomax_modern.audio import MUSIC_CHANNEL, SoundMixer
from lomax_modern.cli import main
from lomax_modern.engine.entities import Input
from lomax_modern.engine.level import MusicCue, load_level, plane_music_cues
from lomax_modern.engine.run import run_slice
from lomax_modern.engine.sound import (
    SND_JINGLE_GAMEOVER,
    SND_JINGLE_LEVELEND,
    SoundEvent,
)
from lomax_modern.engine.state import new_game_state
from lomax_modern.input import SDLK_p
from lomax_modern.sdl_window import _FOCUS_EVENTS, SDL_WINDOWEVENT
from tests.fixtures.install import build_install
from tests.fixtures.pe import build_exe
from tests.fixtures.synth import backdrop_world
from tests.unit.test_audio import FakeBackend, _write_wav
from tests.unit.test_cli_play import _FakeWindow
from tests.unit.test_cli_section import NAMES, _rows
from tests.unit.test_input_scancode import _fake_window
from tests.unit.test_pit_death import pit_y

SECTOR = 2352
RECORDS = (("Start", 0, ()), ("Music", 0x10, ()), ("Exit", 0, ()))


class DiscFake(FakeBackend):
    """Logs the music channel's commands and keeps a play position."""

    def __init__(self) -> None:
        super().__init__()
        self.log: list[tuple] = []
        self.position = 0
        self.is_paused = False

    def play_raw(self, channel, pcm, *, loop, volume) -> bool:
        assert channel == MUSIC_CHANNEL and loop
        self.log.append(("play", pcm[0]))  # the fake sectors hold the track number
        self.busy.add(channel)
        self.position, self.is_paused = 0, False
        return True

    def advance(self, frames: int) -> None:
        if not self.is_paused:
            self.position += frames

    def pause(self, channel: int) -> None:
        self.is_paused = True

    def resume(self, channel: int) -> None:
        self.is_paused = False

    def halt(self, channel: int) -> None:
        super().halt(channel)
        if channel == MUSIC_CHANNEL:
            self.log.append(("stop",))

    @property
    def tracks(self) -> list[int]:
        return [entry[1] for entry in self.log if entry[0] == "play"]


def _disc(folder: Path, last: int = 26) -> Path:
    """Track 1 data, tracks 2..``last`` one sector each, filled with their number."""
    folder.mkdir(parents=True, exist_ok=True)
    data = b"".join(bytes([n]) * SECTOR for n in range(1, last + 1))
    (folder / "Lomax.bin").write_bytes(data)
    lines = ['FILE "Lomax.bin" BINARY']
    for n in range(1, last + 1):
        mode = "MODE2/2352" if n == 1 else "AUDIO"
        lines += [f"TRACK {n:02d} {mode}", f"INDEX 01 00:00:{n - 1:02d}"]
    cue = folder / "Lomax.cue"
    cue.write_text("\n".join(lines) + "\n")
    return cue


def _plane(p1: int | None, flags: int = 0x4000) -> dict:
    gnmy = [(0, 32, 48, 0x4000, (), None), (2, 90, 48, 0, (), None)]
    if p1 is not None:
        gnmy.append((1, 40, 40, flags, (p1 & 0xFFFF,), None))
    floor = {(x, 3): 1 for x in range(8)}
    return {"w": 8, "h": 5, "tiles": floor, "gnmy": gnmy}


def _world(path: Path, *planes: dict) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(backdrop_world(planes, records=RECORDS))
    return path


def _level(tmp_path: Path, p1: int | None, flags: int = 0x4000, name: str = "A"):
    return load_level(_world(tmp_path / f"{name}.WLD", _plane(p1, flags)))


def _director(tmp_path: Path, **kw):
    backend = DiscFake()
    director = music.open_director(
        tmp_path, cd_image=_disc(tmp_path / "disc"), backend=backend, **kw
    )
    assert director is not None
    return director, backend


def _state(**kw) -> SimpleNamespace:
    base = {"sounds": [], "rebuilds": [], "lives": 3, "complete": False}
    return SimpleNamespace(**{**base, **kw})


def _jingle(sound_id: int) -> SoundEvent:
    return SoundEvent(0, sound_id, None, None, None)


def _level_bytes(director, backend, state, ticks: int) -> list[int]:
    """The fade byte after each of ``ticks`` updates."""
    out = []
    for _ in range(ticks):
        director.update(state)
        state.sounds.clear()
        out.append(director.player.level_byte)
    return out


# -- the placement (test 3) -------------------------------------------------


def test_music_placement_p1_flags_and_track(tmp_path: Path) -> None:
    path = _world(
        tmp_path / "W.WLD",
        _plane(1, 0x4001),
        _plane(20, 0x2000),
        _plane(None),
        _plane(-2),
        _plane(0),
    )
    cues = plane_music_cues(path)
    assert cues == (
        MusicCue(1, 0x4001),
        MusicCue(20, 0x2000),
        None,
        MusicCue(-2, 0x4000),
        MusicCue(0, 0x4000),
    )
    assert [c.fade_on_exit for c in cues if c] == [True, False, False, False]
    # 0x2000 is never spawned by the pass; p1 <= 0 requests nothing.
    assert [c.requested for c in cues if c] == [1, None, None, None]
    assert load_level(path).music_cue == MusicCue(1, 0x4001)
    assert load_level(path, playfield=2).music_cue is None


@pytest.mark.parametrize("p1", [1, 3, 12, 19, 18, 23, 20])
def test_cue_plays_disc_track_p1_plus_1(tmp_path: Path, p1: int) -> None:
    director, backend = _director(tmp_path)
    director.build(_level(tmp_path, p1))
    assert backend.tracks == [p1 + 1]


def test_no_cue_leaves_the_music_playing(tmp_path: Path) -> None:
    director, backend = _director(tmp_path)
    director.build(_level(tmp_path, 4))
    for name, p1 in (("B", None), ("C", 0), ("D", -3)):
        director.build(_level(tmp_path, p1, name=name))
    assert backend.log == [("play", 5)]


# -- request semantics (tests 4-10, 14) -------------------------------------


def test_command_strings() -> None:
    assert music.play_command(1) == "play cdaudio from 2 to 3 notify"
    assert music.play_command(20) == "play cdaudio from 21 to 22 notify"
    assert music.resume_command(4, "P") == "play cdaudio from P to 6 notify"


def test_same_cue_is_a_no_op(tmp_path: Path) -> None:
    director, backend = _director(tmp_path)
    director.request(1)
    director.request(1)
    assert backend.tracks == [2]
    director.request(3)
    director.request(1)
    assert backend.tracks == [2, 4, 2]


def test_loop_notification(tmp_path: Path) -> None:
    director, backend = _director(tmp_path)
    director.request(1)
    director.notify(successful=False)  # superseded or aborted
    assert backend.tracks == [2]
    director.notify(successful=True)
    assert backend.tracks == [2, 2]
    director.stop()
    director.notify(successful=True)
    assert backend.tracks == [2, 2]


def test_death_keeps_the_track_and_last_life_raises_the_fade_flag(
    tmp_path: Path,
) -> None:
    director, backend = _director(tmp_path)
    director.build(_level(tmp_path, 1))
    state = _state(lives=2, rebuilds=[(0, 0, 0, 0)])
    director.update(state)
    assert backend.log == [("play", 2)] and not director.fade_flag
    state.lives = 0
    director.update(state)
    assert director.fade_flag and backend.log == [("play", 2)]


def test_sub_level_advance(tmp_path: Path) -> None:
    director, backend = _director(tmp_path)
    director.build(_level(tmp_path, 4, name="s6a"))
    director.build(_level(tmp_path, 4, name="s6b"))
    assert backend.log == [("play", 5)]
    director.build(_level(tmp_path, 1, name="s0a"))
    director.build(_level(tmp_path, 3, name="s0b"))
    assert backend.tracks == [5, 2, 4]


def test_section_load_stops_then_plays(tmp_path: Path) -> None:
    director, backend = _director(tmp_path)
    level = _level(tmp_path, 1)
    director.build(level)
    director.load_section(level)
    assert backend.log == [("play", 2), ("stop",), ("play", 2)]


def test_use_cd_off_and_on(tmp_path: Path) -> None:
    director, backend = _director(tmp_path)
    director.set_enabled(False)
    director.request(3)
    assert backend.log == []
    director.set_enabled(True)
    assert backend.tracks == [4]
    backend.advance(100)
    director.set_enabled(False)
    director.set_enabled(True)
    assert backend.log == [("play", 4), ("stop",), ("play", 4)]
    assert backend.position == 0


def test_absent_disc_is_silent(tmp_path: Path, capsys) -> None:
    director = music.MusicDirector(None)
    director.build(_level(tmp_path, 1))
    director.request(3)
    director.update(_state(sounds=[_jingle(SND_JINGLE_LEVELEND)]))
    director.update(_state())
    director.toggle_pause()
    director.notify(successful=True)
    director.close()
    assert director.last_cue == 3 and director.cue is None
    lines: list[str] = []
    empty = tmp_path / "none" / "game"
    empty.mkdir(parents=True)
    assert music.open_director(empty, warn=lines.append) is None
    assert lines == [f"music: disabled ({music.NO_IMAGE})"]


# -- pause ------------------------------------------------------------------


def test_pause_resume_keeps_the_position(tmp_path: Path) -> None:
    director, backend = _director(tmp_path)
    director.request(1)
    backend.advance(500)
    director.toggle_pause()
    backend.advance(500)
    assert backend.is_paused and backend.position == 500
    director.set_focus(False)
    director.set_focus(True)  # still paused by P
    assert backend.is_paused
    director.toggle_pause()
    backend.advance(1)
    assert not backend.is_paused and backend.position == 501
    director.set_focus(False)
    assert backend.is_paused
    director.request(3)  # a new cue while unfocused starts paused
    assert backend.is_paused
    director.set_focus(True)
    assert not backend.is_paused and backend.tracks == [2, 4]


def test_pause_and_focus_reach_the_backend(tmp_path: Path) -> None:
    director, backend = _director(tmp_path)
    director.request(1)
    calls: list[tuple[str, int]] = []
    backend.pause = lambda channel: calls.append(("pause", channel))
    backend.resume = lambda channel: calls.append(("resume", channel))
    both = [("pause", MUSIC_CHANNEL), ("resume", MUSIC_CHANNEL)]
    director.toggle_pause()
    director.toggle_pause()
    assert calls == both
    director.set_focus(False)
    director.set_focus(True)
    assert calls == both * 2


def test_window_focus_events_are_decoded() -> None:
    assert _FOCUS_EVENTS == {12: True, 13: False}  # SDL FOCUS_GAINED / FOCUS_LOST
    window = _fake_window()
    for code, expected in ((12, [True]), (13, [False])):
        raw = bytearray(56)
        raw[0:4] = SDL_WINDOWEVENT.to_bytes(4, "little")
        raw[12] = code
        window._sdl.queue = [bytes(raw)]
        window.poll_input()
        assert window.focus_events == expected


def test_run_slice_updates_music_before_sound(tmp_path: Path) -> None:
    calls: list[str] = []
    music_sink = SimpleNamespace(
        build=lambda level: None, update=lambda state: calls.append("music")
    )
    sound_sink = SimpleNamespace(update=lambda state: calls.append("sound"))
    run_slice(
        tmp_path,
        world_path=_world(tmp_path / "A.WLD", _plane(1)),
        max_ticks=3,
        music=music_sink,
        sound=sound_sink,
    )
    assert calls == ["music", "sound"] * 3


# -- volume and fades (tests 11-13) -----------------------------------------


def test_volume_known_answers() -> None:
    percents = (0, 25, 50, 75, 100)
    bytes_ = [music.volume_byte(p) for p in percents]
    assert bytes_ == [0, 63, 127, 191, 255]
    assert [music.aux_control(b) for b in bytes_] == [0, 20874, 38211, 52857, 65535]
    assert music.mixer_volume(255, 128) == 128
    assert music.mixer_volume(255, 40) == 40
    assert music.mixer_volume(0, 128) == 0
    assert music.mixer_volume(127, 128) == 128 * 38211 // 65535


def test_jingle_duck_over_32_ticks(tmp_path: Path) -> None:
    director, backend = _director(tmp_path, volume=100)
    director.build(_level(tmp_path, 1))
    state = _state(sounds=[_jingle(SND_JINGLE_LEVELEND)])
    got = _level_bytes(director, backend, state, 34)
    assert got[1:] == [n * 8 for n in range(31, -1, -1)] + [0]
    assert got[1:3] == [248, 240]
    assert backend.volumes[-1] == (MUSIC_CHANNEL, 0)
    assert backend.log == [("play", 2)]  # ducked, never stopped


def test_game_over_mutes_on_the_next_tick(tmp_path: Path) -> None:
    director, backend = _director(tmp_path)
    director.build(_level(tmp_path, 1))
    state = _state(lives=0, sounds=[_jingle(SND_JINGLE_GAMEOVER)])
    assert _level_bytes(director, backend, state, 3) == [255, 0, 0]


def test_exit_fade_without_a_jingle_and_restore(tmp_path: Path) -> None:
    director, backend = _director(tmp_path)
    level = _level(tmp_path, 1, 0x4001)
    director.build(level)
    state = _state(complete=True)
    got = _level_bytes(director, backend, state, 66)
    by_counter = dict(zip(range(-64, 0), got))
    assert (by_counter[-63], by_counter[-32], by_counter[-1]) == (252, 128, 4)
    assert got[-1] == 4
    director.build(level)  # the next start restores at counter 60
    assert _level_bytes(director, backend, _state(), 4) == [4, 4, 4, 255]
    assert backend.log == [("play", 2)]


def test_no_exit_fade_without_the_flag(tmp_path: Path) -> None:
    director, backend = _director(tmp_path)
    director.build(_level(tmp_path, 1))
    assert set(_level_bytes(director, backend, _state(complete=True), 70)) == {255}


def test_title_delay() -> None:
    assert music.TITLE_MUSIC_DELAY_TICKS == 240
    delay = music.TitleDelay()
    for _ in range(240):
        assert delay.tick() is None and delay.muted
    assert delay.tick() == 20 and not delay.muted
    assert delay.tick() is None


# -- jingle events ----------------------------------------------------------


def _jingles(state) -> list[int]:
    return [e.id for e in state.sounds if e.id >= 0x100]


def test_level_complete_requests_no_jingle(tmp_path: Path) -> None:
    # S0-02, §2.38.g / §2.38.h item 7: the Exit plays no jingle (LEVELEND is the Finish lift's).
    state = new_game_state(_level(tmp_path, 1))
    exit_ = state.entities.exits[0]
    state.player.on_ground = True
    state.player.x = state.level.width_px - state.player.width
    state.player.y = exit_.y_px - state.player.height
    state._collect_and_exit()
    state._collect_and_exit()
    assert state.complete and _jingles(state) == []


def test_game_over_requests_gameover(tmp_path: Path) -> None:
    state = new_game_state(_level(tmp_path, 1))
    state.lives = 1
    state.player.y = pit_y(state)
    state._check_fail()
    for _ in range(320):  # FIX-T: the death plays first; the game over comes at timer 150
        state.tick(Input())
    assert state.game_over and _jingles(state) == [SND_JINGLE_GAMEOVER]


def test_death_game_over_requests_gameover(tmp_path: Path) -> None:
    state = new_game_state(_level(tmp_path, 1))
    state.lives, state.death_timer = 1, 300
    for _ in range(320):
        state.tick(Input())
    assert state.game_over and _jingles(state) == [SND_JINGLE_GAMEOVER]


def test_mixer_reads_jingles_from_their_folder(tmp_path: Path) -> None:
    (tmp_path / "SFX").mkdir()
    (tmp_path / "jingles").mkdir()
    _write_wav(tmp_path / "jingles" / "LEVELEND.WAV")
    backend = FakeBackend()
    mixer = SoundMixer(backend, tmp_path / "SFX")
    assert mixer.play_event(_jingle(SND_JINGLE_LEVELEND)) == 0
    assert backend.plays[0]["id"] == SND_JINGLE_LEVELEND


# -- CLI: play, slice, cdinfo -----------------------------------------------


def _install(tmp_path: Path, p1: int = 3, disc: bool = True) -> Path:
    root = build_install(tmp_path / "game")
    for path in (root / "WORLDS").glob("*.WLD"):
        _world(path, _plane(p1))
    if disc:
        _disc(root)
    return root


def _play(monkeypatch, root: Path, *extra: str, window=_FakeWindow) -> list[DiscFake]:
    made: list[DiscFake] = []

    def new_backend(finder=None):
        made.append(DiscFake())
        return made[-1]

    monkeypatch.setattr(audio, "new_backend", new_backend)
    monkeypatch.setattr(cli, "Window", window)
    monkeypatch.setattr(time, "sleep", lambda *_: None)
    argv = ["play", str(root), "--seconds", "1", "--no-sound", *extra]
    assert main(argv) == 0
    return made


def test_play_music_is_on_by_default(tmp_path: Path, monkeypatch, capsys) -> None:
    made = _play(monkeypatch, _install(tmp_path))
    assert len(made) == 1 and made[0].tracks == [4]
    assert made[0].closed and made[0].log[-1] == ("stop",)
    assert "music:" not in capsys.readouterr().err


def test_play_no_music(tmp_path: Path, monkeypatch) -> None:
    assert _play(monkeypatch, _install(tmp_path), "--no-music") == []


def test_play_without_an_image_prints_one_line(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    assert _play(monkeypatch, _install(tmp_path, disc=False)) == []
    assert capsys.readouterr().err == f"music: disabled ({music.NO_IMAGE})\n"


def test_play_forced_track_wins(tmp_path: Path, monkeypatch) -> None:
    made = _play(monkeypatch, _install(tmp_path), "--music-track", "7")
    assert made[0].tracks == [7]


def test_play_p_key_and_focus_pause(tmp_path: Path, monkeypatch) -> None:
    seen: list[bool] = []
    made: list[DiscFake] = []

    class Window(_FakeWindow):
        polls = 0

        def poll_input(self):
            self.polls += 1
            if made:
                seen.append(made[0].is_paused)
            self.focus_events = {10: [False], 20: [True]}.get(self.polls, [])
            pressed = frozenset({SDLK_p}) if self.polls in (30, 40) else frozenset()
            return pressed, pressed, False

    def new_backend(finder=None):
        made.append(DiscFake())
        return made[-1]

    monkeypatch.setattr(audio, "new_backend", new_backend)
    monkeypatch.setattr(cli, "Window", Window)
    monkeypatch.setattr(time, "sleep", lambda *_: None)
    argv = ["play", str(_install(tmp_path)), "--seconds", "1", "--no-sound"]
    assert main(argv) == 0
    # ``seen[i]`` is the state before poll ``i + 1``.
    assert [seen[i] for i in (9, 10, 19, 20, 30, 39, 40)] == [
        False, True, True, False, True, True, False,
    ]  # fmt: skip


def test_slice_prints_the_music_line(tmp_path: Path, capsys) -> None:
    root = _install(tmp_path, p1=3, disc=False)
    assert main(["slice", str(root), "--ticks", "3"]) == 0
    lines = capsys.readouterr().out.splitlines()
    assert [x for x in lines if x.startswith("music:")] == [
        "music: track 4 (p1 3) at tick 0"
    ]


def _section_install(tmp_path: Path) -> Path:
    root = build_install(tmp_path / "game", worlds=("MEDIEVAL", "VILLAGE", "PLAIN"))
    planes = [_plane(1, 0x4001), *(_plane(None) for _ in range(31))]
    for name in NAMES:
        _world(root / "WORLDS" / name, *planes)
    build_exe(rows=_rows(), names=NAMES, write_to=root / "LOMAX.EXE")
    return root


def test_cdinfo_levels_needs_no_disc(tmp_path: Path, capsys, monkeypatch) -> None:
    root = _section_install(tmp_path)
    rows = cli.section_music(root)
    monkeypatch.setenv("LOMAX_GAME_DIR", str(root))
    for argv in (["--levels"], ["--levels", "--game-dir", str(root)]):
        assert main(["cdinfo", *argv]) == 0
        lines = capsys.readouterr().out.splitlines()
        assert lines[0] == "world section sublevel -> plane p1 track [fade]"
        assert lines[1] == "MEDIEVAL 0 0 -> plane 0 p1 1 track 2 fade"
        assert len(lines) == len(rows) + 1
    monkeypatch.delenv("LOMAX_GAME_DIR")
    assert main(["cdinfo", "--levels"]) == 2


# -- the retail cross-check (§2.34.c) ---------------------------------------

#: Per section, the ``(playfield plane, p1)`` of each sub-level; ``-p1`` = fade on exit.
DOC_ROWS = (
    ((0, -1), (1, 3), (2, 3)),
    ((3, 2), (4, -2), (5, 3)),
    ((0, -1), (2, 2)),
    ((6, 16), (7, -16), (8, 3)),
    ((11, 2),),
    ((9, -3), (10, 13)),
    ((0, 4), (1, 4)),
    ((2, 5), (3, 5)),
    ((4, 6),),
    ((7, -4), (8, 5)),
    ((9, 6),),
    ((20, -4), (22, 5)),
    ((23, -5), (24, 12)),
    ((0, -7), (1, 8)),
    ((2, 9),),
    ((5, -7), (6, 8)),
    ((7, 9),),
    ((10, -7), (11, 14)),
    ((0, 10), (1, 10)),
    ((2, 11),),
    ((12, -11), (13, 19)),
    ((0, 23), (1, 23), (2, 23), (3, 23), (4, 23)),
    ((0, 18),),
    ((4, None), (0, 20)),
)


@pytest.mark.realgame
def test_retail_levels_match_the_spec_table() -> None:
    game = os.environ.get("LOMAX_GAME_DIR")
    if not game:
        pytest.skip("LOMAX_GAME_DIR is not set")
    got: dict[int, list] = {}
    for level, cue in cli.section_music(Path(game)):
        p1 = None if cue is None else -cue.p1 if cue.fade_on_exit else cue.p1
        got.setdefault(level.section, []).append((level.playfield, p1))
    assert tuple(tuple(got[s]) for s in sorted(got)) == DOC_ROWS
