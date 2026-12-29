"""FL74 (B3): HUD anchors and the sound pan centre follow the view width (synthetic)."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from lomax_modern.audio import playback_context
from lomax_modern.engine.hud import HUD_ELEMENTS, anchor_offset
from lomax_modern.engine.sound import sound_volume_pan

SND = 0x16  # volume 200, centred


def _origins(view_w):
    return {
        (el.name, i): (p.origin[0] + anchor_offset(p.anchor, view_w), p.origin[1])
        for el in HUD_ELEMENTS
        for i, p in enumerate(el.parts)
    }


def test_origins_at_320_are_todays_constants():
    got = _origins(320)
    want = {(el.name, i): p.origin for el in HUD_ELEMENTS for i, p in enumerate(el.parts)}
    assert got == want


def test_lives_origin_at_426_is_285_plus_106():
    assert _origins(426)[("lives", 0)] == (285 + 106, 43)
    assert _origins(426)[("lives", 1)][0] == 295 + 106


def test_centre_and_left_anchors():
    assert anchor_offset("centre", 426) == 53
    assert anchor_offset("centre", 427) == 53
    assert anchor_offset("left", 427) == 0
    assert anchor_offset("right", 427) == 107
    assert anchor_offset("right", 200) == 0  # never negative


@pytest.mark.parametrize(
    ("offset", "want"),
    [
        (0, (13, 1)),
        (60, (106, 8)),
        (213, (200, 15)),
        (300, (200, 15)),
        (350, (133, 20)),
        (376, (93, 23)),
        (400, (53, 26)),
        (426, (13, 29)),
    ],
)
def test_pan_table_at_213(offset, want):
    # hero at the view centre: the pan side follows hero_x < x, as in the §2.5 table
    got = sound_volume_pan(SND, (offset, 120), hero_x=213, view_w=426)
    assert got is not None
    assert got[:2] == want


def test_default_view_unchanged():
    assert sound_volume_pan(SND, (160 + 104, 120)) == (186, 16, 256)
    assert sound_volume_pan(SND, (160 + 216, 120)) is None


def test_playback_context_carries_view_w():
    st = SimpleNamespace(
        camera=None, player=SimpleNamespace(x=0, width=0), entry=None, view_w=426
    )
    assert playback_context(st)["view_w"] == 426
    del st.view_w
    assert playback_context(st)["view_w"] == 320
