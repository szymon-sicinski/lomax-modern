"""FL98: the launcher's 'Start at' choice (no tkinter needed)."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import pytest

from lomax_modern import cli
from lomax_modern.exe_tables import SectionEntry, SectionTable
from lomax_modern.launcher import core

TABLE = SectionTable(
    world_names=("MEDIEVAL.WLD", "VILLAGE.WLD", "SPACE.WLD"),
    entries=(
        SectionEntry(0, 0, 0, ((0, 1), (2, 3))),
        SectionEntry(0, 0, 1, ((0,),)),
        SectionEntry(0, 0, 2, ((4, 5), (6,), (7,))),
    ),
)


def _argv(**changes) -> list[str]:
    """The 'Debug: start at a level' command line."""
    settings = core.LauncherSettings(game_dir="/g", **changes)
    return core.play_argv(
        settings, start_at_level=True, frozen=False, executable="PY"
    )


def _report(**changes) -> str:
    return core.build_report(
        core.LauncherSettings(**changes),
        {},
        platform="linux",
        frozen=False,
        os_release_text="ID=fedora\n",
        finder=lambda name: None,
    ).format()


# -- the choices, from the executable's table ------------------------------------------------------


def test_start_levels_list_every_sublevel_of_the_table_in_order() -> None:
    rows = core.start_levels(TABLE, modelled_sections=frozenset({0}))
    assert [(r.section, r.sublevel) for r in rows] == [
        (0, 0),
        (0, 1),
        (1, 0),
        (2, 0),
        (2, 1),
        (2, 2),
    ]
    assert rows[0].label == "0.0  MEDIEVAL"
    assert rows[2].label == "1.0  VILLAGE (not modelled yet)"
    assert [r.modelled for r in rows] == [True, True, False, False, False, False]


def test_the_static_modelled_table_covers_sections_0_to_5() -> None:
    assert core.MODELLED_SECTIONS == frozenset(range(6))


def test_start_levels_without_a_readable_exe_fall_back_to_the_first_level(
    tmp_path: Path,
) -> None:
    rows = core.read_start_levels(str(tmp_path))
    assert [(r.section, r.sublevel) for r in rows] == [(0, 0)]
    assert core.read_start_levels(None) == rows


def test_default_start_is_the_first_choice() -> None:
    assert core.LauncherSettings().level == (0, 0)


# -- argv, config -----------------------------------------------------------------------------------


def test_argv_passes_the_chosen_start_in_both_profiles() -> None:
    for modern in (True, False):
        argv = _argv(level=(0, 2), modern=modern)
        i = argv.index("--section")
        assert argv[i : i + 4] == ["--section", "0", "--sublevel", "2"]


def test_the_default_start_still_passes_section_0_sublevel_0() -> None:
    argv = _argv()
    assert argv[argv.index("--section") :][:4] == ["--section", "0", "--sublevel", "0"]


def test_launcher_argv_parses_with_the_play_parser() -> None:
    argv = _argv(level=(3, 1))
    args = cli.build_parser().parse_args(argv[argv.index("play") :])
    assert (args.section, args.sublevel) == (3, 1)


def test_level_round_trips_through_the_config(tmp_path: Path) -> None:
    path = tmp_path / "config.json"
    core.save_launcher(path, core.LauncherSettings(level=(0, 2)))
    assert core.load_launcher(path).level == (0, 2)
    assert json.loads(path.read_text())["launcher"]["level"] == [0, 2]


def test_default_settings_mapping_has_the_old_level_key_and_nothing_new() -> None:
    mapping = core.LauncherSettings().to_mapping()
    assert mapping["level"] == [0, 0]
    assert not any(key.startswith("start") for key in mapping)


def test_an_old_config_without_a_new_key_loads_and_unknown_keys_still_refuse() -> None:
    old = core.LauncherSettings().to_mapping()
    assert core.LauncherSettings.from_mapping(old) == core.LauncherSettings()
    with pytest.raises(core.ConfigError):
        core.LauncherSettings.from_mapping({**old, "start_section": 1})


# -- report ------------------------------------------------------------------------------------------


def test_report_has_a_start_line_after_keys() -> None:
    text = _report()
    assert "debug start level section 0 sub-level 0 (MEDIEVAL level 1)" in text
    assert text.index("Keys:") < text.index("Start:") < text.index("Debug:")
    assert "debug start level section 2 sub-level 1" in _report(level=(2, 1))


# -- drift against `play --help` ------------------------------------------------------------------


def test_the_launcher_flags_exist_in_play() -> None:
    parser = cli.build_parser()
    sub = next(a for a in parser._actions if isinstance(a, argparse._SubParsersAction))
    options = {
        opt for action in sub.choices["play"]._actions for opt in action.option_strings
    }
    assert core.START_FLAGS == ("--section", "--sublevel")
    assert set(core.START_FLAGS) <= options
    assert core.START_FLAG_AVAILABLE is True


def test_flag_unavailable_leaves_the_flags_out(monkeypatch) -> None:
    monkeypatch.setattr(core, "START_FLAG_AVAILABLE", False)
    assert "--section" not in _argv(level=(0, 1))
