"""UPS-4: the launcher's additive `sprite_scale` setting (pure core; the Tk control is not tested)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from lomax_modern.launcher import core

_DEFAULT_KNOWN_ANSWER = (
    '{"game_dir": null, "modern": true, "keys": "default", "sound": true, '
    '"four_channels": false, "music": true, "music_volume": 128, "cd_image": null, '
    '"level": [0, 0]}'
)


def _argv(**kw: object) -> list[str]:
    return core.play_argv(
        core.LauncherSettings(game_dir="/g", **kw), frozen=False, executable="py"
    )  # type: ignore[arg-type]


def test_default_mapping_is_byte_identical_to_before() -> None:
    assert json.dumps(core.LauncherSettings().to_mapping()) == _DEFAULT_KNOWN_ANSWER


@pytest.mark.parametrize("value", ["none", "2", "4"])
def test_round_trip(value: str, tmp_path: Path) -> None:
    settings = core.LauncherSettings(sprite_scale=value)
    mapping = settings.to_mapping()
    assert ("sprite_scale" in mapping) == (value != "none")
    assert core.LauncherSettings.from_mapping(mapping) == settings
    path = tmp_path / "config.json"
    core.save_launcher(path, settings)
    assert core.load_launcher(path) == settings


def test_old_file_without_the_key_loads_unchanged() -> None:
    old = json.loads(_DEFAULT_KNOWN_ANSWER)
    assert core.LauncherSettings.from_mapping(old) == core.LauncherSettings()
    assert core.LauncherSettings.from_mapping(old).sprite_scale == "none"


def test_unknown_key_still_refused_and_bad_value_names_the_key() -> None:
    with pytest.raises(core.ConfigError, match="unknown launcher key"):
        core.LauncherSettings.from_mapping({"sprite_scalee": "2"})
    for bad in ("3", 2, "x2", None):
        with pytest.raises(core.ConfigError, match="sprite_scale"):
            core.LauncherSettings.from_mapping({"sprite_scale": bad})


def test_argv_has_the_flag_exactly_when_set() -> None:
    assert "--sprite-scale" not in _argv()
    assert "--sprite-scale" not in _argv(sprite_scale="none")
    for value in ("2", "4"):
        argv = _argv(sprite_scale=value)
        assert argv[argv.index("--sprite-scale") + 1] == value


def test_flag_off_when_unavailable(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(core, "SPRITE_SCALE_FLAG_AVAILABLE", False)
    assert "--sprite-scale" not in _argv(sprite_scale="2")


def test_authentic_never_gets_the_flag() -> None:
    argv = _argv(modern=False, sprite_scale="4")
    assert "--authentic" in argv
    assert "--sprite-scale" not in argv


def test_preview_summary_mentions_it_and_the_x4_caveat() -> None:
    assert "sprite" not in core._output_summary(core.LauncherSettings())
    assert "sprite scaling x2" in core._output_summary(
        core.LauncherSettings(sprite_scale="2")
    )
    assert "60 fps" in core._output_summary(core.LauncherSettings(sprite_scale="4"))
    assert "sprite" not in core._output_summary(
        core.LauncherSettings(modern=False, sprite_scale="4")
    )


def test_launcher_choices_match_play_choices() -> None:
    from lomax_modern import cli

    for value in core.SPRITE_SCALES:
        cli.build_parser().parse_args(["play", "/g", "--sprite-scale", value])
