"""FL62: the pure helpers of ``scripts/build_bundle.py`` (no PyInstaller, no build)."""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def _load():
    path = ROOT / "scripts" / "build_bundle.py"
    spec = importlib.util.spec_from_file_location("build_bundle_under_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


bb = _load()

LDD = """\
\tlinux-vdso.so.1 (0x00007ffd)
\tlibSDL2_mixer-2.0.so.0 => /lib/x86_64-linux-gnu/libSDL2_mixer-2.0.so.0 (0x1)
\tlibSDL2-2.0.so.0 => /lib/x86_64-linux-gnu/libSDL2-2.0.so.0 (0x2)
\tlibFLAC.so.8 => /lib/x86_64-linux-gnu/libFLAC.so.8 (0x3)
\tlibc.so.6 => /lib/x86_64-linux-gnu/libc.so.6 (0x4)
\tlibm.so.6 => /lib/x86_64-linux-gnu/libm.so.6 (0x5)
\tlibasound.so.2 => /lib/x86_64-linux-gnu/libasound.so.2 (0x6)
\tlibX11.so.6 => /lib/x86_64-linux-gnu/libX11.so.6 (0x7)
\tlibGL.so.1 => /lib/x86_64-linux-gnu/libGL.so.1 (0x8)
\tlibstdc++.so.6 => /lib/x86_64-linux-gnu/libstdc++.so.6 (0x9)
\tlibgcc_s.so.1 => /lib/x86_64-linux-gnu/libgcc_s.so.1 (0xa)
\tlibmpg123.so.0 => not found
\t/lib64/ld-linux-x86-64.so.2 (0xb)
\tlibFLAC.so.8 => /usr/lib/other/libFLAC.so.8 (0xc)
"""


def test_ldd_filter_keeps_only_bundled_libraries() -> None:
    kept = bb.ldd_filter(LDD.splitlines())
    assert [name for name, _ in kept] == [
        "libSDL2_mixer-2.0.so.0",
        "libSDL2-2.0.so.0",
        "libFLAC.so.8",
    ]
    assert (
        dict(kept)["libFLAC.so.8"] == "/lib/x86_64-linux-gnu/libFLAC.so.8"
    )  # first wins


def test_missing_libs() -> None:
    assert bb.missing_libs(LDD.splitlines()) == ["libmpg123.so.0"]


@pytest.mark.parametrize(
    "names",
    [
        ["_internal/libSDL2-2.0.so.0", "licenses/PYTHON-LICENSE.txt", "lomax-modern"],
        ["lomax-modern.exe", "lomax-modern-launcher.exe", "_internal/SDL2.dll"],
        [
            "_internal/python312.dll",
            "_internal/_tkinter.pyd",
            "_internal/tcl8.6/init.tcl",
        ],
        ["lomax-modern\\lomax-modern.exe"],
    ],
)
def test_forbidden_files_accepts_a_clean_bundle(names) -> None:
    assert bb.forbidden_files(names) == []


@pytest.mark.parametrize(
    "name",
    [
        "WORLDS/MEDIEVAL.WLD",
        "a/b/x.wld",
        "sfx/ONE.WAV",
        "disc/game.bin",
        "disc/game.CUE",
        "disc/game.img",
        "LOMAX.EXE",
        "_internal/other.exe",
        "tools\\setup.exe",
    ],
)
def test_forbidden_files_catches(name) -> None:
    assert bb.forbidden_files(["fine.txt", name]) == [name]


def test_parse_ldconfig() -> None:
    text = (
        "\t12 libs found in cache\n"
        "\tlibSDL2-2.0.so.0 (libc6,x86-64) => /lib/x86_64-linux-gnu/libSDL2-2.0.so.0\n"
        "\tlibSDL2_mixer-2.0.so.0 (libc6,x86-64) => /lib/x86_64-linux-gnu/libSDL2_mixer-2.0.so.0\n"
    )
    assert bb.parse_ldconfig(text, "libSDL2_mixer-2.0.so.0") == (
        "/lib/x86_64-linux-gnu/libSDL2_mixer-2.0.so.0"
    )
    assert bb.parse_ldconfig(text, "libnope.so.1") is None


@pytest.mark.parametrize(
    ("output", "package"),
    [
        (
            "libsdl2-2.0-0:amd64: /usr/lib/x86_64-linux-gnu/libSDL2-2.0.so.0\n",
            "libsdl2-2.0-0",
        ),
        ("libflac8: /usr/lib/x86_64-linux-gnu/libFLAC.so.8\n", "libflac8"),
        ("dpkg-query: no path found matching pattern /x\n", None),
        ("", None),
    ],
)
def test_dpkg_package(output, package) -> None:
    assert bb.dpkg_package(output) == package


@pytest.mark.parametrize("windows", [False, True])
def test_readme_first_is_three_lines(windows) -> None:
    text = bb.readme_first(windows)
    lines = text.splitlines()
    assert len(lines) == 3 and text.endswith("\n")
    assert "own copy of the game" in lines[1] and "none is included" in lines[1]
    assert ("lomax-modern-launcher.exe" in lines[2]) is windows
