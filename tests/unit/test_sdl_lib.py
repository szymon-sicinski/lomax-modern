"""FL62: SDL library search order, with everything injected (no SDL2, no Windows)."""

from __future__ import annotations

import ctypes.util
import os

import pytest

from lomax_modern import _sdl_lib, audio, sdl_window
from lomax_modern._sdl_lib import default_name, find_library_path


@pytest.fixture(autouse=True)
def _fresh_dll_dirs():
    _sdl_lib._DLL_DIRS_ADDED.clear()
    yield
    _sdl_lib._DLL_DIRS_ADDED.clear()


def _join(*parts: str) -> str:
    return os.path.join(*parts)


def _search(kind="SDL2", **kw):
    kw.setdefault("finder", lambda name: f"found-{name}")
    kw.setdefault("exists", lambda path: False)
    return find_library_path(kind, **kw)


@pytest.mark.parametrize(
    ("platform", "kind", "name"),
    [
        ("win32", "SDL2", "SDL2.dll"),
        ("win32", "SDL2_mixer", "SDL2_mixer.dll"),
        ("linux", "SDL2", "libSDL2-2.0.so.0"),
        ("linux", "SDL2_mixer", "libSDL2_mixer-2.0.so.0"),
        ("darwin", "SDL2", "libSDL2-2.0.0.dylib"),
        ("darwin", "SDL2_mixer", "libSDL2_mixer-2.0.0.dylib"),
    ],
)
def test_default_names(platform, kind, name) -> None:
    assert default_name(kind, platform) == name


def test_frozen_finds_the_bundle_before_the_finder() -> None:
    wanted = _join("/mei", "libSDL2-2.0.so.0")
    got = _search(
        platform="linux",
        frozen=True,
        meipass="/mei",
        exe_dir="/exe",
        exists=lambda path: path == wanted,
        finder=lambda name: pytest.fail("finder must not run after a bundle hit"),
    )
    assert got == wanted


def test_frozen_tries_meipass_then_exe_dir() -> None:
    both = _search(
        platform="linux",
        frozen=True,
        meipass="/mei",
        exe_dir="/exe",
        exists=lambda path: True,
    )
    assert both == _join("/mei", "libSDL2-2.0.so.0")
    only_exe = _search(
        platform="linux",
        frozen=True,
        meipass="/mei",
        exe_dir="/exe",
        exists=lambda path: path.startswith("/exe"),
    )
    assert only_exe == _join("/exe", "libSDL2-2.0.so.0")


def test_frozen_without_a_bundle_hit_uses_the_finder() -> None:
    got = _search(platform="linux", frozen=True, meipass="/mei", exe_dir="/exe")
    assert got == "found-SDL2"


def test_not_frozen_never_looks_at_the_bundle() -> None:
    seen: list[str] = []

    def exists(path: str) -> bool:
        seen.append(path)
        return True

    got = _search(
        platform="linux", frozen=False, meipass="/mei", exe_dir="/exe", exists=exists
    )
    assert got == "found-SDL2"
    assert seen == []


@pytest.mark.parametrize(
    ("platform", "mixer"),
    [
        ("win32", "SDL2_mixer.dll"),
        ("linux", "libSDL2_mixer-2.0.so.0"),
        ("darwin", "libSDL2_mixer-2.0.0.dylib"),
    ],
)
def test_bundle_file_names_follow_the_platform(platform, mixer) -> None:
    got = _search(
        "SDL2_mixer",
        platform=platform,
        frozen=True,
        meipass="/mei",
        exe_dir="/exe",
        exists=lambda path: True,
        add_dll_directory=lambda folder: None,
    )
    assert got == _join("/mei", mixer)


def test_windows_registers_the_bundle_dir_once_when_frozen() -> None:
    calls: list[str] = []
    kw = {
        "platform": "win32",
        "frozen": True,
        "meipass": "/mei",
        "exe_dir": "/exe",
        "exists": lambda path: True,
        "add_dll_directory": calls.append,
    }
    _search("SDL2_mixer", **kw)
    _search("SDL2", **kw)
    assert calls == ["/mei"]


def test_add_dll_directory_errors_are_ignored() -> None:
    def boom(folder: str) -> None:
        raise OSError("no")

    got = _search(
        platform="win32",
        frozen=True,
        meipass="/mei",
        exe_dir="/exe",
        exists=lambda path: True,
        add_dll_directory=boom,
    )
    assert got == _join("/mei", "SDL2.dll")


@pytest.mark.parametrize(
    ("platform", "frozen", "exists"),
    [
        ("win32", False, True),
        ("linux", True, True),
        ("linux", False, True),
        ("win32", True, False),  # nothing found in the bundle: nothing to register
    ],
)
def test_add_dll_directory_only_when_frozen_on_windows(
    platform, frozen, exists
) -> None:
    calls: list[str] = []
    _search(
        platform=platform,
        frozen=frozen,
        meipass="/mei",
        exe_dir="/exe",
        exists=lambda path: exists,
        add_dll_directory=calls.append,
    )
    assert calls == []


def test_linux_from_source_is_plain_find_library() -> None:
    assert _search(platform="linux", frozen=False, finder=lambda n: None) is None
    assert _search(platform="linux", frozen=False) == "found-SDL2"


def test_fallback_name_returns_the_default_unchecked() -> None:
    got = _search(
        platform="linux", frozen=False, finder=lambda n: None, fallback="name"
    )
    assert got == "libSDL2-2.0.so.0"


def test_mixer_fallback_needs_a_successful_probe() -> None:
    probed: list[str] = []
    ok = _search(
        "SDL2_mixer",
        platform="linux",
        frozen=False,
        finder=lambda n: None,
        fallback="probe",
        probe=probed.append,
    )
    assert ok == "libSDL2_mixer-2.0.so.0"
    assert probed == [ok]

    def fail(name: str) -> None:
        raise OSError(name)

    missing = _search(
        "SDL2_mixer",
        platform="linux",
        frozen=False,
        finder=lambda n: None,
        fallback="probe",
        probe=fail,
    )
    assert missing is None


def test_finder_beats_the_fallback() -> None:
    got = _search(
        "SDL2_mixer",
        platform="linux",
        frozen=False,
        fallback="probe",
        probe=lambda name: pytest.fail("not probed when the finder succeeds"),
    )
    assert got == "found-SDL2_mixer"


def test_real_finders_match_ctypes_when_run_from_source() -> None:
    assert sdl_window._find_sdl2() == ctypes.util.find_library("SDL2")
    mixer = audio._find_sdl2_mixer()
    assert mixer is None or isinstance(mixer, str)
