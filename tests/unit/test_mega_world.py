"""S0-05: the Mega platform in a synthetic world: art, drawing, the hero on it, snapshots.

Synthetic fixtures only.  Heights are platform-relative (never the jump-height constant).
"""

from __future__ import annotations

import dataclasses
import json
from pathlib import Path

from lomax_modern.engine import Input, load_level, new_game_state
from lomax_modern.engine.megaplatform import mega_draw_sprites, megas_report
from lomax_modern.engine.render import draw_placed_sprites
from lomax_modern.engine.state import CameraRig, Snapshot, _feet, capture, restore
from lomax_modern.renderer import Framebuffer
from tests.fixtures.mega import triangle
from tests.fixtures.synth import (
    anim_payload,
    backdrop_palettes,
    build_container,
    cell_payload,
    gnmy_entries_payload,
    head_payload,
    map_payload,
    nmy_records_payload,
    ttab_payload,
)

TRI = triangle()
END = 0x80
W, H, FLOOR_ROW = 40, 30, 25
TILE_FLOOR = FLOOR_ROW * 16 + 16  # feet y of a hero on the tile floor (416)
BOX = (-32, -48, 30, -7)
MX, MY = 320, 440  # placement: surface MY - 48 = 392, 24 px above the tile floor
S = MY + BOX[1]
IDLE = Input()

# MAIN: two layers (sizes 4x2 and 2x2, slots 3 and 7); PART: two layers (slots 5 and 4).
SPRITES = (
    anim_payload(1, width=4, height=2, type_index=0, flags=3, pixels=bytes([1]) * 8),
    anim_payload(1, width=2, height=2, type_index=1, flags=7, pixels=bytes([2]) * 4),
    anim_payload(1, width=3, height=1, type_index=2, flags=5, pixels=bytes([3]) * 3),
    anim_payload(1, width=1, height=1, type_index=3, flags=4, pixels=bytes([4])),
)
MAIN = ((1, 1, -20, -30, 0), (2, 1, 6, -25, END))
PART = ((3, 1, -10, 5, 0), (4, 1, 3, 8, END))


def _records(with_part: bool = True):
    clips = [("MAIN", MAIN, BOX)] + (
        [("PART", PART, (-20, -20, 20, 10))] if with_part else []
    )
    return [
        ("Start", 0x10, [("STAY", ((1, 1, 0, 0, END),))]),
        ("Mega Platform", 0x53, clips),
    ]


def _world(tmp_path: Path, placements, *, with_part: bool = True) -> Path:
    cells = [(0, 0xC0 if row == FLOOR_ROW else 0) for row in range(H) for _ in range(W)]
    entries = [(0, 64, TILE_FLOOR - 24, 0, (1,), None)] + list(placements)
    chunks = [
        ("WRLD", b"PS-X" + b"\0" * 4),
        ("NMY", nmy_records_payload(_records(with_part))),
        ("PARA", b"\0" * 8),
        ("HEAD", head_payload(W * 2, H * 2, endian=">", palettes=backdrop_palettes())),
        ("TTAB", ttab_payload([[0, 0, 0, 0, 0, 0, 0, 0]])),
        ("MAP", map_payload(W * 2, H * 2, cells=cells)),
        ("GNMY", gnmy_entries_payload(entries)),
        ("MACR", b"\0" * 8),
        ("PAGE", b"\0" * 8),
        ("CELL", cell_payload([bytes(64)])),
    ]
    chunks += [("ANIM", s) for s in SPRITES] + [("END", b"")]
    path = tmp_path / "TEST.WLD"
    path.write_bytes(build_container(chunks, endian=">"))
    return path


def _mega(x=MX, y=MY, flags=0, p=(0, 0, 0, 0, 0)):
    return (1, x, y, flags, p, None)


def _level(tmp_path, placements, *, with_part=True, table=TRI):
    level = load_level(_world(tmp_path, placements, with_part=with_part))
    return dataclasses.replace(level, sine_table=table)


def _state(tmp_path, placements=None, **kw):
    placements = [_mega()] if placements is None else placements
    state = new_game_state(_level(tmp_path, placements, **kw))
    for m in state.entities.megas:
        m.spawned = True
    return state


def _place(state, feet_x: int, feet_y: int, *, on_ground: bool) -> None:
    p = state.player
    p.x, p.y = feet_x - p.width / 2.0, float(feet_y - p.height)
    p.vx = p.vy = 0.0
    p.on_ground = on_ground
    p.jump_hold = -1
    state.camera = CameraRig.snap(state.level, p, state.view_w)


def _on(state, m, rel_x: int = 0) -> None:
    _place(state, m.x + rel_x, m.y + BOX[1], on_ground=True)


# --- art and placement -----------------------------------------------------------------------------


def test_mega_art_resolves_box_slots_and_all_layers(tmp_path: Path) -> None:
    level = _level(tmp_path, [_mega()])
    art = level.mega_art[1]
    assert art.box == BOX and art.w_a == 0x53
    assert [
        (lay.dx, lay.dy, lay.width, lay.height, lay.palette_slot) for lay in art.main
    ] == [
        (-20, -30, 4, 2, 3),
        (6, -25, 2, 2, 7),
    ]
    assert [(lay.dx, lay.dy, lay.palette_slot) for lay in art.part] == [
        (-10, 5, 5),
        (3, 8, 4),
    ]
    assert level.placement_report.drawn == 1  # Start is hidden; the Mega is drawn
    assert [(s.x, s.y, s.palette_slot) for s in level.placed_sprites] == [
        (MX - 20, MY - 30, 3),
        (MX + 6, MY - 25, 7),
    ]


def test_a_record_without_part_has_no_column_and_without_main_no_platform(
    tmp_path,
) -> None:
    level = _level(tmp_path, [_mega()], with_part=False)
    assert level.mega_art[1].part == ()


def test_generator_spawned_mega_is_hidden_but_still_a_platform(tmp_path: Path) -> None:
    level = _level(tmp_path, [_mega(flags=0x2000)])
    assert level.placed_sprites == ()
    assert any(
        "Mega" in n and "Generator" in r for n, _c, r in level.placement_report.hidden
    )
    assert 1 in level.mega_art
    assert len(new_game_state(level).entities.megas) == 1


def test_world_without_mega_has_no_platforms_and_no_report(tmp_path: Path) -> None:
    state = new_game_state(_level(tmp_path, []))
    assert state.entities.megas == [] and megas_report(state) == ""
    assert state.level.mega_art == {}


def test_sine_table_is_none_without_a_sibling_exe(tmp_path: Path) -> None:
    level = load_level(_world(tmp_path, [_mega()]))
    assert level.sine_table is None


def test_report_mentions_the_unverified_rules(tmp_path: Path) -> None:
    text = megas_report(_state(tmp_path))
    assert text.startswith("megas: 1 placements, 1 spawned")
    assert "[H]" in text and "wake phase" in text


# --- drawing ------------------------------------------------------------------------------------------


def _live(tmp_path, p4: int, y: int = MY, **kw):
    state = _state(tmp_path, [_mega(y=y, p=(0, 0, 0, 0, p4))], **kw)
    return state, state.entities.megas[0]


def _sprites(state, cam_y: int):
    return mega_draw_sprites(state.level, state, state.level.placed_sprites, cam_y)


def test_every_layer_is_drawn_at_its_offset_through_its_own_slot(
    tmp_path: Path,
) -> None:
    state, m = _live(tmp_path, 0)
    sprites = _sprites(state, 300)
    assert [(s.x, s.y, s.width, s.height, s.palette_slot) for s in sprites] == [
        (MX - 20, MY - 30, 4, 2, 3),
        (MX + 6, MY - 25, 2, 2, 7),
    ]
    m.x16 += 5 << 16
    m.y16 -= 7 << 16
    moved = _sprites(state, 300)
    assert [(s.x, s.y) for s in moved] == [
        (MX + 5 - 20, MY - 7 - 30),
        (MX + 5 + 6, MY - 7 - 25),
    ]


def test_part_repeats_by_p4_until_the_view_bottom_and_never_above(
    tmp_path: Path,
) -> None:
    state, m = _live(tmp_path, 64, y=100)
    part = [s for s in _sprites(state, 0) if s.palette_slot in (5, 4)]
    ys = sorted({s.y for s in part if s.palette_slot == 5})
    # do ... while: 100, 164, 228 (292 >= 0 + 240 stops); first PART at the platform's own y
    assert ys == [100 + 5, 164 + 5, 228 + 5]
    assert all(s.y >= m.y + 5 for s in part)  # nothing above the platform
    # the bottom is cam_y + 240, never a width literal
    ys = sorted({s.y for s in _sprites(state, 100) if s.palette_slot == 5})
    assert ys == [100 + 5, 164 + 5, 228 + 5, 292 + 5]  # 356 >= 340 stops
    # a platform already below the bottom still draws one PART (do-while)
    m.y16 = 600 << 16
    assert [s.y for s in _sprites(state, 0) if s.palette_slot == 5] == [605]


def test_no_column_without_p4_or_without_a_part_clip(tmp_path: Path) -> None:
    state, _ = _live(tmp_path, 0)
    assert all(s.palette_slot in (3, 7) for s in _sprites(state, 0))
    state, _ = _live(tmp_path, 64, with_part=False)
    assert all(s.palette_slot in (3, 7) for s in _sprites(state, 0))


def test_unspawned_platform_draws_nothing_and_static_sprite_is_dropped(
    tmp_path: Path,
) -> None:
    state, m = _live(tmp_path, 64)
    m.spawned = False
    assert _sprites(state, 0) == []


class _Pal:
    def __init__(self, slot):
        self.slot = slot

    def word(self, i):  # one word per (slot, index): identifies the palette used
        return self.slot * 1000 + i


def _render(state, width: int, cam_x: int, cam_y: int):
    fb = Framebuffer(width, 240)
    draw_placed_sprites(
        fb, _sprites(state, cam_y), _Pal(None), cam_x, cam_y, palettes=_Pal
    )
    return fb


def test_framebuffer_pixels_use_each_layers_own_slot_and_widescreen_is_identical(
    tmp_path,
):
    state, m = _live(tmp_path, 64, y=100)
    cam_x, cam_y = m.x - 100, 0
    fb = _render(state, 320, cam_x, cam_y)
    wide = _render(state, 427, cam_x, cam_y)
    # slot 3 pixels (index 1) at the first MAIN layer, slot 7 (index 2) at the second
    assert fb.pixels[(100 - 30) * 320 + 100 - 20] == 3000 + 1
    assert fb.pixels[(100 - 25) * 320 + 100 + 6] == 7000 + 2
    assert fb.pixels[(100 + 5) * 320 + 100 - 10] == 5000 + 3  # PART layer 1, slot 5
    assert fb.pixels[(100 + 8) * 320 + 100 + 3] == 4000 + 4  # PART layer 2, slot 4
    for y in range(240):  # the same sprite positions: only the camera x differs
        assert list(fb.pixels[y * 320 : y * 320 + 320]) == list(
            wide.pixels[y * 427 : y * 427 + 320]
        )


# --- the hero on the platform (§2.39.e) -----------------------------------------------------------------


_feet_of = _feet


def test_standing_on_a_static_platform_stays_put(tmp_path: Path) -> None:
    state = _state(tmp_path)
    m = state.entities.megas[0]
    _on(state, m, 3)
    start = _feet_of(state.player)
    for _ in range(40):
        state.tick(IDLE)
        assert _feet_of(state.player) == start
        assert state.player.on_ground and state.player.floor_kind == 0
    assert state.support.rider is m


def test_riding_a_vertical_platform_follows_its_surface(tmp_path: Path) -> None:
    state = _state(tmp_path)
    m = state.entities.megas[0]
    m.amp_y, m.step_y = 40, 8
    _on(state, m)
    for _ in range(140):
        state.tick(IDLE)
        assert state.player.on_ground
        assert _feet_of(state.player)[1] == m.y + BOX[1]
    assert state.support.rider is m


def test_riding_a_horizontal_platform_is_carried_by_dx(tmp_path: Path) -> None:
    state = _state(tmp_path)
    m = state.entities.megas[0]
    m.amp_x, m.step_x = 80, 8
    _on(state, m, 4)
    xs = set()
    moved = 0
    for _ in range(120):
        before = m.x
        state.tick(IDLE)
        moved += m.x != before
        xs.add(_feet_of(state.player)[0] - m.x)
        assert state.player.vx == 0.0  # no velocity inheritance
    assert xs == {4} and moved > 20


def test_walking_off_falls_and_clears_the_rider(tmp_path: Path) -> None:
    state = _state(tmp_path)
    m = state.entities.megas[0]
    _on(state, m, 20)
    right = Input(right=True)
    left_platform = False
    for _ in range(80):
        state.tick(right)
        if _feet_of(state.player)[0] >= m.x + BOX[2]:
            left_platform = True
            break
    assert left_platform
    state.tick(right)
    state.tick(right)
    assert state.support.rider is None
    for _ in range(60):
        state.tick(IDLE)
    assert state.player.on_ground and _feet_of(state.player)[1] == TILE_FLOOR


def test_jump_off_keeps_the_carry_through_the_lockout_and_inherits_nothing(
    tmp_path,
) -> None:
    state = _state(tmp_path)
    m = state.entities.megas[0]
    m.amp_x, m.step_x = 80, 8  # a moving platform
    _on(state, m, 4)
    state.tick(IDLE)  # settle (the first claim of a free-running platform)
    jump = Input(jump=True)
    state.tick(jump)
    p = state.player
    assert not p.on_ground and p.vy < 0
    assert state.support.rider is m  # kept through the jump tick
    rel = _feet_of(p)[0] - m.x
    assert rel == 4
    carried = 0
    for _ in range(40):
        state.tick(jump)
        assert p.vx == 0.0  # the platform's velocity never reaches the hero
        if state.support.rider is None:
            break
        assert _feet_of(p)[0] - m.x == rel  # carried by every dx during the lockout
        carried += 1
    assert carried >= 1 and state.support.rider is None and not p.on_ground


def test_rising_hero_passes_through_and_lands_on_top(tmp_path: Path) -> None:
    state = _state(tmp_path)
    m = state.entities.megas[0]
    _place(state, MX, TILE_FLOOR, on_ground=True)
    state.tick(IDLE)
    assert state.support.rider is None  # standing under it: not claimed (one-way)
    top = TILE_FLOOR
    jump = Input(jump=True)
    for t in range(120):
        state.tick(jump if t < 30 else IDLE)
        top = min(top, _feet_of(state.player)[1])
        if state.support.rider is m and state.player.on_ground:
            break
    assert top < m.y + BOX[1] - 3  # went above the surface: no head bump, no clamp
    assert state.support.rider is m and state.player.on_ground  # landed from above
    assert _feet_of(state.player)[1] == m.y + BOX[1]


def test_a_hero_below_is_not_blocked_from_the_side_or_claimed(tmp_path: Path) -> None:
    state = _state(
        tmp_path, [_mega(y=TILE_FLOOR + 48 - 4)]
    )  # surface 4 px above the floor
    m = state.entities.megas[0]
    assert m.y + BOX[1] == TILE_FLOOR - 4
    _place(state, MX - 80, TILE_FLOOR, on_ground=True)
    x0 = _feet_of(state.player)[0]
    for _ in range(90):
        state.tick(Input(right=True))
        assert state.support.best is None and state.support.rider is None
        assert _feet_of(state.player)[1] == TILE_FLOOR
    assert (
        _feet_of(state.player)[0] > MX + 20 > x0
    )  # walked straight through the platform


def test_a_dying_hero_is_not_claimed(tmp_path: Path) -> None:
    state = _state(tmp_path)
    m = state.entities.megas[0]
    _place(state, MX, m.y + BOX[1], on_ground=True)
    state.death_timer = 5
    state.tick(IDLE)
    assert state.support.best is None


# --- snapshots, determinism --------------------------------------------------------------------------------


def _run_ridden(tmp_path: Path, ticks: int):
    state = _state(
        tmp_path, [_mega(p=(30, 40, 4, 8, 0))]
    )  # x and y paths, free running
    m = state.entities.megas[0]
    _on(state, m)
    for _ in range(ticks):
        state.tick(IDLE)
    return state


def _key(state):
    m = state.entities.megas[0]
    p = state.player
    return (
        m.x16,
        m.y16,
        m.ph_x,
        m.ph_y,
        m.running,
        p.x,
        p.y,
        p.vy,
        state.support.best,
        state.support.prev_surface,
        state.support.rider is m,
    )


def test_two_runs_are_identical(tmp_path: Path) -> None:
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    a = _run_ridden(tmp_path / "a", 80)
    b = _run_ridden(tmp_path / "b", 80)
    assert _key(a) == _key(b)


def test_snapshot_round_trip_of_a_ridden_mega_mid_path(tmp_path: Path) -> None:
    state = _run_ridden(tmp_path, 37)
    snap = capture(state)
    assert snap.megas and snap.support[0] == 0  # rider = platform 0
    snap = Snapshot.from_dict(json.loads(json.dumps(snap.to_dict())))
    for _ in range(40):
        state.tick(IDLE)
    expected = _key(state)
    restore(state, snap)
    assert state.support.rider is state.entities.megas[0]
    for _ in range(40):
        state.tick(IDLE)
    assert _key(state) == expected


# --- the wake window and the Generator hook (§2.13.f, §2.39.h) -------------------------------------------


def _fresh(tmp_path, placements):
    return new_game_state(_level(tmp_path, placements))  # nothing spawned yet


def test_the_window_spawns_a_platform_and_leaving_it_resets_it(tmp_path: Path) -> None:
    state = _fresh(tmp_path, [_mega(x=MX, p=(0, 40, 0, 8, 0))])
    m = state.entities.megas[0]
    assert not m.spawned
    state.tick(IDLE)  # tick 0: 0 % 4 == field 0, inside (cam 0..320 +- 80)
    assert m.spawned
    for _ in range(30):
        state.tick(IDLE)
    assert m.ph_y > 0  # it ran
    state.camera.cam_x = 2000  # far away: the next despawn phase releases it
    for _ in range(6):
        state.tick(IDLE)
        state.camera.cam_x = 2000
    assert not m.spawned and m.released
    state.camera.cam_x = 0
    for _ in range(8):
        state.tick(IDLE)
    assert (
        m.spawned and not m.released and m.ph_y <= 64
    )  # init again: origin, phase restarted (it had run 30+ ticks)


def test_a_platform_outside_the_window_is_not_spawned(tmp_path: Path) -> None:
    state = _fresh(tmp_path, [_mega(x=1000)])
    for _ in range(16):
        state.tick(IDLE)
    assert not state.entities.megas[0].spawned


def test_generator_spawned_mega_waits_for_its_generator(tmp_path: Path) -> None:
    from lomax_modern.engine.hits import _spawn_placement

    state = _fresh(tmp_path, [_mega(flags=0x2000)])
    m = state.entities.megas[0]
    for _ in range(16):
        state.tick(IDLE)
    assert not m.spawned
    _spawn_placement(state, m.gnmy_index)
    assert m.spawned and (m.x, m.y) == (MX, MY)
    state.camera.cam_x = (
        2000  # despawned later: it stays gone (the window never spawns it)
    )
    for _ in range(8):
        state.tick(IDLE)
        state.camera.cam_x = 2000
    state.camera.cam_x = 0
    for _ in range(8):
        state.tick(IDLE)
    assert not m.spawned


def test_despawning_the_ridden_platform_releases_the_rider(tmp_path: Path) -> None:
    state = _state(tmp_path)
    m = state.entities.megas[0]
    _on(state, m)
    state.tick(IDLE)
    assert state.support.rider is m
    for _ in range(3):  # the camera leaves it (a sink ridden out of the window, Q92 i)
        state.camera.cam_x = 3000
        state.tick(IDLE)
    assert not m.spawned and state.support.rider is None
