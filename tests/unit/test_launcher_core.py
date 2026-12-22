"""FL61 launcher logic: validation, autodetect, detection, argv.  Synthetic files only."""

from __future__ import annotations

import argparse
import itertools
import json
import os
import re
import sys
import wave
from pathlib import Path

import pytest

from lomax_modern import cli
from lomax_modern.cdaudio import SECTOR
from lomax_modern.launcher import core
from tests.unit.test_music_levels import _section_install


def _wav(path: Path, rate: int = 22050) -> None:
    with wave.open(str(path), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(rate)
        out.writeframes(b"\0\0" * 8)


def _install(
    root: Path,
    *,
    exe: bool = True,
    worlds: bool = True,
    world: str | None = "MEDIEVAL.WLD",
    sfx: bool = True,
) -> Path:
    root.mkdir(parents=True)
    if exe:
        (root / "LOMAX.EXE").write_bytes(b"synthetic")
    if worlds:
        (root / "WORLDS").mkdir()
        (root / "WORLDS" / "OTHER.WLD").write_bytes(b"synthetic")
        if world:
            (root / "WORLDS" / world).write_bytes(b"synthetic")
    if sfx:
        (root / "SFX").mkdir()
        _wav(root / "SFX" / "ONE.WAV")
    return root


def _disc(
    folder: Path,
    *,
    audio: int = 3,
    sectors: int | None = None,
    write_bin: bool = True,
) -> Path:
    """Data track 1 plus ``audio`` audio tracks of one sector each."""
    folder.mkdir(parents=True, exist_ok=True)
    lines = ['FILE "synth.bin" BINARY']
    for number in range(1, audio + 2):
        mode = "MODE1/2352" if number == 1 else "AUDIO"
        lines += [
            f"  TRACK {number:02d} {mode}",
            f"    INDEX 01 00:00:{number - 1:02d}",
        ]
    cue = folder / "synth.cue"
    cue.write_text("\n".join(lines) + "\n", encoding="utf-8")
    if write_bin:
        count = audio + 1 if sectors is None else sectors
        (folder / "synth.bin").write_bytes(bytes(SECTOR * count))
    return cue


def _music(root, cue=None, enabled=True, track=lambda *_: 2) -> core.MusicReport:
    return core.music_report(
        root, None if cue is None else str(cue), {}, (0, 0), enabled, track
    )


# -- install ------------------------------------------------------------------


def test_valid_install(tmp_path: Path) -> None:
    status = core.validate_install(_install(tmp_path / "g"))
    assert status.ok and status.problems == () and status.warnings == ()
    assert status.root == tmp_path / "g"


@pytest.mark.parametrize(
    ("kwargs", "problem"),
    [
        ({"worlds": False}, "WORLDS folder not found"),
        ({"world": None}, "MEDIEVAL.WLD not found"),
        ({"exe": False}, "LOMAX.EXE not found"),
    ],
)
def test_invalid_install(tmp_path: Path, kwargs: dict, problem: str) -> None:
    status = core.validate_install(_install(tmp_path / "g", **kwargs))
    assert not status.ok and status.problems == (problem,)


def test_case_differences_and_missing_sfx(tmp_path: Path) -> None:
    root = tmp_path / "g"
    (root / "worlds").mkdir(parents=True)
    (root / "worlds" / "medieval.wld").write_bytes(b"synthetic")
    (root / "lomax.exe").write_bytes(b"synthetic")
    status = core.validate_install(root)
    assert status.ok and status.warnings == ("SFX folder not found",)


def test_nonexistent_and_unset_folder(tmp_path: Path) -> None:
    assert core.validate_install(tmp_path / "no").problems == ("folder not found",)
    assert core.validate_install("").problems == ("no folder chosen",)
    assert core.validate_install(None).problems == ("no folder chosen",)


# -- autodetect ---------------------------------------------------------------


def _detect(saved, env, home, platform="linux", good=()) -> Path | None:
    return core.autodetect_game_dir(
        saved,
        env,
        home,
        platform,
        validator=lambda p: core.InstallStatus(p in good, p),
        exists=lambda p: True,
    )


def test_autodetect_order() -> None:
    home = Path("/h")
    saved, env_dir, fixed = Path("/saved"), Path("/env"), home / "Games" / "LOMAX"
    env = {"LOMAX_GAME_DIR": str(env_dir)}
    good = (saved, env_dir, fixed)
    assert _detect(str(saved), env, home, good=good) == saved
    assert _detect(str(saved), env, home, good=(env_dir, fixed)) == env_dir
    assert _detect("/gone", env, home, good=(fixed,)) == fixed
    assert _detect(None, {}, home, good=()) is None


def test_autodetect_with_real_folders(tmp_path: Path) -> None:
    game = _install(tmp_path / "Games" / "Lomax")
    bad = _install(tmp_path / "bad", exe=False)
    assert core.autodetect_game_dir(str(bad), {}, tmp_path, "linux") == game


def test_windows_candidates_only_on_windows() -> None:
    linux = [p.as_posix() for p in core.candidate_dirs({}, "/h", "linux")]
    windows = [p.as_posix() for p in core.candidate_dirs({}, "/h", "win32")]
    assert linux == [
        f"/h/{base}{name}"
        for base in ("Games/", "")
        for name in ("LOMAX", "Lomax", "The Adventures of Lomax")
    ]
    assert windows[: len(linux)] == linux
    assert "C:/GOG Games/Lomax" in windows
    assert "C:/Program Files (x86)/Steam/steamapps/common/LOMAX" in windows
    assert "C:/Program Files (x86)/GOG Galaxy/Games/The Adventures of Lomax" in windows
    assert not any(p.startswith("C:") for p in linux)


# -- libraries ----------------------------------------------------------------


def test_sdl_detection_uses_the_finder() -> None:
    assert core.sdl_libraries(lambda name: None) == core.LibraryReport(False, False)
    only_sdl = core.sdl_libraries(lambda name: "x" if name == "SDL2" else None)
    assert only_sdl == core.LibraryReport(True, False)
    assert core.sdl_libraries(lambda name: "x") == core.LibraryReport(True, True)


@pytest.mark.parametrize(
    ("text", "platform", "frozen", "hint"),
    [
        ("ID=fedora\n", "linux", False, "sudo dnf install SDL2 SDL2_mixer"),
        (
            'ID=nobara\nID_LIKE="rhel centos fedora"\n',
            "linux",
            False,
            "sudo dnf install SDL2 SDL2_mixer",
        ),
        (
            "ID=debian\n",
            "linux",
            False,
            "sudo apt install libsdl2-2.0-0 libsdl2-mixer-2.0-0",
        ),
        (
            "ID=mint\nID_LIKE=ubuntu\n",
            "linux",
            False,
            "sudo apt install libsdl2-2.0-0 libsdl2-mixer-2.0-0",
        ),
        (
            None,
            "win32",
            False,
            "SDL2.dll / SDL2_mixer.dll must sit next to the program",
        ),
        ("ID=fedora\n", "linux", True, "bundled"),
        (
            "ID=arch\n",
            "linux",
            False,
            "install SDL2 and SDL2_mixer with your system's package manager",
        ),
        (
            None,
            "darwin",
            False,
            "install SDL2 and SDL2_mixer with your system's package manager",
        ),
    ],
)
def test_install_hint(text, platform, frozen, hint) -> None:
    assert core.install_hint(text, platform, frozen) == hint


# -- sound effects and music ----------------------------------------------------


def test_sfx_report(tmp_path: Path) -> None:
    root = _install(tmp_path / "g")
    _wav(root / "SFX" / "two.wav")
    _wav(root / "SFX" / "RATE.WAV", rate=8000)
    (root / "SFX" / "BAD.WAV").write_bytes(b"nope")
    (root / "SFX" / "note.txt").write_bytes(b"nope")
    assert core.sfx_report(root) == (4, 2, 67)
    assert core.sfx_report(tmp_path / "absent") == (0, 0, 67)
    assert core.sfx_report(None) == (0, 0, 67)


@pytest.mark.parametrize("audio", [1, 3, 25])
def test_music_ok_counts_only_audio_tracks(tmp_path: Path, audio: int) -> None:
    cue = _disc(tmp_path, audio=audio)
    report = _music(None, cue)
    assert report.audio_tracks == audio  # the data track 1 is not counted
    assert report.found and report.cue == cue and report.size_ok
    assert (report.verdict, report.reason) == ("music: OK", None)


def test_music_finds_the_cue_beside_the_install(tmp_path: Path) -> None:
    root = _install(tmp_path / "g")
    cue = _disc(root)
    report = _music(root)
    assert report.cue == cue and report.level_track == 2


NOT_FOUND = "music: not found, the game will run without music"


def _check_missing(report: core.MusicReport, reason: str) -> None:
    assert (report.verdict, report.reason) == (NOT_FOUND, reason)


def test_music_failures(tmp_path: Path) -> None:
    _check_missing(_music(None), "no cue found")
    _check_missing(_music(None, tmp_path / "absent.cue"), "no cue found")

    bad = tmp_path / "bad.cue"
    bad.write_text("TRACK nonsense\n", encoding="utf-8")
    _check_missing(_music(None, bad), "cue unreadable")

    data_only = _music(None, _disc(tmp_path / "data", audio=0))
    _check_missing(data_only, "no audio tracks")
    assert data_only.audio_tracks == 0

    no_bin = _music(None, _disc(tmp_path / "nobin", write_bin=False))
    _check_missing(no_bin, "missing .bin beside the cue")
    assert no_bin.audio_tracks == 3 and not no_bin.size_ok

    short = _music(None, _disc(tmp_path / "short", sectors=3))
    _check_missing(short, "track range does not fit")
    assert not short.size_ok

    off = _music(None, _disc(tmp_path / "off"), enabled=False)
    _check_missing(off, "music disabled in settings")
    assert off.size_ok and off.audio_tracks == 3


def test_level_track_comes_from_the_callable(tmp_path: Path) -> None:
    seen = []

    def stub(root: Path, level: tuple[int, int]) -> int:
        seen.append((root, level))
        return 9

    assert _music(tmp_path, track=stub).level_track == 9
    assert seen == [(tmp_path, (0, 0))]

    def broken(*_):
        raise ValueError("unreadable")

    assert _music(tmp_path, track=broken).level_track is None


def test_default_level_track_reads_the_music_placement(tmp_path: Path) -> None:
    root = _section_install(tmp_path)  # plane 0 has p1 = 1
    expected = {
        (level.section, level.sublevel): cue for level, cue in cli.section_music(root)
    }[(0, 0)]
    want = None if expected is None or expected.p1 <= 0 else expected.p1 + 1
    assert core.default_level_track(root, (0, 0)) == want


# -- report -------------------------------------------------------------------


def test_report_text(tmp_path: Path) -> None:
    root = _install(tmp_path / "g")
    _disc(root, audio=3)
    report = core.build_report(
        core.LauncherSettings(game_dir=str(root), keys="original"),
        {},
        platform="linux",
        frozen=False,
        os_release_text="ID=fedora\n",
        finder=lambda name: "x" if name == "SDL2" else None,
        level_track=lambda *_: 2,
    )
    text = core.copy_text(report, "9.9", "TestOS")
    assert text.startswith("lomax-modern 9.9\nPlatform: TestOS\nInstall: OK")
    assert "Sound effects: SFX folder found, 1 of 67 readable" in text
    assert "SDL2_mixer no (sudo dnf install SDL2 SDL2_mixer)" in text
    assert "3 audio tracks, size check OK" in text
    assert "MEDIEVAL level 1 -> disc track 2" in text
    assert "music: OK" in text
    assert "Display: SDL2 yes" in text
    assert "Keys: original (arrows, W jump)" in text
    assert not re.search(r"[0-9a-fA-F]{32}", text.replace(str(tmp_path), ""))


def test_key_help_matches_the_play_parser() -> None:
    sub = next(a for a in cli.build_parser()._actions if a.dest == "command")
    action = next(a for a in sub.choices["play"]._actions if a.dest == "keys")
    assert action.help == core.KEY_HELP


# -- play argv ----------------------------------------------------------------

HEAD = ["PY", "-m", "lomax_modern", "play", "/g", "--section", "0", "--sublevel", "0"]


@pytest.mark.parametrize(
    ("changes", "tail"),
    [
        ({}, ["--modern", "--keys", "default", "--music-volume", "128"]),
        (
            {"modern": False, "keys": "original", "four_channels": True},
            [
                "--authentic",
                "--keys",
                "original",
                "--4channels",
                "--music-volume",
                "128",
            ],
        ),
        (
            {"sound": False, "four_channels": True, "cd_image": "/d.cue"},
            [
                "--modern",
                "--keys",
                "default",
                "--no-sound",
                "--cd-image",
                "/d.cue",
                "--music-volume",
                "128",
            ],
        ),
        (
            {"music": False, "cd_image": "/d.cue", "music_volume": 3},
            ["--modern", "--keys", "default", "--no-music"],
        ),
    ],
)
def test_play_argv_golden(changes: dict, tail: list[str]) -> None:
    settings = core.LauncherSettings(game_dir="/g", textbox="readable", **changes)
    if settings.modern:
        tail = [*tail, "--textbox", "readable"]
    assert core.play_argv(settings, frozen=False, executable="PY") == HEAD + tail


def test_play_argv_frozen(monkeypatch) -> None:
    settings = core.LauncherSettings(game_dir="/g", level=(2, 1), music=False)
    expected = [
        "APP",
        "play",
        "/g",
        "--section",
        "2",
        "--sublevel",
        "1",
        "--modern",
        "--keys",
        "default",
        "--no-music",
        "--textbox",
        "shadow",
    ]
    assert core.play_argv(settings, frozen=True, executable="APP") == expected
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    assert core.play_argv(settings, executable="APP") == expected


def test_play_argv_invariants() -> None:
    parser = cli.build_parser()
    flags = (False, True)
    product = itertools.product(
        flags, flags, core.KEY_LAYOUTS, flags, flags, flags, (None, "/d.cue", "-d.cue")
    )
    for frozen, modern, keys, sound, four, music, cd_image in product:
        settings = core.LauncherSettings(
            game_dir="-odd dir",
            modern=modern,
            keys=keys,
            sound=sound,
            four_channels=four,
            music=music,
            cd_image=cd_image,
        )
        argv = core.play_argv(settings, frozen=frozen)
        rest = argv[1 if frozen else 3 :]
        assert argv[0] == sys.executable
        used = [a for a in rest if a.startswith("--")]
        assert len(used) == len(set(used))
        assert not ({"--4channels", "--no-sound"} <= set(used))
        if "--no-music" in used:
            assert not {"--cd-image", "--music-volume"} & set(used)
        assert ("--textbox" in used) == modern
        args = parser.parse_args(rest)
        assert args.game_dir == os.path.join(".", "-odd dir")
        assert (args.modern, args.keys) == (modern, keys)


def test_play_needs_a_usable_folder(tmp_path: Path) -> None:
    with pytest.raises(core.ConfigError):
        core.play_argv(core.LauncherSettings())
    settings = core.LauncherSettings(game_dir=str(tmp_path / "no"))
    assert core.play_blocker(settings) == "Not usable: folder not found"
    settings = core.LauncherSettings(game_dir=str(_install(tmp_path / "g")))
    assert core.play_blocker(settings) is None


def test_exit_summary() -> None:
    assert core.exit_summary(0, ["x\n"]) == "Game closed."
    assert core.exit_summary(2, ["a\n", "\n", "b\n"]) == (
        "Game exited with code 2.\na\nb"
    )


@pytest.mark.realgame
def test_retail_install_numbers() -> None:
    game = os.environ.get("LOMAX_GAME_DIR")
    if not game:
        pytest.skip("LOMAX_GAME_DIR is not set")
    status = core.validate_install(game)
    assert status.ok
    sfx = core.sfx_report(status.root)
    assert (sfx.present, sfx.readable) == (67, 67)
    music = core.music_report(status.root, None, os.environ, (0, 0), True)
    if music.found:
        assert music.audio_tracks == 25
        assert music.level_track == 2


def test_report_says_bundled_in_a_frozen_build(tmp_path: Path) -> None:
    root = _install(tmp_path / "g")
    report = core.build_report(
        core.LauncherSettings(game_dir=str(root), keys="original"),
        {},
        platform="linux",
        frozen=True,
        os_release_text="ID=fedora\n",
        finder=lambda name: None,
        level_track=lambda *_: 2,
    )
    text = report.format()
    assert "Display: SDL2 bundled" in text
    assert "SDL2_mixer bundled" in text
    assert "Display: SDL2 no" not in text


# -- display settings (widescreen / fullscreen / filter) ----------

_DISPLAY = {
    "widescreen": "16:9",
    "fullscreen": True,
    "filter": "sharp",
}
_DISPLAY_FLAGS = {
    "widescreen": ["--widescreen", "16:9"],
    "fullscreen": ["--fullscreen"],
    "filter": ["--filter", "sharp"],
}
_DISPLAY_AVAILABLE = {
    "widescreen": "WIDESCREEN_FLAG_AVAILABLE",
    "fullscreen": "FULLSCREEN_FLAG_AVAILABLE",
    "filter": "FILTER_FLAG_AVAILABLE",
}
_OLD_DEFAULT_MAPPING = {
    "game_dir": None,
    "modern": True,
    "keys": "default",
    "sound": True,
    "four_channels": False,
    "music": True,
    "music_volume": 128,
    "cd_image": None,
    "level": [0, 0],
    "textbox": "original",
}


def test_default_mapping_is_the_old_one_minus_textbox() -> None:
    assert core.LauncherSettings().textbox == "shadow"
    new = {k: v for k, v in _OLD_DEFAULT_MAPPING.items() if k != "textbox"}
    assert core.LauncherSettings().to_mapping() == new
    assert "textbox" not in core.LauncherSettings().to_mapping()


def test_old_default_mapping_means_the_default_look() -> None:
    # The FL61/FL77 build wrote `"textbox": "original"` for default settings and
    # never applied it, so a stored `original` was never an explicit choice.
    loaded = core.LauncherSettings.from_mapping(_OLD_DEFAULT_MAPPING)
    assert loaded == core.LauncherSettings()
    assert loaded.textbox == "shadow"
    assert "textbox" not in loaded.to_mapping()
    no_key = {k: v for k, v in _OLD_DEFAULT_MAPPING.items() if k != "textbox"}
    assert core.LauncherSettings.from_mapping(no_key).textbox == "shadow"


@pytest.mark.parametrize("style", ["readable", "spaced", "plain", "large"])
def test_textbox_is_written_when_changed_and_round_trips(
    style: str, tmp_path: Path
) -> None:
    settings = core.LauncherSettings(textbox=style)
    mapping = settings.to_mapping()
    assert mapping["textbox"] == style
    assert core.LauncherSettings.from_mapping(mapping) == settings
    legacy = {**_OLD_DEFAULT_MAPPING, "textbox": style}
    assert core.LauncherSettings.from_mapping(legacy) == settings
    path = tmp_path / "config.json"
    core.save_launcher(path, settings)
    assert core.load_launcher(path) == settings


def test_textbox_styles_match_the_engine_looks() -> None:
    from lomax_modern.engine.lorock import TEXT_BOX_STYLES

    # `original` is the authentic profile's box, not a modern-profile choice.
    assert set(core.TEXTBOX_STYLES) == set(TEXT_BOX_STYLES) - {"original"}
    assert core.TEXTBOX_STYLES[0] == "shadow"


def test_original_is_not_a_modern_look_and_never_persists() -> None:
    assert "original" not in core.TEXTBOX_STYLES
    with pytest.raises(core.ConfigError):
        core.LauncherSettings(textbox="original")
    # A stored `original` (old default or hand-edited) loads as the default
    # look, and writing it back stays stable instead of flipping per restart.
    loaded = core.LauncherSettings.from_mapping({"textbox": "original"})
    assert loaded.textbox == "shadow"
    assert core.LauncherSettings.from_mapping(loaded.to_mapping()) == loaded


@pytest.mark.parametrize("key", list(_DISPLAY))
def test_display_key_round_trips(key: str, tmp_path: Path) -> None:
    settings = core.LauncherSettings(**{key: _DISPLAY[key]})
    mapping = settings.to_mapping()
    assert mapping[key] == _DISPLAY[key]
    assert set(mapping) - set(_OLD_DEFAULT_MAPPING) == {key}
    assert core.LauncherSettings.from_mapping(mapping) == settings
    path = tmp_path / "config.json"
    core.save_launcher(path, settings)
    assert core.load_launcher(path) == settings


def test_display_keys_refuse_bad_input() -> None:
    with pytest.raises(core.ConfigError, match="bogus"):
        core.LauncherSettings.from_mapping({"bogus": 1})
    bad_values = (
        {"widescreen": "4:3"},
        {"filter": "linear"},
        {"fullscreen": "yes"},
    )
    for bad in bad_values:
        with pytest.raises(core.ConfigError, match=next(iter(bad))):
            core.LauncherSettings(**bad)


def test_legacy_scanlines_key_is_accepted_and_ignored(tmp_path: Path) -> None:
    for value in (True, False):
        mapping = {**_OLD_DEFAULT_MAPPING, "widescreen": "16:9", "scanlines": value}
        loaded = core.LauncherSettings.from_mapping(mapping)
        assert loaded == core.LauncherSettings(widescreen="16:9")
        path = tmp_path / f"config-{value}.json"
        path.write_text(json.dumps({"launcher": mapping}), encoding="utf-8")
        assert core.load_launcher(path) == loaded
    # the value is not validated
    assert core.LauncherSettings.from_mapping({"scanlines": "junk"}) == (
        core.LauncherSettings()
    )


def test_legacy_scanlines_key_is_never_written_back(tmp_path: Path) -> None:
    path = tmp_path / "config.json"
    mapping = {**_OLD_DEFAULT_MAPPING, "scanlines": True}
    path.write_text(json.dumps({"launcher": mapping}), encoding="utf-8")
    loaded = core.load_launcher(path)
    assert "scanlines" not in loaded.to_mapping()
    assert "scanlines" not in core.LauncherSettings(**_DISPLAY).to_mapping()
    out = tmp_path / "resaved.json"
    core.save_launcher(out, loaded)
    assert "scanlines" not in out.read_text(encoding="utf-8")


def test_legacy_scanlines_key_never_reaches_argv(tmp_path: Path) -> None:
    path = tmp_path / "config.json"
    mapping = {**_OLD_DEFAULT_MAPPING, "game_dir": "/g", "scanlines": True}
    path.write_text(json.dumps({"launcher": mapping}), encoding="utf-8")
    argv = core.play_argv(core.load_launcher(path), frozen=False, executable="PY")
    assert "--scanlines" not in argv


@pytest.mark.parametrize("value", ["120", "auto", "60", 120, "junk", None])
def test_legacy_fps_key_is_accepted_ignored_and_never_written_back(
    tmp_path: Path, value: object
) -> None:
    path = tmp_path / "config.json"
    mapping = {**_OLD_DEFAULT_MAPPING, "widescreen": "16:9", "game_dir": "/g", "fps": value}
    path.write_text(json.dumps({"launcher": mapping}), encoding="utf-8")
    loaded = core.load_launcher(path)
    assert loaded == core.LauncherSettings(widescreen="16:9", game_dir="/g")
    assert "fps" not in loaded.to_mapping()
    out = tmp_path / "resaved.json"
    core.save_launcher(out, loaded)
    assert "fps" not in out.read_text(encoding="utf-8")
    argv = core.play_argv(loaded, frozen=False, executable="PY")
    assert "--fps" not in argv


@pytest.mark.parametrize("data", [{"bogus": 1}, {"scanlines": True, "bogus": 1}, {"fps": "120", "bogus": 1}])
def test_other_unknown_keys_still_raise(data: dict) -> None:
    with pytest.raises(core.ConfigError, match="bogus") as info:
        core.LauncherSettings.from_mapping(data)
    assert "scanlines" not in str(info.value)


def _argv(**changes) -> list[str]:
    settings = core.LauncherSettings(game_dir="/g", **changes)
    return core.play_argv(settings, frozen=False, executable="PY")


def test_play_argv_display_defaults_add_nothing() -> None:
    argv = _argv()
    for flags in _DISPLAY_FLAGS.values():
        assert flags[0] not in argv


@pytest.mark.parametrize("key", list(_DISPLAY))
def test_play_argv_display_flag_alone(key: str) -> None:
    base = _argv()
    argv = _argv(**{key: _DISPLAY[key]})
    assert [a for a in argv if a not in base] == _DISPLAY_FLAGS[key]


def test_play_argv_authentic_keeps_only_fullscreen() -> None:
    argv = _argv(modern=False, **_DISPLAY)
    assert "--fullscreen" in argv
    for flag in ("--widescreen", "--filter"):
        assert flag not in argv


@pytest.mark.parametrize("key", list(_DISPLAY))
def test_play_argv_unavailable_flag_is_dropped(key: str, monkeypatch) -> None:
    monkeypatch.setattr(core, _DISPLAY_AVAILABLE[key], False)
    argv = _argv(**{key: _DISPLAY[key]})
    assert _DISPLAY_FLAGS[key][0] not in argv


def _report_text(**changes) -> str:
    report = core.build_report(
        core.LauncherSettings(**changes),
        {},
        platform="linux",
        frozen=False,
        os_release_text="ID=fedora\n",
        finder=lambda name: None,
    )
    return report.format()


def test_report_output_line() -> None:
    text = _report_text(**_DISPLAY)
    assert "Output: 426x240 source (16:9), filter sharp, fullscreen" in text
    assert text.index("Keys:") < text.index("Output:")
    assert "Output: 320x240 source" in _report_text()
    assert "Output: 384x240 source (16:10)" in _report_text(widescreen="16:10")
    authentic = _report_text(modern=False, **_DISPLAY)
    assert "Output: 320x240 source, fullscreen" in authentic


# -- FIX-R: the text box setting reaches `play` --------------------------------


def _play_choices() -> tuple[str, ...]:
    """The real ``play --textbox`` choices, read from the argparse parser."""
    parser = cli.build_parser()
    sub = next(
        a for a in parser._actions if isinstance(a, argparse._SubParsersAction)
    )
    action = next(
        a for a in sub.choices["play"]._actions if "--textbox" in a.option_strings
    )
    return tuple(action.choices)


def test_launcher_offers_exactly_what_play_accepts() -> None:
    assert set(core.TEXTBOX_STYLES) == set(_play_choices()) - {"original"}
    assert len(core.TEXTBOX_STYLES) == 5
    assert set(core.TEXTBOX_LABELS) == set(core.TEXTBOX_STYLES)
    assert all(label.isascii() and label for label in core.TEXTBOX_LABELS.values())


@pytest.mark.parametrize("style", core.TEXTBOX_STYLES)
def test_modern_play_argv_passes_every_look(style: str) -> None:
    settings = core.LauncherSettings(game_dir="/g", textbox=style)
    argv = core.play_argv(settings, frozen=False, executable="PY")
    assert argv[argv.index("--textbox") :][:2] == ["--textbox", style]
    args = cli.build_parser().parse_args(argv[3:])
    assert args.textbox == style and args.modern is True


@pytest.mark.parametrize("style", core.TEXTBOX_STYLES)
def test_authentic_play_argv_never_carries_a_look(style: str) -> None:
    settings = core.LauncherSettings(game_dir="/g", modern=False, textbox=style)
    argv = core.play_argv(settings, frozen=False, executable="PY")
    assert "--textbox" not in argv
    args = cli.build_parser().parse_args(argv[3:])
    assert args.textbox is None and args.modern is False


def test_report_shows_the_text_box_look() -> None:
    assert "Text box: shadow" in _report_text()
    assert "Text box: large" in _report_text(textbox="large")
    assert "Text box: original (authentic)" in _report_text(
        modern=False, textbox="large"
    )
