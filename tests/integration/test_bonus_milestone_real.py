"""BON-B7: each real bonus level loads, runs idle and times out at 320 and 426 px (opt-in).

Set ``LOMAX_GAME_DIR`` to run; ``-s`` shows one line of numbers per run.  The install is read only
and nothing read from it is stored.  No input is given, so this shows that a level loads, draws
every tick and ends by its clock.  It does **not** show that a lift can be reached.  The camera
follow along the wide plane of 21.3 is in ``test_bonus_level_real``.
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from lomax_modern import cli
from lomax_modern.engine import Input
from lomax_modern.engine.bonus_end import BonusEnd
from lomax_modern.engine.bonus_play import play_bonus
from lomax_modern.engine.progress import CarriedState
from lomax_modern.exe_tables import read_section_table
from lomax_modern.sdl_window import load_sdl2

GAME_DIR = os.environ.get("LOMAX_GAME_DIR")

pytestmark = [
    pytest.mark.realgame,
    pytest.mark.skipif(
        not GAME_DIR or not Path(GAME_DIR).is_dir(),
        reason="set LOMAX_GAME_DIR to a Lomax installation to run",
    ),
]

#: sub-level -> the tick the run ends when idle: clock at 0 (§2.67.d) + 183 (§2.67.c)
END_TICK = {0: 3688, 1: 3689, 2: 3686, 3: 3685, 4: 3686}


@pytest.mark.parametrize("view_w", [320, 426])
@pytest.mark.parametrize("k", sorted(END_TICK))
def test_an_idle_bonus_level_is_drawn_and_times_out(k: int, view_w: int) -> None:
    game = Path(GAME_DIR or "")
    frames: list[tuple[int, int]] = []
    cameras: set[int] = set()
    live: list = []

    class Watch:
        def update(self, state) -> None:
            live[:] = [state]
            cameras.add(state.camera.cam_x)

    result = play_bonus(
        GAME_DIR,
        read_section_table(game / "LOMAX.EXE"),
        k,
        CarriedState(),
        lambda resolved: game / "WORLDS" / resolved.world_file,
        script=lambda tick, state: Input(),
        on_frame=lambda tick, frame: frames.append((frame.width, frame.height)),
        sound=Watch(),
        view_w=view_w,
        max_ticks=5000,
    )

    level = live[0].level
    assert result.end is BonusEnd.TIME_OUT
    assert result.report.ticks == END_TICK[k] == len(frames)
    assert set(frames) == {(view_w, 240)}
    assert 0 <= min(cameras) and max(cameras) <= level.width_px - view_w
    print(
        f"21.{k} at {view_w}: {level.width_px}x{level.height_px} px, {len(frames)} frames, "
        f"end {result.end.value} at tick {result.report.ticks}, "
        f"cam_x {min(cameras)}..{max(cameras)} of 0..{level.width_px - view_w}"
    )


@pytest.mark.parametrize("number", [1, 2, 3, 4, 5])
def test_play_bonus_widescreen_426_runs(monkeypatch, capsys, number: int) -> None:
    try:
        load_sdl2()
    except Exception as exc:  # noqa: BLE001 - no SDL2 on this machine
        pytest.skip(str(exc))

    def refuse(*args, **kwargs):
        raise AssertionError("a bonus debug start touched the save")

    monkeypatch.setattr(cli, "default_save_path", refuse)
    code = cli.main(
        ["play", GAME_DIR or "", "--bonus", str(number), "--widescreen", "16:9"]  # 426 px
        + ["--seconds", "1", "--no-sound", "--no-music"]
    )
    out = capsys.readouterr().out
    assert code == 0, out
    assert "play: 60 frames" in out
