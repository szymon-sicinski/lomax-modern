"""Draw audit (G2) on synthetic levels: one hand-made sprite per placement, no game bytes."""

from __future__ import annotations

import importlib
from dataclasses import replace
from pathlib import Path

import pytest

from lomax_modern.anim_nmy import GnmyEntry
from lomax_modern.engine import load_level
from lomax_modern.engine.drawaudit import MIN_DIFF_PIXELS, audit_level
from lomax_modern.engine.hud import HudSprite
from lomax_modern.engine.level import (
    GENERATOR_SPAWNED_FLAG,
    ParallaxLayer,
    PlacedSprite,
    PlacementSpriteReport,
    SpriteClip,
)
from tests.fixtures.lv31 import airship_level
from tests.fixtures.synth import (
    anim_payload,
    build_container,
    head_payload,
    map_payload,
    nmy_records_payload,
)

#: The module, not the ``render`` function the package exports under the same name.
render_module = importlib.import_module("lomax_modern.engine.render")

SIDE = 8


def _world(tmp_path: Path) -> Path:
    """An empty 640 x 480 plane; two records, each with one 8 x 8 sprite of its own colour."""
    palette = [0, 0x7C00, 0x03E0] + [0] * 253
    clips = lambda tag, sprite: [(tag, [(sprite, 1, 0, 0, 0x80)])]
    chunks = [
        ("WRLD", b"PS-X" + b"\0" * 4),
        ("NMY", nmy_records_payload([("Thing", 0, clips("IDLE", 1)), ("Unseen", 0, clips("JUMP", 2))])),
        ("PARA", b"\0" * 8),
        ("HEAD", head_payload(80, 60, endian=">", palettes=[palette, palette])),
        ("TTAB", b"\0" * 16),
        ("MAP", map_payload(80, 60)),
        ("GNMY", b"\0" * 4),
        ("CELL", b"\0" * 64),
        *(
            ("ANIM", anim_payload(type_index=i, width=SIDE, height=SIDE, pixels=bytes([i + 1]) * 64))
            for i in range(2)
        ),
        ("END", b""),
    ]
    path = tmp_path / "SYNTH.WLD"
    path.write_bytes(build_container(chunks, endian=">"))
    return path


def _entry(name: str, x: int = 300, y: int = 200, flags: int = 0, params=()) -> GnmyEntry:
    return GnmyEntry(10, 0, x, y, flags, tuple(params), None, name)


def _sprite(entry: GnmyEntry) -> PlacedSprite:
    return PlacedSprite(entry, entry.x, entry.y, SIDE, SIDE, (1,) * 64)


def _level(tmp_path: Path, drawn=(), hidden=(), missing=()):
    entries = (*drawn, *hidden, *missing)
    report = PlacementSpriteReport(len(entries), len(drawn), (), tuple(missing))
    return replace(
        load_level(_world(tmp_path)),
        gnmy=entries,
        placed_sprites=tuple(_sprite(e) for e in drawn),
        placement_report=report,
    )


def test_a_visible_entity_passes(tmp_path):
    entry = _entry("Thing")
    (result,) = audit_level(_level(tmp_path, drawn=[entry])).placements
    assert (result.status, result.pixels, result.drawn) == ("pass", SIDE * SIDE, True)


def test_the_level_is_restored(tmp_path):
    level = _level(tmp_path, drawn=[_entry("Thing")])
    before = level.gnmy, level.placed_sprites, level.parallax_layers, level.placement_report
    audit_level(level)
    after = level.gnmy, level.placed_sprites, level.parallax_layers, level.placement_report
    assert all(a is b for a, b in zip(before, after, strict=True))


def test_an_entity_whose_draw_is_stubbed_out_fails_and_is_named(tmp_path, monkeypatch):
    real = render_module.draw_placed_sprites

    def stub(fb, sprites, *args, **kwargs):
        real(fb, [s for s in sprites if s.entry.name != "Thing"], *args, **kwargs)

    monkeypatch.setattr(render_module, "draw_placed_sprites", stub)
    audit = audit_level(_level(tmp_path, drawn=[_entry("Thing")]))
    assert [(p.name, p.status, p.pixels) for p in audit.failures] == [("Thing", "fail", 0)]
    assert "FAIL: plane 0 #0 Thing at (300, 200): 0 pixels" in audit.format()


def test_fewer_than_the_minimum_pixels_fail(tmp_path):
    level = _level(tmp_path, drawn=[_entry("Thing")])
    assert audit_level(level, min_pixels=SIDE * SIDE + 1).failures
    assert not audit_level(level, min_pixels=SIDE * SIDE).failures
    assert 1 < MIN_DIFF_PIXELS <= SIDE * SIDE


def test_an_allow_listed_hidden_entity_passes_with_its_reason(tmp_path):
    level = _level(tmp_path, hidden=[_entry("Music")])
    (result,) = audit_level(level).placements
    assert (result.status, result.reason) == ("allowed", "a music cue has no picture")
    assert [p.name for p in audit_level(level, allow={}).failures] == ["Music"]


@pytest.mark.parametrize("reason", ["", "   ", None])
def test_an_allow_list_entry_needs_a_reason(tmp_path, reason):
    level = _level(tmp_path, hidden=[_entry("Music")])
    with pytest.raises(ValueError, match="Musi"):
        audit_level(level, allow={"Musi": reason})


def test_only_the_generator_flag_excuses_a_barrel(tmp_path):
    level = _level(
        tmp_path,
        hidden=[_entry("Barrel", flags=GENERATOR_SPAWNED_FLAG), _entry("Barrel", x=400)],
    )
    assert [p.status for p in audit_level(level).placements] == ["allowed", "fail"]


def test_a_placement_without_a_handler_is_a_failure(tmp_path):
    audit = audit_level(_level(tmp_path, missing=[_entry("Mystery")]))
    assert [(p.name, p.status) for p in audit.failures] == [("Mystery", "missing")]


def test_a_scrolling_parallax_layer_is_brought_on_screen_and_taken_out(tmp_path):
    entry = _entry("Parallax", x=400, y=600, params=(0, 0, 0, 150, 0, 150, 0))
    layer = HudSprite(0, 0, SIDE, SIDE, (1,) * 64, 0)
    level = replace(
        _level(tmp_path, hidden=[entry]),
        parallax_layers=(ParallaxLayer(entry, (layer,), (0, 0, SIDE, SIDE)),),
    )
    (result,) = audit_level(level).placements
    assert (result.status, result.pixels) == ("pass", SIDE * SIDE)


def test_the_ledger_lists_the_clips_no_draw_used(tmp_path):
    audit = audit_level(_level(tmp_path, drawn=[_entry("Thing")]))
    assert audit.clips == 2
    assert [(c.record, c.tag, c.sprites) for c in audit.undrawn] == [("Unseen", "JUMP", 1)]
    assert "Unseen JUMP: 1 sprites" in audit.format()


def _flash_level(tmp_path: Path, *poses):
    """One ``Flash``; each pose is one layer ``(side, dx)`` of the synthetic record's colour."""
    entry = _entry("Flash")
    clip = SpriteClip(
        64,
        tuple((HudSprite(dx, 0, side, side, (1,) * side * side, 0),) for side, dx in poses),
    )
    return replace(_level(tmp_path, hidden=[entry]), flash_art={0: clip})


def test_a_twinkle_is_waited_for(tmp_path):
    (result,) = audit_level(_flash_level(tmp_path, (SIDE, 0))).placements
    assert result.status == "pass" and result.pixels >= MIN_DIFF_PIXELS


def test_a_twinkle_that_is_never_drawn_fails(tmp_path, monkeypatch):
    monkeypatch.setattr(render_module, "draw_flashes", lambda *args: None)
    audit = audit_level(_flash_level(tmp_path, (SIDE, 0)))
    assert [(p.name, p.pixels) for p in audit.failures] == [("Flash", 0)]


def test_a_twinkle_counts_each_screen_pixel_of_one_pass_once(tmp_path):
    # 9 pixels a pose, under the minimum: side by side they make 18, on one spot they stay 9
    assert not audit_level(_flash_level(tmp_path, (3, -8), (3, 5))).failures
    (same,) = audit_level(_flash_level(tmp_path, (3, 5), (3, 5))).failures
    assert same.pixels == 9


def test_the_airship_is_panned_to_and_flies_in(tmp_path):
    # the made-up bomber is 4 pixels, so 4 is the minimum here
    results = audit_level(airship_level(tmp_path), min_pixels=4).placements
    (ship,) = [p for p in results if p.name == "Airship"]
    assert (ship.status, ship.pixels) == ("pass", 4)


def test_an_airship_that_is_never_drawn_fails(tmp_path, monkeypatch):
    monkeypatch.setattr(render_module, "draw_airship", lambda *args: None)
    results = audit_level(airship_level(tmp_path), min_pixels=4).placements
    (ship,) = [p for p in results if p.name == "Airship"]
    assert (ship.status, ship.pixels) == ("fail", 0)
