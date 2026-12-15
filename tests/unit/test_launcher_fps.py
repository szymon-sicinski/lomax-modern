"""FPS-3: the launcher's 'Frame rate' setting (no tkinter needed)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import pytest

from lomax_modern import cli
from lomax_modern.launcher import core


def _argv(**changes) -> list[str]:
    settings = core.LauncherSettings(game_dir="/g", **changes)
    return core.play_argv(settings, frozen=False, executable="PY")


def _report(**changes) -> str:
    report = core.build_report(
        core.LauncherSettings(**changes),
        {},
        platform="linux",
        frozen=False,
        os_release_text="ID=fedora\n",
        finder=lambda name: None,
    )
    return report.format()


# -- settings ----------------------------------------------------------------


def test_default_is_60_and_the_default_mapping_has_no_fps() -> None:
    assert core.LauncherSettings().fps == "60"
    assert "fps" not in core.LauncherSettings().to_mapping()
    assert core.LauncherSettings().to_mapping() == {
        "game_dir": None,
        "modern": True,
        "keys": "default",
        "sound": True,
        "four_channels": False,
        "music": True,
        "music_volume": 128,
        "cd_image": None,
        "level": [0, 0],
    }


@pytest.mark.parametrize("value", ["120", "auto"])
def test_fps_is_written_when_changed_and_round_trips(
    value: str, tmp_path: Path
) -> None:
    settings = core.LauncherSettings(fps=value)
    mapping = settings.to_mapping()
    assert mapping["fps"] == value
    assert core.LauncherSettings.from_mapping(mapping) == settings
    path = tmp_path / "config.json"
    core.save_launcher(path, settings)
    assert core.load_launcher(path) == settings
    assert json.loads(path.read_text(encoding="utf-8"))["version"] == 1


def test_a_file_without_the_key_loads_as_60(tmp_path: Path) -> None:
    path = tmp_path / "config.json"
    old = core.LauncherSettings().to_mapping()
    path.write_text(json.dumps({"version": 1, "launcher": old}), encoding="utf-8")
    assert core.load_launcher(path).fps == "60"


def test_a_bad_value_names_the_key() -> None:
    for bad in ("30", "144", "", 120):
        with pytest.raises(core.ConfigError, match="fps"):
            core.LauncherSettings(fps=bad)


def test_an_unknown_key_still_refuses() -> None:
    with pytest.raises(core.ConfigError, match="bogus"):
        core.LauncherSettings.from_mapping({"fps": "120", "bogus": 1})


# -- argv ------------------------------------------------------------------------


def test_argv_has_no_fps_at_the_default() -> None:
    assert "--fps" not in _argv()


@pytest.mark.parametrize("value", ["120", "auto"])
def test_argv_passes_the_choice_in_the_modern_profile(value: str) -> None:
    base = _argv()
    argv = _argv(fps=value)
    assert [a for a in argv if a not in base] == ["--fps", value]
    assert cli.build_parser().parse_args(argv[3:]).fps == value


@pytest.mark.parametrize("value", ["120", "auto"])
def test_argv_authentic_drops_it(value: str) -> None:
    argv = _argv(modern=False, fps=value)
    assert "--fps" not in argv
    assert cli.build_parser().parse_args(argv[3:]).fps == "60"


def test_argv_drops_it_when_the_flag_is_unavailable(monkeypatch) -> None:
    assert core.FPS_FLAG_AVAILABLE is True
    monkeypatch.setattr(core, "FPS_FLAG_AVAILABLE", False)
    assert "--fps" not in _argv(fps="120")


# -- drift against the real `play --help` ------------------------------------------


def test_the_launcher_offers_exactly_what_play_accepts() -> None:
    parser = cli.build_parser()
    sub = next(a for a in parser._actions if isinstance(a, argparse._SubParsersAction))
    action = next(
        a for a in sub.choices["play"]._actions if "--fps" in a.option_strings
    )
    assert tuple(action.choices) == core.FPS_MODES
    assert action.default == core.LauncherSettings().fps == "60"
    assert set(core.FPS_LABELS) == set(core.FPS_MODES)
    assert all(label.isascii() and label for label in core.FPS_LABELS.values())


# -- report -------------------------------------------------------------------------


def test_report_frame_rate_line() -> None:
    assert "Frame rate: 60" in _report()
    assert "Frame rate: 120" in _report(fps="120")
    assert "Frame rate: match the display" in _report(fps="auto")
    text = _report(modern=False, fps="120")
    assert "Frame rate: 60 (authentic profile)" in text
    assert _report().index("Output:") < _report().index("Frame rate:")
    assert _report().index("Frame rate:") < _report().index("Debug:")


def test_each_combobox_label_maps_to_its_stored_value() -> None:
    assert [core.fps_from_label(core.FPS_LABELS[m]) for m in core.FPS_MODES] == list(
        core.FPS_MODES
    )
    assert list(core.FPS_LABELS.values()) == [
        "60 (original)",
        "120 (smooth motion)",
        "Match the display",
    ]
