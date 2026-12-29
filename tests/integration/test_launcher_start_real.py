"""FL98 on the real install: the launcher's start choice reaches ``play`` and the engine."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from lomax_modern import cli
from lomax_modern.engine import Input
from lomax_modern.engine.run import run_slice
from lomax_modern.launcher import core
from tests.fixtures.video import require_video_device

GAME_DIR = os.environ.get("LOMAX_GAME_DIR")

pytestmark = [
    pytest.mark.realgame,
    pytest.mark.skipif(
        not GAME_DIR or not Path(GAME_DIR).is_dir(),
        reason="set LOMAX_GAME_DIR to a Lomax installation to run",
    ),
]


def test_the_real_exe_table_offers_the_first_world_as_modelled() -> None:
    rows = core.read_start_levels(GAME_DIR)
    by_key = {(r.section, r.sublevel): r for r in rows}
    assert (0, 0) in by_key and (0, 1) in by_key and (0, 2) in by_key
    assert all(by_key[(0, k)].modelled for k in (0, 1, 2))
    assert rows[0].section == 0 and rows[0].sublevel == 0


def test_launcher_argv_for_0_1_runs_headless(capsys) -> None:
    require_video_device()  # ``play`` opens a window; "headless" means no keyboard
    settings = core.LauncherSettings(
        game_dir=GAME_DIR, level=(0, 1), sound=False, music=False
    )
    argv = core.play_argv(
        settings, start_at_level=True, frozen=False, executable="PY"
    )
    code = cli.main([*argv[argv.index("play") :], "--seconds", "3"])
    assert code == 0
    assert "sub-level 1" in capsys.readouterr().out


def test_launcher_start_at_0_1_then_a_death_before_any_revive_does_not_loop() -> None:
    settings = core.LauncherSettings(game_dir=GAME_DIR, level=(0, 1))
    argv = core.play_argv(
        settings, start_at_level=True, frozen=False, executable="PY"
    )
    args = cli.build_parser().parse_args(argv[argv.index("play") :])
    assert (args.section, args.sublevel) == (0, 1)
    from lomax_modern.install import check_install

    cursor, _start = cli._play_cursor(check_install(GAME_DIR), args)
    assert cursor is not None
    resolved = cli.resolve_level(cli._read_exe_table(Path(GAME_DIR)), args.section, args.sublevel)
    seen: dict = {}

    def script(tick, state):
        seen["state"] = state
        if tick == 250:  # a pit death before any Revive
            state.player.y = float(state.level.plane.height_cells * 16 + 300)
            state.player.on_ground, state.player.vy = False, 6.0
        return Input()

    run_slice(
        GAME_DIR,
        world_path=cli._section_world_path(Path(GAME_DIR), resolved),
        playfield=resolved.playfield,
        backdrop_planes=resolved.backdrop,
        max_ticks=1200,
        script=script,
        entry=True,
        cursor=cursor,
        stop_on_end=False,
    )
    state = seen["state"]
    assert len(state.rebuilds) == 1 and state.lives == 2  # one death, no loop
