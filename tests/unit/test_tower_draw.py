"""``Turm``, ``Tumble`` and the ``Clock`` as pictures (docs/file-formats.md §2.54.l), synthetic only.

The models are invented boxes with the measured extents (:mod:`tests.fixtures.towers`).  The oracle
of the fast painter is :func:`quad.raster`, which tests a depth per pixel as the original does.
Cost is counted, never timed.
"""

from __future__ import annotations

import importlib
import random
from array import array
from dataclasses import replace
from pathlib import Path

import pytest

from lomax_modern.engine import (
    Input,
    bake,
    load_level,
    new_game_state,
    quad,
    render_tiles,
    tower,
)
from lomax_modern.engine import clock as clock_mod
from lomax_modern.engine.level import ModelArt
from lomax_modern.engine.state import CameraRig
from lomax_modern.renderer import StampCache, new_framebuffer
from tests.fixtures.calls import count_calls
from tests.fixtures.synth import anim_payload, backdrop_world
from tests.fixtures.towers import (
    SINE,
    box,
    texture,
    tower_pixels,
    tumble_art,
    turm_art,
    with_towers,
)
from tests.unit.test_backdrop_render import K7, PARALLAX, make_level, playfield
from tests.unit.test_zoom_planes import _state as _zoom_state

R = importlib.import_module("lomax_modern.engine.render")
RIGHT, IDLE = Input(right=True), Input()
START, TURM, TUMBLE = range(3)
RECORDS = [("Start", 0x10, []), ("Turm", 0x00, []), ("Tumble", 0x00, [])]
FLOOR = 288  # the floor's surface
WIDTH = 1600


def _pixels(pictures, view_w: int = 320, k: int = 1) -> dict[tuple[int, int], int]:
    out = {}
    for _bucket, runs in pictures:
        for y, x, words in runs:
            out.update({(x + i, y): w for i, w in enumerate(words[::k])})
    assert all(0 <= x < view_w and 0 <= y < 240 for x, y in out)
    return out


def _at(nodes, dx: int, dy: int):
    return [
        quad.Node(n.bucket, n.pose, tuple((x + dx, y + dy, z) for x, y, z in n.verts)) for n in nodes
    ]


def _compare(nodes, textures, at, view_w: int = 320) -> tuple[int, int]:
    """``(pixels, wrong ones)`` of the painter against the depth-tested picture."""
    fast = _pixels(quad.paint(nodes, textures, view_w, shift=at), view_w)
    slow = _pixels(quad.raster(_at(nodes, *at), textures, view_w), view_w)
    return len(slow), sum(fast.get(p) != slow.get(p) for p in fast.keys() | slow.keys())


# --- the painter ---------------------------------------------------------------------------------


def test_a_turm_is_painted_as_the_depth_test_shows_it() -> None:
    art, rnd, total, wrong = turm_art(), random.Random(3), 0, 0
    for _ in range(60):
        at = rnd.randrange(-60, 340), rnd.randrange(150, 420)
        n, bad = _compare(tower.turm_nodes(art, SINE, at[1] - 232 - 48 < 0), art.textures, at)
        total, wrong = total + n, wrong + bad
    assert total > 300_000 and wrong < total / 2000  # a texel's border may round either way


def test_a_tumble_at_any_turn_is_painted_as_the_depth_test_shows_it() -> None:
    art, rnd, total, wrong = tumble_art(), random.Random(4), 0, 0
    for _ in range(40):
        rot = tuple(rnd.randrange(-900, 1500) for _ in range(3))
        at = rnd.randrange(0, 320), rnd.randrange(100, 260)
        n, bad = _compare(tower.tumble_nodes(art, SINE, rot), art.textures, at)
        total, wrong = total + n, wrong + bad
    assert total > 200_000 and wrong < total / 200


def test_the_buckets_are_the_originals() -> None:
    turm = tower.turm_nodes(turm_art(), SINE, True)
    assert list(dict.fromkeys(n.bucket for n in turm)) == [110, 126, 156, 186]  # farthest first
    assert {n.bucket for n in tower.tumble_nodes(tumble_art(), SINE, (0, 0, 0))} == {132}


@pytest.mark.parametrize("k", [2, 4])
def test_a_scaled_picture_is_the_plain_one_in_blocks(k: int) -> None:
    art = turm_art()
    nodes = tower.turm_nodes(art, SINE, True)
    pictures = quad.paint(nodes, art.textures, 320, shift=(150, 220), scale=k)
    fb, plain = new_framebuffer(320, 240, 7, k), new_framebuffer(320, 240, 7, words=True)
    for _bucket, runs in pictures:
        quad.draw_wide(fb, runs)
    for _bucket, runs in quad.paint(nodes, art.textures, 320, shift=(150, 220)):
        quad.draw_wide(plain, runs)
    for y in range(240):
        assert list(fb.row_words(y, 0, 320)) == list(plain.row_words(y, 0, 320))
        for line in range(1, k):
            at = (y * k + line) * fb.pw
            assert fb.pixels[at : at + fb.pw] == fb.pixels[y * k * fb.pw : (y * k + 1) * fb.pw]


# --- in a level ----------------------------------------------------------------------------------


def _state(tmp_path: Path, *things, view_w: int = 320, tiles=None, art: bool = True):
    """A flat floor of 1600 px and the given placements."""
    gnmy = [(START, 64, FLOOR, 0, (1,), None), *((k, x, y, 0x100, (), None) for k, x, y in things)]
    if len(things) % 2:
        gnmy.append((TURM, 5000, 0, 0x2100, (), None))  # the writer wants an even word count
    plane = {
        "w": WIDTH // 16,
        "h": 24,
        "collision": {(x, FLOOR // 16): 0xC0 for x in range(WIDTH // 16)},
        "tiles": tiles or {},
        "gnmy": gnmy,
    }
    path = tmp_path / "T.WLD"
    path.write_bytes(backdrop_world([plane], records=RECORDS))
    level = load_level(path)
    state = new_game_state(with_towers(level) if art else level, view_w=view_w)
    state.entry = None
    return state


def _stand(state, x: float) -> None:
    p = state.player
    p.x, p.y, p.vx, p.vy, p.on_ground = x - p.width / 2, FLOOR - p.height, 0.0, 0.0, True
    state.camera = CameraRig.snap(state.level, p, state.view_w)


def _hero_pixels(state) -> set[int]:
    shown = list(render_tiles(state.level, state).pixels)
    hidden = state.player.x
    state.player.x = -500.0
    bare = list(render_tiles(state.level, state).pixels)
    state.player.x = hidden
    return {i for i, (a, b) in enumerate(zip(shown, bare)) if a != b}


def test_the_near_tower_of_a_turm_hides_the_hero_and_the_far_one_does_not(tmp_path) -> None:
    state = _state(tmp_path, (TURM, 700, FLOOR))
    # the near tower's middle is 1.27 times its distance from the screen's middle, the far one's 0.79
    for x, hidden in ((750, True), (610, False)):
        _stand(state, x)
        for _ in range(8):
            state.tick(IDLE)
        (turm,) = [t for t in state.entities.turms if t.spawned]
        assert turm.y == FLOOR + 10
        assert len(tower_pixels(state, kind="turms")) > 8000
        turms, state.entities.turms = state.entities.turms, []
        whole = _hero_pixels(state)
        state.entities.turms = turms
        assert len(whole) > 100
        assert (len(_hero_pixels(state)) < len(whole) / 4) is hidden


def test_the_far_parts_are_behind_the_tiles_and_the_near_ones_before_them(tmp_path) -> None:
    wall = {(x, y): 1 for x in range(30, 60) for y in range(24)}
    open_, walled = (_state(tmp_path, (TURM, 700, FLOOR), tiles=t) for t in ({}, wall))
    for state in (open_, walled):
        _stand(state, 650)
        for _ in range(8):
            state.tick(IDLE)
    near = {
        y * 320 + x + i
        for bucket, runs in tower.tower_pictures(open_, open_.camera.cam_x, open_.camera.cam_y, 320)
        if bucket > R.TILE_DEPTH  # the near tower and the near half of the walkway
        for y, x, words in runs
        for i in range(len(words))
    }
    assert len(near) > 5000
    assert tower_pixels(open_, kind="turms") - near  # the far tower and the walkway show ...
    assert tower_pixels(walled, kind="turms") <= near  # ... but not through a wall


@pytest.mark.parametrize("view_w", [320, 426])
@pytest.mark.parametrize("x", [700, WIDTH - 147])
def test_a_tumble_falls_on_the_tick_the_hero_comes_by_and_never_stops_him(tmp_path, view_w, x) -> None:
    """Walked by input.  1453 is as far from the level's end as the last ``Tumble`` of 1.0."""
    paths = []
    for things in ([(TUMBLE, x, FLOOR)], []):
        state = _state(tmp_path, *things, view_w=view_w)
        _stand(state, x - 130)
        path, tumble = [], (state.entities.tumbles or [None])[0]
        fell = None
        for n in range(320):
            feet = int(state.player.x + state.player.width / 2)
            state.tick(RIGHT if feet < x + 40 else IDLE)
            path.append((state.player.x, state.player.y, state.player.vx, state.player.vy))
            if tumble is None:
                continue
            if fell is None:
                middle = min(feet, WIDTH - 160)
                assert tumble.triggered is (tumble.spawned and abs(x - middle) < 16)
                if n == 20:
                    whole = tower_pixels(state, kind="tumbles")
                    assert len(whole) > 6000
                if tumble.triggered:
                    fell = n
                    assert tumble.y == FLOOR
            elif not tumble.spent:
                assert tumble.y == FLOOR + n - fell  # one pixel a tick
                if n - fell == 60:
                    leaning = tower_pixels(state, kind="tumbles")
                    assert 1000 < len(leaning) < len(whole)
                    assert min(leaning) // view_w > min(whole) // view_w + 40  # its top came down
        paths.append(path)
        if tumble is not None:
            assert fell is not None and tumble.spent and not tumble.spawned
            assert tower_pixels(state, kind="tumbles") == set()
    assert paths[0] == paths[1]  # the hero walks as if it were not there


def test_a_level_without_the_model_lists_draws_no_tower(tmp_path) -> None:
    state = _state(tmp_path, (TURM, 700, FLOOR), (TUMBLE, 640, FLOOR), art=False)
    _stand(state, 600)
    for _ in range(8):
        state.tick(IDLE)
    assert state.entities.turms[0].spawned and state.level.turm_art is None
    assert tower_pixels(state, kind="turms") == tower_pixels(state, kind="tumbles") == set()


def test_a_tower_that_is_not_awake_is_not_drawn(tmp_path) -> None:
    state = _state(tmp_path, (TURM, 700, FLOOR), (TUMBLE, 640, FLOOR))
    _stand(state, 600)
    for _ in range(8):
        state.tick(IDLE)
    for kind in ("turms", "tumbles"):
        assert tower_pixels(state, kind=kind)
        for thing in getattr(state.entities, kind):
            thing.spawned = False
        assert tower_pixels(state, kind=kind) == set()


@pytest.mark.parametrize(("bucket", "over"), [(133, False), (139, False), (144, True), (149, True)])
def test_quads_are_sorted_against_the_tiles_by_their_bucket(tmp_path, monkeypatch, bucket, over) -> None:
    """In the tiles' own bucket the quads come last (§2.65.c)."""
    state = _state(tmp_path, (TURM, 700, FLOOR), tiles={(x, y): 1 for x in range(60) for y in range(24)})
    _stand(state, 600)
    words = array("H", texture(9).words[:8])
    strip = [(bucket, [(20, 30, words)])]
    monkeypatch.setattr(R, "tower_pictures", lambda *_a: list(strip))
    at = 20 * 320 + 30
    shown = list(render_tiles(state.level, state).pixels[at : at + 8])
    assert (shown == list(words)) is over


@pytest.mark.parametrize("k", [1, 2])
def test_the_block_copies_of_a_tower_level_change_no_pixel(tmp_path, monkeypatch, k) -> None:
    tiles = {(x, y): 1 + (x * 3 + y) % 6 for x in range(100) for y in range(14, 24) if (x + y) % 5}
    state = _state(tmp_path, (TURM, 700, FLOOR), (TUMBLE, 620, FLOOR), tiles=tiles)
    _stand(state, 600)
    for _ in range(40):
        state.tick(RIGHT)
    fast = list(render_tiles(state.level, state, sprite_scale=k).pixels)
    monkeypatch.setattr(bake, "ENABLED", False)
    assert list(render_tiles(state.level, state, sprite_scale=k).pixels) == fast


# --- what it costs -------------------------------------------------------------------------------


@pytest.fixture
def _cold(monkeypatch):
    for name, size in (("_PICTURES", 24), ("_MODELS", 8)):
        monkeypatch.setattr(tower, name, StampCache(size))
    monkeypatch.setattr(quad, "_STRETCHED", StampCache(512))


@pytest.mark.usefixtures("_cold")
def test_a_standing_camera_paints_nothing_and_a_moving_one_a_few_calls_a_row(tmp_path) -> None:
    state = _state(tmp_path, (TURM, 700, FLOOR), (TUMBLE, 640, FLOOR), view_w=426)
    _stand(state, 600)
    for _ in range(8):
        state.tick(IDLE)

    def draw(cam_x: int):
        return tower.tower_pictures(state, cam_x, 100, 426)

    shown = len(_pixels(draw(400), 426))
    assert shown > 25_000
    assert count_calls(lambda: draw(400)) < 60
    for x in range(401, 465):  # one walk past: the stretched rows are found
        draw(x)
    rows = sum(len(runs) for _b, runs in draw(470))
    assert count_calls(lambda: draw(471)) < 6 * rows < shown / 2

    def again() -> int:
        tower._PICTURES = StampCache(24)
        return count_calls(lambda: draw(471))

    warm = again()
    quad._STRETCHED = StampCache(512)
    assert warm < again()  # the stretched rows are kept from picture to picture


@pytest.mark.usefixtures("_cold")
def test_a_falling_tumble_costs_calls_by_the_row_not_by_the_pixel() -> None:
    art = tumble_art()
    pictures = []

    def draw() -> None:
        nodes = tower.tumble_nodes(art, SINE, (-108, 31, 279))
        pictures.append(quad.paint(nodes, art.textures, 320, shift=(170, 170)))

    calls = count_calls(draw)
    rows = sum(len(runs) for _b, runs in pictures[0])
    assert len(_pixels(pictures[0])) > 10_000 and calls < 2500 + 12 * rows


# --- the clock tower -----------------------------------------------------------------------------


def _clock_art() -> ModelArt:
    eaves = []
    for (ax, az), (bx, bz) in (
        ((-1, -1), (1, -1)), ((-1, 1), (-1, -1)), ((1, 1), (-1, 1)), ((1, -1), (1, 1)),
    ):  # fmt: skip
        out = (ax * 32, -80, az * 32), (bx * 32, -80, bz * 32), (bx * 45, -65, bz * 45), (ax * 45, -65, az * 45)
        eaves += [(2, out), (3, (out[1], out[0], out[3], out[2]))]
    lists = (
        box(32, -80, 0, -32, 32, 0, 1),
        box(32, 0, 48, -32, 32, 0, 1),
        tuple(eaves),
        box(32, -160, -80, -32, 32, 0, 1),
        *(box(24, y, y + 48, -24, 24, 0, 1) for y in (48, 96, 144)),
    )
    return ModelArt(tuple(texture(30 + i, 58, 40) for i in range(4)), lists)


def test_the_clock_tower_is_painted_as_the_depth_test_shows_it() -> None:
    art = _clock_art()
    lists = clock_mod.clock_nodes(art, 0, SINE)
    assert sum(map(len, lists)) == clock_mod.QUAD_COUNT
    assert len({n.bucket for part in lists for n in part}) == 1
    total = wrong = 0
    for x in range(-20, 341, 40):
        for y in (87, 130, 199):  # the camera of 2.0 is held between 32 and 144
            n, bad = _compare(clock_mod.back_to_front(lists, y), art.textures, (x, y))
            total, wrong = total + n, wrong + bad
    assert total > 300_000 and wrong < total / 250


def test_the_clock_slides_with_the_tiles_and_no_frame_paints_more_than_its_share(monkeypatch) -> None:
    art = _clock_art()
    painter = clock_mod._Painter()
    lists = clock_mod.clock_nodes(art, 0, SINE)
    painted = []

    def make(key, picture):
        x, y = key[1]
        for node in quad.painting(
            picture, clock_mod.back_to_front(lists, y), art.textures, 328, (-4, 244), (x + 4, y), 1
        ):
            painted.append(node)
            yield node

    worst, last = 0, None
    for i, x in enumerate(range(200, 100, -2)):  # a walk of 2 px a tick
        painted.clear()
        picture, cell = painter.get("m", (x, 130), (), make)
        ((_bucket, runs),) = picture.items()
        pixels = _pixels([(0, quad.moved(runs, x - cell[0] - 4, 130 - cell[1], 320, 240, 1))])
        assert abs(x - cell[0]) <= clock_mod.CELL // 2
        assert _compare(clock_mod.back_to_front(lists, 130), art.textures, (x, 130))[0] == pytest.approx(
            len(pixels), rel=0.02
        )
        if last is not None and cell == last[0]:  # inside a square the picture only slides
            assert {(px + 2, py) for px, py in pixels if px < 317} == {p for p in last[1] if 1 < p[0]}
        last = (cell, set(pixels))
        if i > 8:
            worst = max(worst, len(painted))
    assert 0 < worst <= clock_mod.QUADS_AHEAD


def test_the_clock_is_drawn_in_its_island_and_only_when_it_is_awake(tmp_path, monkeypatch) -> None:
    state = _zoom_state(tmp_path)
    level = replace(state.level, clock_art=_clock_art())
    state.level = level
    monkeypatch.setattr(clock_mod, "_PAINTER", clock_mod._Painter())
    clock = clock_mod.Clock(place_x=state.camera.cam_x + 160, place_y=130, flags=0)

    def frame(clocks, k: int = 1) -> list[int]:
        state.entities.clocks = clocks
        return list(render_tiles(level, state, sprite_scale=k).pixels)

    bare = frame([])
    clock.spawned = True
    assert sum(a != b for a, b in zip(frame([clock]), bare)) > 5000
    bare2 = frame([], 2)
    assert sum(a != b for a, b in zip(frame([clock], 2), bare2)) > 20_000
    clock.spawned = False
    assert frame([clock]) == bare


# --- the backdrop's joined sky -------------------------------------------------------------------


def _three_part_sky(tmp_path: Path, drifts=(-17, -17, -17)):
    size = 10
    art = bytes((1 + (x * 5 + y * 3) % 60) for y in range(size) for x in range(size))
    records = [("ScrollMap", 0x71, []), ("Parallax", K7, [("PARA", [(1, 1, 0, 0, 0)])]), ("O", 0x30, [])]
    gnmy = [
        (PARALLAX, 8 * i, 3, 0, (24, 0, drift & 0xFFFF, 0, 0, 0, 0), None) for i, drift in enumerate(drifts)
    ]
    sky = {"w": 4, "h": 4, "gnmy": gnmy}
    return make_level(
        tmp_path, [playfield(), sky], (1,), records=records, sprites=[anim_payload(1, width=size, height=size, flags=4, pixels=art)]
    )


@pytest.mark.parametrize("k", [1, 2])
@pytest.mark.parametrize("drifts", [(-17, -17, -17), (-17, 5, -17)])
def test_a_sky_in_three_parts_is_one_bitmap_and_the_same_picture(tmp_path, monkeypatch, k, drifts) -> None:
    cache = R.BackdropCache(_three_part_sky(tmp_path, drifts))
    assert [layer[0] for layer in cache.layers] == ["sky"] * 3
    for ticks in (0, 7, 100, 611):
        got = []
        for enabled in (True, False):
            monkeypatch.setattr(bake, "ENABLED", enabled)
            fb = new_framebuffer(90, 40, 9, k, words=True)
            cache.draw(fb, 13, 2, ticks)
            got.append(fb.pixels)
        assert got[0] == got[1] and len(set(got[0])) > 10
    joined = cache._panorama(k)
    assert [joined.get(i, "own") is None for i in range(3)] == [False, *[len(set(drifts)) == 1] * 2]
