"""MAP-11b: the debug "unlock full map" switch: full navigation, and the save is never written.

Synthetic install, fake window, scripted map (no SDL, no game bytes).
"""

from __future__ import annotations

from pathlib import Path

import pytest

from lomax_modern import cli
from lomax_modern.engine import progress as rules
from lomax_modern.launcher import core
from lomax_modern.save import SaveData, write_save
from tests.unit.test_cli_play_map import Play, game, save_path  # noqa: F401 (fixtures)

LAST = 5  # the last modelled section


def _right_stops(progress: rules.Progress) -> list[int]:
    stops = [0]
    while (step := rules.step_right(stops[-1], progress)) != stops[-1]:
        stops.append(step)
    return stops


@pytest.mark.parametrize(("extra", "furthest"), [((), 1), (("--unlock-map",), LAST)])
def test_right_is_active_up_to_the_last_modelled_section_only_when_unlocked(
    game: Path, save_path: Path, monkeypatch, extra, furthest  # noqa: F811
) -> None:
    write_save(save_path, SaveData(lives=7, furthest_section=1), game)
    play = Play(monkeypatch, [None])
    assert play(game, *extra) == 0
    progress = play.maps[0][0]
    assert _right_stops(progress) == list(range(furthest + 1))
    assert progress.carried.lives == 7  # the equipment is read either way


def test_an_unlocked_run_that_finishes_sections_leaves_the_save_byte_identical(
    game: Path, save_path: Path, monkeypatch, capsys  # noqa: F811
) -> None:
    write_save(save_path, SaveData(lives=7, coins=9, furthest_section=1), game)
    before = save_path.read_bytes()
    play = Play(monkeypatch, [3, 4, None], ending="finish")
    assert play(game, "--unlock-map") == 0
    assert len(play.levels) == 2
    assert play.entered == [(7, 9), (7, 42)]  # carried in memory, as in a normal run
    assert [e.outcome.value for _p, e in play.maps] == ["start", "finished", "finished"]
    assert save_path.read_bytes() == before
    assert list(save_path.parent.iterdir()) == [save_path]
    assert "the save is not written" in capsys.readouterr().err
    assert "[DEBUG: unlock-map]" in play.windows[0].titles[-1]


def test_an_unlocked_run_without_a_save_is_a_new_game_and_creates_none(
    game: Path, save_path: Path, monkeypatch  # noqa: F811
) -> None:
    play = Play(monkeypatch, [LAST, None], ending="last", press=(200, "key"))
    assert play(game, "--unlock-map", "--no-end-dialog", "--seconds", "20") == 0
    assert play.entered == [(3, 0)]
    assert not save_path.parent.exists()


def test_an_unlocked_run_does_not_move_a_damaged_save_aside(
    game: Path, save_path: Path, monkeypatch, capsys  # noqa: F811
) -> None:
    save_path.parent.mkdir(parents=True)
    save_path.write_bytes(b"{ not json")
    assert Play(monkeypatch, [None])(game, "--unlock-map") == 0
    assert save_path.read_bytes() == b"{ not json"
    assert list(save_path.parent.iterdir()) == [save_path]
    assert "left as it is" in capsys.readouterr().err


def test_the_debug_options_apply_on_the_unlocked_map_instead_of_skipping_it(
    game: Path, save_path: Path, monkeypatch  # noqa: F811
) -> None:
    write_save(save_path, SaveData(furthest_section=1), game)  # no helmet in the save
    before = save_path.read_bytes()
    worn: list = []
    real = cli.run_slice

    def spy(*args, **kwargs):
        inner = kwargs["script"]

        def script(tick, state):
            worn.append((state.helmet, state.spare_helmet, state.weapon_counts[0]))
            return inner(tick, state)

        kwargs["script"] = script
        return real(*args, **kwargs)

    monkeypatch.setattr(cli, "run_slice", spy)
    play = Play(monkeypatch, [2, None], ending="finish")
    options = ("--debug-lives", "--debug-helmet", "--debug-spare", "--debug-weapons")
    assert play(game, "--unlock-map", *options) == 0
    assert len(play.maps) == 2 and play.levels[0]["debug"].lives
    assert worn[0] == (True, True, 99)  # the restored equipment does not undo them
    assert save_path.read_bytes() == before
    assert "[DEBUG: lives helmet spare weapons unlock-map]" in play.windows[0].titles[-1]


@pytest.mark.parametrize(
    "other",
    [("--authentic",), ("--new-game",), ("--section", "1"), ("--skip-entry",), ("--debug-input",)],
)
def test_unlock_map_is_refused_with(
    game: Path, save_path: Path, monkeypatch, capsys, other  # noqa: F811
) -> None:
    write_save(save_path, SaveData(coins=5), game)
    before = save_path.read_bytes()
    play = Play(monkeypatch)
    assert play(game, "--unlock-map", *other) == 2
    assert "cannot be combined with" in capsys.readouterr().err
    assert save_path.read_bytes() == before and not play.windows


def test_unlock_map_without_a_map_is_ignored_with_a_note(
    game: Path, save_path: Path, monkeypatch, capsys  # noqa: F811
) -> None:
    (game / "WORLDS" / "MAP.WLD").unlink()
    assert Play(monkeypatch)(game, "--unlock-map", "--seconds", "1") == 0
    assert "--unlock-map ignored" in capsys.readouterr().err
    assert not save_path.parent.exists()


def test_help_says_the_save_is_not_written(capsys) -> None:
    with pytest.raises(SystemExit):
        cli.build_parser().parse_args(["play", "--help"])
    text = " ".join(capsys.readouterr().out.split())
    assert "--unlock-map" in text and "never written" in text
    assert "save not written" in core.UNLOCK_MAP_LABEL


# -- launcher ----------------------------------------------------------------


def _settings(**changes) -> core.LauncherSettings:
    return core.LauncherSettings(game_dir="/g", **changes)


def test_the_launcher_setting_is_off_and_stored_only_when_on() -> None:
    off = core.LauncherSettings()
    assert off.unlock_map is False and "unlock_map" not in off.to_mapping()
    assert core.UNLOCK_MAP_FLAG not in core.play_argv(_settings())
    assert core.LauncherSettings(unlock_map=True).to_mapping()["unlock_map"] is True
    with pytest.raises(core.ConfigError, match="unlock_map"):
        core.LauncherSettings(unlock_map=1)


@pytest.mark.parametrize("lives", [False, True])
def test_play_passes_the_flag_and_play_keeps_the_map(lives: bool) -> None:
    argv = core.play_argv(_settings(unlock_map=True, debug_lives=lives))
    args = cli.build_parser().parse_args(argv[argv.index("play") :])
    assert args.unlock_map is True and args.debug_lives is lives
    assert cli._level_options(args) == []


@pytest.mark.parametrize(
    ("settings", "keywords"),
    [
        ({"modern": False}, {}),
        ({}, {"start_at_level": True}),
        ({}, {"new_game": True}),
    ],
)
def test_the_flag_is_dropped_where_play_would_refuse_it(settings, keywords) -> None:
    assert core.UNLOCK_MAP_FLAG not in core.play_argv(
        _settings(unlock_map=True, **settings), **keywords
    )


@pytest.mark.parametrize("lives", [False, True])
def test_the_report_says_what_play_will_do(lives: bool) -> None:
    text = core.build_report(
        core.LauncherSettings(unlock_map=True, debug_lives=lives),
        {},
        platform="linux",
        frozen=False,
        os_release_text="",
        finder=lambda name: None,
    ).format()
    assert "Play opens the unlocked level map, the save is not written" in text
    assert f"Debug: {'lives ' if lives else ''}unlock-map" in text
