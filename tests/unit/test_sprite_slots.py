"""FIX-F: sprites drawn through their own ``ANIM`` palette slot, the ``PAD`` ``0x80`` poses,
and the fallen bag / coin clips (§2.11.e, §2.15.f, §2.16).  Synthetic worlds only."""

from __future__ import annotations

import dataclasses
from pathlib import Path
from types import SimpleNamespace

import pytest

from lomax_modern.engine import load_level, new_game_state
from lomax_modern.engine import moneybag as mb
from lomax_modern.engine.jumppad import jumppads_report, pad_draw_sprites
from lomax_modern.engine.level import PAD_POSE_COUNT, drawn_clips_line
from lomax_modern.engine.lorock import lorock_draw_sprites
from lomax_modern.engine.moneybag import Coin, bag_draw_sprites
from lomax_modern.engine.render import (
    COLOUR_COIN,
    COLOUR_COLLECTIBLE,
    draw_moneybags,
    draw_placed_sprites,
    draw_pots,
    slot_palettes,
)
from lomax_modern.renderer import Framebuffer, head_palette565
from tests.fixtures.synth import anim_frames_payload, backdrop_world

FILL = 0x1234
ROPE, PAD, BAG = range(3)
# PAD as measured: 19 keyframes of one sprite, 7 distinct steps; 0x80 closes each of the
# 9 poses (keyframes 0-1, 2-3, 4-6, 7-8, 9-10, 11-12, 13-14, 15-16, 17-18).  Keyframes
# 0, 7, 13 and 17 share step 2 (the old "first keyframe's step" rule took all four).
PAD_STEPS = (2, 1, 3, 1, 4, 1, 5, 2, 1, 6, 1, 7, 1, 2, 1, 3, 1, 2, 1)
PAD_CLOSERS = {1, 3, 6, 8, 10, 12, 14, 16, 18}
PAD_GROUP_SIZES = [2, 2, 3, 2, 2, 2, 2, 2, 2]
JUMP_POSES = 6
COIN_POSES = 8


def _px(base: int, n: int) -> tuple[bytes, ...]:
    return tuple(bytes([base + i]) for i in range(n))


def _sprite(type_index: int, frames, slot: int) -> bytes:
    return anim_frames_payload(type_index, frames, width=1, height=1, flags=slot)


def _world(tmp_path: Path, slot: int, *, main: bool = True) -> Path:
    """Rope (sprite 1), Jumppad (sprite 2), Moneybag HANG (3) / JUMP (4); all in ``slot``.

    With ``main`` a sibling ``MAIN.WLD`` holds ``Items`` ``COIN`` and ``Krug`` ``CLAY``.
    """
    pad = tuple(
        (2, step, 0, i, 0x80 if i in PAD_CLOSERS else 0)
        for i, step in enumerate(PAD_STEPS)
    )
    records = (
        ("Rope", 0x10, (("ROPE", ((1, 1, 0, 0, 0x80), (1, 2, 0, 0, 0x80))),)),
        ("Jumppad", 0x10, (("PAD", pad),)),  # W_A >> 4 = 1 parameter per placement
        (
            "Moneybag",
            0x10,
            (
                ("HANG", ((3, 1, 0, 0, 0x80),)),
                ("JUMP", tuple((4, i + 1, -1, -2, 0x80) for i in range(JUMP_POSES))),
            ),
        ),
    )
    sprites = (
        _sprite(0, _px(10, 2), slot),
        _sprite(1, _px(100, 7), slot),
        _sprite(2, _px(20, 1), slot),
        _sprite(3, _px(30, JUMP_POSES), slot),
    )
    gnmy = [
        (ROPE, 40, 40, 0, (2,), None),  # p1 2: body twice, tip at +32
        (PAD, 120, 100, 0, (0,), None),
        (BAG, 200, 60, 0, (1,), None),
    ]
    path = tmp_path / "D.WLD"
    path.write_bytes(
        backdrop_world(
            [{"w": 40, "h": 30, "gnmy": gnmy}], records=records, sprites=sprites
        )
    )
    if main:
        main_records = (
            (
                "Items",
                0,
                (("COIN", tuple((1, i + 1, -1, -3, 0x80) for i in range(COIN_POSES))),),
            ),
            ("Krug", 0, (("CLAY", ((2, 1, -2, -1, 0x80),)),)),
        )
        main_sprites = (
            _sprite(0, _px(50, COIN_POSES), slot),
            _sprite(1, _px(70, 1), slot),
        )
        (tmp_path / "MAIN.WLD").write_bytes(
            backdrop_world(
                [{"w": 4, "h": 4}], records=main_records, sprites=main_sprites
            )
        )
    return path


def _level(tmp_path: Path, slot: int = 6, **kw):
    return load_level(_world(tmp_path, slot, **kw))


def _head(level):
    return level.sections[level.playfield].head


def _palettes(level):
    return slot_palettes(_head(level), head_palette565(_head(level), 0))


def _fb() -> Framebuffer:
    return Framebuffer(320, 240, fill=FILL)


def _colours(fb: Framebuffer) -> set[int]:
    return set(fb.pixels) - {FILL}


def _expected(level, slot: int, indices) -> set[int]:
    pal = head_palette565(_head(level), slot)
    return {pal.word(i) for i in indices}


def _of(sprites, gnmy_index: int, level):
    entry = level.gnmy[gnmy_index]
    return [sp for sp in sprites if sp.entry is entry]


# --- one colour rule, per object kind -------------------------------------------------------


def _draw_kind(kind: str, level, state, fb) -> set[int]:
    """Draw one kind; return the palette indices it is expected to show."""
    pals = _palettes(level)
    if kind in ("rope", "jumppad"):
        sprites = _of(level.placed_sprites, ROPE if kind == "rope" else PAD, level)
        draw_placed_sprites(
            fb, sprites, head_palette565(_head(level), 0), 0, 0, palettes=pals
        )
        return {i for sp in sprites for i in sp.indices}
    if kind == "jumppad pose":
        pad = state.entities.jumppads[0]
        pad.animating, pad.pos = True, 4 * 256
        sprites = _of(pad_draw_sprites(level, state), PAD, level)
        draw_placed_sprites(
            fb, sprites, head_palette565(_head(level), 0), 0, 0, palettes=pals
        )
        return {i for sp in sprites for i in sp.indices}
    if kind == "moneybag":
        bag = state.entities.moneybags[0]
        bag.state, bag.anim = mb.LAND, 2 * 256
        draw_moneybags(fb, level, state, pals, 0, 0)
        return {32}
    if kind == "coin":
        state.entities.coins.append(Coin(100 << 16, 100 << 16, 0, 0))
        state.tick_count = 0
        draw_moneybags(fb, level, state, pals, 0, 0)
        return {50}
    assert kind == "pots"
    pots = SimpleNamespace(
        entities=SimpleNamespace(pots=[SimpleNamespace(exists=True, state=0, x=9, y=9, hop_pose=0, hop_dy=0, hop_started=True, rising=False)])
    )
    draw_pots(fb, level, pots, pals, 0, 0)
    return {70}


@pytest.mark.parametrize(
    "kind", ["rope", "jumppad", "jumppad pose", "moneybag", "coin", "pots"]
)
@pytest.mark.parametrize("slot", [0, 6])
def test_each_kind_is_drawn_through_its_chunks_slot(
    tmp_path: Path, kind: str, slot: int
) -> None:
    level = _level(tmp_path, slot)
    state = new_game_state(level)
    fb = _fb()
    indices = _draw_kind(kind, level, state, fb)
    assert _colours(fb) == _expected(level, slot, indices)
    if slot:
        assert _colours(fb).isdisjoint(_expected(level, 0, indices))


def test_layers_and_clips_carry_the_slot(tmp_path: Path) -> None:
    level = _level(tmp_path, 6)
    assert {sp.palette_slot for sp in level.placed_sprites} == {6}
    assert {sp.palette_slot for pose in level.pad_poses[PAD] for sp in pose} == {6}
    assert level.moneybag_clip.palette_slot == 6
    assert level.coin_clip.palette_slot == 6
    assert level.pot_clip.palette_slot == 6


def test_without_palettes_every_sprite_uses_the_given_palette(tmp_path: Path) -> None:
    level = _level(tmp_path, 6)
    fb = _fb()
    sprites = _of(level.placed_sprites, ROPE, level)
    draw_placed_sprites(fb, sprites, head_palette565(_head(level), 0), 0, 0)
    assert _colours(fb) == _expected(
        level, 0, {i for sp in sprites for i in sp.indices}
    )


# --- PAD: nine 0x80 poses, one pose drawn per placement -----------------------------------------


def test_pad_groups_by_the_0x80_flag_into_nine_poses(tmp_path: Path) -> None:
    level = _level(tmp_path)
    poses = level.pad_poses[PAD]
    assert len(poses) == PAD_POSE_COUNT
    assert [len(p) for p in poses] == PAD_GROUP_SIZES
    static = _of(level.placed_sprites, PAD, level)
    assert len(static) == PAD_GROUP_SIZES[0]  # not the four step-2 keyframes
    static_keys = [(sp.x, sp.y, sp.indices) for sp in static]
    assert sorted(static_keys) == sorted((sp.x, sp.y, sp.indices) for sp in poses[0])
    assert len(set(static_keys)) == len(static)  # no duplicate layer
    state = new_game_state(level)
    assert "pose 0 drawn" not in jumppads_report(state)
    assert drawn_clips_line(level) == (
        "drawn clips: moneybag fall resolved, coin resolved, pad poses 9/9"
    )


def _frame_sprites(level, state):
    return bag_draw_sprites(
        lorock_draw_sprites(level, state, pad_draw_sprites(level, state)), state
    )


@pytest.mark.parametrize("pose", range(PAD_POSE_COUNT))
def test_each_placement_draws_exactly_one_pose_per_frame(
    tmp_path: Path, pose: int
) -> None:
    level = _level(tmp_path)
    state = new_game_state(level)
    pad = state.entities.jumppads[0]
    pad.animating, pad.pos = True, pose * 256 + 7
    sprites = _frame_sprites(level, state)
    assert _of(sprites, PAD, level) == list(level.pad_poses[PAD][pose])
    assert len(_of(sprites, ROPE, level)) == 3  # rope body x p1 + tip
    assert len(_of(sprites, BAG, level)) == 1  # the hanging HANG sprite
    assert len(sprites) == PAD_GROUP_SIZES[pose] + 4


# --- the fallen bag and the coins -------------------------------------------------------------


def test_hit_bag_draws_its_jump_clip_after_the_hit_and_when_landed(
    tmp_path: Path,
) -> None:
    level = _level(tmp_path, 0)
    state = new_game_state(level)
    bag = state.entities.moneybags[0]
    mb.hit_bag(state, bag, 1.0)
    assert bag.state == mb.FALL
    assert _of(_frame_sprites(level, state), BAG, level) == []  # HANG placement gone
    pal = _palettes(level)
    seen = []
    for st, anim in (
        (mb.FALL, 0),
        (mb.LAND, 3 * 128),
        (mb.LAND, 11 * 128),
        (mb.LAND, 99 * 256),
    ):
        bag.state, bag.anim = st, anim
        fb = _fb()
        draw_moneybags(fb, level, state, pal, 0, 0)
        assert COLOUR_COLLECTIBLE not in fb.pixels
        (colour,) = _colours(fb)
        seen.append(colour)
        # top-left = (bag x, bag y) + (dx, dy) = (-1, -2)
        assert fb.pixel(bag.x - 1, bag.y - 2) == colour
    words = [head_palette565(_head(level), 0).word(30 + i) for i in range(JUMP_POSES)]
    assert seen == [words[0], words[1], words[JUMP_POSES - 1], words[JUMP_POSES - 1]]
    bag.state = mb.RELEASED
    fb = _fb()
    draw_moneybags(fb, level, state, pal, 0, 0)
    assert _colours(fb) == set()


def test_markers_only_when_the_clips_do_not_resolve(tmp_path: Path) -> None:
    level = _level(tmp_path, 0, main=False)
    assert level.coin_clip is None and level.moneybag_clip is not None
    bare = dataclasses.replace(level, moneybag_clip=None)
    state = new_game_state(bare)
    state.entities.moneybags[0].state = mb.FALL
    state.entities.coins.append(Coin(100 << 16, 100 << 16, 0, 0))
    fb = _fb()
    draw_moneybags(fb, bare, state, _palettes(bare), 0, 0)
    assert _colours(fb) == {COLOUR_COLLECTIBLE, COLOUR_COIN}
    assert drawn_clips_line(bare).startswith(
        "drawn clips: moneybag fall MISSING, coin MISSING"
    )


def test_coins_draw_the_coin_clip_not_the_marker_and_loop(tmp_path: Path) -> None:
    level = _level(tmp_path, 0)
    state = new_game_state(level)
    state.entities.coins.append(Coin(100 << 16, 100 << 16, 0, 0))
    rate = level.coin_clip.rate if level.coin_clip.rate > 0 else 256
    words = [head_palette565(_head(level), 0).word(50 + i) for i in range(COIN_POSES)]
    for tick in (0, 3, 17, 1000):
        state.tick_count = tick
        fb = _fb()
        draw_moneybags(fb, level, state, _palettes(level), 0, 0)
        assert COLOUR_COIN not in fb.pixels
        assert _colours(fb) == {words[(tick * rate >> 8) % COIN_POSES]}
        assert fb.pixel(100 - 1, 100 - 3) != FILL  # coin origin + (dx, dy)


# --- FL38 (§2.24.c): PUFF slot 7, the LET'S GO! banner and the Cset font slot 6 -----------------


def _main_world(tmp_path: Path) -> Path:
    """A synthetic ``MAIN.WLD``: PUFF (flags 7), CSET/ZWEI/LID (flags 6), trapdoor EINS (0).

    Keyframes name sprites 1-based (type index + 1), like the other fixtures here.
    """
    records = (
        ("Trapdoor", 0, (("PUFF", ((1, 1, 0, 0, 0x80),)), ("EINS", ((5, 1, 0, 0, 0x80),)))),
        ("Cset", 0, (("CSET", tuple((2, i + 1, 0, 0, 0x80) for i in range(40))),)),
        ("Inserts", 0, (("ZWEI", ((3, 1, 0, 0, 0x80),)),)),
        ("Krug", 0, (("LID", tuple((4, i + 1, 0, 0, 0x80) for i in range(16))),)),
    )
    sprites = (
        _sprite(0, _px(60, 1), 7),
        _sprite(1, _px(80, 40), 6),
        _sprite(2, _px(120, 1), 6),
        _sprite(3, _px(140, 16), 6),
        _sprite(4, _px(200, 1), 0),
    )
    path = tmp_path / "MAIN.WLD"
    path.write_bytes(backdrop_world([{"w": 4, "h": 4}], records=records, sprites=sprites))
    return path


def test_clips_carry_the_slot_of_their_anim_chunk(tmp_path: Path) -> None:
    from lomax_modern.engine.level import (
        load_entry_clips,
        load_lid_clip,
        load_text_box_clips,
    )

    main = _main_world(tmp_path)
    font, puff = load_text_box_clips(main)
    entry = load_entry_clips(main)
    assert (puff.palette_slot, font.palette_slot) == (7, 6)
    assert entry["BANNER"].palette_slot == 6
    assert entry["EINS"].palette_slot is None  # the trapdoor stays slot 0
    lid = load_lid_clip(main)
    assert len(lid.poses) == 16 and lid.palette_slot == 6


def test_puff_banner_and_font_draw_through_their_slot(tmp_path: Path) -> None:
    from lomax_modern.engine.entry import BANNER_TICKS, draw_banner, draw_puff
    from lomax_modern.engine.level import load_entry_clips, load_text_box_clips
    from lomax_modern.engine.lorock import draw_text_boxes

    level = _level(tmp_path, 0)
    main = _main_world(tmp_path)
    font, puff = load_text_box_clips(main)
    clips = load_entry_clips(main)
    level = dataclasses.replace(
        level, cset_font=font, puff_clip=puff, entry_clips={"BANNER": clips["BANNER"]}
    )
    pals = _palettes(level)
    plain = head_palette565(_head(level), 0)
    entry = SimpleNamespace(
        puff_age=0, puff_x=20, puff_y=20, banner_ttl=BANNER_TICKS, box_visible=False,
        walk_in=False,  # S0-02: the banner is skipped while the walk-in lock is set
    )
    box = SimpleNamespace(spawned=True, box_alive=True, box_visible=True, lines=[b"A"])
    state = SimpleNamespace(
        level=level, entry=entry, entities=SimpleNamespace(lorocks=[box])
    )
    cases = (
        (7, 60, lambda fb, p: draw_puff(fb, state, p, 0, 0)),
        (6, 120, lambda fb, p: draw_banner(fb, state, p)),
        (6, 80, lambda fb, p: draw_text_boxes(fb, level, state, p)),  # 'A' = CSET key 0
    )
    for slot, index, draw in cases:
        want = head_palette565(_head(level), slot).word(index)
        old = head_palette565(_head(level), 0).word(index)
        assert want != old
        fb = _fb()
        draw(fb, pals)  # the slot map: the clip's own slot
        assert want in fb.pixels and old not in fb.pixels
        fb = _fb()
        draw(fb, plain)  # a plain palette is still accepted: every sprite uses it
        assert old in fb.pixels and want not in fb.pixels
