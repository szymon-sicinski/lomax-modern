"""S0-02: the ``Exit`` advances 0.0 -> 0.1 -> 0.2 (file-formats §2.38).

Synthetic worlds only.  Every expected number is a known answer of §2.38.i / §2.38.c, not a value
read back from the code under test.
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from lomax_modern import music
from lomax_modern.engine import Input, load_level, new_game_state
from lomax_modern.engine import run as run_mod
from lomax_modern.engine.entities import Revive
from lomax_modern.engine.entry import (
    apply_exit_fade,
    draw_banner,
    respawn_standing,
)
from lomax_modern.engine.run import run_slice
from lomax_modern.engine.sequence import (
    EXIT_RUN_TICKS,
    LevelCursor,
    begin_walk_in,
    build_next_state,
    carry_across_exit,
)
from lomax_modern.engine.sound import (
    LOOP_HELMET,
    SND_JINGLE_LEVELEND,
    SND_LETSGO,
    STOP_LOOP,
)
from lomax_modern.engine.state import new_game_state as fresh_state
from lomax_modern.exe_tables import SectionEntry, SectionTable
from lomax_modern.renderer import Framebuffer
from tests.fixtures.synth import (
    anim_frames_payload,
    build_container,
    cell_payload,
    gnmy_entries_payload,
    head_payload,
    map_payload,
    nmy_records_payload,
    ttab_payload,
)
from tests.unit.test_music_levels import DiscFake, _disc

W, H, FLOOR_ROW = 80, 40, 29
IDLE = Input()


def _world(
    tmp_path: Path,
    name: str,
    start_x: int,
    *,
    exit_: bool = False,
    music_p1: int | None = None,
    music_flags: int = 0x4000,
    floor_row: int = FLOOR_ROW,
) -> Path:
    """One plane, a flat floor; ``Start`` at (start_x, 407), an ``Exit`` near the right edge."""
    cells = [(0, 0xC0 if row == floor_row else 0) for row in range(H) for _ in range(W)]
    records = [("Start", 0x10, [])]
    entries = [(0, start_x, 407, 0x4000, (1,), None)]
    if exit_:
        records.append(("Exit", 0, []))
        entries.append((1, 1200, 480, 0, (), None))
    if music_p1 is not None:
        records.append(("Music", 0x10, []))
        entries.append((len(records) - 1, 40, 40, music_flags, (music_p1,), None))
    chunks = [
        ("WRLD", b"PS-X" + b"\0" * 4),
        ("NMY", nmy_records_payload(records)),
        ("PARA", b"\0" * 8),
        ("HEAD", head_payload(W * 2, H * 2)),
        ("TTAB", ttab_payload([[0] * 8])),
        ("MAP", map_payload(W * 2, H * 2, cells=cells)),
        (
            "GNMY",
            gnmy_entries_payload(
                entries, trailer=len(gnmy_entries_payload(entries, trailer=0)) % 4
            ),
        ),
        ("MACR", b"\0" * 8),
        ("PAGE", b"\0" * 8),
        ("CELL", cell_payload([bytes(64)])),
        ("ANIM", anim_frames_payload(0, (bytes([5]) * 16,), width=4, height=4)),
        ("END", b""),
    ]
    path = tmp_path / name
    path.write_bytes(build_container(chunks, endian=">"))
    return path


def _exit_state(tmp_path: Path, **kw):
    state = new_game_state(load_level(_world(tmp_path, "A.WLD", 98, exit_=True, **kw)))
    state.has_next = True
    exit_ = state.entities.exits[0]
    p = state.player
    p.on_ground = True
    p.x = state.level.width_px - 20 - p.width / 2
    p.y = exit_.y_px - p.height
    return state


def _feet_x(state) -> float:
    return state.player.x + state.player.width / 2


# --- the exit run (§2.38.b, §2.38.i item 1) ------------------------------------------------------


def test_exit_run_known_answers(tmp_path: Path) -> None:
    state = _exit_state(tmp_path)
    x0, y0 = _feet_x(state), state.player.y
    vx, evals, due = [], [], []
    for k in range(EXIT_RUN_TICKS):
        state.tick(Input(left=True, jump=True))  # the keys are replaced by empty input
        vx.append(state.player.vx)
        evals.append(state.fade_eval)
        due.append(state.advance_due)
        if k == 29:
            assert _feet_x(state) - x0 == pytest.approx(55.5)
            assert state.transition == 0 and state.fade_eval == 0
        assert state.player.y == y0 and state.player.on_ground
        assert state.complete
    assert _feet_x(state) - x0 == pytest.approx(247.5)  # ticks 0 .. 93
    assert vx[0] == 0.125 and vx[23] == 3.0 and vx[93] == 3.0
    assert evals[:30] == [0] * 30
    assert evals[30:] == list(range(-64, 0))  # 64 evaluations, the first in tick F + 30
    assert state.transition == 0
    assert due[:93] == [False] * 93 and due[93] is True
    assert state.player.facing == 1


def test_exit_run_ignores_hurts(tmp_path: Path) -> None:
    state = _exit_state(tmp_path)
    assert not state.hurt_immune
    state.tick(IDLE)
    assert state.hurt_immune and state.forced_run
    state.player.y = float(state.level.height_px)  # the pit rule must not fire
    lives = state.lives
    state._check_fail()
    assert state.lives == lives and state.death_timer == 0


def test_exit_without_cursor_is_the_old_end_of_level(tmp_path: Path) -> None:
    state = _exit_state(tmp_path)
    state.has_next = False
    state.tick(IDLE)
    assert state.complete and state.exit_run is None and not state.forced_run
    assert [e.id for e in state.sounds if e.id >= 0x100] == []  # no LEVELEND at an Exit


def test_no_jingle_during_the_exit_run(tmp_path: Path) -> None:
    state = _exit_state(tmp_path)
    for _ in range(EXIT_RUN_TICKS):
        state.tick(IDLE)
    assert SND_JINGLE_LEVELEND not in {e.id for e in state.sounds}


def test_exit_fade_draw_is_a_pure_function_of_the_evaluated_counter() -> None:
    fb = Framebuffer(2, 2, 0xFFFF)
    apply_exit_fade(fb, SimpleNamespace(fade_eval=0))
    assert fb.pixels == [0xFFFF] * 4
    apply_exit_fade(fb, SimpleNamespace(fade_eval=-64))  # kept share 64/64
    assert fb.pixels == [0xFFFF] * 4
    apply_exit_fade(fb, SimpleNamespace(fade_eval=-32))  # half
    assert fb.pixels == [(15 << 11) | (31 << 5) | 15] * 4


# --- the walk-in (§2.38.c, §2.38.i items 2-3) ------------------------------------------------------


def _walk_in(tmp_path: Path, start_x: int, name: str = "B.WLD"):
    state = new_game_state(load_level(_world(tmp_path, name, start_x)))
    begin_walk_in(state)
    return state


@pytest.mark.parametrize(
    ("start_x", "reach", "x_reach", "clear", "live", "rest"),
    [
        (98, 78, 99.5, 79, 80, 146.0),
        (53, 63, 54.5, 64, 65, 101.0),
        (100, 79, 102.5, 80, 81, 149.0),
    ],
)
def test_walk_in_known_answers(
    tmp_path, start_x, reach, x_reach, clear, live, rest
) -> None:
    state = _walk_in(tmp_path, start_x)
    entry = state.entry
    floor_y = entry.respawn_point[1]
    assert entry.respawn_point[0] == start_x
    assert entry.walk_in and not entry.box_visible and entry.fade == 64
    assert state.player.y + state.player.height == floor_y and state.player.on_ground
    assert not state.player.jump_straight
    reached = cleared = None
    held_vx = {}
    for k in range(1, 141):
        # Right is held from the start (locked, so ignored) and from tick `live` on it counts.
        state.tick(Input(right=True) if k >= live else IDLE)
        held_vx[k] = state.player.vx
        if k == 1:
            assert _feet_x(state) == pytest.approx(-99.875)  # integer x -100
        if reached is None and _feet_x(state) // 1 >= start_x:
            reached = k
            assert _feet_x(state) == pytest.approx(x_reach)
        if cleared is None and not entry.walk_in:
            cleared = k
        assert state.player.y + state.player.height == floor_y
    assert (reached, cleared) == (reach, clear)
    assert held_vx[reach] == 3.0
    assert (
        held_vx[clear] < 3.0
    )  # the clear tick decays: no forced Right, keys still locked
    assert (
        held_vx[live] > held_vx[live - 1] or held_vx[live] == 3.0
    )  # live input from `live`
    # the same walk with no key at all: the skid ends at the known rest x
    quiet = _walk_in(tmp_path, start_x, "C.WLD")
    for _ in range(clear + 40):
        quiet.tick(IDLE)
    assert _feet_x(quiet) == pytest.approx(rest)
    assert quiet.player.vx == 0.0


def test_walk_in_floor_probe_scans_100_rows(tmp_path: Path) -> None:
    # floor 12 cell rows (192 px) below the Start's row: out of reach of the 7-row probe
    state = new_game_state(
        load_level(_world(tmp_path, "D.WLD", 98, floor_row=FLOOR_ROW + 8))
    )
    sx, sy = state.level.spawn
    assert state.level.floor_at(sx, sy, 7) is None
    floor = state.level.floor_at(sx, sy, 100)[0]
    begin_walk_in(state)
    assert state.entry.respawn_point == (98, floor)
    assert state.player.y + state.player.height == floor and state.player.on_ground
    for _ in range(150):
        state.tick(IDLE)
    assert state.player.on_ground
    assert state.player.y + state.player.height == floor


def test_walk_in_locks_input_until_the_tick_after_the_clear(tmp_path: Path) -> None:
    state = _walk_in(tmp_path, 98)
    for _ in range(79):
        state.tick(Input(right=True))
    vx79 = state.player.vx  # tick 79: cleared, input still locked: decayed from 3.0
    assert vx79 == pytest.approx(3.0 - 0.09375)
    state.tick(IDLE)  # tick 80, no key: decays on
    assert state.player.vx == pytest.approx(3.0 - 2 * 0.09375)


def test_walk_in_banner_sound_at_tick_10_and_banner_hidden_while_locked(
    tmp_path: Path,
) -> None:
    state = _walk_in(tmp_path, 98)
    letsgo_ticks, alive = [], []
    for _ in range(90):
        state.tick(IDLE)
        alive.append(state.entry.banner_ttl > 0)
    letsgo_ticks = [e.tick for e in state.sounds if e.id == SND_LETSGO]
    assert letsgo_ticks == [9]  # walk-in tick 10 = tick_count 9
    assert alive[8] is False and alive[9] is True
    assert [e.id for e in state.sounds if e.id in (0x2F, 0x45)] == []  # no drop sounds

    drawn = []
    clip = SimpleNamespace(
        poses=[[SimpleNamespace(indices=b"", width=1, height=1, dx=0, dy=0)]],
        rate=0,
        palette_slot=0,
    )
    fb = SimpleNamespace(width=320, blit_sprite=lambda *a: drawn.append(a))

    def stub(walk_in):
        entry = SimpleNamespace(banner_ttl=50, walk_in=walk_in)
        return SimpleNamespace(
            entry=entry, level=SimpleNamespace(entry_clips={"BANNER": clip})
        )

    draw_banner(fb, stub(True), None)
    assert drawn == []  # 0x427DE4: hidden while the lock flag is set
    draw_banner(fb, stub(False), None)
    assert len(drawn) == 1


def test_respawn_inside_the_next_sublevel_keeps_the_trapdoor_hidden(
    tmp_path: Path,
) -> None:
    state = _walk_in(tmp_path, 98)
    for _ in range(100):
        state.tick(IDLE)
    state.respawn()
    entry = state.entry
    assert not entry.box_visible and entry.lock == 60 and not entry.walk_in
    assert (_feet_x(state), state.player.y + state.player.height) == (
        98,
        entry.respawn_point[1],
    )
    respawn_standing(state, state.player)
    assert not entry.box_visible


# --- the carry table (§2.38.f, §2.38.i items 5-6) ------------------------------------------------


def _old_state(tmp_path: Path):
    old = new_game_state(
        load_level(_world(tmp_path, "A.WLD", 98, exit_=True)),
        revives=[Revive(300, 400)],
    )
    old.lives, old.coins, old.freed_lemmings, old.bonus_flag = 2, 37, 12, False
    old.helmet, old.spare_helmet = True, True
    old.weapon_select, old.weapon_counts = 4, [0, 3, 0, 0, 0, 0]
    old.entities.touched_revive = 0
    old.entities.touched_revives = {0}
    return old


def test_carry_table(tmp_path: Path) -> None:
    old = _old_state(tmp_path)
    new = new_game_state(load_level(_world(tmp_path, "B.WLD", 53)))
    begin_walk_in(new)
    old.death_timer, old.hurt_timer, old.tick_count = 5, -7, 400
    carry_across_exit(old, new)
    assert (new.lives, new.coins, new.freed_lemmings, new.bonus_flag) == (
        2,
        37,
        12,
        False,
    )
    assert new.helmet and new.spare_helmet and not new.helmet_flying
    assert new.weapon_select == 4 and new.weapon_counts == [0, 3, 0, 0, 0, 0]
    assert new.weapon_counts is not old.weapon_counts
    assert new.entities.touched_revive is None and not new.entities.touched_revives
    assert new.entry.respawn_point[0] == 53  # the new Start's
    assert (new.death_timer, new.hurt_timer, new.tick_count) == (0, 0, 0)
    assert new.projectile is None and new.freed == []


def test_helmet_in_flight_returns_and_stops_its_hum(tmp_path: Path) -> None:
    old = _old_state(tmp_path)
    old.helmet, old.helmet_flying = False, True
    new = new_game_state(load_level(_world(tmp_path, "B.WLD", 53)))
    carry_across_exit(old, new)
    assert new.helmet and not new.helmet_flying
    assert [(e.key, e.action) for e in new.sounds] == [(LOOP_HELMET, STOP_LOOP)]


def test_weapons_survive_a_death_and_reset_only_with_a_new_game(tmp_path: Path) -> None:
    state = new_game_state(load_level(_world(tmp_path, "A.WLD", 98)), entry=True)
    state.weapon_select, state.weapon_counts = 2, [1, 0, 4, 0, 0, 2]
    state.lives = 3
    state.respawn()
    assert state.weapon_select == 2 and state.weapon_counts == [1, 0, 4, 0, 0, 2]
    state.respawn()
    assert state.weapon_counts == [1, 0, 4, 0, 0, 2]
    brand_new = fresh_state(load_level(_world(tmp_path, "D.WLD", 98)))
    assert brand_new.weapon_select == 1 and brand_new.weapon_counts == [0] * 6


# --- cursor and run_slice (§2.38.h item 1) ----------------------------------------------------------


def _table(sublevels: int) -> SectionTable:
    entry = SectionEntry(0b111, 0, 0, tuple((i,) for i in range(sublevels)))
    return SectionTable(world_names=("MEDIEVAL.WLD",), entries=(entry,))


def test_cursor_has_next_and_advance() -> None:
    cursor = LevelCursor(_table(3), 0, 0, lambda r: Path(r.world_file))
    assert cursor.has_next() and cursor.current().playfield == 0
    assert cursor.advance().playfield == 1 and cursor.has_next()
    assert cursor.advance().sublevel == 2 and not cursor.has_next()
    with pytest.raises(IndexError):
        cursor.advance()


def _two_level_cursor(tmp_path: Path, monkeypatch, *, third: bool = False):
    paths = {
        0: _world(tmp_path, "L0.WLD", 98, exit_=True),
        1: _world(tmp_path, "L1.WLD", 53, exit_=third),
        2: _world(tmp_path, "L2.WLD", 100),
    }
    monkeypatch.setattr(
        run_mod, "_load_resolved", lambda path, resolved: load_level(path)
    )
    return LevelCursor(
        _table(3 if third else 2), 0, 0, lambda r: paths[r.sublevel]
    ), paths


def test_run_slice_swaps_and_ends_on_the_last_level(
    tmp_path: Path, monkeypatch
) -> None:
    cursor, paths = _two_level_cursor(tmp_path, monkeypatch)
    seen = []

    def script(tick, state):
        if tick == 0:  # put the hero in the Exit zone of level 0
            p = state.player
            p.on_ground, p.x = True, state.level.width_px - 20 - p.width / 2
            p.y = state.entities.exits[0].y_px - p.height
        seen.append((state.level.name, state.tick_count))
        return IDLE

    report, _frame = run_slice(
        tmp_path,
        world_path=paths[0],
        max_ticks=EXIT_RUN_TICKS + 20,
        script=script,
        cursor=cursor,
        entry=False,
    )
    names = [n for n, _ in seen]
    assert names[:EXIT_RUN_TICKS] == ["L0"] * EXIT_RUN_TICKS
    assert names[EXIT_RUN_TICKS:] == ["L1"] * 20
    assert seen[EXIT_RUN_TICKS][1] == 0  # tick_count restarts at 0
    assert report.events[0] == "exit at tick 0: section 0 sub-level 0 -> 1"
    assert (
        report.ticks == EXIT_RUN_TICKS + 20 and not report.complete
    )  # L1 is the last, no Exit
    assert cursor.sublevel == 1


def test_run_slice_carries_state_and_builds_the_walk_in(
    tmp_path: Path, monkeypatch
) -> None:
    cursor, paths = _two_level_cursor(tmp_path, monkeypatch)
    holder = {}

    def script(tick, state):
        holder["state"] = state
        if tick == 0:
            p = state.player
            p.on_ground, p.x = True, state.level.width_px - 20 - p.width / 2
            p.y = state.entities.exits[0].y_px - p.height
            state.lives, state.coins, state.weapon_counts = 2, 37, [0, 3, 0, 0, 0, 0]
        return IDLE

    run_slice(
        tmp_path,
        world_path=paths[0],
        max_ticks=EXIT_RUN_TICKS + 12,
        script=script,
        cursor=cursor,
    )
    state = holder["state"]
    assert state.level.name == "L1" and not state.has_next
    assert (state.lives, state.coins, state.weapon_counts) == (
        2,
        37,
        [0, 3, 0, 0, 0, 0],
    )
    assert state.entry.walk_in and state.tick_count == 12  # restarted at the swap


def test_run_slice_chain_of_three_and_end_dialog_gate(
    tmp_path: Path, monkeypatch
) -> None:
    cursor, paths = _two_level_cursor(tmp_path, monkeypatch, third=True)
    flags = []

    def script(tick, state):
        p = state.player
        if state.level.name in ("L0", "L1") and state.exit_run is None:
            p.on_ground, p.x = True, state.level.width_px - 20 - p.width / 2
            p.y = state.entities.exits[0].y_px - p.height
        flags.append((state.level.name, state.complete and not state.has_next))
        return IDLE

    report, _ = run_slice(
        tmp_path,
        world_path=paths[0],
        max_ticks=2 * EXIT_RUN_TICKS + 30,
        script=script,
        cursor=cursor,
        stop_on_end=False,
    )
    assert (
        [e for e in report.events if e.startswith("exit at")]
        == [
            "exit at tick 0: section 0 sub-level 0 -> 1",
            "exit at tick 0: section 0 sub-level 1 -> 2",  # numbered on the new state's own ticks
        ]
    )
    assert ("L2", False) in flags
    # the "level over" the end dialog keys on is False through both transitions
    assert all(not over for name, over in flags if name != "L2")


def test_build_next_state_uses_the_loader_seam(tmp_path: Path) -> None:
    old = _old_state(tmp_path)
    old.requested_view_w = 320
    paths = {1: _world(tmp_path, "N.WLD", 53)}
    cursor = LevelCursor(_table(2), 0, 0, lambda r: paths[r.sublevel])
    level, new, resolved = build_next_state(
        old, cursor, lambda path, r: load_level(path)
    )
    assert resolved.sublevel == 1 and level is new.level and not new.has_next
    assert new.lives == 2 and new.entry.walk_in


# --- music (§2.38.g, §2.38.i items 7-8) -------------------------------------------------------------


def _level_with_music(tmp_path: Path, name: str, p1: int, flags: int):
    return load_level(
        _world(tmp_path, name, 98, exit_=True, music_p1=p1, music_flags=flags)
    )


def _drive_exit(tmp_path: Path, cd_volume: int):
    backend = DiscFake()
    director = music.open_director(
        tmp_path, cd_image=_disc(tmp_path / "disc"), backend=backend
    )
    director.cd_volume = cd_volume
    level = _level_with_music(tmp_path, "M0.WLD", 1, 0x4001)  # fade-on-exit
    state = new_game_state(level)
    state.has_next = True
    p = state.player
    p.on_ground, p.x = True, level.width_px - 20 - p.width / 2
    p.y = state.entities.exits[0].y_px - p.height
    director.build(level)
    written = []
    orig = director.player.set_level
    director.player.set_level = lambda b: (
        written.append((state.tick_count, b)),
        orig(b),
    )[1]
    director.update(state)
    written.clear()
    for _ in range(EXIT_RUN_TICKS):
        state.tick(IDLE)
        director.update(state)
    return director, backend, level, written, state


def test_exit_fade_bytes_start_when_the_counter_is_minus_64(tmp_path: Path) -> None:
    _director, _backend, _level, written, _state = _drive_exit(tmp_path, 100)
    fade = [(t, b) for t, b in written if t >= 30]
    assert fade[0] == (31, 0)  # tick F + 30 (tick_count is read after its increment)
    bytes_ = [b for _t, b in fade]
    assert bytes_[:3] == [0, 252, 248] and bytes_[32] == 128 and bytes_[-1] == 4
    assert len(bytes_) == 64
    # before F + 30 only the 5th-tick re-assert of the full volume (§2.20.d) is written
    assert [b for t, b in written if t < 31] == [255]


def test_exit_fade_bytes_at_cd_volume_50(tmp_path: Path) -> None:
    *_, written, _state = _drive_exit(tmp_path, 50)
    bytes_ = [b for t, b in written if t >= 30]
    assert bytes_[:3] == [128, 126, 124] and bytes_[-1] == 2 and len(bytes_) == 64


def test_music_requests_at_the_swap(tmp_path: Path) -> None:
    director, backend, _level, _written, _state = _drive_exit(tmp_path, 100)
    assert backend.tracks == [2]  # MEDI1 (p1 1 -> disc track 2) only so far
    stops = []
    director.stop = lambda: stops.append(
        1
    )  # the selector's stop (load_section), not a build's
    director.build(_level_with_music(tmp_path, "M1.WLD", 3, 0x4000))
    assert backend.tracks == [
        2,
        4,
    ]  # one play of the new cue (the mixer supersedes the old voice)
    assert stops == []  # ... and no stop of the music
    assert director.player.level_byte == 255  # the new cue at full volume
    director.build(_level_with_music(tmp_path, "M2.WLD", 3, 0x4000))
    assert backend.tracks == [2, 4]  # 0.1 -> 0.2: the same cue, no command


def test_music_without_a_next_level_keeps_the_complete_trigger(tmp_path: Path) -> None:
    backend = DiscFake()
    director = music.open_director(
        tmp_path, cd_image=_disc(tmp_path / "disc"), backend=backend
    )
    level = _level_with_music(tmp_path, "S.WLD", 1, 0x4001)
    director.build(level)
    director.update(SimpleNamespace(sounds=[], rebuilds=[], lives=3, complete=True))
    assert (
        director.exit_counter == -63
    )  # evaluated at once, as the original's first tick


# --- the CLI's cursor (§2.38.h item 1; `play` with no level arguments starts at 0.0) -------------


def _install(tmp_path: Path, *, exe: bool = True) -> Path:
    from tests.fixtures.install import build_install
    from tests.fixtures.pe import build_exe
    from tests.fixtures.synth import multi_plane_world
    from tests.unit.test_cli_section import NAMES, _rows

    root = build_install(tmp_path / "game", worlds=("MEDIEVAL", "VILLAGE", "PLAIN"))
    four = multi_plane_world([[3], [0, 3, 1, 2], [], [1]])
    for name in ("MEDIEVAL", "VILLAGE"):
        (root / "WORLDS" / f"{name}.WLD").write_bytes(four)
    if exe:
        build_exe(rows=_rows(), names=NAMES, write_to=root / "LOMAX.EXE")
    return root


def _play_args(*argv: str):
    from lomax_modern.cli import build_parser

    return build_parser().parse_args(["play", *argv])


def test_play_cursor_default_start_and_selections(tmp_path: Path) -> None:
    from lomax_modern.cli import _play_cursor
    from lomax_modern.install import check_install

    root = _install(tmp_path)
    manifest = check_install(root)
    cursor, start = _play_cursor(manifest, _play_args(str(root)))  # no level arguments
    assert cursor is not None and (cursor.section, cursor.sublevel) == (0, 0)
    assert start is not None and start.world == "MEDIEVAL"
    cursor, start = _play_cursor(manifest, _play_args(str(root), "--section", "0"))
    assert cursor is not None and start is None
    cursor, start = _play_cursor(
        manifest, _play_args(str(root), "--world", "VILLAGE", "--playfield", "0")
    )
    assert cursor is not None and start is None
    cursor, _ = _play_cursor(
        manifest, _play_args(str(root), "--world", "VILLAGE", "--playfield", "9")
    )
    assert cursor is None  # not in the table: the old single-level behaviour


def test_play_cursor_falls_back_without_a_readable_table(tmp_path: Path) -> None:
    from lomax_modern.cli import _play_cursor
    from lomax_modern.install import check_install

    root = _install(tmp_path, exe=False)
    assert _play_cursor(check_install(root), _play_args(str(root))) == (None, None)
