"""Keeps ``src/`` importable without an install and provides the repo root."""

from __future__ import annotations

import atexit
import os
import shutil
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
for path in (str(ROOT), str(SRC)):
    if path not in sys.path:
        sys.path.insert(0, path)

#: Test package needs to be importable as ``tests.fixtures.synth``.
(ROOT / "tests" / "__init__.py").touch(exist_ok=True)

from tests.fixtures.headless import apply_headless_defaults

# At import, not in a fixture: subprocesses and xdist workers inherit it.
_runtime_dir = apply_headless_defaults(os.environ)
if _runtime_dir:
    atexit.register(shutil.rmtree, _runtime_dir, ignore_errors=True)


@pytest.fixture(autouse=True)
def _dummy_audio_driver(monkeypatch: pytest.MonkeyPatch) -> None:
    """``play`` opens SDL2_mixer when installed; tests never touch a real sound card."""
    monkeypatch.setenv("SDL_AUDIODRIVER", "dummy")
    # Music is on by default: no test may reach the developer's real disc image.
    monkeypatch.delenv("LOMAX_CD_IMAGE", raising=False)


@pytest.fixture(autouse=True)
def _private_run_logs(
    monkeypatch: pytest.MonkeyPatch, tmp_path_factory: pytest.TempPathFactory
) -> None:
    """``cli.main`` writes a run log: never into the developer's own folder."""
    monkeypatch.setenv("LOMAX_LOG_DIR", str(tmp_path_factory.getbasetemp() / "run-logs"))
    monkeypatch.delenv("LOMAX_LOG_LEVEL", raising=False)


@pytest.fixture(autouse=True)
def _keyboard_is_the_last_device(monkeypatch: pytest.MonkeyPatch) -> None:
    """The prompts follow the last-used device: a pad in one test must not reach the next."""
    from lomax_modern.pad import last_device

    monkeypatch.setattr(last_device, "pad", False)


@pytest.fixture(autouse=True)
def _no_controller_probe(monkeypatch: pytest.MonkeyPatch) -> None:
    """The ``doctor`` report asks SDL for controllers; tests never look at real ones."""
    from lomax_modern import doctor

    monkeypatch.setattr(doctor, "_probe_pads", lambda: ([], None))
