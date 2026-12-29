"""What a frame of a zoom section (2.0, 2.1, 4.0) and a level change may cost, counted, never timed.

Synthetic worlds only.  The causes these guard against: turned swing leaves put on the screen one
pixel at a time, upright sprites copied pixel by pixel at scale 1, a frame kept as a list of Python
numbers, and a level change that decodes the same world files dozens of times.
"""

from __future__ import annotations

import random
from array import array
from types import SimpleNamespace

import pytest

from lomax_modern import anim_clip, wld
from lomax_modern.anim_nmy import AnimPixels
from lomax_modern.engine import bake, load_level, quad, render_tiles, rotate, zoomplane
from lomax_modern.engine.level import PlacedSprite
from lomax_modern.engine.render import draw_placed_sprites, prepare_scaled_art
from lomax_modern.renderer import Framebuffer, Palette565, new_framebuffer
from tests.fixtures.calls import count_calls
from tests.unit.test_plane_life import state  # noqa: F401 (the two-island world, a fixture)

PALETTE = Palette565(0, tuple(range(2000, 2256)))


def _leaf(size: int, x: int, y: int, rot: int) -> PlacedSprite:
    rnd = random.Random(size)
    art = tuple(rnd.choice((0, 0, 3, 5, 9)) for _ in range(size * size))
    entry = SimpleNamespace(name="Schaukel")
    return PlacedSprite(entry, x, y, size, size, art, None, rot, (x + 2, y + 1))


def _views(kind: str):
    """``(the framebuffer, what is drawn into)``."""
    base = new_framebuffer(120, 100, 7, words=kind != "plain")
    zoom = {"zoomed": 750, "near": 1379}.get(kind)  # behind him; in front, while he crosses
    if zoom is None:
        return base, base
    return base, zoomplane.ZoomFramebuffer(base, zoom, zoomplane.plane_offsets(zoom, 5, 40, 120))


@pytest.mark.parametrize("kind", ["plain", "words", "zoomed", "near"])
@pytest.mark.parametrize("rot", [0, 1, 90, 256, 700, -128])
def test_a_placed_sprite_is_the_pixel_by_pixel_picture(kind, rot) -> None:
    w, h = _views(kind)[1].width, _views(kind)[1].height
    places = [(40, 40), (400, 40), (30, -9), (30, h - 9)] + [(x, 30) for x in range(-20, w + 20, 7)]
    for x, y in places:
        (fast, into), (slow, dots) = _views(kind), _views(kind)
        sprite = _leaf(20, x, y, rot)
        draw_placed_sprites(into, [sprite], PALETTE, 0, 0)
        if zoomplane.ZoomFramebuffer is type(dots) and not rot:  # an upright sprite is stretched as a whole
            dots.blit_sprite(sprite.indices, 20, 20, PALETTE, x, y)
        else:
            pix: dict[int, int] = {}
            size = dots.width, dots.height
            rotate.blit_rotated(
                pix, *size, PALETTE.words, sprite.indices, 20, 20, x, y, rot, sprite.pivot
            )
            for at, word in pix.items():
                dots.set(at % dots.width, at // dots.width, word)
        assert fast.to_bytes() == slow.to_bytes()


@pytest.mark.parametrize("kind", ["plain", "words", "zoomed"])
@pytest.mark.parametrize("rot", [0, 90])
def test_a_sprites_cost_does_not_follow_its_area(kind, rot) -> None:
    """A 64 x 64 sprite of 4096 pixels: a few calls a row at most, once its stamp is made."""
    _base, into = _views(kind)
    sprite = _leaf(64, 20, 20, rot)
    into.set = lambda *_a: pytest.fail("drawn pixel by pixel")

    def draw() -> None:
        draw_placed_sprites(into, [sprite], PALETTE, 0, 0)

    draw()
    # the art is noise, so a row has many runs: count by run, not by row
    runs = len(rotate.turned(PALETTE, sprite.indices, 64, 64, -2, -1, rot)[0].runs)
    assert count_calls(draw) < 40 + 4 * runs


def test_a_turned_sprite_out_of_sight_is_not_turned(monkeypatch) -> None:
    monkeypatch.setattr(rotate, "_turned", lambda *_a: pytest.fail("turned"))
    fb = Framebuffer(120, 100)
    for x, y in ((-40, 50), (150, 50), (50, -40), (50, 130)):  # 20 x 20, pivot in its corner
        draw_placed_sprites(fb, [_leaf(20, x, y, 90)], PALETTE, 0, 0)


def test_art_that_can_change_is_not_kept() -> None:
    art = [3] * 16
    draws = []
    for word in (3, 5):
        art[:] = [word] * 16
        stamp, _x, _y = rotate.turned(PALETTE, art, 4, 4, 0, 0, 256)
        draws.append({w for *_at, words in stamp.runs for w in words})
    assert draws == [{2003}, {2005}]


# --- the frame ------------------------------------------------------------------------------------


def test_a_zoom_frame_is_block_copies_into_an_array(state, monkeypatch) -> None:  # noqa: F811
    s = state
    prepare_scaled_art(s.level, 1)
    frame = render_tiles(s.level, s)
    assert isinstance(frame.pixels, array) and (frame.width, frame.height) == (320, 240)
    for _ in range(20):  # the pieces around the view are made one per frame
        render_tiles(s.level, s)
    calls = count_calls(lambda: render_tiles(s.level, s))
    assert count_calls(lambda: render_tiles(s.level, s)) == calls  # a standing view builds nothing
    assert calls < 3000
    monkeypatch.setattr(bake, "ENABLED", False)
    plain = render_tiles(s.level, s)
    assert isinstance(plain.pixels, list) and plain.to_bytes() == frame.to_bytes()


def test_a_level_without_zoom_keeps_the_list(tmp_path) -> None:
    fb, words = Framebuffer(40, 30, 5), new_framebuffer(40, 30, 5, words=True)
    assert type(new_framebuffer(40, 30, 5)) is Framebuffer
    for target in (fb, words):
        target.fill_rect(-3, 4, 20, 9, 70)
        target.write_row(6, 11, (1, 2, 3))
        target.set(39, 29, 9)
        target.blit_sprite((0, 1, 2, 3), 2, 2, PALETTE, 38, 12)
        target.blit_sprite_alpha((4, 0, 2, 3), 2, 2, PALETTE, 5, 5, 138)
    assert fb.to_bytes() == words.to_bytes()


# --- the footbridge -------------------------------------------------------------------------------


def _node(x0: int, x1: int) -> quad.Node:
    return quad.Node(144, 0, ((x0, 100, 0), (x1, 100, 0), (x1, 140, 0), (x0, 140, 0)))


def test_a_footbridge_beside_the_view_costs_no_row(monkeypatch) -> None:
    texture = quad.Texture(8, 8, tuple(range(64)))
    monkeypatch.setattr(quad, "ceil", lambda _v: pytest.fail("a row was looked at"))
    for x0 in (-200, 330):
        assert quad.raster([_node(x0, x0 + 60)], (texture,), 320) == [(144, [])]


def test_a_footbridge_at_the_edge_keeps_its_visible_columns() -> None:
    texture = quad.Texture(8, 8, tuple(range(64)))
    for x0 in (-30, 290):
        ((_bucket, runs),) = quad.raster([_node(x0, x0 + 60)], (texture,), 320)
        columns = {x + i for _y, x, words in runs for i in range(len(words))}
        assert columns == set(range(max(x0, 0), min(x0 + 60, 320)))


def test_a_model_is_turned_once_however_the_camera_moves(monkeypatch) -> None:
    sine = tuple((k * 97) % 16384 for k in range(1024))
    quads = ((0, ((1, 2, 3), (4, 5, 6), (7, 8, 9), (1, 1, 1))),)
    turns = []
    real = quad._turn_vertex
    monkeypatch.setattr(quad, "_turn_vertex", lambda *a: turns.append(1) or real(*a))
    first = quad.queue_list(quads, (0x2C, 0, 0), (0, 0, 0), 0, sine)
    second = quad.queue_list(quads, (0x2C, 0, 0), (-7, 3, 0), 0, sine)
    assert len(turns) == 4
    assert [(x - 7, y + 3, z) for x, y, z in first[0].verts] == list(second[0].verts)


# --- the level change -----------------------------------------------------------------------------


def test_the_next_sub_level_decodes_nothing_again(state, monkeypatch) -> None:  # noqa: F811
    path = state.level.path
    reads, sprites, records = [], [], []

    def counted(module, name: str, into: list) -> None:
        real = getattr(module, name)
        monkeypatch.setattr(module, name, lambda *a, **k: into.append(1) or real(*a, **k))

    counted(wld, "parse_file", reads)
    counted(anim_clip, "decode_anim", sprites)
    counted(anim_clip, "decode_nmy", records)
    again = load_level(path, playfield=1, hero_planes=(), backdrop_planes=(2, 3))
    assert again.playfield == 1 and (reads, sprites, records) == ([], [], [])


def test_a_changed_world_file_is_read_again(tmp_path) -> None:
    path = tmp_path / "A.WLD"
    world = wld.World([wld.Chunk("CELL", b"CELL", 4, b"abcd", 0)])
    wld.write_file(world, path)
    first = wld.shared_file(path)
    assert wld.shared_file(path) is first
    wld.write_file(wld.World([wld.Chunk("CELL", b"CELL", 8, b"abcdefgh", 0)]), path)
    assert wld.shared_file(path).chunks[0].payload == b"abcdefgh"


def test_what_a_world_keeps_ends_with_its_chunks() -> None:
    world = wld.World([wld.Chunk("CELL", b"CELL", 4, b"abcd", 0)])
    made = []
    for _ in range(3):
        world.once("n", lambda: made.append(1) or len(made))
    assert made == [1]
    world.chunks.append(wld.Chunk("CELL", b"CELL", 4, b"efgh", 12))
    assert world.once("n", lambda: made.append(1) or len(made)) == 2


def test_the_content_box_is_the_pixel_by_pixel_one() -> None:
    rnd = random.Random(4)
    for _ in range(200):
        w, h = rnd.randrange(1, 9), rnd.randrange(1, 9)
        art = tuple(rnd.choice((0, 0, 0, 0, 0, 0, 7)) for _ in range(w * h))
        solid = [(i % w, i // w) for i, index in enumerate(art) if index]
        xs, ys = [x for x, _ in solid], [y for _, y in solid]
        want = (min(xs), min(ys), max(xs), max(ys)) if solid else None
        assert anim_clip._content_bbox(AnimPixels(w, h, art)) == want
