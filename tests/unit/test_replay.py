"""The ``replay`` command on synthetic recordings and a synthetic level."""

from __future__ import annotations

import struct
from pathlib import Path

import pytest

from lomax_modern import cli, replay
from lomax_modern.engine.demo import END_MARK
from lomax_modern.exe_tables import SectionEntry, SectionTable
from tests.unit.test_sequence import _world

RIGHT = 0x2000


def _recording(*records: tuple[int, int]) -> bytes:
    """``(held word, ticks)`` pairs, then the end mark."""
    words = [(word, ticks - 1) for word, ticks in records] + [(END_MARK, 0)]
    return b"".join(struct.pack("<HH", *pair) for pair in words)


def _install(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, *, demos: dict | None = None, **world
) -> Path:
    """A folder with a dummy exe, one world and (unless ``demos`` is None) ``Demos/``."""
    root = tmp_path / "game"
    (root / "WORLDS").mkdir(parents=True)
    _world(root / "WORLDS", "MEDIEVAL.WLD", 98, **world)
    (root / "LOMAX.EXE").write_bytes(b"synthetic")
    if demos is not None:
        (root / "Demos").mkdir()
        for name, data in demos.items():
            (root / "Demos" / name).write_bytes(data)
    entry = SectionEntry(0b1, 0, 0, ((0,),))
    table = SectionTable(("MEDIEVAL.WLD",), (entry,) * 5)
    monkeypatch.setattr(replay, "read_section_table", lambda _path: table)
    return root


def _run(capsys, *argv: object) -> tuple[int, str, str]:
    code = cli.main(["replay", *map(str, argv), "--no-log"])
    out, err = capsys.readouterr()
    return code, out, err


def _numbers(out: str) -> dict[str, str]:
    return dict(line.split(": ", 1) for line in out.splitlines())


def test_list_prints_the_recordings_in_name_order(tmp_path, monkeypatch, capsys) -> None:
    demos = {"DEMO04N1.DAT": b"", "demo02n1.dat": b"", "notes.txt": b""}
    root = _install(tmp_path, monkeypatch, demos=demos)
    assert _run(capsys, root, "--list")[:2] == (0, "demo02n1.dat\nDEMO04N1.DAT\n")


def test_without_a_demos_folder_list_is_fine_and_demo_is_not(tmp_path, monkeypatch, capsys):
    root = _install(tmp_path, monkeypatch)
    assert _run(capsys, root, "--list") == (0, replay.NO_DEMOS + "\n", "")
    assert _run(capsys, root, "--demo", "DEMO04N1") == (2, "", f"error: {replay.NO_DEMOS}\n")


def test_an_empty_demos_folder_is_not_reported_as_missing(tmp_path, monkeypatch, capsys):
    root = _install(tmp_path, monkeypatch, demos={})
    assert _run(capsys, root, "--list")[:2] == (0, "no recordings in DEMOS/\n")


@pytest.mark.parametrize("name", ["DEMO04N1", "demo04n1.dat"])
def test_summary_of_a_recording_found_by_name(tmp_path, monkeypatch, capsys, name) -> None:
    demos = {"DEMO04N1.DAT": _recording((0, 300), (RIGHT, 100))}
    root = _install(tmp_path, monkeypatch, demos=demos)
    code, out, err = _run(capsys, root, "--demo", name)
    assert (code, err) == (0, "")
    got = _numbers(out)
    assert got["demo"] == "DEMO04N1.DAT (400 ticks recorded)"
    assert got["level"] == "section 3 sub-level 0 = MEDIEVAL, playfield plane 0"
    assert (got["ticks run"], got["alive until tick"]) == ("400", "400")
    assert got["result"] == "alive at the end"
    x, y, plane = got["final"].split()[1::2]
    assert int(x) == int(got["furthest x"]) > 98 + 100  # it walked right after the trapdoor
    assert (int(y) > 0, plane) == (True, "0")


@pytest.mark.parametrize(
    ("flags", "ticks"),
    [([], "400"), (["--max-ticks", "7"], "7"), (["--seconds", "2"], "120")],
)
def test_length_options(tmp_path, monkeypatch, capsys, flags, ticks) -> None:
    root = _install(tmp_path, monkeypatch, demos={"DEMO04N1.DAT": _recording((0, 400))})
    assert _numbers(_run(capsys, root, "--demo", "DEMO04N1", *flags)[1])["ticks run"] == ticks


def test_the_run_stops_at_the_heros_death(tmp_path, monkeypatch, capsys) -> None:
    demos = {"DEMO04N1.DAT": _recording((0, 2000))}
    root = _install(tmp_path, monkeypatch, demos=demos, floor_row=999)  # no floor: a pit
    got = _numbers(_run(capsys, root, "--demo", "DEMO04N1")[1])
    assert got["result"] == "died"
    assert int(got["alive until tick"]) == int(got["ticks run"]) - 1 < 1999


def test_the_run_stops_when_the_level_is_complete(tmp_path, monkeypatch, capsys) -> None:
    demos = {"DEMO04N1.DAT": _recording((RIGHT, 5000))}
    root = _install(tmp_path, monkeypatch, demos=demos, exit_=True)
    got = _numbers(_run(capsys, root, "--demo", "DEMO04N1")[1])
    assert got["result"] == "level complete"
    assert int(got["ticks run"]) < 5000


def test_a_path_with_an_other_name_needs_a_section(tmp_path, monkeypatch, capsys) -> None:
    root = _install(tmp_path, monkeypatch)  # no DEMOS/ is needed for a file
    path = tmp_path / "mine.dat"
    path.write_bytes(_recording((0, 5)))
    code, _, err = _run(capsys, root, "--demo", path)
    assert code == 2 and "not a DEMOxxNy name" in err
    code, out, _ = _run(capsys, root, "--demo", path, "--section", 1)
    assert code == 0 and _numbers(out)["level"].startswith("section 1 sub-level 0")


@pytest.mark.parametrize(
    ("argv", "message"),
    [
        (["--demo", "DEMO09N9"], "no recording 'DEMO09N9' in DEMOS/"),
        (["--demo", "DEMO04N1", "--sublevel", "0"], "--sublevel needs --section"),
        (["--demo", "DEMO04N1", "--section", "99"], "section 99 is outside"),
        (["--demo", "DEMO99N1"], "section 98 is outside"),
        (["--demo", "DEMO00N1"], "not a DEMOxxNy name"),
        (["--demo", "DEMO02N1"], "not a multiple of 4"),
    ],
)
def test_bad_requests_are_usage_errors(tmp_path, monkeypatch, capsys, argv, message) -> None:
    good = _recording((0, 5))
    demos = {"DEMO04N1.DAT": good, "DEMO99N1.DAT": good, "DEMO00N1.DAT": good}
    root = _install(tmp_path, monkeypatch, demos=demos | {"DEMO02N1.DAT": b"\0"})
    code, out, err = _run(capsys, root, *argv)
    assert (code, out) == (2, "") and message in err


def test_the_playlist_weapon_selection_is_applied(tmp_path, monkeypatch) -> None:
    root = _install(tmp_path, monkeypatch)
    seen = {}
    for section in (3, 4):  # 3.0 is in the playlist with selection 0, 4.0 with 1
        resolved = replay.resolve_level(replay.read_section_table(None), section, 0)
        seen[section] = replay._load_state(root, resolved).weapon_select
    assert seen == {3: 0, 4: 1}


def test_gif_is_written_outside_the_game_folder_only(tmp_path, monkeypatch, capsys) -> None:
    root = _install(tmp_path, monkeypatch, demos={"DEMO04N1.DAT": _recording((0, 30))})
    out_file = tmp_path / "run.gif"
    code, out, _ = _run(capsys, root, "--demo", "DEMO04N1", "--gif", out_file)
    assert code == 0 and "(5 frames)" in out  # every 6th of 30 ticks
    assert out_file.read_bytes()[:6] == b"GIF89a"
    code, _, err = _run(capsys, root, "--demo", "DEMO04N1", "--gif", root / "run.gif")
    assert code == 2 and "inside the game folder" in err
    assert not (root / "run.gif").exists()
