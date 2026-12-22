"""FL89: the launcher says which rule found the game folder."""

from __future__ import annotations

from pathlib import Path

import pytest

from lomax_modern.launcher import core
from tests.unit.test_launcher_core import _install

ROOT = Path(__file__).resolve().parents[2]
HOME = Path("/h")
SAVED, ENVDIR = Path("/saved"), Path("/env")
GAMES = HOME / "Games" / "Lomax"
TOP = HOME / "The Adventures of Lomax"
ENV = {"LOMAX_GAME_DIR": str(ENVDIR)}


@pytest.mark.parametrize(
    ("saved", "env", "good", "want", "via"),
    [
        (str(SAVED), ENV, (SAVED, ENVDIR, GAMES), SAVED, "saved"),
        (str(SAVED), ENV, (ENVDIR, GAMES), ENVDIR, "env"),
        ("/gone", ENV, (GAMES,), GAMES, "place"),
        (None, {}, (TOP,), TOP, "place"),
        (None, {}, (GAMES, TOP), GAMES, "place"),
        (None, {}, (), None, "none"),
        (None, ENV, (), None, "none"),
        # the same folder named twice: the saved setting wins
        (str(ENVDIR), ENV, (ENVDIR,), ENVDIR, "saved"),
    ],
)
def test_detect_via(saved, env, good, want, via) -> None:
    kwargs = {
        "validator": lambda p: core.InstallStatus(p in good, p),
        "exists": lambda p: True,
    }
    assert core.detect_game_dir(saved, env, HOME, "linux", **kwargs) == (want, via)
    assert core.autodetect_game_dir(saved, env, HOME, "linux", **kwargs) == want


def test_startup_detection_with_real_folders(tmp_path: Path) -> None:
    home = tmp_path / "home"
    saved = _install(tmp_path / "saved")
    env_dir = _install(tmp_path / "env")
    place = _install(home / "Games" / "LOMAX")
    base = core.LauncherSettings()

    def run(settings, env, **kw):
        got = core.startup_detection(
            settings, env=env, home=home, platform="linux", **kw
        )
        same = core.startup_settings(
            settings, env=env, home=home, platform="linux", **kw
        )
        assert same == got[0]
        return got[0].game_dir, got[1]

    env = {"LOMAX_GAME_DIR": str(env_dir)}
    assert run(core.LauncherSettings(game_dir=str(saved)), env) == (str(saved), "saved")
    assert run(base, env) == (str(env_dir), "env")
    assert run(base, {}) == (str(place), "place")
    assert run(base, {}, game_dir="/flag") == ("/flag", "flag")
    empty = tmp_path / "empty-home"
    empty.mkdir()
    got = core.startup_detection(base, env={}, home=empty, platform="linux")
    assert (got[0].game_dir, got[1]) == (None, "none")


def _report(game_dir: str | None, via: str) -> core.Report:
    return core.build_report(
        core.LauncherSettings(game_dir=game_dir),
        {},
        platform="linux",
        frozen=False,
        os_release_text="",
        finder=lambda name: None,
        level_track=lambda root, level: None,
        found_via=via,
    )


@pytest.mark.parametrize(
    ("via", "suffix"),
    [
        ("saved", " (found via the saved setting)"),
        ("env", " (found via $LOMAX_GAME_DIR)"),
        ("place", " (found in one of the usual places)"),
        ("flag", " (set with --game-dir)"),
        ("chosen", " (chosen in this window)"),
        ("", ""),
    ],
)
def test_report_line_ok(tmp_path: Path, via: str, suffix: str) -> None:
    game = _install(tmp_path / "Lomax")
    root = core.validate_install(str(game)).root
    line = _report(str(game), via).format().splitlines()[0]
    assert line == f"Install: OK [{root}]{suffix}"


def test_report_line_none() -> None:
    line = _report(None, "none").format().splitlines()[0]
    assert line == (
        "Install: Not usable: no folder chosen (no usable folder in the saved "
        "setting, $LOMAX_GAME_DIR or the usual places)"
    )


def test_docs_name_every_place() -> None:
    usage = (ROOT / "docs" / "usage.md").read_text(encoding="utf-8")
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    dirs = core.candidate_dirs({"LOMAX_GAME_DIR": "x"}, "/h", "win32")
    assert dirs[0] == Path("x")
    names = {path.name for path in dirs[1:]}
    assert names == set(core._GAME_NAMES)
    for name in names:
        assert name in usage
        assert name in readme
    for library in core._WINDOWS_LIBRARIES:
        assert library in usage
    for word in ("~/Games", "Steam", "GOG", "LOMAX_GAME_DIR"):
        assert word in readme
