"""FL61: the optional ``launcher`` block in the shared config file."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from lomax_modern.config import (
    ConfigError,
    PresentSettings,
    load_config,
    load_launcher,
    save_launcher,
    write_config,
)
from lomax_modern.launcher import core

CUSTOM = core.LauncherSettings(
    game_dir="/g",
    modern=False,
    keys="original",
    sound=False,
    four_channels=True,
    music=False,
    music_volume=5,
    cd_image="/d.cue",
    level=(1, 2),
    textbox="readable",
)


def _write(path: Path, data: object) -> Path:
    path.write_text(json.dumps(data), encoding="utf-8")
    return path


def test_round_trip_and_defaults(tmp_path: Path) -> None:
    path = tmp_path / "sub" / "config.json"
    assert load_launcher(path) == core.LauncherSettings()
    save_launcher(path, CUSTOM)
    assert load_launcher(path) == CUSTOM
    assert load_config(path) == PresentSettings()  # present keys were created
    assert json.loads(path.read_text(encoding="utf-8"))["version"] == 1


def test_save_launcher_keeps_present_keys(tmp_path: Path) -> None:
    path = tmp_path / "config.json"
    present = PresentSettings(modern=False, filter="nearest", surface=(640, 480))
    write_config(path, present)
    assert load_launcher(path) == core.LauncherSettings()
    save_launcher(path, CUSTOM)
    assert load_config(path) == present


def test_present_save_keeps_the_launcher_block(tmp_path: Path) -> None:
    path = tmp_path / "config.json"
    save_launcher(path, CUSTOM)
    write_config(path, PresentSettings(modern=False))
    assert load_launcher(path) == CUSTOM
    assert load_config(path).modern is False


def test_unknown_keys_are_rejected(tmp_path: Path) -> None:
    path = _write(tmp_path / "c.json", {"launcher": {"fullscreen": True}})
    with pytest.raises(ConfigError, match="unknown launcher key.*fullscreen"):
        load_config(path)
    path = _write(tmp_path / "c.json", {"launchr": {}})
    with pytest.raises(ConfigError, match="unknown config key.*launchr.*launcher"):
        load_config(path)


@pytest.mark.parametrize(
    "block",
    [
        [],
        None,
        {"modern": 1},
        {"sound": "yes"},
        {"keys": "wasd"},
        {"textbox": "big"},
        {"music_volume": True},
        {"music_volume": 129},
        {"music_volume": -1},
        {"music_volume": 1.5},
        {"game_dir": 3},
        {"cd_image": ""},
        {"level": [0]},
        {"level": [0, True]},
        {"level": [-1, 0]},
        {"level": "00"},
    ],
)
def test_bad_values_are_rejected(tmp_path: Path, block: object) -> None:
    path = _write(tmp_path / "c.json", {"launcher": block})
    with pytest.raises(ConfigError):
        load_launcher(path)


def test_corrupt_file_is_reported_and_left_alone(tmp_path: Path) -> None:
    path = tmp_path / "c.json"
    path.write_bytes(b"{nope")
    for action in (lambda: load_launcher(path), lambda: save_launcher(path, CUSTOM)):
        with pytest.raises(ConfigError, match="invalid JSON"):
            action()
    assert path.read_bytes() == b"{nope"


def test_nothing_is_written_inside_the_game_folder(tmp_path: Path) -> None:
    game = tmp_path / "game"
    (game / "WORLDS").mkdir(parents=True)
    settings = core.LauncherSettings(game_dir=str(game))
    with pytest.raises(ConfigError, match="inside the game folder"):
        core.save_launcher(game / "config.json", settings)
    assert not (game / "config.json").exists()
    assert core.log_path(game / "config.json", str(game)) is None
    outside = tmp_path / "cfg" / "config.json"
    core.save_launcher(outside, settings)
    assert load_launcher(outside) == settings
    assert core.log_path(outside, str(game)) == outside.parent / "launcher.log"
