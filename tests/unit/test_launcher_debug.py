"""DBG-1: the launcher's 'Debug (for testing)' settings (no tkinter needed)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import pytest

from lomax_modern import cli
from lomax_modern.launcher import core

KEYS = ("debug_lives", "debug_helmet", "debug_spare", "debug_weapons")
FLAGS = {
    "debug_lives": "--debug-lives",
    "debug_helmet": "--debug-helmet",
    "debug_spare": "--debug-spare",
    "debug_weapons": "--debug-weapons",
}
AVAILABLE = {
    "debug_lives": "DEBUG_LIVES_FLAG_AVAILABLE",
    "debug_helmet": "DEBUG_HELMET_FLAG_AVAILABLE",
    "debug_spare": "DEBUG_SPARE_FLAG_AVAILABLE",
    "debug_weapons": "DEBUG_WEAPONS_FLAG_AVAILABLE",
}
LABELS = (
    "Infinite lives",
    "Start with helmet",
    "Start with a spare helmet",
    "All weapons",
)

# What an FL80-era build wrote for default settings (no debug keys).
OLD_DEFAULT = {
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


def _argv(**changes) -> list[str]:
    return core.play_argv(
        core.LauncherSettings(game_dir="/g", **changes), frozen=False, executable="PY"
    )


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


# -- settings ---------------------------------------------------------------------------------


def test_defaults_are_off_and_the_default_mapping_is_unchanged() -> None:
    settings = core.LauncherSettings()
    assert not any(getattr(settings, key) for key in KEYS)
    mapping = settings.to_mapping()
    assert mapping == OLD_DEFAULT
    assert not set(KEYS) & set(mapping)


@pytest.mark.parametrize("key", KEYS)
def test_a_debug_key_is_written_only_when_true_and_round_trips(
    key: str, tmp_path: Path
) -> None:
    settings = core.LauncherSettings(**{key: True})
    mapping = settings.to_mapping()
    assert mapping[key] is True
    assert set(mapping) - set(OLD_DEFAULT) == {key}
    assert core.LauncherSettings.from_mapping(mapping) == settings
    path = tmp_path / "config.json"
    core.save_launcher(path, settings)
    assert core.load_launcher(path) == settings
    core.save_launcher(
        path, core.LauncherSettings()
    )  # switching it off drops the key again
    assert key not in json.loads(path.read_text(encoding="utf-8"))["launcher"]


def test_an_old_config_without_the_keys_still_loads() -> None:
    assert core.LauncherSettings.from_mapping(OLD_DEFAULT) == core.LauncherSettings()


def test_unknown_keys_still_refuse_and_bad_values_refuse() -> None:
    with pytest.raises(core.ConfigError, match="bogus"):
        core.LauncherSettings.from_mapping(
            {**OLD_DEFAULT, "debug_lives": True, "bogus": 1}
        )
    with pytest.raises(core.ConfigError, match="debug_lives"):
        core.LauncherSettings(debug_lives="yes")  # type: ignore[arg-type]


# -- play argv --------------------------------------------------------------------------------


def test_defaults_add_no_debug_flag_to_argv() -> None:
    assert not any(flag in _argv() for flag in FLAGS.values())


@pytest.mark.parametrize("key", KEYS)
def test_each_option_adds_exactly_its_flag(key: str) -> None:
    base = _argv()
    assert [a for a in _argv(**{key: True}) if a not in base] == [FLAGS[key]]


def test_all_four_are_passed_and_the_real_play_parser_takes_them() -> None:
    argv = _argv(**dict.fromkeys(KEYS, True))
    args = cli.build_parser().parse_args(argv[3:])
    assert (
        args.debug_lives
        and args.debug_helmet
        and args.debug_spare
        and args.debug_weapons
    )
    assert args.modern is True


@pytest.mark.parametrize("key", KEYS)
def test_the_authentic_profile_drops_every_debug_flag(key: str) -> None:
    argv = _argv(modern=False, **{key: True})
    assert not any(flag in argv for flag in FLAGS.values())
    args = cli.build_parser().parse_args(argv[3:])  # and play accepts what is left
    assert args.modern is False


@pytest.mark.parametrize("key", KEYS)
def test_an_unavailable_flag_is_dropped(
    key: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(core, AVAILABLE[key], False)
    assert FLAGS[key] not in _argv(**{key: True})


def test_every_flag_is_available_in_this_build() -> None:
    assert all(getattr(core, name) is True for name in AVAILABLE.values())


# -- drift against the real `play --help` ----------------------------------------------------------


def _play_debug_flags() -> set[str]:
    """The options of ``play``'s 'debug' help group (``--debug-input`` is an unrelated option)."""
    parser = cli.build_parser()
    sub = next(a for a in parser._actions if isinstance(a, argparse._SubParsersAction))
    group = next(
        g for g in sub.choices["play"]._action_groups if g.title.startswith("debug")
    )
    return {opt for action in group._group_actions for opt in action.option_strings}


def test_the_launcher_names_exactly_the_flags_play_has() -> None:
    assert set(FLAGS.values()) == _play_debug_flags() == set(cli.DEBUG_FLAGS)
    assert {flag for _key, _label, flag in core.DEBUG_OPTIONS} == _play_debug_flags()
    assert tuple(key for key, _label, _flag in core.DEBUG_OPTIONS) == KEYS
    assert tuple(label for _key, label, _flag in core.DEBUG_OPTIONS) == LABELS
    assert all(label.isascii() for label in LABELS)


# -- report --------------------------------------------------------------------------------------


def test_report_has_a_debug_line_none_or_the_active_options() -> None:
    assert "Debug: none" in _report()
    text = _report(debug_lives=True, debug_weapons=True)
    assert "Debug: lives weapons" in text
    assert text.index("Output:") < text.index("Debug:")


def test_report_says_the_authentic_profile_ignores_them() -> None:
    text = _report(modern=False, debug_helmet=True)
    assert "Debug: none (the authentic profile ignores: helmet)" in text
