"""Launcher helpers for the sprite-scaling example images (UPS-5)."""

from __future__ import annotations

from pathlib import Path

import lomax_modern
from lomax_modern.launcher import core


def test_examples_dir_is_the_package_folder() -> None:
    expected = Path(lomax_modern.__file__).parent / "assets" / "upscale-examples"
    assert core.examples_dir() == expected


def test_example_image_maps_choices(tmp_path: Path) -> None:
    for name in ("none.png", "x2.png", "x4.png"):
        (tmp_path / name).write_bytes(b"x")
    assert core.example_image("none", tmp_path) == tmp_path / "none.png"
    assert core.example_image("2", tmp_path) == tmp_path / "x2.png"
    assert core.example_image("4", tmp_path) == tmp_path / "x4.png"


def test_example_image_missing_or_unknown(tmp_path: Path) -> None:
    (tmp_path / "x2.png").write_bytes(b"x")
    assert core.example_image("none", tmp_path) is None
    assert core.example_image("3", tmp_path) is None
    assert core.example_image("", tmp_path) is None
    assert core.example_image("4", tmp_path / "missing") is None
