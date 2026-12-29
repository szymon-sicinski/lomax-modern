"""FL79: the spare helmet drop (``docs/file-formats.md`` §2.14.f, ``0x42E690``).

Synthetic levels only.  Known answers come from the doc: the spare key (held) with a spare
clears it and spawns an ``Items`` ``HELM`` at camera + (view_w // 2, 40) with vy +1.0; the
item is one slot of the shared pool; touching it gives the helmet, or the spare again.
"""

from __future__ import annotations

import dataclasses
from pathlib import Path

import pytest

from lomax_modern.engine import Input, render_tiles
from lomax_modern.engine.hud import HudSprite
from lomax_modern.engine.lemming import pool_used
from lomax_modern.engine.level import SpriteClip
from lomax_modern.engine.pot_items import HELM, STAR_RING_DY, PotItem
from lomax_modern.engine.state import capture, restore
from lomax_modern.input import DEFAULT_KEYMAP, ORIGINAL_KEYMAP, scancode_key
from tests.unit.test_contact import _state

SPARE = Input(spare=True)
ONE = 1 << 16


def _with_spare(tmp_path: Path, *, worn: bool = False):
    state = _state(tmp_path)
    state.spare_helmet, state.helmet = True, worn
    return state


def _item(state) -> PotItem:
    assert len(state.entities.pot_items) == 1
    return state.entities.pot_items[0]


def test_spare_key_drops_the_helmet_at_camera_plus_160_40(tmp_path: Path) -> None:
    state = _with_spare(tmp_path)
    cam_x, cam_y = state.camera.cam_x, state.camera.cam_y
    state.tick(SPARE)
    item = _item(state)
    assert item.kind == HELM and item.star
    assert (item.x, item.y) == (cam_x + 160, cam_y + 40)
    assert item.vy16 == ONE  # +1.0
    assert item.vx16 == 0
    assert state.spare_helmet is False  # the HUD flag is cleared the same tick
    assert not state.helmet  # the drop does not give the helmet


def test_drop_centres_on_the_view_width(tmp_path: Path) -> None:
    state = _with_spare(tmp_path)
    state.view_w = 426
    cam_x, cam_y = state.camera.cam_x, state.camera.cam_y
    state.tick(SPARE)
    assert (_item(state).x, _item(state).y) == (cam_x + 213, cam_y + 40)


def test_the_item_falls_at_a_constant_one_pixel_per_tick(tmp_path: Path) -> None:
    # [H] no gravity: the recording's ring crosses ~58 px in 70 frames at a near-constant rate
    state = _with_spare(tmp_path)
    state.tick(SPARE)
    item = _item(state)
    y0 = item.y16
    for n in range(1, 31):
        state.tick(Input())
        assert item.vy16 == ONE
        assert item.y16 == y0 + n * ONE


def test_held_key_drops_once(tmp_path: Path) -> None:
    state = _with_spare(tmp_path)
    for _ in range(5):
        state.tick(SPARE)
    assert len(state.entities.pot_items) == 1


def test_no_spare_no_drop(tmp_path: Path) -> None:
    state = _state(tmp_path)
    state.tick(SPARE)
    assert state.entities.pot_items == []


def test_no_drop_during_a_death(tmp_path: Path) -> None:
    state = _with_spare(tmp_path)
    state.death_timer = 30
    state.tick(SPARE)
    assert state.entities.pot_items == [] and state.spare_helmet


def test_the_drop_costs_one_pool_slot(tmp_path: Path) -> None:
    state = _with_spare(tmp_path)
    before = pool_used(state)
    state.tick(SPARE)
    assert pool_used(state) == before + 1


def test_a_full_pool_keeps_the_spare(tmp_path: Path) -> None:
    state = _with_spare(tmp_path)
    state.entities.pot_items = [
        PotItem(HELM, 0, 0, 0, 0) for _ in range(61)
    ]  # POOL_SLOTS [H]
    state.tick(SPARE)
    assert state.spare_helmet and len(state.entities.pot_items) == 61


def _land_on_hero(state) -> None:
    item = _item(state)
    item.delay = 0
    feet_x, feet_y = state.player.x + state.player.width // 2, state.player.y + state.player.height
    item.x16, item.y16 = int(feet_x) << 16, int(feet_y) << 16


def test_touching_the_dropped_helmet_gives_the_helmet(tmp_path: Path) -> None:
    state = _with_spare(tmp_path)
    state.tick(SPARE)
    _land_on_hero(state)
    state.tick(Input())
    assert state.helmet and not state.spare_helmet
    assert state.entities.pot_items == []


def test_touching_it_with_a_helmet_worn_gives_the_spare_again(tmp_path: Path) -> None:
    state = _with_spare(tmp_path, worn=True)
    state.tick(SPARE)
    assert state.helmet and not state.spare_helmet
    _land_on_hero(state)
    state.tick(Input())
    assert state.helmet and state.spare_helmet
    assert state.entities.pot_items == []


def test_touching_it_with_a_helmet_in_flight_gives_the_spare(tmp_path: Path) -> None:
    state = _with_spare(tmp_path)
    state.tick(SPARE)
    state.helmet, state.helmet_flying = False, True
    _land_on_hero(state)
    state.tick(Input())
    assert state.spare_helmet and not state.helmet


def test_the_star_flag_survives_a_snapshot(tmp_path: Path) -> None:
    state = _with_spare(tmp_path)
    state.tick(SPARE)
    snap = capture(state)
    state.entities.pot_items = []
    restore(state, snap)
    assert _item(state).star


def test_old_nine_field_pot_item_snapshots_still_load() -> None:
    assert PotItem(*(HELM, 1, 2, 3, 4, 5, 6, 7, 1)).star is False


def test_hud_spare_icon_goes_the_tick_the_key_is_pressed(tmp_path: Path) -> None:
    from lomax_modern.engine.hud import _spare_helmet

    state = _with_spare(tmp_path)
    assert _spare_helmet(state)
    state.tick(SPARE)
    assert not _spare_helmet(state)


# --- the STAR overlay ----------------------------------------------------------------------

HELM_CLIP = SpriteClip(0, ((HudSprite(0, -3, 2, 2, (5, 5, 5, 5)),),))
STAR_CLIP = SpriteClip(
    0,
    (
        (HudSprite(-4, -8, 8, 1, (7,) * 8),),
        (HudSprite(-2, -8, 4, 1, (8,) * 4),),
    ),
)


def _diff(state, **clips):
    level = state.level
    base = render_tiles(dataclasses.replace(level, helm_item_clip=HELM_CLIP), state)
    frame = render_tiles(dataclasses.replace(level, helm_item_clip=HELM_CLIP, **clips), state)
    return {
        (x, y)
        for y in range(frame.height)
        for x in range(frame.width)
        if frame.pixel(x, y) != base.pixel(x, y)
    }


def test_the_dropped_helmet_is_drawn_with_its_star_ring(tmp_path: Path) -> None:
    state = _with_spare(tmp_path)
    state.tick(SPARE)
    item = _item(state)
    ox, oy = item.x - state.camera.cam_x, item.y - state.camera.cam_y
    ring = _diff(state, star_item_clip=STAR_CLIP)
    # age 0 → STAR pose 0: 8 px wide at (-4, -8) from the item origin
    assert ring == {(ox - 4 + i, oy + STAR_RING_DY - 8) for i in range(8)}


def test_mirror_layer_known_answers() -> None:
    from lomax_modern.engine.level import _mirror_layer

    s = HudSprite(-3, -5, 3, 2, (1, 2, 3, 4, 5, 6), 7)

    def mirrored(h: bool, v: bool) -> HudSprite:
        return _mirror_layer(s, horizontal=h, vertical=v)

    assert mirrored(False, False) == s
    assert mirrored(True, False).indices == (3, 2, 1, 6, 5, 4)
    assert mirrored(False, True).indices == (4, 5, 6, 1, 2, 3)
    both = mirrored(True, True)
    assert both.indices == (6, 5, 4, 3, 2, 1)
    assert (both.dx, both.dy, both.width, both.height) == (-3, -5, 3, 2)
    assert both.palette_slot == 7 and both.flip is False


def test_a_plain_pot_helmet_has_no_star(tmp_path: Path) -> None:
    state = _state(tmp_path)
    state.entities.pot_items.append(PotItem(HELM, 100 << 16, 100 << 16, 0, 0))
    assert _diff(state, star_item_clip=STAR_CLIP) == set()


# --- keys ------------------------------------------------------------------------------------

S_KEYS = (0x73, scancode_key(22))


@pytest.mark.parametrize("keymap", [DEFAULT_KEYMAP, ORIGINAL_KEYMAP], ids=["default", "original"])
def test_s_is_the_spare_key_in_both_layouts(keymap) -> None:
    for key in S_KEYS:
        assert keymap.update({key}, ()) == Input(spare=True)


def test_spare_is_held_not_edge_triggered() -> None:
    assert DEFAULT_KEYMAP.update((), {0x73}).spare is True  # tapped within one poll
    assert DEFAULT_KEYMAP.update((), ()).spare is False


@pytest.mark.parametrize("keymap", [DEFAULT_KEYMAP, ORIGINAL_KEYMAP], ids=["default", "original"])
def test_every_input_field_is_reachable_from_the_keymap(keymap) -> None:
    reached: set[str] = set()
    keys = set().union(*(getattr(keymap, f.name) for f in dataclasses.fields(keymap)))
    for key in keys:
        got = keymap.update({key}, ())
        reached |= {f.name for f in dataclasses.fields(got) if getattr(got, f.name)}
    assert reached == {f.name for f in dataclasses.fields(Input)}


# --- slice QA hook ---------------------------------------------------------------------------


def test_slice_with_a_start_spare_and_the_key_held_drops_it(tmp_path: Path) -> None:
    from lomax_modern.engine.run import run_slice
    from tests.unit.test_contact import _path

    script = [["spare"]] * 3
    import json

    from lomax_modern.engine.run import parse_input_script

    report, _ = run_slice(
        tmp_path,
        world_path=_path(tmp_path),
        max_ticks=3,
        start_helmet=True,
        start_spare=True,
        script=parse_input_script(json.dumps(script)),
    )
    text = report.format()
    assert "spare 0" in text and "spare at start (--spare QA hook)" in text
    assert "  final: helmet worn; spare 0" in text
