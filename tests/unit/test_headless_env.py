"""The headless defaults: fill what is unset, never override a real display."""

from __future__ import annotations

import os
import stat
import subprocess
import sys
from pathlib import Path

import pytest

from tests.fixtures.headless import apply_headless_defaults

ROOT = Path(__file__).resolve().parents[2]
linux_only = pytest.mark.skipif(not sys.platform.startswith("linux"), reason="Linux only")


@pytest.fixture(autouse=True)
def _temp_under_tmp_path(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setattr("tempfile.tempdir", str(tmp_path))


def test_a_machine_with_nothing_set_gets_the_dummy_driver_and_a_private_folder() -> None:
    env: dict[str, str] = {}
    created = apply_headless_defaults(env, "linux")
    assert env == {"SDL_VIDEODRIVER": "dummy", "XDG_RUNTIME_DIR": created}
    assert os.path.isdir(created)
    if os.name == "posix":
        assert stat.S_IMODE(os.stat(created).st_mode) == 0o700


@pytest.mark.parametrize(
    "name", ["DISPLAY", "WAYLAND_DISPLAY", "SDL_VIDEODRIVER", "SDL_VIDEO_DRIVER"]
)
def test_a_display_or_a_chosen_driver_is_left_alone(name: str) -> None:
    env = {name: "mine", "XDG_RUNTIME_DIR": "/run/user/1"}
    assert apply_headless_defaults(env, "linux") is None
    assert env == {name: "mine", "XDG_RUNTIME_DIR": "/run/user/1"}


@pytest.mark.parametrize("platform", ["win32", "darwin"])
def test_other_systems_are_not_touched(platform: str) -> None:
    env: dict[str, str] = {}
    assert apply_headless_defaults(env, platform) is None
    assert env == {}


@linux_only
def test_loading_conftest_applies_them_and_removes_the_folder_at_exit(tmp_path: Path) -> None:
    drop = ("DISPLAY", "WAYLAND_DISPLAY", "SDL_VIDEODRIVER", "SDL_VIDEO_DRIVER", "XDG_RUNTIME_DIR")
    env = {k: v for k, v in os.environ.items() if k not in drop}
    env["TMPDIR"] = str(tmp_path)
    code = (
        "import os, runpy\n"
        "runpy.run_path('tests/conftest.py')\n"
        "print(os.environ['SDL_VIDEODRIVER'])\n"
        "print(os.environ['XDG_RUNTIME_DIR'])\n"
        "print(os.path.isdir(os.environ['XDG_RUNTIME_DIR']))\n"
    )
    done = subprocess.run(
        [sys.executable, "-c", code], cwd=ROOT, env=env, capture_output=True, text=True, check=True
    )
    driver, folder, existed = done.stdout.splitlines()
    assert (driver, existed) == ("dummy", "True")
    assert Path(folder).parent == tmp_path
    assert not Path(folder).exists()
