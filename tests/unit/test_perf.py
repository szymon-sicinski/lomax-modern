"""``play --perf``, the HUD fps, the first-frame stall fixes and render budgets.

Synthetic data only; no assertion reads a wall clock.
"""

from __future__ import annotations

import importlib
import importlib.util
import pstats
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from lomax_modern import audio, cli, perf, renderer
from lomax_modern.engine.entry import FADE_TICKS, apply_fade
from lomax_modern.engine.level import load_level
from lomax_modern.engine.run import run_slice
from lomax_modern.engine.sound import JINGLES, SOUND_TABLE
from lomax_modern.engine.state import new_game_state
from lomax_modern.renderer import Framebuffer, Palette565
from tests.fixtures.install import build_install
from tests.fixtures.synth import backdrop_world
from tests.unit.test_audio import FakeBackend, _write_wav
from tests.unit.test_cli_play import _FakeWindow
from tests.unit.test_sprite_slots import _world

render_mod = importlib.import_module("lomax_modern.engine.render")

# -- the pure statistics ------------------------------------------------------


def test_percentile_is_nearest_rank() -> None:
    values = [float(v) for v in range(200, 0, -1)]
    assert perf.percentile(values, 99) == 198.0
    assert perf.percentile(values, 50) == 100.0
    assert perf.percentile([7.0], 99) == 7.0
    assert perf.percentile([], 99) == 0.0


def test_format_line_splits_phases_and_leaves_pace_out_of_the_frame() -> None:
    frame = {
        "tick": 0.001,
        "draw": 0.010,
        "convert": 0.002,
        "upload": 0.0005,
        "flip": 0.0015,
        "audio": 0.00025,
        "pace": 0.004,
    }
    slow = dict(frame, draw=0.030)
    assert perf.format_line([frame, slow], 0.5) == (
        "perf: fps 4.0 frames 2 | ms/frame tick 1.00 draw 20.00 present 4.00 "
        "(convert 2.00 upload 0.50 flip 1.50 scale sdl) audio 0.25 other 0.00 "
        "frame 25.25 pace 4.00 | p99 35.25 max 35.25"
    )


def test_summarise_reports_the_warm_up_penalty() -> None:
    frames = [{"draw": 0.020}] * 2 + [{"draw": 0.010, "pace": 1.0}] * 6
    result = perf.summarise(frames, warmup=2)
    assert result["frames"] == 8
    assert result["phases_ms"]["frame"]["mean"] == pytest.approx(12.5)
    assert result["phases_ms"]["frame"]["max"] == pytest.approx(20.0)
    assert result["fps_equivalent"] == pytest.approx(80.0)
    assert result["warmup"]["penalty_ms"] == pytest.approx(10.0)
    assert perf.summarise(frames[:2], warmup=120)["warmup"]["penalty_ms"] is None


def test_perf_clock_books_laps_and_emits_once_per_interval() -> None:
    now = [0.0]
    lines: list[str] = []
    clock = perf.PerfClock(lines.append, clock=lambda: now[0], keep=True)
    now[0] = 5.0  # loading time
    clock.start()
    for _ in range(5):
        now[0] += 0.125
        clock.lap("tick")
        now[0] += 0.125
        clock.lap("draw")
        clock.end_frame()
    assert clock.frames[0] == {"tick": 0.125, "draw": 0.125}
    assert len(lines) == 1 and lines[0].startswith("perf: fps 4.0 frames 4 |")
    clock.flush()
    assert lines[1].startswith("perf: fps 4.0 frames 1 |")
    clock.flush()
    assert len(lines) == 2


def test_profile_capture_stops_after_its_seconds_and_writes_both_files(
    tmp_path,
) -> None:
    now = [0.0]
    notes: list[str] = []
    target = tmp_path / "play.prof"
    capture = perf.ProfileCapture(target, 2, clock=lambda: now[0], warn=notes.append)
    capture.poll()
    sorted([3, 1, 2])
    now[0] = 1.0
    capture.poll()
    assert not target.exists()
    now[0] = 2.0
    capture.poll()
    capture.poll()  # done: does not start again
    capture.finish()
    assert pstats.Stats(str(target)).total_calls > 0
    assert "tottime" in Path(f"{target}.txt").read_text()
    assert len(notes) == 1


# -- play ---------------------------------------------------------------------


def _play(monkeypatch, window, *argv: str) -> int:
    monkeypatch.setattr(cli, "Window", window)
    return cli.main(["play", *argv])


def test_play_perf_prints_lines_on_stderr_and_writes_the_profile(
    tmp_path, monkeypatch, capsys
) -> None:
    root = build_install(tmp_path / "game")
    target = tmp_path / "p.prof"
    monkeypatch.setattr(time, "sleep", lambda *_: None)
    code = _play(
        monkeypatch, _FakeWindow, str(root), "--seconds", "1", "--perf-out", str(target)
    )
    cap = capsys.readouterr()
    assert code == 0, cap.err
    assert "perf: fps " in cap.err and "scale sdl" in cap.err
    assert "perf: fps " not in cap.out
    assert target.is_file() and Path(f"{target}.txt").is_file()


def test_play_without_perf_prints_no_perf_line(tmp_path, monkeypatch, capsys) -> None:
    root = build_install(tmp_path / "game")
    monkeypatch.setattr(time, "sleep", lambda *_: None)
    assert _play(monkeypatch, _FakeWindow, str(root), "--seconds", "1") == 0
    assert "perf:" not in capsys.readouterr().err


def test_play_refuses_a_profile_inside_the_game_folder(
    tmp_path, monkeypatch, capsys
) -> None:
    root = build_install(tmp_path / "game")
    target = root / "p.prof"
    assert _play(monkeypatch, _FakeWindow, str(root), "--perf-out", str(target)) == 2
    assert "inside the game folder" in capsys.readouterr().err
    assert not target.exists()


def test_play_hud_fps_covers_the_last_interval_not_the_whole_run(
    tmp_path, monkeypatch, capsys
) -> None:
    """Catches the cumulative mean: one early stall must not drag later readings."""
    root = build_install(tmp_path / "game")
    now = [100.0]

    class StallingWindow(_FakeWindow):
        def present(self, frame):
            super().present(frame)
            now[0] += 3.0 if len(self.presented) == 1 else 1 / 30

    fake_time = SimpleNamespace(monotonic=lambda: now[0], sleep=lambda *_: None)
    monkeypatch.setattr(cli, "time", fake_time)
    assert _play(monkeypatch, StallingWindow, str(root), "--seconds", "2") == 0
    out = capsys.readouterr().out
    readings = [line.split()[0] for line in out.splitlines() if line.startswith("fps=")]
    assert len(readings) > 2
    assert set(readings[1:]) == {"fps=30.0"}


def test_warm_up_and_perf_leave_every_frame_unchanged(tmp_path) -> None:
    root = build_install(tmp_path / "game")

    def frames(**kw) -> list[bytes]:
        out: list[bytes] = []
        run_slice(
            root,
            max_ticks=90,
            entry=True,
            on_frame=lambda _i, f: out.append(f.to_bytes()),
            **kw,
        )
        return out

    assert frames() == frames(warm_up=True, perf=perf.PerfClock())


# -- first-frame stalls -------------------------------------------------------


def _old_fade(word: int, k: int) -> int:
    r, g, b = (word >> 11) & 31, (word >> 5) & 63, word & 31
    return (
        ((r * k // FADE_TICKS) << 11)
        | ((g * k // FADE_TICKS) << 5)
        | (b * k // FADE_TICKS)
    )


def test_fade_is_bit_identical_to_the_per_pixel_formula_for_every_word_and_step() -> (
    None
):
    words = list(range(0x10000))
    fb = Framebuffer(256, 256)
    for k in range(FADE_TICKS):
        fb.pixels[:] = words
        apply_fade(fb, SimpleNamespace(entry=SimpleNamespace(fade=FADE_TICKS - k)))
        assert fb.pixels == [_old_fade(w, k) for w in words], k


def test_fade_does_not_return_to_a_per_pixel_python_loop() -> None:
    class Counting(list):
        writes = 0

        def __setitem__(self, key, value):
            self.writes += 1
            super().__setitem__(key, value)

    fb = Framebuffer(320, 240)
    fb.pixels = Counting([0xFFFF] * (320 * 240))
    apply_fade(fb, SimpleNamespace(entry=SimpleNamespace(fade=32)))
    assert fb.pixels.writes == 1


def test_preload_leaves_no_wav_read_or_resample_for_the_first_play(
    tmp_path, monkeypatch
) -> None:
    sfx = tmp_path / "SFX"
    present = ("HUP", "LOROKZIP")
    for stem in present:
        _write_wav(sfx / f"{stem}.WAV", 50)
    _write_wav(tmp_path / "JINGLES" / "LEVELEND.WAV", 50)
    warnings: list[str] = []
    backend = FakeBackend()
    mixer = audio.SoundMixer(backend, sfx, warn=warnings.append)
    mixer.preload()
    wanted = {
        r.id
        for r in (*SOUND_TABLE, *JINGLES.values())
        if r.stem in (*present, "LEVELEND")
    }
    assert {sound_id for sound_id, _ in backend.loads} == wanted
    assert warnings == []  # absent files stay quiet until requested
    monkeypatch.setattr(audio, "read_wav", lambda path: pytest.fail("read mid-game"))
    monkeypatch.setattr(audio, "resample", lambda *a: pytest.fail("resample mid-game"))
    for sound_id in wanted:
        assert mixer.chunk(sound_id) is not None


def test_play_audio_preloads_the_effects_before_the_run(monkeypatch, tmp_path) -> None:
    calls: list[str] = []
    mixer = SimpleNamespace(preload=lambda: calls.append("preload"), close=lambda: None)
    monkeypatch.setattr(audio, "open_sound", lambda *a, **kw: mixer)
    args = SimpleNamespace(no_music=True, no_sound=False)
    cli._open_play_audio(args, tmp_path)
    assert calls == ["preload"]


# -- per-frame budgets --------------------------------------------------------


def _count(monkeypatch, owner, name: str, counts: dict) -> None:
    real = getattr(owner, name)

    def wrapper(*args, **kwargs):
        counts[name] = counts.get(name, 0) + 1
        return real(*args, **kwargs)

    monkeypatch.setattr(owner, name, wrapper)


def test_no_palette_is_rebuilt_after_the_first_frame_of_a_level(
    tmp_path, monkeypatch
) -> None:
    level = load_level(_world(tmp_path, 6))  # placed sprites through slot 6
    state = new_game_state(level)
    counts: dict = {}
    _count(monkeypatch, renderer, "head_palette565", counts)
    _count(monkeypatch, render_mod, "head_palette565", counts)
    first = render_mod.render_tiles(level, state).to_bytes()
    assert counts["head_palette565"] >= 3  # slots 1, 0 and 6
    counts.clear()
    assert render_mod.render_tiles(level, state).to_bytes() == first
    assert counts == {}


def test_one_busy_frame_does_not_blit_the_map_more_than_once(
    tmp_path, monkeypatch
) -> None:
    """Budget for a full screen of tiles: overdraw, a second map pass, a per-pixel
    loop or a stamp cache that stops hitting trips it."""
    tiles = {(x, y): 1 + (x + y) % 7 for x in range(40) for y in range(30)}
    path = tmp_path / "B.WLD"
    path.write_bytes(backdrop_world([{"w": 40, "h": 30, "tiles": tiles}]))
    level = load_level(path)
    state = new_game_state(level)
    renderer.STAMPS.clear()
    first = render_mod.render_tiles(level, state).to_bytes()
    assert renderer.STAMPS.builds > 0
    counts: dict = {}
    _count(monkeypatch, Framebuffer, "blit_tile", counts)
    _count(monkeypatch, Framebuffer, "set", counts)
    _count(monkeypatch, Palette565, "word", counts)
    for name in ("_tile_stamp", "_cell_stamp", "_sprite_stamp"):
        _count(monkeypatch, renderer, name, counts)
    assert render_mod.render_tiles(level, state).to_bytes() == first
    # At most 21 x 16 tiles touch the 320x240 view; nothing is built or looked up
    # per pixel on a second identical frame.
    assert 0 < counts.pop("blit_tile") <= 21 * 16
    assert counts == {}


# -- scripts/bench_play.py ----------------------------------------------------


def _bench():
    path = Path(__file__).resolve().parents[2] / "scripts" / "bench_play.py"
    spec = importlib.util.spec_from_file_location("bench_play", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def test_bench_without_a_game_folder_exits_2_with_one_line(monkeypatch, capsys) -> None:
    monkeypatch.delenv("LOMAX_GAME_DIR", raising=False)
    assert _bench().main(["--ticks", "1"]) == 2
    assert len(capsys.readouterr().err.splitlines()) == 1


def test_perf_line_counts_presents_and_reports_frames_per_tick() -> None:
    from lomax_modern.perf import PRESENTS, format_line

    ticks = [{"tick": 0.001, "draw": 0.003, PRESENTS: 2} for _ in range(60)]
    line = format_line(ticks, 1.0)
    assert "fps 120.0 frames 60" in line
    assert line.endswith("frames/tick 2.0")
    plain = format_line([{"tick": 0.001} for _ in range(60)], 1.0)
    assert "fps 60.0" in plain and "frames/tick" not in plain
