"""LV-02: the session carries across sections (0.2 Finish -> 1.0 -> ...), ``--modelled-through``.

Synthetic worlds and tables only (docs/file-formats.md §2.53).  The expected numbers are the
script's own inputs and the cursor rules of the brief, not values read back from the code.
"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from lomax_modern.engine import Input, load_level
from lomax_modern.engine import run as run_mod
from lomax_modern.engine import sequence as seq_mod
from lomax_modern.engine.level import MIRROR_X_BIT
from lomax_modern.engine.render import backdrop_cache
from lomax_modern.engine.run import run_slice
from lomax_modern.engine.sequence import (
    MODELLED_LIMIT,
    MODELLED_THROUGH,
    SECTION_HANDOVER,
    LevelCursor,
    parse_modelled_through,
)
from lomax_modern.engine.state import GameState
from lomax_modern.exe_tables import SectionEntry, SectionTable
from tests.fixtures.finish import LIFT_X, LIFT_Y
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
from tests.unit.test_sequence import _install, _play_args, _table, _two_level_cursor

UP = Input(up=True)
IDLE = Input()


# --- synthetic worlds and a 3-section table -----------------------------------------------------


def _world(
    tmp_path: Path,
    name: str,
    *,
    w: int = 120,
    h: int = 40,
    floor_row: int = 34,
    colour: int = 0x0001,
    finish: bool = True,
    extra: bool = False,
    henc_x: int = 3000,
    flag: int = 0,
) -> Path:
    """A flat floor; ``Start`` at (98, 407), optionally a ``Finish`` at the lift position.

    ``colour`` fills HEAD palette slot 1; ``extra`` adds a ``Moneybag`` placement; ``henc_x`` is
    the x of a ``Henchlemming`` placement (bit 0x10 = mirrored).
    """
    cells = [(0, 0xC0 if row == floor_row else 0) for row in range(h) for _ in range(w)]
    records = [("Start", 0x10, []), ("Henchlemming", 0, [])]
    entries = [(0, 98, 407, 0x4000, (1,), None), (1, henc_x, 300, flag, (), None)]
    if finish:
        records.append(("Finish", 0, []))
        entries.append((len(records) - 1, LIFT_X, LIFT_Y, 0, (), None))
    if extra:
        records.append(("Moneybag", 0, []))
        entries.append((len(records) - 1, 500, 300, 0, (), None))
    palettes = [[colour if slot == 1 else 0] * 256 for slot in range(10)]
    chunks = [
        ("WRLD", b"PS-X" + b"\0" * 4),
        ("NMY", nmy_records_payload(records)),
        ("PARA", b"\0" * 8),
        ("HEAD", head_payload(w * 2, h * 2, palettes=palettes)),
        ("TTAB", ttab_payload([[0] * 8])),
        ("MAP", map_payload(w * 2, h * 2, cells=cells)),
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


def _table3() -> SectionTable:
    """Section 0: world 0, 2 sub-levels; section 1: world 1, 2; section 2: world 0, 1."""
    return SectionTable(
        world_names=("A.WLD", "B.WLD"),
        entries=(
            SectionEntry(0b11, 0, 0, ((0,), (1,))),
            SectionEntry(0b11, 0, 1, ((0,), (1,))),
            SectionEntry(0b11, 0, 0, ((0,),)),
        ),
    )


def _chain(tmp_path: Path, monkeypatch, *, start=(0, 1), limit=None):
    """Worlds per (section, sub-level); world A is section 0's, B is section 1's (different)."""
    paths = {
        (0, 0): _world(tmp_path, "S0M0.WLD"),
        (0, 1): _world(tmp_path, "S0M1.WLD", colour=0x0111, henc_x=3000 | MIRROR_X_BIT),
        (1, 0): _world(
            tmp_path, "S1M0.WLD", w=100, floor_row=30, colour=0x0222, extra=True, henc_x=3200
        ),
        (1, 1): _world(tmp_path, "S1M1.WLD", w=100, floor_row=30),
        (2, 0): _world(tmp_path, "S2M0.WLD"),
    }
    monkeypatch.setattr(run_mod, "_load_resolved", lambda path, resolved: load_level(path))
    cursor = LevelCursor(
        _table3(), *start, lambda r: paths[(r.section, r.sublevel)], limit=limit
    )
    return cursor, paths


# --- 1. the cursor across a boundary ----------------------------------------------------------


def test_cursor_hop_inside_a_section() -> None:
    cursor = LevelCursor(_table3(), 0, 0, lambda r: Path(r.world_file), limit=(1, 0))
    assert cursor.has_next() and cursor.next_label() == "0.1"  # the hop comes first
    assert cursor.advance().sublevel == 1
    assert not cursor.has_next() and cursor.next_label() == "1.0"


def test_cursor_section_boundary_with_a_limit() -> None:
    cursor = LevelCursor(_table3(), 0, 1, lambda r: Path(r.world_file), limit=(1, 0))
    assert not cursor.has_next()
    assert cursor.next_section_target() == (1, 0) and cursor.has_next_section()
    assert cursor.next_label() == "1.0"
    resolved = cursor.advance_section()
    assert (resolved.section, resolved.sublevel) == (1, 0)
    assert (cursor.section, cursor.sublevel) == (1, 0)
    # the limit stops the hop 1.0 -> 1.1 and the next section
    assert not cursor.has_next() and not cursor.has_next_section()
    assert cursor.next_label() is None
    with pytest.raises(IndexError):
        cursor.advance_section()


def test_cursor_default_cap_is_modelled_through(monkeypatch) -> None:
    cursor = LevelCursor(_table3(), 0, 1, lambda r: Path(r.world_file))
    assert MODELLED_THROUGH == (5, 1) and MODELLED_LIMIT == (5, 1)  # LV-32: through 5.1
    monkeypatch.setattr(seq_mod, "MODELLED_THROUGH", (0, 2))  # the synthetic default
    assert not cursor.has_next_section() and cursor.next_label() is None
    monkeypatch.setattr(seq_mod, "MODELLED_THROUGH", (1, 0))
    assert cursor.has_next_section() and cursor.next_label() == "1.0"


def test_the_default_cap_also_bounds_the_exit_hop(monkeypatch) -> None:
    """LV-26: with no explicit limit, the Exit hop stops at ``MODELLED_THROUGH`` (5.1 -> End)."""
    cursor = LevelCursor(_table3(), 0, 0, lambda r: Path(r.world_file))
    monkeypatch.setattr(seq_mod, "MODELLED_THROUGH", (0, 0))
    assert not cursor.has_next() and cursor.next_label() is None
    monkeypatch.setattr(seq_mod, "MODELLED_THROUGH", (0, 1))
    assert cursor.has_next() and cursor.next_label() == "0.1"


def test_the_last_level_of_the_table_has_no_next() -> None:
    cursor = LevelCursor(_table3(), 2, 0, lambda r: Path(r.world_file), limit=MODELLED_LIMIT)
    assert not cursor.has_next() and not cursor.has_next_section()
    assert cursor.next_label() is None


def test_limit_inside_a_section_stops_the_hop() -> None:
    cursor = LevelCursor(_table3(), 1, 0, lambda r: Path(r.world_file), limit=(1, 0))
    assert not cursor.has_next()
    wide = LevelCursor(_table3(), 1, 0, lambda r: Path(r.world_file), limit=(2, 0))
    assert wide.has_next() and wide.next_label() == "1.1"


def test_section_handover_table() -> None:
    assert {s: (a.ambience, a.jingle_slot) for s, a in SECTION_HANDOVER.items()} == {
        0: ("MEDIEV", 1),
        1: ("MEDIEV", 1),
        2: ("MEDIEV", 1),
        3: ("AMAZON", 1),
        4: ("MEDIEV", 1),
        5: ("MEDIEV", 2),
    }


# --- 2. the default is unchanged -------------------------------------------------------------


def test_default_has_next_is_the_old_rule() -> None:
    for sublevels in (1, 2, 3):
        table = _table(sublevels)
        for sub in range(sublevels):
            cursor = LevelCursor(table, 0, sub, lambda r: Path(r.world_file))
            assert cursor.limit is None
            assert cursor.has_next() == (sub + 1 < sublevels)


@pytest.mark.parametrize("complete", [False, True])
@pytest.mark.parametrize("has_next", [False, True])
@pytest.mark.parametrize("section_end", [False, True])
def test_level_over_is_unchanged_without_a_next_section(complete, has_next, section_end) -> None:
    fake = SimpleNamespace(
        complete=complete, has_next=has_next, section_end=section_end, has_next_section=False
    )
    assert GameState.level_over.fget(fake) == (complete and (not has_next or section_end))


def test_level_over_waits_for_the_handover() -> None:
    fake = SimpleNamespace(complete=True, has_next=False, section_end=True, has_next_section=True)
    assert GameState.level_over.fget(fake) is False


# --- 3. parse_modelled_through -----------------------------------------------------------------


@pytest.mark.parametrize("text, value", [("2.1", (2, 1)), ("3.0", (3, 0)), ("5.1", (5, 1))])
def test_parse_accepts(monkeypatch, text, value) -> None:
    monkeypatch.setattr(seq_mod, "MODELLED_THROUGH", (2, 1))  # the floor moves with each card
    assert parse_modelled_through(text) == value


def test_parse_floor_is_the_default_cap() -> None:
    """LV-32: the default cap is 5.1, so only 5.1 parses without a patched floor."""
    assert parse_modelled_through("5.1") == (5, 1)
    for text in ("4.0", "5.0"):
        with pytest.raises(ValueError):
            parse_modelled_through(text)


@pytest.mark.parametrize(
    "text",
    ["", "1", "1.", ".1", "1.2.3", "a.b", "-1.0", "1.a", " 1.0", "0.1", "1.1", "1.2", "2.0", "5.2", "6.0"],
)
def test_parse_rejects(text) -> None:
    with pytest.raises(ValueError):
        parse_modelled_through(text)


def test_parse_checks_the_table(monkeypatch) -> None:
    monkeypatch.setattr(seq_mod, "MODELLED_THROUGH", (1, 0))  # the synthetic default
    assert parse_modelled_through("2.0", _table3()) == (2, 0)
    with pytest.raises(ValueError):
        parse_modelled_through("2.5", _table3())
    with pytest.raises(ValueError):
        parse_modelled_through("3.0", _table3())


# --- 4. the hand-over end to end ---------------------------------------------------------------

CARRY = {"lives": 2, "coins": 37, "freed_lemmings": 12, "weapon_select": 1}
COUNTS = [0, 3, 0, 0, 0, 0]


def _lift_script(seen: list, *, only_level: str = "S0M1", bonus: bool = True):
    """Put the hero under the lift of ``only_level`` and hold Up there; record each state."""

    def script(tick, state):
        seen.append(state)
        if tick == 0:
            p = state.player
            p.on_ground, p.x = True, LIFT_X - p.width / 2
            p.y = LIFT_Y + 102 - p.height
            for key, value in CARRY.items():
                setattr(state, key, value)
            state.weapon_counts = list(COUNTS)
            state.helmet = state.spare_helmet = True
            state.bonus_flag = bonus
        return UP if state.level.name == only_level else IDLE

    return script


def _lift_end_ticks() -> int:
    return 450  # launch + rise + banner 120 + 64 dissolve + margin


def test_handover_enters_section_one_with_the_carry(tmp_path: Path, monkeypatch) -> None:
    cursor, _paths = _chain(tmp_path, monkeypatch, limit=(1, 0))
    seen: list = []
    report, _ = run_slice(
        tmp_path,
        world_path=_paths[(0, 1)],
        max_ticks=_lift_end_ticks(),
        script=_lift_script(seen),
        cursor=cursor,
        entry=False,
        stop_on_end=False,
    )
    names = [s.level.name for s in seen]
    assert names[0] == "S0M1" and names[-1] == "S1M0"
    final = seen[-1]
    assert final.entry is not None and not final.entry.walk_in  # the fresh trapdoor entry
    swap_at = names.index("S1M0")
    assert final.tick_count == len(seen) - swap_at  # restarted at the hand-over
    assert (final.lives, final.coins, final.freed_lemmings) == (2, 37, 12)
    assert final.helmet and final.spare_helmet and final.weapon_select == 1
    assert final.weapon_counts == COUNTS
    assert final.bonus_flag is False
    assert final.has_next_section is False and final.has_next is False  # at the limit
    assert any(
        e.startswith("finish at tick ") and e.endswith("section 0 -> 1 (world B.WLD)")
        for e in report.events
    )
    assert (cursor.section, cursor.sublevel) == (1, 0)
    assert report.next_level is None  # the limit: nothing after 1.0


def test_level_over_only_at_the_cap(tmp_path: Path, monkeypatch) -> None:
    cursor, paths = _chain(tmp_path, monkeypatch, limit=(1, 0))
    over: dict[str, list[bool]] = {}
    placed: list[bool] = []

    def script(tick, state):
        over.setdefault(state.level.name, []).append(state.level_over)
        if state.level.name == "S1M0" and not placed:  # the limit level's own lift
            placed.append(True)
            p = state.player
            p.on_ground, p.x = True, LIFT_X - p.width / 2
            p.y = 31 * 16 - p.height  # floor row 30
        return _lift_script([])(tick, state) if state.level.name == "S0M1" else UP

    report, _ = run_slice(
        tmp_path,
        world_path=paths[(0, 1)],
        max_ticks=1500,
        script=script,
        cursor=cursor,
        entry=False,
        skip_entry=True,
        stop_on_end=True,
    )
    assert not any(over["S0M1"])  # no "End of demo" at the hand-over
    assert over["S1M0"][0] is False and report.complete
    assert report.ticks < 1500  # stop_on_end fired on the limit level's Finish
    assert (cursor.section, cursor.sublevel) == (1, 0)


# --- 5. the world switch -----------------------------------------------------------------------


def test_world_switch_rebuilds_per_level_data(tmp_path: Path, monkeypatch) -> None:
    cursor, paths = _chain(tmp_path, monkeypatch, limit=(1, 0))
    seen: list = []
    run_slice(
        tmp_path,
        world_path=paths[(0, 1)],
        max_ticks=_lift_end_ticks(),
        script=_lift_script(seen),
        cursor=cursor,
        entry=False,
        stop_on_end=False,
    )
    old, new = seen[0].level, seen[-1].level
    assert new is not old and new.name == "S1M0" and old.name == "S0M1"
    assert (new.width_px, new.height_px) == (100 * 16, 40 * 16) != (old.width_px, old.height_px)
    assert new.palette.colours[5] != old.palette.colours[5]  # HEAD slot 1 of the NEW world
    assert new.palette.colours[5] == load_level(paths[(1, 0)]).palette.colours[5]
    names_old = [e.name for e in old.gnmy]
    names_new = [e.name for e in new.gnmy]
    assert "Moneybag" in names_new and "Moneybag" not in names_old
    mirror_old = [bool(e.x & MIRROR_X_BIT) for e in old.gnmy if e.name == "Henchlemming"]
    mirror_new = [bool(e.x & MIRROR_X_BIT) for e in new.gnmy if e.name == "Henchlemming"]
    assert mirror_old == [True] and mirror_new == [False]  # not mixed with the old world's
    assert backdrop_cache(new) is not backdrop_cache(old)


# --- 6. music ------------------------------------------------------------------------------------


class _Music:
    def __init__(self, section: bool) -> None:
        self.calls: list[str] = []
        if section:
            self.load_section = lambda level: self.calls.append(f"load_section:{level.name}")

    def build(self, level) -> None:
        self.calls.append(f"build:{level.name}")

    def update(self, state) -> None:
        pass


def test_music_load_section_at_the_swap_only(tmp_path: Path, monkeypatch) -> None:
    cursor, paths = _chain(tmp_path, monkeypatch, limit=(1, 0))
    fake = _Music(section=True)
    run_slice(
        tmp_path,
        world_path=paths[(0, 1)],
        max_ticks=_lift_end_ticks(),
        script=_lift_script([]),
        cursor=cursor,
        entry=False,
        stop_on_end=False,
        music=fake,
    )
    assert fake.calls == ["build:S0M1", "load_section:S1M0"]


def test_music_without_load_section_uses_build(tmp_path: Path, monkeypatch) -> None:
    cursor, paths = _chain(tmp_path, monkeypatch, limit=(1, 0))
    fake = _Music(section=False)
    run_slice(
        tmp_path,
        world_path=paths[(0, 1)],
        max_ticks=_lift_end_ticks(),
        script=_lift_script([]),
        cursor=cursor,
        entry=False,
        stop_on_end=False,
        music=fake,
    )
    assert fake.calls == ["build:S0M1", "build:S1M0"]


def test_music_load_section_is_not_called_at_an_exit_hop(tmp_path: Path, monkeypatch) -> None:
    cursor, paths = _two_level_cursor(tmp_path, monkeypatch)
    fake = _Music(section=True)

    def script(tick, state):
        if tick == 0:
            p = state.player
            p.on_ground, p.x = True, state.level.width_px - 20 - p.width / 2
            p.y = state.entities.exits[0].y_px - p.height
        return IDLE

    run_slice(
        tmp_path,
        world_path=paths[0],
        max_ticks=seq_mod.EXIT_RUN_TICKS + 5,
        script=script,
        cursor=cursor,
        entry=False,
        music=fake,
    )
    assert [c.split(":")[0] for c in fake.calls] == ["build", "build"]


# --- 7. the CLI --------------------------------------------------------------------------------


def test_play_parses_modelled_through() -> None:
    assert _play_args("g", "--modelled-through", "1.0").modelled_through == "1.0"
    assert _play_args("g").modelled_through is None


def test_play_cursor_carries_the_limit(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(seq_mod, "MODELLED_THROUGH", (1, 0))  # the synthetic default
    from lomax_modern.cli import _play_cursor
    from lomax_modern.install import check_install

    root = _install(tmp_path)
    manifest = check_install(root)
    cursor, _ = _play_cursor(manifest, _play_args(str(root), "--modelled-through", "2.0"))
    assert cursor is not None and cursor.limit == (2, 0)
    cursor, _ = _play_cursor(manifest, _play_args(str(root)))
    assert cursor is not None and cursor.limit is None
    cursor, _ = _play_cursor(
        manifest, _play_args(str(root), "--section", "0", "--modelled-through", "2.0")
    )
    assert cursor is not None and (cursor.section, cursor.limit) == (0, (2, 0))


@pytest.mark.parametrize("value", ["bad", "0.1", "9.9", "30.0"])
def test_play_rejects_an_invalid_value_with_exit_2(tmp_path: Path, capsys, value) -> None:
    from lomax_modern.cli import main

    root = _install(tmp_path)
    code = main(["play", str(root), "--modelled-through", value])
    assert code == 2
    assert "error: --modelled-through" in capsys.readouterr().err


def test_play_rejects_a_value_outside_the_table(tmp_path: Path, capsys) -> None:
    from lomax_modern.cli import main

    root = _install(tmp_path)  # in range (<= 5.1) but section 4 has 5 sub-levels: 4.9 does not exist
    code = main(["play", str(root), "--modelled-through", "4.9"])
    assert code == 2
    assert "error: --modelled-through" in capsys.readouterr().err


def test_the_launcher_never_passes_it() -> None:
    from lomax_modern.launcher import core

    settings = core.LauncherSettings(game_dir="/g")
    argv = core.play_argv(settings, frozen=False, executable="PY")
    assert not any("modelled" in a for a in argv)


# --- 8. slice ------------------------------------------------------------------------------------


def test_slice_prints_the_next_level_label(tmp_path: Path, capsys) -> None:
    from lomax_modern.cli import main

    root = _install(tmp_path)
    assert main(["slice", str(root), "--section", "0", "--ticks", "2"]) == 0
    assert "next level: 1.0" in capsys.readouterr().out
    assert main(["slice", str(root), "--section", "1", "--sublevel", "0", "--ticks", "300",
                 "--skip-entry"]) == 0
    assert "next level: 2.0" in capsys.readouterr().out
    assert main(["slice", str(root), "--world", "VILLAGE", "--ticks", "2"]) == 0
    assert "next level: none (end of sequence or exit not reached)" in capsys.readouterr().out


# --- 9. the default still ends after the last level of the default cap ------------------------


def test_default_finish_ends_the_session(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(seq_mod, "MODELLED_THROUGH", (0, 1))  # the synthetic default cap
    cursor, paths = _chain(tmp_path, monkeypatch, limit=None)
    seen: list = []
    report, _ = run_slice(
        tmp_path,
        world_path=paths[(0, 1)],
        max_ticks=_lift_end_ticks() + 300,
        script=_lift_script(seen),
        cursor=cursor,
        entry=False,
        stop_on_end=True,
    )
    final = seen[-1]
    assert final.level.name == "S0M1" and final.level_over and final.section_end
    assert not any(e.startswith("finish at") for e in report.events)
    assert report.ticks < _lift_end_ticks() + 300  # stop_on_end stopped it
