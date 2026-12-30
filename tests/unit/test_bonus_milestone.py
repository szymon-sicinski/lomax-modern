"""BON-B7: the whole bonus flow through ``play``, six times over (synthetic install, no SDL).

Six times: the map starts section 0, 50 lemmings are freed by the engine's own kill routine, the
hero takes the real ``Finish`` lift, the bonus level runs until its own ``Timer`` ends it, and the
map comes back.  Both saves are read from the file each time.  The glue is the freed enemies (made
by the test), the hero put under the lift, the scripted map and window, and one coin added inside
the bonus so that the second save differs from the first.
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from lomax_modern import cli
from lomax_modern.engine import Input, bonus_play
from lomax_modern.engine.entities import Henchlemming
from lomax_modern.engine.hits import kill_enemy
from lomax_modern.engine.state import CameraRig
from lomax_modern.save import load_save
from tests.fixtures.pe import DEFAULT_ROWS, Row, build_exe
from tests.fixtures.timer import LIFT_X, LIFT_Y, timer_world
from tests.unit.test_cli_play import _FakeWindow
from tests.unit.test_cli_play_map import NAMES, game, save_path  # noqa: F401

NONE: frozenset = frozenset()


def _install(game: Path, tmp_path: Path) -> None:  # noqa: F811
    """Section 0 = one level with a ``Finish``; section 21 = five sub-levels with a 1 s clock."""
    rows = list(DEFAULT_ROWS)
    rows[:6] = [Row(1, 1, 0, (1,))] * 5 + [Row(1, 1, 0, (1, 1))]
    rows[21] = Row(1, 1, 2, (1,) * 5)
    build_exe(rows=tuple(rows), names=NAMES, write_to=game / "LOMAX.EXE")
    for name, options in (("MEDIEVAL", {"p1": None, "lift": True}), ("PLAIN", {"p1": 1})):
        (tmp_path / name).mkdir()
        world = timer_world(tmp_path / name, **options)
        (game / "WORLDS" / f"{name}.WLD").write_bytes(world.read_bytes())


def test_six_sections_earn_six_bonuses_with_both_saves_and_the_cursor_wraps(
    game, save_path, tmp_path, monkeypatch, capsys  # noqa: F811
) -> None:
    _install(game, tmp_path)
    maps: list = []  # (outcome, section, furthest, the saved data when the map opens)
    earned: list = []  # (counter, flag) after the 49th and after the 50th, per section
    bonuses: list = []  # per bonus: the saved data at its start, then its end
    choices = [0] * 6 + [None]

    def saved():
        return load_save(save_path, game)[0] if save_path.exists() else None

    class Window(_FakeWindow):
        key_name = staticmethod(str)
        last_key_events: tuple = ()
        focus_events: tuple = ()
        close_requested = esc_pressed = False

        def set_source_size(self, size):
            self.source_size = tuple(size)

        def poll_input(self):
            self.poll_count += 1
            assert self.poll_count < 12000, "play did not end"
            return NONE, NONE, False

    def run_map(window, assets, progress, event, **kwargs):
        maps.append((event.outcome.value, event.section, progress.furthest, saved()))
        section = choices.pop(0)
        return SimpleNamespace(kind="quit" if section is None else "start", section=section)

    real_section, real_bonus = cli.run_slice, bonus_play.run_slice

    def run_section(*args, **kwargs):
        inner = kwargs["script"]
        freed = 0
        under_lift = False

        def script(tick, state):
            nonlocal freed, under_lift
            inner(tick, state)
            if freed < 50:
                enemy = Henchlemming(freed, 400, 544, 0, spawned=True, x=400, y=544)
                kill_enemy(state, enemy, "helmet")
                freed += 1
                if freed >= 49:
                    earned.append((state.freed_lemmings, state.bonus_flag))
                return Input()
            entry = state.entry
            if entry is not None and (entry.holding or entry.walk_in or entry.lock > 0):
                return Input()
            if not under_lift:
                under_lift = True
                p = state.player
                p.x, p.y = LIFT_X - p.width / 2, float(LIFT_Y + 102 - p.height)
                p.vx = p.vy = 0.0
                p.on_ground = True
                state.camera = CameraRig.snap(state.level, p, state.view_w)
            return Input(up=True)

        return real_section(*args, **{**kwargs, "script": script})

    def run_bonus(*args, **kwargs):
        inner = kwargs["script"]
        seen: dict = {"save_1": saved()}
        bonuses.append(seen)

        def script(tick, state):
            inner(tick, state)
            seen["in_bonus"] = state.in_bonus
            seen["timed_out"] = state.timed_out
            if tick == 5:
                state.coins += 1
            return Input()

        return real_bonus(*args, **{**kwargs, "script": script})

    art_glyph = SimpleNamespace(dx=0, dy=4, width=1, height=1, indices=(1,), palette_slot=6)
    art = SimpleNamespace(
        font=((art_glyph,),) * 46, palettes=(SimpleNamespace(words=(0, 1)),) * 7
    )
    monkeypatch.setattr(cli, "Window", Window)
    monkeypatch.setattr(cli, "run_map", run_map)
    monkeypatch.setattr(cli, "load_map_assets", lambda root, view_w: SimpleNamespace(art=art))
    monkeypatch.setattr(cli, "run_slice", run_section)
    monkeypatch.setattr(bonus_play, "run_slice", run_bonus)
    monkeypatch.setattr(
        cli, "_pacer_for", lambda _scale: SimpleNamespace(wait=lambda: None, take_dropped=lambda: 0)
    )

    assert cli.main(["play", str(game), "--no-sound", "--no-music"]) == 0

    out = capsys.readouterr().out
    played = [int(line.split("sub-level ")[1][0]) for line in out.splitlines()
              if line.startswith("level: section 21 ")]
    assert played == [0, 1, 2, 3, 4, 0]  # five in order, then the first again
    assert earned == [(49, False), (0, True)] * 6
    assert len(bonuses) == 6 and not choices

    # map -> section -> bonus -> map, the map on the section the Finish unlocked
    assert [m[:3] for m in maps] == [("start", None, 0)] + [("finished", 0, 1)] * 6
    for n, seen in enumerate(bonuses):
        first, second = seen["save_1"], maps[n + 1][3]
        assert seen["in_bonus"] and seen["timed_out"]  # its own clock ended it
        cursor = (n + 1) % 5  # save #1 already counts this bonus as taken
        assert (first.bonus_cursor, second.bonus_cursor) == (cursor, cursor)
        assert first.furthest_section == second.furthest_section == 1
        assert first.freed_lemmings == second.freed_lemmings == 0
        assert second.coins == first.coins + 1  # save #2 holds what came out
        if n:
            assert first.coins == maps[n][3].coins  # carried through the next section
    assert saved() == maps[-1][3]
