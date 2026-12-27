"""BON-B6: ``play --bonus N`` and the launcher's bonus rows; neither touches the save (Q19, Q25).

Synthetic install, fake window (no SDL, no game bytes).  The bonus level runs through the real
``play_bonus`` and ``run_slice``; the launcher core is tested without tkinter.
"""

from __future__ import annotations

import pytest

from lomax_modern import cli
from lomax_modern.engine import bonus_play
from lomax_modern.engine.bonus_end import BonusEnd
from lomax_modern.engine.entities import STARTING_LIVES
from lomax_modern.exe_tables import SectionEntry, SectionTable
from lomax_modern.launcher import core
from lomax_modern.save import SaveData, write_save
from tests.unit.test_bonus_flow import bonus_game  # noqa: F401
from tests.unit.test_cli_play_map import Play, game, save_path  # noqa: F401


class Level:
    """Wraps the bonus level's ``run_slice``: ends it at tick 5 as ``how`` says, and records."""

    def __init__(self, monkeypatch, how: str = "lift") -> None:
        self.runs: list[dict] = []
        self.entered: list = []
        self.ticks = 0
        real = bonus_play.run_slice

        def run_slice(*args, **kwargs):
            self.runs.append(kwargs)
            inner = kwargs["script"]

            def script(tick, state):
                self.ticks += 1
                if tick == 0:
                    self.entered.append((state.in_bonus, state.lives, state.coins))
                if tick == 5:
                    if how == "lift":
                        state.bonus_end = BonusEnd.LIFT
                    elif how == "game over":
                        state.lives, state.game_over = 0, True
                return inner(tick, state)

            kwargs["script"] = script
            return real(*args, **kwargs)

        monkeypatch.setattr(bonus_play, "run_slice", run_slice)


def _no_save_access(monkeypatch) -> None:
    """Fail on any read or write of the save, not only on a changed file."""

    def refuse(*args, **kwargs):
        raise AssertionError("a bonus debug start touched the save")

    monkeypatch.setattr(cli.SaveSession, "load", refuse)
    monkeypatch.setattr(cli, "reset_save", refuse)
    monkeypatch.setattr(cli, "default_save_path", refuse)


# --- play --bonus N -------------------------------------------------------------------------------


@pytest.mark.parametrize("saved", [True, False], ids=["a save", "no save"])
@pytest.mark.parametrize("how", ["lift", "game over"])
def test_bonus_3_plays_sublevel_2_once_and_leaves_the_save_alone(
    bonus_game, save_path, monkeypatch, capsys, saved, how  # noqa: F811
) -> None:
    if saved:
        write_save(save_path, SaveData(lives=7, coins=9, bonus_cursor=4), bonus_game)
    before = save_path.read_bytes() if saved else None
    play = Play(monkeypatch)
    level = Level(monkeypatch, how)
    _no_save_access(monkeypatch)

    assert play(bonus_game, "--bonus", "3") == 0  # the run ends by itself

    assert len(level.runs) == 1 and not play.levels and not play.maps
    assert level.runs[0]["playfield"] == 2  # sub-level 2 of section 21 (planes 2, then none)
    assert level.entered == [(True, STARTING_LIVES, 0)]  # fresh, not the saved state
    assert (save_path.read_bytes() if save_path.exists() else None) == before
    out = capsys.readouterr().out
    assert "level: section 21 sub-level 2 = " in out
    assert "map: open" not in out and "level complete" not in out
    assert play.windows[0].closed


@pytest.mark.parametrize("number", [1, 5])
def test_the_first_and_last_bonus_numbers(
    bonus_game, save_path, monkeypatch, capsys, number  # noqa: F811
) -> None:
    play = Play(monkeypatch)
    level = Level(monkeypatch)
    assert play(bonus_game, "--bonus", str(number)) == 0
    assert len(level.runs) == 1 and not save_path.exists()
    assert f"level: section 21 sub-level {number - 1} = " in capsys.readouterr().out


def test_seconds_caps_a_bonus(bonus_game, save_path, monkeypatch, capsys) -> None:  # noqa: F811
    play = Play(monkeypatch)
    level = Level(monkeypatch, "stay")
    assert play(bonus_game, "--bonus", "1", "--seconds", "1") == 0
    assert level.ticks == 60 and "play: 60 frames" in capsys.readouterr().out


@pytest.mark.parametrize("key", ["esc", "close"])
def test_esc_or_close_quits_a_bonus_debug_start_without_asking(
    bonus_game, save_path, monkeypatch, key  # noqa: F811
) -> None:
    play = Play(monkeypatch, press=(8, key))
    level = Level(monkeypatch, "stay")
    assert play(bonus_game, "--bonus", "1") == 0
    assert level.ticks == 8 and not play.questions and not save_path.exists()


def test_the_debug_options_and_skip_entry_reach_a_bonus(
    bonus_game, save_path, monkeypatch  # noqa: F811
) -> None:
    play = Play(monkeypatch)
    level = Level(monkeypatch)
    assert play(bonus_game, "--bonus", "1", "--skip-entry", "--debug-lives") == 0
    assert level.runs[0]["skip_entry"] is True and level.runs[0]["debug"].lives
    assert not save_path.exists()


@pytest.mark.parametrize("number", ["0", "6", "x", "-1", "1.5"])
def test_a_bonus_number_outside_1_to_5_is_an_argument_error(number, capsys) -> None:
    with pytest.raises(SystemExit) as excinfo:
        cli.main(["play", "somewhere", "--bonus", number])
    assert excinfo.value.code == 2
    assert "--bonus" in capsys.readouterr().err


@pytest.mark.parametrize(
    "extra",
    [
        ("--section", "1"),
        ("--section", "21", "--sublevel", "0"),
        ("--sublevel", "1"),
        ("--world", "MEDIEVAL"),
        ("--playfield", "0"),
        ("--new-game",),
        ("--unlock-map",),
    ],
)
def test_bonus_refuses_another_start_and_the_save_options(
    bonus_game, save_path, monkeypatch, capsys, extra  # noqa: F811
) -> None:
    write_save(save_path, SaveData(furthest_section=2), bonus_game)
    before = save_path.read_bytes()
    play = Play(monkeypatch)
    assert play(bonus_game, "--bonus", "2", *extra) == 2
    err = capsys.readouterr().err
    assert "--bonus" in err and extra[0] in err
    assert not play.windows and save_path.read_bytes() == before


def test_bonus_on_a_table_without_section_21_is_an_error(
    game, save_path, monkeypatch, capsys  # noqa: F811
) -> None:
    (game / "LOMAX.EXE").write_bytes(b"MZ, not the retail build")
    play = Play(monkeypatch)
    assert play(game, "--bonus", "1") == 2
    assert "section table" in capsys.readouterr().err
    assert not play.windows and not save_path.exists()


def test_help_documents_bonus(capsys) -> None:
    with pytest.raises(SystemExit):
        cli.build_parser().parse_args(["play", "--help"])
    text = " ".join(capsys.readouterr().out.split())
    assert "--bonus N" in text and "bonus level N (1-5)" in text
    assert "--bonus, --section" in text  # listed in the debug override


# --- the launcher ---------------------------------------------------------------------------------

_STORY = SectionEntry(0, 0, 0, ((0, 1),))
TABLE = SectionTable(
    ("MEDIEVAL.WLD", "BONUS.WLD"),
    (_STORY,) * 21 + (SectionEntry(1, 0, 1, ((0,),) * 5),),
)


def _argv(level: tuple[int, int], *, start_at_level: bool = True, **changes) -> list[str]:
    settings = core.LauncherSettings(game_dir="/g", level=level, **changes)
    return core.play_argv(
        settings, start_at_level=start_at_level, frozen=False, executable="PY"
    )


def _bonus_rows() -> list[core.StartLevel]:
    return [row for row in core.start_levels(TABLE) if row.label.startswith("Bonus level")]


def test_the_picker_has_one_row_for_each_bonus_level() -> None:
    rows = core.start_levels(TABLE)
    assert [(r.label, r.section, r.sublevel, r.modelled) for r in _bonus_rows()] == [
        (f"Bonus level {n}", 21, n - 1, True) for n in range(1, 6)
    ]
    assert len(rows) == 26  # they replace the section 21 rows, nothing is listed twice
    assert rows[0].label == "0.0  MEDIEVAL"


@pytest.mark.parametrize("modern", [True, False])
def test_the_five_rows_build_bonus_n(modern: bool) -> None:
    for number, row in enumerate(_bonus_rows(), start=1):
        argv = _argv((row.section, row.sublevel), modern=modern)
        assert argv[argv.index("--bonus") + 1] == str(number)
        assert "--section" not in argv and "--sublevel" not in argv
        args = cli.build_parser().parse_args(argv[argv.index("play") :])
        assert args.bonus == number and args.section is None


def test_a_bonus_row_keeps_the_debug_options_and_drops_unlock_map() -> None:
    argv = _argv((21, 0), debug_lives=True, unlock_map=True)
    assert "--debug-lives" in argv and "--unlock-map" not in argv
    assert "--new-game" not in argv


def test_play_passes_no_level_option_with_a_bonus_row_picked() -> None:
    argv = _argv((21, 2), start_at_level=False)
    assert not {"--bonus", "--section", "--sublevel"} & set(argv)


def test_other_levels_still_use_section_and_sublevel() -> None:
    for level in ((20, 0), (21, 5), (22, 0)):
        argv = _argv(level)
        assert "--section" in argv and "--bonus" not in argv
