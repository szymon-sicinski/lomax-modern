"""MAP-09: ``play`` opens the map, plays the chosen section and saves; the debug override does not.

Synthetic install, fake window, scripted map (no SDL, no game bytes).  The levels run through the
real ``run_slice`` and the real save session.
"""

from __future__ import annotations

import re
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from lomax_modern import cli
from lomax_modern.cli import main
from lomax_modern.end_dialog import END_HOLD_TICKS
from lomax_modern.engine import mapscreen_loop as loop
from lomax_modern.save import SaveData, load_save, write_save
from tests.fixtures.install import build_install
from tests.fixtures.pe import DEFAULT_ROWS, Row, build_exe
from tests.fixtures.synth import multi_plane_world
from tests.unit.test_cli_play import _FakeWindow

NAMES = ("MEDIEVAL.WLD", "VILLAGE.WLD", "PLAIN.WLD") + tuple(f"{c}.WLD" for c in "DEFGHIJ")
KEY = frozenset({0x0D})
NONE = frozenset()


@pytest.fixture
def game(tmp_path: Path) -> Path:
    root = build_install(tmp_path / "game", worlds=("MEDIEVAL", "VILLAGE", "PLAIN"))
    for name in ("MEDIEVAL", "VILLAGE", "PLAIN"):
        (root / "WORLDS" / f"{name}.WLD").write_bytes(multi_plane_world([[3], [0, 3, 1, 2], [], [1]]))
    (root / "WORLDS" / "MAP.WLD").write_bytes(b"not read: the map is scripted")
    rows = list(DEFAULT_ROWS)
    # sections 0..5 all resolve to MEDIEVAL planes 0..3; only 5 has a sub-level 1 (the 5.1 cap)
    rows[:6] = [Row(0b1111, 1, 0, (0b1111,))] * 5 + [Row(0b1111, 1, 0, (0b1111, 0b1111))]
    build_exe(rows=tuple(rows), names=NAMES, write_to=root / "LOMAX.EXE")
    return root


def snapshot(state) -> str:
    """Every field of ``state`` but the level and object addresses."""
    fields = {k: v for k, v in vars(state).items() if k != "level"}
    return re.sub(r" at 0x[0-9a-f]+", "", repr(fields))


@pytest.fixture
def save_path(tmp_path: Path, monkeypatch) -> Path:
    path = tmp_path / "data" / "save.json"
    monkeypatch.setattr(cli, "default_save_path", lambda: path)
    return path


class Play:
    """Scripted map choices and keyboard around the real ``play``.

    ``choices``: one section (or ``None`` = close) per map.  ``ending``: what happens to the
    level at tick 5: ``"finish"``, ``"last"`` (a Finish with no next section), ``"game over"``.
    ``press``: ``(poll, "key" | "esc" | "close" | "repeat")``, or a dict of them, for the
    level's own polls.
    ``dialog``: one per poll while the Esc question is open: ``"yes"``, ``"no"``, ``"esc"``,
    ``"close"``, ``"repeat"`` (a held Esc), ``"p"``, ``"blur"`` or ``None``.
    """

    def __init__(
        self, monkeypatch, choices=(), ending=None, press=None, dialog=(), bonus=False
    ) -> None:
        self.choices = list(choices)
        self.dialog = list(dialog)
        self.questions: list = []
        self.states: list = []  # one snapshot per level tick
        self.maps: list = []  # (progress, event)
        self.levels: list[dict] = []  # run_slice keywords
        self.entered: list = []  # (lives, coins) at each level's first tick
        self.windows: list = []
        play = self
        presses = dict([press] if isinstance(press, tuple) else press or {})
        holder: dict = {"polls": 0}

        class Window(_FakeWindow):
            key_name = staticmethod(str)
            last_key_events: tuple = ()

            close_requested = esc_pressed = False
            focus_events: tuple = ()

            def __init__(self, *args, **kwargs):
                super().__init__(*args, **kwargs)
                play.windows.append(self)

            def set_source_size(self, size):
                self.source_size = tuple(size)

            def poll_input(self):
                self.poll_count += 1
                self.close_requested = self.esc_pressed = False
                if holder.get("asking"):
                    step = play.dialog.pop(0)
                    self.close_requested = step == "close"
                    self.esc_pressed = step == "esc"
                    self.focus_events = (False,) if step == "blur" else ()
                    keys = {"yes": KEY, "no": frozenset({ord("n")}), "p": frozenset({0x70})}.get(
                        step, NONE
                    )
                    return NONE, keys, step in ("esc", "close", "repeat")
                holder["polls"] += 1
                assert self.poll_count < 1500, "play did not end"
                if ending and holder["polls"] == 5 and "state" in holder:
                    state = holder["state"]
                    if ending == "game over":
                        state.lives, state.game_over = 0, True
                    else:
                        state.coins = 42
                        state.bonus_flag = bonus  # BON-B5a: a bonus is waiting at the Finish
                        state.complete = state.section_end = True
                        if ending == "last":
                            state.has_next = state.has_next_section = False
                kind = presses.get(holder["polls"])
                if kind == "key":
                    return NONE, KEY, False
                if kind is not None:
                    self.close_requested = kind == "close"
                    self.esc_pressed = kind == "esc"
                    return NONE, NONE, True
                return NONE, NONE, False

        real = cli.run_slice

        def run_slice(*args, **kwargs):
            play.levels.append(kwargs)
            holder["polls"] = 0
            holder.pop("state", None)
            inner = kwargs["script"]

            def script(tick, state):
                play.states.append(snapshot(state))
                if tick == 0:
                    play.entered.append((state.lives, state.coins))
                holder["state"] = state
                return inner(tick, state)

            kwargs["script"] = script
            return real(*args, **kwargs)

        def run_map(window, assets, progress, event, **kwargs):
            play.maps.append((progress, event))
            section = play.choices.pop(0)
            if section is None:
                return SimpleNamespace(kind="quit", section=None)
            return SimpleNamespace(kind="start", section=section)

        real_ask = cli.ask

        def ask(window, frame, question, *args, **kwargs):
            play.questions.append(question)
            holder["asking"] = True
            try:
                return real_ask(window, frame, question, *args, **kwargs)
            finally:
                holder["asking"] = False

        glyph = SimpleNamespace(dx=0, dy=4, width=1, height=1, indices=(1,), palette_slot=6)
        art = SimpleNamespace(
            font=((glyph,),) * 46, palettes=(SimpleNamespace(words=(0, 1)),) * 7
        )
        monkeypatch.setattr(cli, "ask", ask)
        monkeypatch.setattr(cli, "Window", Window)
        monkeypatch.setattr(cli, "run_slice", run_slice)
        monkeypatch.setattr(cli, "run_map", run_map)
        monkeypatch.setattr(cli, "load_map_assets", lambda root, view_w: SimpleNamespace(art=art))
        monkeypatch.setattr(time, "sleep", lambda *_: None)

    def __call__(self, game: Path, *extra: str) -> int:
        return main(["play", str(game), "--no-sound", "--no-music", *extra])


@pytest.mark.parametrize("extra", [(), ("--authentic",), ("--modern",)])
def test_without_a_level_option_play_opens_the_map(
    game, save_path, monkeypatch, capsys, extra
) -> None:
    play = Play(monkeypatch, [None])
    assert play(game, *extra) == 0
    assert len(play.maps) == 1 and not play.levels
    assert "map: open, sections 0..0 unlocked" in capsys.readouterr().out
    assert play.windows[0].closed and not save_path.exists()


@pytest.mark.parametrize(
    "extra",
    [
        ("--section", "1"),
        ("--section", "1", "--sublevel", "0"),
        ("--world", "MEDIEVAL"),
        ("--playfield", "0"),
        ("--modelled-through", "5.1"),
        ("--skip-entry",),
        ("--debug-lives",),
        ("--debug-input",),
    ],
)
def test_a_level_option_skips_the_map_and_never_touches_the_save(
    game, save_path, monkeypatch, extra
) -> None:
    write_save(save_path, SaveData(lives=7, furthest_section=2), game)
    before = save_path.read_bytes()
    play = Play(monkeypatch, ending="finish", press=(60, "close"))
    assert play(game, *extra) == 0
    assert not play.maps and len(play.levels) == 1
    assert "save_session" not in play.levels[0]
    assert play.entered[0] == (3, 0)  # a fresh state, not the saved one
    assert save_path.read_bytes() == before


def test_a_finish_saves_and_returns_to_the_map_on_the_next_section(
    game, save_path, monkeypatch
) -> None:
    write_save(save_path, SaveData(lives=7, furthest_section=1), game)
    play = Play(monkeypatch, [1, 2, None], ending="finish")
    assert play(game) == 0
    assert play.entered == [(7, 0), (7, 42)]  # the second section starts with what was saved
    assert [(e.outcome.value, e.section) for _p, e in play.maps] == [
        ("start", None),
        ("finished", 1),
        ("finished", 2),
    ]
    data, notice = load_save(save_path, game)
    assert notice is None and (data.coins, data.furthest_section) == (42, 3)


def test_game_over_writes_nothing_and_restarts_with_lives_topped_up(
    game, save_path, monkeypatch, capsys
) -> None:
    write_save(save_path, SaveData(lives=1, coins=9), game)
    before = save_path.read_bytes()
    play = Play(monkeypatch, [0, 0, None], ending="game over")
    assert play(game) == 0
    assert [e.outcome.value for _p, e in play.maps] == ["start", "lost", "lost"]
    assert play.entered == [(1, 9), (3, 9)]
    assert save_path.read_bytes() == before
    assert "game over: to the map" in capsys.readouterr().out


def test_close_quits_at_once_from_a_level_and_saves_nothing(
    game, save_path, monkeypatch
) -> None:
    play = Play(monkeypatch, [0], press=(10, "close"))
    assert play(game) == 0
    assert len(play.maps) == 1 and len(play.levels) == 1 and not play.questions
    assert not save_path.exists()


def test_esc_then_confirm_returns_to_the_map_and_writes_nothing(
    game, save_path, monkeypatch
) -> None:
    write_save(save_path, SaveData(lives=7, coins=9, furthest_section=2), game)
    before = save_path.read_bytes()
    dialog = [None, "repeat", "yes"]
    play = Play(monkeypatch, [1, None], press=(10, "esc"), dialog=dialog)
    assert play(game) == 0
    assert play.questions == ["RETURN TO THE MAP?"] and not play.dialog
    assert [(e.outcome.value, e.section) for _p, e in play.maps] == [
        ("start", None),
        ("left", 1),
    ]
    assert len(play.states) == 10  # no tick ran after the Esc tick
    assert save_path.read_bytes() == before


@pytest.mark.parametrize("cancel", ["no", "esc"])
def test_esc_then_cancel_leaves_the_level_as_it_was_tick_for_tick(
    game, save_path, monkeypatch, cancel
) -> None:
    plain = Play(monkeypatch, [0], press=(60, "close"))
    assert plain(game) == 0
    monkeypatch.undo()
    monkeypatch.setattr(cli, "default_save_path", lambda: save_path)
    dialog = [None] * 5 + [cancel]
    asked = Play(monkeypatch, [0], press={10: "esc", 60: "close"}, dialog=dialog)
    assert asked(game) == 0
    assert asked.questions == ["RETURN TO THE MAP?"] and not asked.dialog
    assert len(plain.states) == 60 and len(set(plain.states)) == 60  # each tick shows
    assert asked.states == plain.states
    assert not save_path.exists()


def test_close_in_the_dialog_quits_the_game(game, save_path, monkeypatch) -> None:
    play = Play(monkeypatch, [0], press=(10, "esc"), dialog=["close"])
    assert play(game) == 0
    assert len(play.maps) == 1 and len(play.levels) == 1
    assert not save_path.exists()


def test_the_repeat_of_a_held_esc_neither_asks_nor_quits(game, save_path, monkeypatch) -> None:
    play = Play(monkeypatch, [0], press={10: "repeat", 20: "close"})
    assert play(game) == 0
    assert len(play.states) == 20 and not play.questions


def test_focus_and_p_still_reach_the_music_while_the_question_is_open(
    game, save_path, monkeypatch
) -> None:
    calls: list = []
    director = SimpleNamespace(
        build=lambda level: None,
        update=lambda state: None,
        set_focus=lambda focused: calls.append(focused),
        toggle_pause=lambda: calls.append("p"),
    )
    monkeypatch.setattr(cli, "_open_play_audio", lambda args, root: (None, director, lambda: None))
    play = Play(monkeypatch, [0, None], press=(10, "esc"), dialog=["p", "blur", "yes"])
    assert play(game) == 0
    assert calls == ["p", False]


@pytest.mark.parametrize("extra", [("--section", "0"), ("--skip-entry",)])
def test_a_direct_level_start_quits_on_esc_without_asking(
    game, save_path, monkeypatch, extra
) -> None:
    play = Play(monkeypatch, press=(10, "esc"))
    assert play(game, *extra) == 0
    assert len(play.states) == 10 and not play.questions


# no dialog script: a question here would fail on the empty list
@pytest.mark.parametrize(("key", "maps"), [("key", 2), ("esc", 2), ("close", 1)])
def test_the_last_section_shows_the_end_dialog_then_the_map(
    game, save_path, monkeypatch, capsys, key, maps
) -> None:
    play = Play(monkeypatch, [0, None], ending="last", press=(5 + END_HOLD_TICKS + 5, key))
    assert play(game) == 0
    assert "demo end: level complete" in capsys.readouterr().out
    assert len(play.maps) == maps
    assert load_save(save_path, game)[0].coins == 42


def test_without_the_dialog_esc_after_the_end_leads_to_the_map(
    game, save_path, monkeypatch, capsys
) -> None:
    play = Play(monkeypatch, [0, None], ending="last", press=(40, "esc"))
    assert play(game, "--no-end-dialog") == 0
    assert len(play.maps) == 2
    assert "level complete: press Esc for the map" in capsys.readouterr().out


def test_new_game_resets_the_save_before_the_map(game, save_path, monkeypatch, capsys) -> None:
    write_save(save_path, SaveData(lives=9, coins=5, furthest_section=4), game)
    play = Play(monkeypatch, [None])
    assert play(game, "--new-game") == 0
    assert play.maps[0][0].furthest == 0
    assert load_save(save_path, game) == (SaveData(), None)
    assert "new game: the save was reset" in capsys.readouterr().out


def test_new_game_with_a_level_option_is_refused(game, save_path, monkeypatch, capsys) -> None:
    write_save(save_path, SaveData(coins=5), game)
    before = save_path.read_bytes()
    play = Play(monkeypatch)
    assert play(game, "--new-game", "--section", "1") == 2
    assert "--new-game cannot be combined with --section" in capsys.readouterr().err
    assert save_path.read_bytes() == before and not play.windows


def test_new_game_without_a_map_is_refused(game, save_path, monkeypatch, capsys) -> None:
    (game / "WORLDS" / "MAP.WLD").unlink()
    write_save(save_path, SaveData(coins=5), game)
    before = save_path.read_bytes()
    assert Play(monkeypatch)(game, "--new-game") == 1
    assert "the save was not reset" in capsys.readouterr().err
    assert save_path.read_bytes() == before


def test_without_map_wld_the_first_level_starts_and_the_save_is_not_used(
    game, save_path, monkeypatch, capsys
) -> None:
    (game / "WORLDS" / "MAP.WLD").unlink()
    play = Play(monkeypatch)
    assert play(game, "--seconds", "1") == 0
    assert not play.maps and len(play.levels) == 1 and not save_path.exists()
    assert "note: no level map (MAP.WLD not found)" in capsys.readouterr().out


def test_a_damaged_save_starts_a_new_game_with_one_notice(
    game, save_path, monkeypatch, capsys
) -> None:
    save_path.parent.mkdir(parents=True)
    save_path.write_text("{ not json", encoding="utf-8")
    play = Play(monkeypatch, [None])
    assert play(game) == 0
    err = capsys.readouterr().err
    assert err.count("save: Save file") == 1 and "starting a new game" in err
    assert play.maps[0][0].furthest == 0


def test_a_mark_beyond_the_modelled_sections_leaves_the_file_alone(
    game, save_path, monkeypatch
) -> None:
    write_save(save_path, SaveData(furthest_section=12), game)
    before = save_path.read_bytes()
    play = Play(monkeypatch, [None])
    assert play(game) == 0
    assert play.maps[0][0].furthest == 5
    assert save_path.read_bytes() == before


def test_a_failed_write_is_reported_and_the_map_still_follows(
    game, save_path, monkeypatch, capsys
) -> None:
    save_path.parent.write_text("a file where the folder should be", encoding="utf-8")
    play = Play(monkeypatch, [0, None], ending="finish")
    assert play(game) == 0
    assert "cannot write the save" in capsys.readouterr().err
    assert play.maps[1][0].furthest == 1


def test_seconds_caps_the_map_and_ends_the_run(game, save_path, monkeypatch, capsys) -> None:
    play = Play(monkeypatch)
    monkeypatch.setattr(cli, "run_map", loop.run_map)  # the real loop, nothing drawn
    monkeypatch.setattr(loop, "draw_map", lambda *args: None)
    assets = loop.MapAssets(SimpleNamespace(nodes=((0, 0),) * 6, view_w=320), None, None)
    monkeypatch.setattr(cli, "load_map_assets", lambda root, view_w: assets)
    assert play(game, "--seconds", "2") == 0
    assert len(play.windows[0].presented) == 120
    assert "play: 120 frames" in capsys.readouterr().out


def test_help_documents_the_map_and_the_debug_override(capsys) -> None:
    with pytest.raises(SystemExit):
        cli.build_parser().parse_args(["play", "--help"])
    text = " ".join(capsys.readouterr().out.split())
    assert "Opens the level map" in text
    assert "Debug override:" in text and "never reads or writes the save" in text
    assert "--new-game" in text


def test_a_replay_of_the_last_section_gets_its_own_dialog(game, save_path, monkeypatch) -> None:
    drawn: list = []
    real = cli.draw_end_dialog
    monkeypatch.setattr(cli, "draw_end_dialog", lambda frame: drawn.append(1) or real(frame))
    play = Play(monkeypatch, [0, 0, None], ending="last", press=(5 + END_HOLD_TICKS + 5, "key"))
    assert play(game) == 0
    assert len(play.maps) == 3 and len(drawn) == 2
