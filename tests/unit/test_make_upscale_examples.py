"""The example-screenshot generator's pure parts (synthetic data only)."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "make_upscale_examples.py"
_spec = importlib.util.spec_from_file_location("make_upscale_examples", SCRIPT)
assert _spec is not None and _spec.loader is not None
gen = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(gen)


def _image() -> bytes:
    """4 x 3 RGBA; pixel (x, y) is (x, y, 0, 255)."""
    return b"".join(bytes((x, y, 0, 255)) for y in range(3) for x in range(4))


def test_constants_match_the_documented_rule() -> None:
    assert gen.CAPTURE_TICK == 420
    assert (gen.CROP_X0, gen.CROP_Y0, gen.CROP_W, gen.CROP_H) == (20, 48, 160, 120)
    assert (gen.OUT_W, gen.OUT_H) == (640, 480)
    assert [name for name, _ in gen.SCALES] == ["none.png", "x2.png", "x4.png"]
    assert all(gen.OUT_W % (gen.CROP_W * k) == 0 for _, k in gen.SCALES)


def test_crop_known_answer() -> None:
    out = gen.crop_rgba(_image(), 4, 3, 1, 1, 2, 2)
    assert out == b"".join(bytes((x, y, 0, 255)) for y in (1, 2) for x in (1, 2))


def test_crop_outside_is_refused() -> None:
    with pytest.raises(ValueError):
        gen.crop_rgba(_image(), 4, 3, 3, 0, 2, 1)
    with pytest.raises(ValueError):
        gen.crop_rgba(b"\x00", 4, 3, 0, 0, 1, 1)


def test_enlarge_known_answer() -> None:
    src = bytes((1, 0, 0, 255)) + bytes((2, 0, 0, 255))  # 2 x 1
    out = gen.enlarge_nearest(src, 2, 1, 2)
    a, b = bytes((1, 0, 0, 255)), bytes((2, 0, 0, 255))
    assert out == (a * 2 + b * 2) * 2
    assert gen.enlarge_nearest(_image(), 4, 3, 1) == _image()
    assert len(gen.enlarge_nearest(_image(), 4, 3, 4)) == 16 * 12 * 4


def test_check_out_dir(tmp_path: Path) -> None:
    allowed = tmp_path / "pkg" / "upscale-examples"
    game = tmp_path / "game"
    (game / "sub").mkdir(parents=True)
    assert gen.check_out_dir(allowed, game, allowed) is None
    assert gen.check_out_dir(tmp_path / "elsewhere", game, allowed)
    assert gen.check_out_dir(allowed / "child", game, allowed)
    assert "game folder" in gen.check_out_dir(game / "sub", game, allowed)
    assert "game folder" in gen.check_out_dir(game, game, allowed)


def test_main_refuses_without_writing(tmp_path: Path, monkeypatch, capsys) -> None:
    game = tmp_path / "game"
    game.mkdir()
    target = tmp_path / "out"
    monkeypatch.delenv("LOMAX_GAME_DIR", raising=False)
    assert gen.main([]) == 2  # no game folder
    assert gen.main([str(game), "--out", str(target)]) == 2  # invalid install
    assert not target.exists()
    assert list(game.iterdir()) == []
    assert capsys.readouterr().err


def test_readme_pictures_are_whole_frames() -> None:
    assert [(name, width) for name, width in gen.VIEWS] == [
        ("original-view.png", 320),
        ("widescreen.png", 426),
    ]
    assert gen.README_OUT.parts[-2:] == ("docs", "screenshots")
    frame = type("F", (), {"width": 2, "height": 1, "pixels": [0xF800, 0x001F]})()
    width, height, rgba = gen.full_frame(frame)
    assert (width, height) == (4, 2)
    red, blue = bytes((255, 0, 0, 255)), bytes((0, 0, 255, 255))
    assert rgba == (red * 2 + blue * 2) * 2


@pytest.mark.parametrize("flag", ["--readme", "--launcher"])
def test_readme_modes_refuse_another_folder(flag, tmp_path: Path, monkeypatch, capsys) -> None:
    from lomax_modern import install

    class Manifest:
        ok = True
        root = tmp_path / "game"

    Manifest.root.mkdir()
    monkeypatch.setattr(install, "check_install", lambda _root: Manifest)
    for out in (gen.DEFAULT_OUT, tmp_path / "elsewhere"):
        assert gen.main([str(Manifest.root), flag, "--out", str(out)]) == 2
        assert "must be exactly" in capsys.readouterr().err
    assert not (tmp_path / "elsewhere").exists()
