"""TTL-T5: Play opens the title, "Start over" too, "Skip the title" (no tkinter needed)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from lomax_modern import cli
from lomax_modern.config import load_launcher, save_launcher
from lomax_modern.launcher import core

# The default settings' options, after `play <folder> [--new-game] [level]`.
TAIL = [
    "--modern",
    "--keys",
    "default",
    "--music-volume",
    "128",
    "--textbox",
    "shadow",
]
HEAD = ["PY", "-m", "lomax_modern", "play", "/g"]


def _settings(**changes) -> core.LauncherSettings:
    return core.LauncherSettings(game_dir="/g", **changes)


def _argv(settings: core.LauncherSettings, **keywords) -> list[str]:
    return core.play_argv(settings, frozen=False, executable="PY", **keywords)


def _start_over(settings: core.LauncherSettings) -> list[str] | None:
    return core.start_over_argv(
        settings, lambda title, question: True, frozen=False, executable="PY"
    )


def _accepted(argv: list[str]):
    return cli.build_parser().parse_args(argv[argv.index("play") :])


def test_play_and_start_over_open_the_title_by_default() -> None:
    assert core.LauncherSettings().skip_title is False
    assert _argv(_settings()) == [*HEAD, *TAIL]
    assert _start_over(_settings()) == [*HEAD, "--new-game", *TAIL]
    assert _accepted(_argv(_settings())).no_title is False


def test_skip_the_title_adds_no_title_to_play_and_start_over() -> None:
    settings = _settings(skip_title=True)
    assert _argv(settings) == [*HEAD, *TAIL, "--no-title"]
    start_over = _start_over(settings)
    assert start_over == [*HEAD, "--new-game", *TAIL, "--no-title"]
    args = _accepted(start_over)
    assert (args.new_game, args.no_title) == (True, True)


def test_the_authentic_profile_can_skip_the_title_too() -> None:
    assert _argv(_settings(modern=False, skip_title=True)) == [
        *HEAD,
        "--authentic",
        "--keys",
        "default",
        "--music-volume",
        "128",
        "--no-title",
    ]


@pytest.mark.parametrize("skip", [False, True])
@pytest.mark.parametrize(
    ("level", "flags"),
    [
        ((2, 1), ["--section", "2", "--sublevel", "1"]),
        ((21, 2), ["--bonus", "3"]),
    ],
)
def test_a_debug_start_is_the_same_with_and_without_the_box(
    skip: bool, level: tuple[int, int], flags: list[str]
) -> None:
    argv = _argv(_settings(level=level, skip_title=skip), start_at_level=True)
    assert argv == [*HEAD, *flags, *TAIL]


@pytest.mark.parametrize(
    ("key", "flag"),
    [(key, flag) for key, _label, flag in core.DEBUG_OPTIONS]
    + [("unlock_map", core.UNLOCK_MAP_FLAG)],
)
def test_the_debug_options_are_unchanged(key: str, flag: str) -> None:
    assert _argv(_settings(**{key: True})) == [*HEAD, *TAIL, flag]


def test_the_box_is_remembered_and_written_only_when_on(tmp_path: Path) -> None:
    path = tmp_path / "config.json"
    save_launcher(path, _settings(skip_title=True))
    assert json.loads(path.read_text(encoding="utf-8"))["launcher"]["skip_title"] is True
    assert load_launcher(path).skip_title is True
    save_launcher(path, _settings())
    assert "skip_title" not in json.loads(path.read_text(encoding="utf-8"))["launcher"]
    assert load_launcher(path).skip_title is False


def test_a_non_boolean_box_value_is_refused() -> None:
    with pytest.raises(core.ConfigError, match="skip_title"):
        core.LauncherSettings(skip_title=1)


def test_saving_the_box_writes_nothing_into_the_game_folder(tmp_path: Path) -> None:
    game = tmp_path / "game"
    (game / "WORLDS").mkdir(parents=True)
    settings = core.LauncherSettings(game_dir=str(game), skip_title=True)
    with pytest.raises(core.ConfigError, match="inside the game folder"):
        core.save_launcher(game / "config.json", settings)
    assert [p.name for p in game.rglob("*")] == ["WORLDS"]


def _report(**changes) -> list[str]:
    return (
        core.build_report(
            core.LauncherSettings(**changes),
            {},
            platform="linux",
            frozen=False,
            os_release_text="",
            finder=lambda name: None,
        )
        .format()
        .splitlines()
    )


@pytest.mark.parametrize(
    ("changes", "line"),
    [
        ({}, "Title: shown before the level map"),
        ({"skip_title": True}, "Title: skipped"),
        ({"unlock_map": True}, "Title: skipped"),
        ({"debug_lives": True}, "Title: skipped"),
        # The authentic profile drops the debug options, not the box.
        ({"modern": False, "debug_lives": True}, "Title: shown before the level map"),
        ({"modern": False, "skip_title": True}, "Title: skipped"),
    ],
)
def test_the_report_says_whether_play_shows_the_title(changes: dict, line: str) -> None:
    assert line in _report(**changes)


@pytest.mark.parametrize(
    ("skip", "place"), [(False, "the title screen"), (True, "the level map")]
)
def test_start_over_asks_with_the_screen_it_will_open(skip: bool, place: str) -> None:
    asked: list[str] = []

    def refuse(title: str, question: str) -> bool:
        asked.append(question)
        return False

    assert core.start_over_argv(_settings(skip_title=skip), refuse) is None
    assert len(asked) == 1
    assert f"open on {place}. This cannot be undone." in asked[0]
