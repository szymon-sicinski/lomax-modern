"""LV-04: the Kippfelsen art resolver and draw: every layer of the clip's pose through its own
palette slot and mirror flag, rotation ``0x40 - phase`` about the entity origin.  Synthetic
fixtures only; sign and pivot are [H] (Q93 b, as the trees)."""

from __future__ import annotations

from types import SimpleNamespace

from lomax_modern.engine import new_game_state
from lomax_modern.engine.kippfelsen import (
    draw_kippfelsen_children,
    kippfelsen_draw_sprites,
    rock_rot,
)
from lomax_modern.engine.level import SpriteClip
from lomax_modern.engine.render import Framebuffer, draw_placed_sprites
from tests.fixtures.kippfelsen import (
    ROT1_BOX,
    ROT1_LAYERS,
    ROT2_BOX,
    ROT2_LAYERS,
    kipp_level,
)

ROT1 = (1, 300, 200, 0x0, (0,), None)
ROT2 = (1, 500, 200, 0x1, (0,), None)


def _mirrored(raw: bytes, width: int) -> tuple[int, ...]:
    rows = [tuple(raw[i : i + width]) for i in range(0, len(raw), width)]
    return tuple(v for r in rows for v in reversed(r))


def test_resolver_gives_each_clip_its_box_and_every_layer_its_slot_and_mirror(
    tmp_path,
) -> None:
    level = kipp_level(tmp_path, [ROT1, ROT2])
    art = level.kipp_art
    assert sorted(art) == [1, 2]  # placement indices after the Start
    assert art[1].boxes == {"ROT1": ROT1_BOX, "ROT2": ROT2_BOX}
    for tag, layers in (("ROT1", ROT1_LAYERS), ("ROT2", ROT2_LAYERS)):
        got = {(lay.dx, lay.dy): lay for lay in art[1].layers[tag]}
        assert len(got) == len(layers)
        for _s, dx, dy, w, h, slot, px, fl in layers:
            lay = got[(dx, dy)]
            assert (lay.width, lay.height, lay.palette_slot) == (w, h, slot)
            want = _mirrored(px, w) if fl & 0x08 else tuple(px)
            assert lay.indices == want, (tag, dx, dy)
    assert (
        len({lay.palette_slot for lay in art[1].layers["ROT2"]}) == 3
    )  # distinct slots
    mirrored = {
        (dx, dy) for _s, dx, dy, *_r, fl in (*ROT1_LAYERS, *ROT2_LAYERS) if fl & 0x08
    }
    assert mirrored and all(
        {(lay.dx, lay.dy): lay.indices for lay in art[1].layers[t]}
        for t in ("ROT1", "ROT2")
    )


def test_both_rock_modes_are_created_and_the_static_sprite_is_hidden(tmp_path) -> None:
    level = kipp_level(tmp_path, [ROT1, ROT2])
    state = new_game_state(level)
    r1, r2 = state.entities.kippfelsen
    assert (r1.clip, r2.clip) == ("ROT1", "ROT2")
    assert (r1.box, r2.box) == (ROT1_BOX, ROT2_BOX)
    assert all(
        (e.name or "")[:4] != "Kipp" for e in (sp.entry for sp in level.placed_sprites)
    )
    assert level.placement_report is not None
    assert not any((e.name or "")[:4] == "Kipp" for e in level.placement_report.missing)


def _drawn(tmp_path):
    level = kipp_level(tmp_path, [ROT1, ROT2])
    state = new_game_state(level)
    r1, r2 = state.entities.kippfelsen
    r1.spawned = r2.spawned = True
    return level, state, r1, r2


def test_every_layer_is_drawn_turned_by_0x40_minus_phase_about_the_origin(
    tmp_path,
) -> None:
    level, state, r1, r2 = _drawn(tmp_path)
    r1.phase, r2.phase = 100, 64
    sprites = kippfelsen_draw_sprites(level, state, [], 0)
    s1, s2 = sprites[: len(ROT1_LAYERS)], sprites[len(ROT1_LAYERS) :]
    # base layer (largest) first: compare by offset, not by position
    assert {(s.x - 300, s.y - 200): s.palette_slot for s in s1} == {
        (lay[1], lay[2]): lay[5] for lay in ROT1_LAYERS
    }
    assert {(s.x - 500, s.y - 200): s.palette_slot for s in s2} == {
        (lay[1], lay[2]): lay[5] for lay in ROT2_LAYERS
    }
    assert {s.rot for s in s1} == {64 - 100} == {rock_rot(r1)}
    assert {s.rot for s in s2} == {0}
    assert {s.pivot for s in s1} == {(300, 200)} and {s.pivot for s in s2} == {
        (500, 200)
    }


def test_an_unspawned_or_spent_rock_is_not_drawn_and_other_sprites_are_kept(
    tmp_path,
) -> None:
    level, state, r1, r2 = _drawn(tmp_path)
    r1.spawned = False
    r2.spawned, r2.spent = False, True
    keep = [SimpleNamespace(tag="x")]
    assert kippfelsen_draw_sprites(level, state, keep, 0) == keep


class _Pal:
    def __init__(self, slot):
        self.slot = slot

    def word(self, i):  # one word per (slot, index): identifies the palette used
        return (self.slot or 0) * 1000 + i


def test_the_framebuffer_shows_each_layer_through_its_own_slot_and_mirror(
    tmp_path,
) -> None:
    level, state, r1, r2 = _drawn(tmp_path)
    r2.spawned = False
    r1.phase = 64  # upright: the plain blit
    sprites = kippfelsen_draw_sprites(level, state, [], 0)
    fb = Framebuffer(120, 120)
    draw_placed_sprites(fb, sprites, _Pal(None), 300 - 60, 200 - 60, palettes=_Pal)
    # layer 0: slot 3, 4 x 3 at (-12, -6), mirrored horizontally: row 0 reads 4, 3, 2, 1
    assert [fb.pixel(60 - 12 + i, 60 - 6) for i in range(4)] == [3004, 3003, 3002, 3001]
    # layer 1: slot 7, 2 x 2 at (2, 1): (0, 5 / 6, 7); index 0 is transparent
    assert fb.pixel(60 + 3, 60 + 1) == 7005
    assert fb.pixel(60 + 2, 60 + 2) == 7006 and fb.pixel(60 + 3, 60 + 2) == 7007


def test_the_children_are_drawn_at_the_water_line_either_side_of_the_rock() -> None:
    layer = SimpleNamespace(dx=0, dy=0, width=1, height=1, indices=(5,), palette_slot=2)
    clip = SpriteClip(rate=64, poses=((layer,),), palette_slot=2)
    rock_ = SimpleNamespace(x=100, child=True, child_age=0, child_s=314, children=[])
    state = SimpleNamespace(
        entities=SimpleNamespace(kippfelsen=[rock_]),
        level=SimpleNamespace(water_art={"SPL3": clip}),
    )
    fb = Framebuffer(200, 400)
    draw_kippfelsen_children(fb, state, _Pal, 0, 200)
    assert fb.pixel(89, 114) == 2005 and fb.pixel(117, 114) == 2005  # x - 11, x + 17
    assert fb.pixel(100, 114) != 2005
    rock_.child = False
    fb = Framebuffer(200, 400)
    draw_kippfelsen_children(fb, state, _Pal, 0, 200)
    assert fb.pixel(89, 114) != 2005
