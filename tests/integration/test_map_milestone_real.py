"""MAP-12: the save round trip of ``play`` over real sections (opt-in, game folder read-only).

``play`` runs as it ships, with the real map, levels and save code.  The save is a temporary
file, never the player's own.  Numbers only: nothing read from the game is stored.

**Glue, not play.**  The window is a stand-in that injects key presses, nothing is paced, and the
hero is *teleported* into every ``Exit`` zone and under every ``Finish`` lift (plane 10 of 2.1
entered directly, the hero pinned in 5.1 and the Airship set to its last hit point, a game over set
by hand).  It proves what is written, read back and shown, not that a section can be won.
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest

from lomax_modern import cli
from lomax_modern.engine import Input, entities
from lomax_modern.engine import mapscreen_loop as loop
from lomax_modern.engine.sequence import MODELLED_THROUGH
from lomax_modern.engine.state import CameraRig
from lomax_modern.input import SDLK_LEFT

GAME_DIR = os.environ.get("LOMAX_GAME_DIR")

pytestmark = [
    pytest.mark.realgame,
    pytest.mark.skipif(
        not GAME_DIR or not Path(GAME_DIR).is_dir(),
        reason="set LOMAX_GAME_DIR to a Lomax installation to run",
    ),
]

ENTER = frozenset({loop.SDLK_RETURN})
NONE: frozenset = frozenset()
#: section -> its last modelled sub-level
LAST_SUBLEVEL = {0: 2, 1: 2, 2: 1, 3: 2, 4: 0, 5: 1}
FIELDS = (
    "lives",
    "coins",
    "freed_lemmings",
    "helmet",
    "spare_helmet",
    "weapon_select",
    "weapon_counts",
)


def ending(section: int) -> dict:
    """Distinct values to finish ``section`` with, so every write is visible."""
    return {
        "lives": 5 + section,
        "coins": 11 + section,
        "freed_lemmings": 21 + section,
        "helmet": True,
        "spare_helmet": section % 2 == 1,
        "weapon_select": section % 6,
        "weapon_counts": [section + i for i in range(6)],
    }


SEED = {"version": 1, **ending(9), "lives": 1, "furthest_section": 5}


class _NoWait:
    def wait(self) -> None:
        pass

    def take_dropped(self) -> int:
        return 0


class Play:
    """One ``play`` session.  ``choices``: per map, a section to start or ``None`` to close.

    ``level``: what to do with each section entered: ``"finish"``, ``"game over"``, ``"close"``
    (the window button mid-section), ``"esc"`` (Esc, then confirm) or ``"debug"`` (finish section
    0 in a direct level start, then close).
    """

    def __init__(self, monkeypatch, choices, level=()) -> None:
        self.choices = list(choices)
        self.level = list(level)
        self.maps: list = []  # (progress, event)
        self.entered: list = []  # (section, carried values at the first tick)
        self.visited: list = []  # (section, sublevel)
        play = self
        now: dict = {}

        class Window:
            focus_events: tuple = ()
            last_key_events: tuple = ()
            close_requested = esc_pressed = False
            key_name = staticmethod(str)

            def __init__(self, source_size, surface_size, **_kwargs) -> None:
                self.source_size = tuple(source_size)
                self.layout = SimpleNamespace(scale=1)

            def set_source_size(self, size) -> None:
                self.source_size = tuple(size)

            def set_title(self, _title) -> None:
                pass

            def present(self, _frame) -> None:
                pass

            def close(self) -> None:
                pass

            def poll_input(self):
                self.close_requested = self.esc_pressed = False
                now["polls"] += 1
                n = now["polls"]
                assert n < 30000, f"play did not end ({now['mode']})"
                if now["mode"] == "map":
                    if now["want"] is None:
                        self.close_requested = True
                        return NONE, NONE, True
                    lefts = now["lefts"]
                    if n <= 200 * lefts and n % 200 == 1:
                        return NONE, frozenset({SDLK_LEFT}), False
                    return NONE, ENTER if n == 200 * lefts + 100 else NONE, False
                if now.get("asked"):
                    return NONE, ENTER, False  # yes, return to the map
                state = now.get("state")
                if state is None:
                    return NONE, NONE, False
                if now["do"] == "debug" and now["cursor"].section == 1:
                    self.close_requested = True  # the debug run is past a whole section
                    return NONE, NONE, True
                if now["do"] == "close" and n == 30:
                    self.close_requested = True
                    return NONE, NONE, True
                if now["do"] == "esc" and n == 30:
                    now["asked"] = self.esc_pressed = True
                    return NONE, NONE, True
                if state.level_over and n % 30 == 0:  # the End-of-demo dialog: any key
                    return NONE, ENTER, False
                return NONE, NONE, False

        real_map, real_slice = cli.run_map, cli.run_slice

        def run_map(window, assets, progress, event, **kwargs):
            play.maps.append((progress, event))
            want = play.choices.pop(0)
            start = loop.rules.initial_selection(progress, event, kwargs.get("modelled_through"))
            assert want is None or want <= start, (want, start)
            now.update(mode="map", polls=0, want=want, lefts=0 if want is None else start - want)
            result = real_map(window, assets, progress, event, **kwargs)
            if want is not None:
                assert (result.kind, result.section) == ("start", want)
            return result

        def run_slice(*args, **kwargs):
            cursor, inner = kwargs["cursor"], kwargs["script"]
            do = play.level.pop(0)
            now.update(mode="level", polls=0, do=do, asked=False, state=None, cursor=cursor)
            done: set = set()

            def script(tick, state):
                inner(tick, state)  # poll the window as the keyboard does
                now["state"] = state
                if tick == 0:
                    values = {f: getattr(state, f) for f in FIELDS}
                    values["weapon_counts"] = list(values["weapon_counts"])
                    play.entered.append((cursor.section, values))
                key = (cursor.section, cursor.sublevel)
                if not play.visited or play.visited[-1] != key:
                    play.visited.append(key)
                return _glue(state, cursor, do, done)

            return real_slice(*args, **{**kwargs, "script": script})

        monkeypatch.setattr(cli, "Window", Window)
        monkeypatch.setattr(cli, "run_map", run_map)
        monkeypatch.setattr(cli, "run_slice", run_slice)
        monkeypatch.setattr(cli, "_pacer_for", lambda _scale: _NoWait())
        monkeypatch.setattr(loop, "FramePacer", _NoWait)

    def run(self, *extra: str) -> int:
        args = ["play", GAME_DIR or "", "--no-title", "--no-sound", "--no-music", *extra]
        return cli.main(args)


def _ready(state) -> bool:
    entry = state.entry
    return entry is None or not (entry.holding or entry.walk_in or entry.lock > 0)


def _glue(state, cursor, do: str, done: set) -> Input:
    """The teleport glue of ``test_levels_range_verify_real`` (LV-33), after the entry."""
    idle = Input()
    if not _ready(state):
        return idle
    key = (cursor.section, cursor.sublevel)
    p = state.player
    if do in ("close", "esc", "game over"):
        if "changed" not in done:
            done.add("changed")
            state.coins += 7  # something a wrong write would show
            if do == "game over":
                state.lives, state.game_over = 0, True
        return idle
    if key[1] == LAST_SUBLEVEL[key[0]] and "values" not in done:
        done.add("values")
        for name, value in ending(key[0]).items():
            setattr(state, name, list(value) if name == "weapon_counts" else value)
    if key == (2, 1) and "plane" not in done:
        done.add("plane")
        state.enter_plane(10)  # glue: skip the nine chained rooms
        return idle
    if key == (5, 1):
        air = state.entities.airship
        if not state.entities.finale.scrolling:
            return Input(right=True)
        p.x, p.y = state.camera.cam_x + 100 - p.width / 2, 224 - p.height
        p.vx, p.vy, p.on_ground = 0.0, 0.0, True
        state.hurt_timer = 5
        if "hit" not in done and air is not None and air.spawned and air.form == 0 and air.timer > 30:
            done.add("hit")
            state.airship_hits = 1
            air.hit_pending = True
        return idle
    if state.has_next and state.exit_run is None and state.entities.exits and not state.complete:
        p.on_ground, p.x = True, state.level.width_px - 20 - p.width / 2
        p.y = state.entities.exits[0].y_px - p.height
    elif state.entities.finishes and not state.entities.finishes[0].launched:
        lift = state.entities.finishes[0]
        floor = state.level.floor_at(lift.x, lift.y + 8, 200)
        assert floor is not None, "no floor under the lift"
        p.x, p.y = lift.x - p.width / 2.0, floor[0] - p.height
        p.vx = p.vy = 0.0
        p.on_ground = True
        state.hurt_timer = 0
        state.camera = CameraRig.snap(state.level, p, state.view_w)
        return Input(up=True)
    return idle


@pytest.fixture
def save_path(tmp_path: Path, monkeypatch) -> Path:
    path = tmp_path / "data" / "save.json"
    monkeypatch.setattr(cli, "default_save_path", lambda: path)
    return path


def _seed(path: Path) -> bytes:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(SEED) + "\n", encoding="utf-8")
    return path.read_bytes()


def _saved(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _values(mapping: dict) -> dict:
    return {f: mapping[f] for f in FIELDS}


def _carried(progress) -> dict:
    values = {f: getattr(progress.carried, f) for f in FIELDS}
    values["weapon_counts"] = list(values["weapon_counts"])
    return values


def test_every_section_finished_then_a_restart_shows_the_save(save_path, monkeypatch) -> None:
    assert MODELLED_THROUGH == (5, 1), "a new cap: extend LAST_SUBLEVEL and the checklist"
    first = Play(monkeypatch, choices=[0, 1, 2, 3, 4, 5, None], level=["finish"] * 6)
    assert first.run() == 0
    assert first.visited == [(s, m) for s, last in LAST_SUBLEVEL.items() for m in range(last + 1)]
    # each section is entered with what the one before it was finished with
    assert [v for _s, v in first.entered[1:]] == [ending(s) for s in range(5)]
    assert [p.furthest for p, _e in first.maps] == [0, 1, 2, 3, 4, 5, 5]
    saved = _saved(save_path)
    assert _values(saved) == ending(5) and saved["furthest_section"] == 5
    print(f"saved after section 5: {saved}")

    monkeypatch.undo()
    monkeypatch.setattr(cli, "default_save_path", lambda: save_path)
    again = Play(monkeypatch, choices=[5, None], level=["close"])
    written = save_path.read_bytes()
    assert again.run() == 0
    progress, event = again.maps[0]
    assert event.outcome is loop.rules.Outcome.START
    assert progress.furthest == 5 and _carried(progress) == ending(5)
    assert loop.rules.initial_selection(progress, event) == 5
    assert again.entered == [(5, ending(5))]
    assert save_path.read_bytes() == written


def test_a_replay_of_section_0_overwrites_the_state_and_keeps_the_mark(
    save_path, monkeypatch
) -> None:
    _seed(save_path)
    play = Play(monkeypatch, choices=[0, None], level=["finish"])
    assert play.run() == 0
    assert play.entered == [(0, _values(SEED))]  # Q6: the current equipment
    saved = _saved(save_path)
    assert _values(saved) == ending(0) and saved["furthest_section"] == 5


def test_game_over_writes_nothing_and_restarts_with_topped_up_lives(
    save_path, monkeypatch
) -> None:
    before = _seed(save_path)
    play = Play(monkeypatch, choices=[0, 0, None], level=["game over", "close"])
    assert play.run() == 0
    assert play.maps[1][1].outcome is loop.rules.Outcome.LOST
    lives = [values["lives"] for _s, values in play.entered]
    assert lives == [SEED["lives"], entities.STARTING_LIVES]
    assert save_path.read_bytes() == before


@pytest.mark.parametrize("how", ["close", "esc"])
def test_leaving_in_mid_section_writes_nothing(save_path, monkeypatch, how) -> None:
    before = _seed(save_path)
    choices = [0] if how == "close" else [0, None]
    play = Play(monkeypatch, choices=choices, level=[how])
    assert play.run() == 0
    assert not play.choices  # close leaves at once; a confirmed Esc goes back to the map
    assert save_path.read_bytes() == before


@pytest.mark.parametrize(
    "options",
    [
        ("--section", "0"),
        ("--section", "0", "--skip-entry"),
        ("--debug-lives",),
        ("--debug-weapons", "--debug-helmet", "--debug-spare"),
    ],
)
def test_the_debug_override_leaves_the_save_byte_identical(
    save_path, monkeypatch, capsys, options
) -> None:
    before = _seed(save_path)

    def never(*_args, **_kwargs):
        raise AssertionError("a debug run must not touch the save")

    monkeypatch.setattr(cli.SaveSession, "load", never)
    monkeypatch.setattr(cli, "reset_save", never)
    play = Play(monkeypatch, choices=[], level=["debug"])
    assert play.run(*options) == 0
    assert not play.maps and "map: open" not in capsys.readouterr().out
    # a whole section was finished, lift and hand-over included
    assert play.visited == [(0, 0), (0, 1), (0, 2), (1, 0)]
    assert save_path.read_bytes() == before


def test_new_game_resets_the_save(save_path, monkeypatch) -> None:
    _seed(save_path)
    play = Play(monkeypatch, choices=[None])
    assert play.run("--new-game") == 0
    progress = play.maps[0][0]
    assert progress.furthest == 0 and progress.carried == loop.rules.CarriedState()
    assert _saved(save_path)["furthest_section"] == 0


def test_a_damaged_save_gives_one_notice_and_a_new_game(save_path, monkeypatch, capsys) -> None:
    save_path.parent.mkdir(parents=True)
    save_path.write_bytes(b"{not a save")
    play = Play(monkeypatch, choices=[None])
    assert play.run() == 0
    assert play.maps[0][0] == loop.rules.Progress()
    notices = [line for line in capsys.readouterr().err.splitlines() if line.startswith("save:")]
    assert len(notices) == 1 and "damaged" in notices[0]
    assert save_path.with_name("save.json.bad-1").read_bytes() == b"{not a save"
    assert not save_path.exists()
