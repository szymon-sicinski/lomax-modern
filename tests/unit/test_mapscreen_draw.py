"""MAP-07: the map's drawing, with a fabricated picture and fabricated sprites.

Every sprite is a flat block of its own palette index, and every palette word is
``slot << 8 | index``, so a pixel says which art is on top.
"""

from __future__ import annotations

import pytest

from lomax_modern import art, wld
from lomax_modern.anim_nmy import GnmyEntry
from lomax_modern.engine import mapscreen as m
from lomax_modern.engine.hud import HudClip, HudSprite
from lomax_modern.renderer import Palette565, mix565, new_framebuffer, rgb565_to_rgb8

MINI, MINI_AIR, STRIP, TREE, STUMP, HORN, WIZARD, CRATE = range(200, 208)
FILL, FRAME, FACE, LEMMING, COIN = 150, 151, 180, 181, 182
ARROW, GLYPH, DIGIT = 40, 100, 160
#: Plane columns are 16 px; column c holds index c + 1.  Rows 6 and below only.
COLS, FIRST_ROW = 60, 6
NODES = ((88, 181), (139, 170), (160, 160), (400, 170), (650, 180), (900, 190))


def _sprite(index, w, h, dx=0, dy=0, slot=None, flags=0) -> HudSprite:
    return HudSprite(dx, dy, w, h, (index,) * (w * h), slot, flags=flags)


def _palette(slot: int) -> Palette565:
    return Palette565(slot, tuple(slot << 8 | i for i in range(256)))


def _picture() -> tuple[art.PlaneSection, tuple[art.Cell, ...]]:
    cells = tuple(art.Cell(i, bytes([i]) * art.CELL_SIZE) for i in range(COLS + 1))
    tiles = tuple(
        art.TileRecord(i, tuple(art.TileSlot(i, 0) for _ in range(4))) for i in range(COLS + 1)
    )
    words = tuple(
        art.MapCell(x + 1 if y >= FIRST_ROW else 0, 0) for y in range(15) for x in range(COLS)
    )
    chunk = wld.Chunk("HEAD", b"HEAD", 0, b"", 0)
    section = art.PlaneSection(chunk, chunk, chunk, tiles, art.MapPlane(COLS, 15, words, b""))
    return section, cells


def _data(view_w: int) -> m.MapData:
    picture, cells = _picture()
    placements = [
        GnmyEntry(0, 0, x, y, 0, (n + 1,), None, "Little Hero") for n, (x, y) in enumerate(NODES)
    ]
    placements.append(GnmyEntry(0, 0, 53, 100, 0, (), None, "MapTrapdoor"))
    return m.map_data(picture, cells, art.Palette(1, ()), placements, view_w)


def _art(front=(True, False, True, True, True, True)) -> m.MapArt:
    triangle = tuple(
        ARROW if x <= 12 - 3 * abs(y - 4) else 0 for y in range(9) for x in range(13)
    )
    clips = {
        "Display.KLEI": HudClip(
            "Display", "KLEI", tuple((_sprite(DIGIT + d, 5, 7, -3, -7),) for d in range(10))
        ),
        "Display.ZWEI": HudClip("Display", "ZWEI", ((_sprite(FACE, 29, 25, -15, -32),),)),
        "Display.DREI": HudClip("Display", "DREI", ((_sprite(LEMMING, 22, 20, -11, -29),),)),
        "Display.VIER": HudClip("Display", "VIER", ((_sprite(COIN, 16, 15, -7, -25),),) * 8),
    }
    return m.MapArt(
        palettes=tuple(_palette(s) for s in range(10)),
        miniature=((_sprite(MINI, 16, 16, -8, -16),), (_sprite(MINI_AIR, 16, 16, -8, -16),)),
        front=front,
        # One wide piece per scroll ratio, over every node's height.
        strip=((0, 186, 110, (_sprite(STRIP, 1200, 4, 0, -10),)),),
        tree=(_sprite(TREE, 8, 8),),
        stump=(
            _sprite(STUMP, 24, 8, 0, -50),
            _sprite(HORN, 8, 8, 16, -50, flags=0x102),
        ),
        wizard=(_sprite(WIZARD, 16, 8, 8, 0),),
        crate=(_sprite(CRATE, 8, 8),),
        arrow=HudSprite(0, 0, 13, 9, triangle, 6),
        font=tuple((_sprite(GLYPH + k, 8, 8, 0, 4, 6),) for k in range(46)),
        window_fill=((),) * 8 + ((_sprite(FILL, 16, 16, slot=7),),),
        window_frame=((_sprite(FRAME, 4, 4, slot=6),),) * 8,
        hud_clips=clips,
    )


def _view(**over) -> m.MapView:
    base = dict(  # noqa: C408
        section=0, miniature=NODES[0], left_active=False, right_active=True,
        lives=3, lemmings=12, coins=45,
    )  # fmt: skip
    return m.MapView(**{**base, **over})


def _draw(view_w: int = 320, scale: int = 1, map_art: m.MapArt | None = None, **over):
    fb = new_framebuffer(view_w, 240, 0, scale)
    m.draw_map(fb, _data(view_w), map_art or _art(), _view(**over))
    return fb


@pytest.mark.parametrize("view_w", [320, 426])
@pytest.mark.parametrize("section", range(6))
def test_the_label_counts_from_one(view_w: int, section: int) -> None:
    fb = _draw(view_w, section=section)
    left = view_w // 2 - 28
    read = []
    for j in range(7):
        word = fb.pixel(left + 8 * j + 4, m.LABEL_Y + 3)
        k = (word & 0xFF) - GLYPH
        read.append(" " if word == 0 else chr(65 + k) if k < 26 else str(k - 26))
    assert "".join(read) == f"LEVEL {section + 1}" == m.label_text(section)
    assert fb.pixel(left - 1, m.LABEL_Y + 3) == fb.pixel(left + 56, m.LABEL_Y + 3) == 0
    assert fb.pixel(left, m.LABEL_Y - 1) == fb.pixel(left, m.LABEL_Y + 8) == 0


@pytest.mark.parametrize("left", [False, True])
@pytest.mark.parametrize("right", [False, True])
def test_an_active_arrow_is_twice_as_bright_an_inactive_one_as_stored(left, right) -> None:
    stored = _art().palettes[6].word(ARROW)
    bright = m.brightened(_art().palettes[6]).word(ARROW)
    assert stored != bright
    data = _data(320)
    fb = _draw(left_active=left, right_active=right)
    # Row 4 is the whole width; column 1 of row 0 tells which way the triangle points.
    for rect, active, tip_x, base_x in (
        (data.left_arrow, left, 0, 12),
        (data.right_arrow, right, 12, 0),
    ):
        want = bright if active else stored
        assert fb.pixel(rect.x + tip_x, rect.y + 4) == want
        assert fb.pixel(rect.x + base_x, rect.y) == want
        assert fb.pixel(rect.x + tip_x, rect.y) == 0


def test_brightened_doubles_each_channel_and_clips() -> None:
    words = (0, 4 << 11 | 10 << 5 | 20) + (0,) * 254
    out = m.brightened(Palette565(0, words))
    r, g, b = rgb565_to_rgb8(out.word(1))
    assert (r >> 3, g >> 2, b >> 3) == (8, 20, 31)  # blue 20 * 2 clips at 31
    assert out.word(0) == 0


@pytest.mark.parametrize("view_w", [320, 426])
def test_the_panel_holds_the_three_counts_and_nothing_else(view_w: int) -> None:
    fb = _draw(view_w)
    data = _data(view_w)
    shift = view_w - 320
    panel = data.panel
    inside = {
        (x, y): fb.pixel(x, y)
        for y in range(panel.y, panel.y + panel.h)
        for x in range(panel.x, panel.x + panel.w)
    }
    fill = fb.pixel(panel.x + 40, panel.y + 12)  # between the face and the digits' top
    frame = 6 << 8 | FRAME
    boxes = {  # index -> (x, y, w, h) at 320
        FACE: (183, 46, 29, 25),
        DIGIT + 3: (220, 55, 5, 7),  # 3 lives: no tens digit
        LEMMING: (232, 48, 22, 20),
        DIGIT + 1: (256, 55, 5, 7),
        DIGIT + 2: (262, 55, 5, 7),
        COIN: (274, 51, 16, 15),
        DIGIT + 4: (292, 55, 5, 7),
        DIGIT + 5: (298, 55, 5, 7),
    }
    for index, (x, y, w, h) in boxes.items():
        drawn = {p for p, word in inside.items() if word == index}
        assert drawn == {
            (i, j) for i in range(x + shift, x + shift + w) for j in range(y, y + h)
        }, index
    assert set(inside.values()) <= {0, fill, frame, *boxes}
    assert fill == mix565(7 << 8 | FILL, 0, 130)  # blended (A.5), here over black
    assert fill not in (0, frame, *boxes) and frame in inside.values()
    assert fb.pixel(panel.x + 8, panel.y + panel.h - 1) == 0  # nothing below the window


def test_the_window_pieces_of_a_7_by_1_call() -> None:
    pieces = m.window_pieces(188, 50, 7, 1)
    assert len(pieces) == 7 + 4 + 2 * 7 + 2
    assert [p for p in pieces if p[0] == 8] == [(8, 188 + 16 * i, 50) for i in range(7)]
    assert {(0, 172, 34), (1, 300, 34), (2, 300, 66), (3, 172, 66)} <= set(pieces)
    assert {(5, 300, 50), (7, 172, 50), (4, 188, 34), (6, 188, 66)} <= set(pieces)


@pytest.mark.parametrize(
    ("view_w", "x", "cam"),
    [(320, 88, 0), (320, 400, 240), (320, 900, 640), (426, 88, 0), (426, 400, 187),
     (426, 900, 534)],
)  # fmt: skip
def test_the_camera_follows_the_miniature_and_clamps(view_w, x, cam) -> None:
    fb = _draw(view_w, miniature=(x, 120))
    for sx in (0, view_w - 1):  # picture words are slot 1, index column + 1
        assert fb.pixel(sx, 200) == 1 << 8 | (cam + sx) // 16 + 1
    assert fb.pixel(x - cam, 112) == MINI


def test_stump_wizard_horn_order_and_screen_places() -> None:
    for view_w in (320, 426):
        fb = _draw(view_w)
        x = view_w - 320 + 280
        assert fb.pixel(x, 136) == STUMP
        assert fb.pixel(x + 8, 136) == WIZARD  # over the stump
        assert fb.pixel(x + 16, 136) == HORN  # over the wizard
        assert fb.pixel(50, 186) == TREE
        assert fb.pixel(50, 100) == CRATE


def test_a_back_node_is_behind_the_island_strip_and_a_front_node_before_it() -> None:
    strip_over = m.MapArt(**{**_art().__dict__, "strip": ((0, 176, 110, (_sprite(STRIP, 900, 8),)),)})
    front = _draw(map_art=strip_over, section=0, miniature=(88, 181))
    back = _draw(map_art=strip_over, section=1, miniature=(88, 181))
    assert front.pixel(88, 178) == MINI
    assert back.pixel(88, 178) == STRIP


def test_the_strip_scrolls_at_its_own_ratio() -> None:
    one = m.MapArt(**{**_art().__dict__, "strip": ((500, 100, 110, (_sprite(STRIP, 4, 4),)),)})
    fb = _draw(map_art=one, miniature=(360, 120))  # camera 200
    assert fb.pixel(500 - 220, 100) == STRIP
    assert fb.pixel(500 - 221, 100) != STRIP


def test_the_miniature_hops_with_both_frames() -> None:
    assert _draw(tick=29).pixel(88, 180) == MINI
    air = _draw(tick=34)
    assert air.pixel(88, 181 - 5 - 16) == MINI_AIR
    assert air.pixel(88, 181 - 5 - 17) != MINI_AIR


@pytest.mark.parametrize(
    ("tick", "want"),
    [(0, (0, 0)), (1, (0, 0)), (29, (0, 0)), (30, (1, -1)), (34, (1, -5)), (41, (1, -8)),
     (48, (1, -8)), (59, (1, -1)), (60, (0, 0)), (89, (0, 0)), (90, (1, -1))],
)  # fmt: skip
def test_hop_known_answers(tick, want) -> None:
    assert m.hop(tick) == want


def test_glide_endpoints_and_speed() -> None:
    a, b = (88, 181), (139, 170)
    n = m.glide_ticks(a, b)
    assert n == 27  # 52.2 px at 2 px per tick
    assert m.glide_position(a, b, -1) == m.glide_position(a, b, 0) == a
    assert m.glide_position(a, b, n) == m.glide_position(a, b, n + 99) == b
    assert m.glide_position(b, a, n) == a
    assert m.glide_position((0, 0), (60, 80), 10) == (12, 16)
    assert m.glide_position(a, a, 0) == m.glide_position(a, a, 5) == a


def test_fade_table() -> None:
    assert [m.fade_level(t) for t in (-1, 0, 1, 32, 64, 65)] == [0, 0, 1, 32, 64, 64]
    assert [m.fade_level(t, fade_out=True) for t in (0, 1, 32, 64, 65)] == [64, 63, 32, 0, 0]


@pytest.mark.parametrize("scale", [1, 2])
def test_the_fade_scales_the_whole_frame(scale: int) -> None:
    full, half, black = (_draw(scale=scale, fade=f) for f in (64, 32, 0))
    assert set(black.pixels) == {0}
    word = full.pixel(319, 200)
    want = (word >> 11) // 2 << 11 | (word >> 5 & 63) // 2 << 5 | (word & 31) // 2
    assert half.pixel(319, 200) == want != word


@pytest.mark.parametrize("scale", [2, 4])
def test_a_sprite_scale_draws_the_same_layout_bigger(scale: int) -> None:
    big, small = _draw(scale=scale), _draw()
    assert len(big.pixels) == len(small.pixels) * scale * scale
    for x, y in ((4, 200), (50, 100), (296, 136), (222, 58)):
        assert big.pixel(x, y) == small.pixel(x, y)


def test_a_framebuffer_of_the_wrong_width_is_refused() -> None:
    with pytest.raises(ValueError, match="426"):
        m.draw_map(new_framebuffer(320, 240), _data(426), _art(), _view())


def test_trimmed_cuts_to_the_opaque_box() -> None:
    sprite = HudSprite(3, 4, 4, 3, (0, 0, 0, 0, 0, 7, 8, 0, 0, 0, 9, 0), 6)
    assert m.trimmed(sprite) == HudSprite(0, 0, 2, 2, (7, 8, 0, 9), 6)
