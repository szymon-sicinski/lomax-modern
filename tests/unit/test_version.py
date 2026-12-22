"""The release version is consistent across the package, pyproject and the CLI."""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

import lomax_modern
from lomax_modern import cli

VERSION = "0.6.0"
PYPROJECT = Path(__file__).resolve().parents[2] / "pyproject.toml"


def _pyproject_version() -> str:
    text = PYPROJECT.read_text(encoding="utf-8")
    if sys.version_info >= (3, 11):
        import tomllib

        return tomllib.loads(text)["project"]["version"]
    match = re.search(r'^version\s*=\s*"([^"]+)"', text, re.MULTILINE)
    assert match is not None
    return match.group(1)


def test_package_version() -> None:
    assert lomax_modern.__version__ == VERSION


def test_pyproject_matches_package() -> None:
    assert _pyproject_version() == lomax_modern.__version__


def test_cli_version_output(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exc:
        cli.main(["--version"])
    assert exc.value.code == 0
    out = capsys.readouterr()
    assert VERSION in out.out + out.err


def test_pep440_normalisation() -> None:
    # A final release has no pre-release tag, so PEP 440 leaves it unchanged.
    assert re.fullmatch(r"\d+\.\d+\.\d+", VERSION)
