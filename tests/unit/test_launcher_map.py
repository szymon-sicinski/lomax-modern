"""MAP-11: Play opens the map, the debug level start, "Start over" (no tkinter needed)."""

from __future__ import annotations

import pytest

from lomax_modern import cli
from lomax_modern.launcher import core

DEBUG_KEYS = tuple(key for key, _label, _flag in core.DEBUG_OPTIONS)


def _settings(**changes) -> core.LauncherSettings:
    return core.LauncherSettings(game_dir="/g", **changes)


def _play_args(argv: list[str]):
    return cli.build_parser().parse_args(argv[argv.index("play") :])


@pytest.mark.parametrize("modern", [True, False])
def test_play_passes_no_level_option_whatever_the_picker_says(modern: bool) -> None:
    argv = core.play_argv(_settings(level=(2, 1), modern=modern))
    assert not {"--section", "--sublevel", "--new-game"} & set(argv)
    assert cli._level_options(_play_args(argv)) == []  # so `play` opens the map


@pytest.mark.parametrize("modern", [True, False])
def test_the_debug_start_passes_the_picked_level(modern: bool) -> None:
    argv = core.play_argv(_settings(level=(2, 1), modern=modern), start_at_level=True)
    at = argv.index("--section")
    assert argv[at : at + 4] == ["--section", "2", "--sublevel", "1"]
    assert "--new-game" not in argv


@pytest.mark.parametrize("key", DEBUG_KEYS)
def test_debug_toggles_still_reach_play_and_keep_the_save_out(key: str) -> None:
    args = _play_args(core.play_argv(_settings(**{key: True})))
    assert getattr(args, key) is True
    assert cli._level_options(args)  # a direct start: `play` neither reads nor writes


def test_start_over_without_confirmation_does_nothing() -> None:
    asked: list[tuple[str, str]] = []

    def refuse(title: str, message: str) -> bool:
        asked.append((title, message))
        return False

    assert core.start_over_argv(_settings(), refuse) is None
    assert asked == [(core.START_OVER_TITLE, core.START_OVER_QUESTION)]


@pytest.mark.parametrize("modern", [True, False])
def test_confirmed_start_over_builds_new_game_that_play_accepts(modern: bool) -> None:
    # A saved picker level and every debug toggle: `play` refuses --new-game with any.
    settings = _settings(
        level=(2, 1), modern=modern, **dict.fromkeys(DEBUG_KEYS, True)
    )
    argv = core.start_over_argv(
        settings, lambda title, message: True, frozen=False, executable="PY"
    )
    assert argv is not None
    assert argv[:5] == ["PY", "-m", "lomax_modern", "play", "/g"]
    args = _play_args(argv)
    assert args.new_game is True
    assert cli._level_options(args) == []


def test_new_game_with_a_level_start_is_refused() -> None:
    with pytest.raises(core.ConfigError, match="start over"):
        core.play_argv(_settings(), start_at_level=True, new_game=True)


def _start_line(**changes) -> str:
    text = core.build_report(
        core.LauncherSettings(**changes),
        {},
        platform="linux",
        frozen=False,
        os_release_text="",
        finder=lambda name: None,
    ).format()
    return next(line for line in text.splitlines() if line.startswith("Start:"))


def test_report_says_what_play_does() -> None:
    level = "section 0 sub-level 0 (MEDIEVAL level 1)"
    assert _start_line() == f"Start: Play opens the level map; debug start level {level}"
    assert _start_line(debug_lives=True) == (
        "Start: Play skips the map and the save (debug options on); "
        f"debug start level {level}"
    )
    # The authentic profile drops the debug options, so Play still opens the map.
    assert _start_line(debug_lives=True, modern=False) == _start_line()
