"""What the run log says about a play run (roadmap 61 §2.4, §2.5; card L3).

Synthetic install only.  The smoke runs use the real SDL2 with its dummy drivers; the others use
fakes and run without SDL2.
"""

from __future__ import annotations

import ctypes.util
import logging
import re
import struct
import time
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace

import pytest

from lomax_modern import cli, save, sdl_window
from lomax_modern.cli import main
from lomax_modern.logfacts import InputCounter, LevelTrace
from lomax_modern.music import MusicDirector
from lomax_modern.save import SaveData, SaveError, load_save, write_save
from tests.fixtures.install import build_install
from tests.unit.test_cli_play_map import Play, game, save_path  # noqa: F401 - fixtures
from tests.unit.test_controller import _FakeLib

_HAS_SDL = all(ctypes.util.find_library(name) for name in ("SDL2", "SDL2_mixer"))
needs_sdl = pytest.mark.skipif(not _HAS_SDL, reason="SDL2 / SDL2_mixer not installed")


@pytest.fixture
def logs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    folder = tmp_path / "logs"
    monkeypatch.setenv("LOMAX_LOG_DIR", str(folder))
    monkeypatch.setattr(time, "sleep", lambda *_: None)
    return folder


def _text(folder: Path) -> str:
    (path,) = folder.glob("lomax-*.log")
    return path.read_text(encoding="utf-8")


def _smoke(tmp_path: Path, monkeypatch, *extra: str) -> None:
    monkeypatch.setenv("SDL_VIDEODRIVER", "dummy")
    monkeypatch.setenv("SDL_AUDIODRIVER", "dummy")
    root = build_install(tmp_path / "game")
    (root / "SFX").mkdir(exist_ok=True)  # an empty one: the device opens, no sample is read
    assert main(["play", str(root), "--seconds", "2", *extra]) == 0


HEADER = (
    (
        r"video: sdl=\d+\.\d+\.\d+ pygame-sdl2=not-used driver=dummy renderer=\S+ window=\d+x\d+ "
    r"surface=\d+x\d+ source=320x240 scale_mode=auto scale=\S+ filter=nearest fullscreen=False "
    r"vsync=(on|off) refresh=\S+"
    ),
    r"controllers: \d+ joystick\(s\) connected",
    r"audio: output=system-default driver=dummy rate=44100 channels=2 format=0x8010 sdl2_mixer=\d",
    r"audio: sound=on four_channels=False music=off \(unavailable\) music_volume=\d+",
    (
        r"settings: profile=modern scale=auto filter=nearest scanlines=False integer_scale=False "
    r"fullscreen=False view_w=320 sprite_scale=1 rumble=\S+ keys=\S+ textbox=\S+ "
    r"skip_entry=False end_dialog=True title=True unlock_map=False seconds=2 debug_options=none"
    ),
    r"level start: reason=direct start world=\S+ playfield=\d+",
    r"play exit: reason=time limit \(--seconds\) game_over=False",
    r"RUN END ok",
)

DEBUG_ONLY = ("input: ticks=60", "audio queue: voices=", "entities: spawned=", "every argument")


@needs_sdl
def test_headless_run_has_every_header_field_and_no_debug_lines(
    logs, tmp_path, monkeypatch
) -> None:
    _smoke(tmp_path, monkeypatch)
    text = _text(logs)
    for pattern in HEADER:
        assert re.search(pattern, text), pattern
    for line in DEBUG_ONLY:
        assert line not in text
    assert " DEBUG " not in text
    assert len(text.splitlines()) < 60  # 120 frames: nothing is written per frame


@needs_sdl
def test_debug_adds_the_extra_lines(logs, tmp_path, monkeypatch) -> None:
    _smoke(tmp_path, monkeypatch, "--log-level", "debug")
    text = _text(logs)
    for line in DEBUG_ONLY:
        assert line in text, line
    assert text.count("input: ticks=60") == 2  # one per second of play


def test_map_flow_logs_transitions_and_saves(logs, game, save_path, monkeypatch) -> None:  # noqa: F811
    Play(monkeypatch, choices=[0, None], ending="finish")
    assert main(["play", str(game), "--no-title"]) == 0  # INFO, the default
    text = _text(logs)
    for line in (
        "map screen: unlocked=0..0 arrival=start",
        "map screen: section 0 chosen",
        "level start: reason=map world=MEDIEVAL",
        "section=0 sublevel=0",
        "section finished: tick=",
        "save written: slot=save.json furthest_section=1",
        "section 0 left: finished",
        "quit from the map screen",
        "play exit: reason=quit chosen on the title or map",
    ):
        assert line in text, line


def test_leave_question_and_window_close_are_logged(logs, game, save_path, monkeypatch) -> None:  # noqa: F811
    Play(monkeypatch, choices=[0], press={3: "esc", 6: "close"}, dialog=["no"])
    assert main(["play", str(game), "--no-title", "--log-level", "debug"]) == 0
    text = _text(logs)
    assert "save read: nothing to restore, a new game" in text
    assert "pause: leave-the-level question" in text
    assert "resume: play on" in text
    assert "play exit: reason=window closed" in text


@pytest.mark.parametrize(
    ("section", "flag", "line"),
    [
        ("0", "section_end", "level start: reason=finish world=MEDIEVAL playfield=0 section=1"),
        ("5", "advance_due", "level start: reason=exit world=MEDIEVAL"),
    ],
)
def test_level_hand_over_has_a_reason(logs, game, save_path, monkeypatch, section, flag, line) -> None:  # noqa: F811
    real = cli.run_slice

    def run_slice(*args, **kwargs):
        inner = kwargs["script"]

        def script(tick, state):
            if tick == 3:
                setattr(state, flag, True)
                state.has_next_section = True
            return inner(tick, state)

        return real(*args, **{**kwargs, "script": script})

    Play(monkeypatch)
    monkeypatch.setattr(cli, "run_slice", run_slice)
    assert main(["play", str(game), "--section", section, "--seconds", "1"]) == 0
    assert line in _text(logs)


def test_save_refusals_name_no_bytes(tmp_path: Path, caplog) -> None:
    caplog.set_level(logging.DEBUG, logger="lomax_modern")
    path = tmp_path / "data" / "save.json"
    path.parent.mkdir()
    path.write_bytes(b"MARKBYTES{")
    assert load_save(path)[0] is None
    with pytest.raises(SaveError):
        write_save(tmp_path / "game" / "save.json", SaveData(), tmp_path / "game")
    write_save(path, SaveData(furthest_section=2), tmp_path / "game")
    assert load_save(path)[1] is None
    assert save.reset_save(path, tmp_path / "game") is None
    for line in (
        "save refused: load: save.json is damaged (not readable JSON)",
        "save read: save.json kept as save.json.bad-1",
        "save refused: write:",
        "save load: slot=save.json furthest_section=2",
        "save reset: new game",
    ):
        assert line in caplog.text, line
    assert "MARKBYTES" not in caplog.text


class _Player:
    level_byte = 0

    def play(self, track: int) -> bool:
        return True

    def stop(self) -> None:
        pass

    pause = resume = stop


def test_music_changes_and_pauses_are_logged_once(caplog) -> None:
    caplog.set_level(logging.INFO, logger="lomax_modern")
    director = MusicDirector(_Player())
    director.request(3)
    director.request(3)  # already playing
    director.toggle_pause()
    director.set_focus(False)  # already paused
    director.set_focus(True)
    director.toggle_pause()
    director.stop()
    director.stop()
    lines = [r.getMessage() for r in caplog.records]
    assert lines[0].startswith("music: track ") and lines[0].endswith("(cue 3)")
    assert lines[1:] == ["music: paused", "music: resumed", "music: stopped"]


def test_controller_line_has_name_guid_prefix_and_buttons(caplog) -> None:
    class Lib(_FakeLib):
        def SDL_GameControllerOpen(self, index):
            return 7

        def SDL_GameControllerGetJoystick(self, handle):
            return 9

        def SDL_JoystickInstanceID(self, joystick):
            return 1

        def SDL_GameControllerName(self, handle):
            return b"Fake Pad"

        def SDL_GameControllerGetType(self, handle):
            return 2

        def SDL_GameControllerHasRumble(self, handle):
            return 1

        def SDL_JoystickNumButtons(self, joystick):
            return 15

        def SDL_JoystickGetGUID(self, joystick):
            return sdl_window._Guid((sdl_window.ctypes.c_uint8 * 16)(*range(1, 17)))

        def SDL_JoystickGetSerial(self, joystick):
            raise AssertionError("no serial numbers")

    sdl = sdl_window._SDL2.__new__(sdl_window._SDL2)
    sdl._lib = Lib()
    caplog.set_level(logging.INFO, logger="lomax_modern")
    pads = sdl_window._PadSet(sdl)
    added = struct.pack("<IIi", sdl_window.SDL_CONTROLLERDEVICEADDED, 0, 0).ljust(56, b"\0")
    removed = struct.pack("<IIi", sdl_window.SDL_CONTROLLERDEVICEREMOVED, 0, 1).ljust(56, b"\0")
    pads.handle(sdl_window.SDL_CONTROLLERDEVICEADDED, added)
    pads.handle(sdl_window.SDL_CONTROLLERDEVICEREMOVED, removed)
    assert [r.getMessage() for r in caplog.records] == [
        "controller: name=Fake Pad guid=010203040506 buttons=15 layout=xbox rumble=yes",
        "controller removed: name=Fake Pad",
    ]


def test_input_summary_counts_events_and_names_no_key(caplog) -> None:
    caplog.set_level(logging.DEBUG, logger="lomax_modern")
    counter = InputCounter()
    counter.poll([(0x300, 0x61, 4, 0), (0x300, 0x61, 4, 1), (0x301, 0x61, 4, 0)], 2)
    counter.flush()
    counter.flush()
    assert [r.getMessage() for r in caplog.records] == [
        "input: ticks=1 key_down=1 key_up=1 pad_events=2"
    ]


@dataclass
class _Entities:
    enemies: list = field(default_factory=list)
    coins: list = field(default_factory=list)


def test_trace_logs_changes_once_and_counts_spawns(caplog) -> None:
    caplog.set_level(logging.DEBUG, logger="lomax_modern")
    enemy = SimpleNamespace(spawned=False)
    state = SimpleNamespace(
        entities=_Entities(enemies=[enemy]), dormant={}, freed=[], rebuilds=[], lives=2,
        game_over=False, section_end=False, complete=False, tick_count=0,
    )  # fmt: skip
    trace = LevelTrace()
    trace.start(state, "direct start", "PLAIN", 0)
    enemy.spawned = True
    state.entities.coins.append(object())
    trace.tick(state)
    enemy.spawned = False
    state.rebuilds.append((1, 2, 3, 4))
    trace.tick(state)
    state.game_over = True
    trace.tick(state)
    trace.tick(state)
    trace.leave()
    trace.leave()
    messages = [r.getMessage() for r in caplog.records]
    assert [m.split(":")[0] for m in messages] == [
        "level start",
        "level rebuild",
        "game over",
        "entities",
    ]
    assert messages[-1].startswith("entities: spawned=2 despawned=1 live=1 ")


@needs_sdl
def test_no_names_or_paths_in_a_debug_play_log(tmp_path, monkeypatch) -> None:
    """The L2 privacy markers over the new lines: paths, user and machine name."""
    home = tmp_path / "MARKHOME"
    monkeypatch.setenv("HOME", str(home))
    monkeypatch.setenv("USERPROFILE", str(home))
    monkeypatch.setenv("XDG_DATA_HOME", str(home / "data"))
    monkeypatch.setenv("USER", "markuser")
    monkeypatch.setenv("HOSTNAME", "markbox")
    monkeypatch.setenv("LOMAX_LOG_DIR", str(tmp_path / "logs"))
    monkeypatch.setattr(time, "sleep", lambda *_: None)
    _smoke(home / "MARKGAMEPARENT", monkeypatch, "--log-level", "debug", "--no-title")
    text = _text(tmp_path / "logs")
    assert "level start:" in text
    for marker in ("MARKHOME", "MARKGAMEPARENT", "markuser", "markbox"):
        assert marker.lower() not in text.lower(), marker
