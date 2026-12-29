"""MAP-03: the save file.  Synthetic files in ``tmp_path`` only."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest

from lomax_modern import save
from lomax_modern.save import (
    SaveData,
    SaveError,
    default_save_path,
    load_save,
    reset_save,
    write_save,
)

PLAYED = SaveData(
    lives=7,
    coins=42,
    freed_lemmings=13,
    helmet=True,
    spare_helmet=True,
    weapon_select=4,
    weapon_counts=(1, 2, 3, 4, 5, 6),
    furthest_section=3,
    bonus_cursor=2,
)


@pytest.fixture
def game(tmp_path: Path) -> Path:
    folder = tmp_path / "game"
    folder.mkdir()
    return folder


@pytest.fixture
def target(tmp_path: Path) -> Path:
    return tmp_path / "data" / "lomax-modern" / "save.json"


def _files(folder: Path) -> list[str]:
    return sorted(item.name for item in folder.iterdir())


def _document(**changes: object) -> dict:
    """A current (version 2) file, built by hand."""
    document = {
        "version": 2,
        "lives": 3,
        "coins": 0,
        "freed_lemmings": 0,
        "helmet": False,
        "spare_helmet": False,
        "weapon_select": 1,
        "weapon_counts": [0, 0, 0, 0, 0, 0],
        "furthest_section": 0,
        "bonus_cursor": 0,
    }
    document.update(changes)
    return document


def _version_1(**changes: object) -> dict:
    """A file as the released version-1 build wrote it: no ``bonus_cursor``."""
    document = _document(version=1)
    del document["bonus_cursor"]
    document.update(changes)
    return document


def _put(target: Path, text: str) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")


def test_round_trip(target: Path, game: Path) -> None:
    write_save(target, PLAYED, game)
    assert load_save(target) == (PLAYED, None)
    assert _files(target.parent) == ["save.json"]
    # 2, not 1: the file format gained ``bonus_cursor`` (BON-B2).
    assert json.loads(target.read_text(encoding="utf-8"))["version"] == 2


@pytest.mark.parametrize("cursor", range(5))
def test_round_trip_of_every_bonus_cursor(target: Path, game: Path, cursor: int) -> None:
    write_save(target, SaveData(bonus_cursor=cursor), game)
    assert load_save(target) == (SaveData(bonus_cursor=cursor), None)


# The rule: a version bump needs a migration, or the player's save is set aside as damaged.
def test_a_version_1_file_loads_with_cursor_0_and_is_not_rewritten(
    target: Path, game: Path
) -> None:
    values = {
        "lives": 7,
        "coins": 42,
        "freed_lemmings": 13,
        "helmet": True,
        "spare_helmet": True,
        "weapon_select": 4,
        "weapon_counts": [1, 2, 3, 4, 5, 6],
        "furthest_section": 3,
    }
    _put(target, json.dumps(_version_1(**values)))
    before = target.read_bytes()

    data, notice = load_save(target, game)

    assert notice is None
    assert data == SaveData(**values, bonus_cursor=0)
    assert target.read_bytes() == before
    assert _files(target.parent) == ["save.json"]
    write_save(target, data, game)  # the next normal save writes version 2
    assert json.loads(target.read_text(encoding="utf-8")) == _document(**values)


def test_a_version_1_file_cannot_bring_its_own_cursor(target: Path) -> None:
    _put(target, json.dumps(_version_1(bonus_cursor=3)))
    assert load_save(target) == (SaveData(), None)


def test_missing_file_is_a_new_game_without_notice(target: Path) -> None:
    assert load_save(target) == (None, None)
    assert not target.parent.exists()


def test_new_game_defaults() -> None:
    fresh = SaveData()
    assert (fresh.lives, fresh.coins, fresh.weapon_select, fresh.furthest_section) == (3, 0, 1, 0)
    assert fresh.weapon_counts == (0,) * 6


def test_unknown_keys_are_ignored(target: Path) -> None:
    _put(target, json.dumps(_document(coins=5, snapshots=[1])))
    assert load_save(target) == (SaveData(coins=5), None)


@pytest.mark.parametrize(
    "changes, expected",
    [
        ({"lives": -1}, {"lives": 0}),
        ({"lives": 999}, {"lives": 30}),
        ({"coins": 500}, {"coins": 99}),
        ({"freed_lemmings": 50}, {"freed_lemmings": 49}),
        ({"weapon_select": 9}, {"weapon_select": 5}),
        ({"weapon_counts": [-3, 100, 99, 0, 1, 2]}, {"weapon_counts": (0, 99, 99, 0, 1, 2)}),
        ({"furthest_section": -2}, {"furthest_section": 0}),
        ({"furthest_section": 99}, {"furthest_section": 20}),
        # not capped to the modelled sections here (Q26)
        ({"furthest_section": 12}, {"furthest_section": 12}),
        ({"bonus_cursor": -1}, {"bonus_cursor": 0}),
        ({"bonus_cursor": 5}, {"bonus_cursor": 4}),  # clamped like the rest, not wrapped
    ],
)
def test_values_are_clamped(target: Path, changes: dict, expected: dict) -> None:
    _put(target, json.dumps(_document(**changes)))
    data, notice = load_save(target)
    assert notice is None
    for name, value in expected.items():
        assert getattr(data, name) == value


@pytest.mark.parametrize(
    "text",
    [
        "",
        "{not json",
        "[1, 2]",
        "[" * 100_000,
        json.dumps({"version": 1}),
        json.dumps({k: v for k, v in _document().items() if k != "version"}),
        json.dumps(_document(version="1")),
        json.dumps(_document(version=True)),
        json.dumps(_document(version=0)),
        json.dumps(_document(version=-1)),
        json.dumps({k: v for k, v in _document().items() if k != "bonus_cursor"}),  # version 2
        json.dumps(_document(bonus_cursor="1")),
        json.dumps(_document(bonus_cursor=True)),
        json.dumps({k: v for k, v in _version_1().items() if k != "coins"}),
        json.dumps(_version_1(lives="3")),
        json.dumps(_document(lives="3")),
        json.dumps(_document(lives=True)),
        json.dumps(_document(coins=1.5)),
        json.dumps(_document(helmet=1)),
        json.dumps(_document(weapon_counts=[0] * 5)),
        json.dumps(_document(weapon_counts=[0, 0, 0, 0, 0, None])),
        json.dumps(_document(weapon_counts="000000")),
    ],
)
def test_bad_file_is_renamed_aside(target: Path, text: str) -> None:
    _put(target, text)
    data, notice = load_save(target)
    assert data is None
    assert notice and "save.json.bad-1" in notice and "\n" not in notice
    assert _files(target.parent) == ["save.json.bad-1"]
    assert (target.parent / "save.json.bad-1").read_text(encoding="utf-8") == text


def test_non_utf8_file_is_renamed_aside(target: Path) -> None:
    target.parent.mkdir(parents=True)
    target.write_bytes(b"\xff\xfe\x00")
    data, notice = load_save(target)
    assert data is None and notice
    assert _files(target.parent) == ["save.json.bad-1"]


def test_newer_version_says_so(target: Path) -> None:
    _put(target, json.dumps({"version": 3, "something": "else"}))  # 2 is current since BON-B2
    data, notice = load_save(target)
    assert data is None
    assert "newer version" in notice
    assert _files(target.parent) == ["save.json.bad-1"]


def test_bad_files_never_overwrite_each_other(target: Path) -> None:
    for text in ("first", "second", "third"):
        _put(target, text)
        load_save(target)
    kept = [(target.parent / f"save.json.bad-{n}").read_text() for n in (1, 2, 3)]
    assert kept == ["first", "second", "third"]


def test_failed_rename_keeps_the_file_and_does_not_raise(
    target: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _put(target, "junk")

    def refuse(*_: object) -> None:
        raise PermissionError("no")

    monkeypatch.setattr(save.os, "replace", refuse)
    data, notice = load_save(target)
    assert data is None and "could not be moved" in notice
    assert _files(target.parent) == ["save.json"]


def test_directory_in_place_of_the_file_is_left_alone(target: Path) -> None:
    target.mkdir(parents=True)
    data, notice = load_save(target)
    assert data is None and notice
    assert target.is_dir()


def test_unreadable_file_is_left_alone(target: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _put(target, json.dumps(_document()))

    def refuse(_: Path) -> bytes:
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(Path, "read_bytes", refuse)
    data, notice = load_save(target)
    assert data is None and "cannot be read" in notice
    assert _files(target.parent) == ["save.json"]


def test_refuses_inside_the_game_folder(game: Path) -> None:
    for path in (game / "save.json", game / "new" / "save.json"):
        with pytest.raises(SaveError, match="inside the game folder"):
            write_save(path, PLAYED, game)
        with pytest.raises(SaveError, match="inside the game folder"):
            reset_save(path, game)
    assert _files(game) == []


def test_refuses_a_dotdot_path_into_the_game_folder(
    tmp_path: Path, game: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (tmp_path / "work").mkdir()
    monkeypatch.chdir(tmp_path / "work")
    with pytest.raises(SaveError):
        write_save(Path("..") / "game" / "save.json", PLAYED, game)
    assert _files(game) == []


def _link(link: Path, to: Path) -> None:
    try:
        link.symlink_to(to, target_is_directory=to.is_dir())
    except (OSError, NotImplementedError):
        pytest.skip("symlinks are not available")


def test_refuses_a_linked_directory_into_the_game(tmp_path: Path, game: Path) -> None:
    _link(tmp_path / "data", game)
    with pytest.raises(SaveError):
        write_save(tmp_path / "data" / "save.json", PLAYED, game)
    assert _files(game) == []


def test_refuses_a_linked_file_into_the_game(tmp_path: Path, game: Path) -> None:
    (game / "victim").write_text("keep")
    _link(tmp_path / "save.json", game / "victim")
    with pytest.raises(SaveError):
        write_save(tmp_path / "save.json", PLAYED, game)
    assert (game / "victim").read_text() == "keep"


def test_refuses_a_link_inside_the_game_that_points_out(tmp_path: Path, game: Path) -> None:
    (tmp_path / "outside").write_text("keep")
    _link(game / "save.json", tmp_path / "outside")
    with pytest.raises(SaveError):
        write_save(game / "save.json", PLAYED, game)
    assert (game / "save.json").is_symlink()


def test_refuses_the_folder_known_only_by_identity(
    game: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """As on a case-insensitive filesystem, where the path text does not match."""
    monkeypatch.setattr(save, "is_inside_tree", lambda *_: False)
    with pytest.raises(SaveError):
        write_save(game / "save.json", PLAYED, game)
    assert _files(game) == []


def test_load_does_not_rename_inside_the_game_folder(game: Path) -> None:
    (game / "save.json").write_text("junk")
    data, notice = load_save(game / "save.json", game)
    assert data is None and "could not be moved" in notice
    assert _files(game) == ["save.json"]


@pytest.mark.parametrize("step", ["fsync", "replace"])
@pytest.mark.parametrize("error, raised", [(OSError, SaveError), (KeyboardInterrupt, KeyboardInterrupt)])
def test_interrupted_write_keeps_the_old_file_and_no_partial_one(
    target: Path,
    game: Path,
    monkeypatch: pytest.MonkeyPatch,
    step: str,
    error: type[BaseException],
    raised: type[BaseException],
) -> None:
    write_save(target, PLAYED, game)
    before = target.read_bytes()

    def interrupt(*_: object) -> None:
        raise error("stop")

    monkeypatch.setattr(save.os, step, interrupt)
    with pytest.raises(raised):
        write_save(target, SaveData(), game)
    assert target.read_bytes() == before
    assert _files(target.parent) == ["save.json"]


def test_write_replaces_atomically_from_the_same_directory(
    target: Path, game: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    calls: list[str] = []
    real_fsync, real_replace = os.fsync, os.replace

    def fsync(fd: int) -> None:
        calls.append("fsync")
        real_fsync(fd)

    def replace(source: str, destination: Path) -> None:
        assert Path(source).parent == destination.parent
        calls.append("replace")
        real_replace(source, destination)

    monkeypatch.setattr(save.os, "fsync", fsync)
    monkeypatch.setattr(save.os, "replace", replace)
    write_save(target, PLAYED, game)
    assert calls == ["fsync", "replace"]


def test_reset_replaces_the_save_with_a_new_game(target: Path, game: Path) -> None:
    write_save(target, PLAYED, game)
    assert reset_save(target, game) is None
    assert load_save(target) == (SaveData(), None)
    assert load_save(target)[0].bonus_cursor == 0


def test_reset_of_a_version_1_save_needs_no_set_aside(target: Path, game: Path) -> None:
    _put(target, json.dumps(_version_1(coins=5)))
    assert reset_save(target, game) is None
    assert json.loads(target.read_text(encoding="utf-8")) == _document()
    assert _files(target.parent) == ["save.json"]


def test_reset_keeps_a_newer_save_aside(target: Path, game: Path) -> None:
    text = json.dumps({"version": 3})
    _put(target, text)
    assert "newer version" in reset_save(target, game)
    assert (target.parent / "save.json.bad-1").read_text() == text
    assert load_save(target) == (SaveData(), None)


def test_reset_does_not_overwrite_what_it_cannot_move(
    target: Path, game: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _put(target, "junk")

    def refuse(_: Path) -> Path:
        raise PermissionError("no")

    monkeypatch.setattr(save, "_move_aside", refuse)
    with pytest.raises(SaveError, match="not overwriting"):
        reset_save(target, game)
    assert target.read_text() == "junk"


HOME = "/home/u"


@pytest.mark.parametrize(
    "platform, env, base",
    [
        ("win32", {"LOCALAPPDATA": "L", "APPDATA": "R"}, Path("L")),
        ("win32", {"APPDATA": "R"}, Path("R")),
        ("win32", {"USERPROFILE": HOME}, Path(HOME, "AppData", "Local")),
        ("darwin", {"HOME": HOME, "XDG_DATA_HOME": "/x"}, Path(HOME, "Library", "Application Support")),
        ("linux", {"HOME": HOME, "XDG_DATA_HOME": "/x"}, Path("/x")),
        ("linux", {"HOME": HOME}, Path(HOME, ".local", "share")),
        ("linux", {"HOME": HOME, "XDG_DATA_HOME": ""}, Path(HOME, ".local", "share")),
        ("linux", {"HOME": HOME, "XDG_DATA_HOME": "rel"}, Path(HOME, ".local", "share")),
    ],
)
def test_default_save_path(platform: str, env: dict, base: Path) -> None:
    if platform == "linux" and env.get("XDG_DATA_HOME") == "/x" and not Path("/x").is_absolute():
        base = Path(HOME, ".local", "share")  # "/x" is not absolute to Windows
    assert default_save_path(env, platform) == base / "lomax-modern" / "save.json"


def test_default_save_path_reads_the_process_by_default() -> None:
    assert default_save_path().parts[-2:] == ("lomax-modern", "save.json")
