"""FIX-G: a freed lemming's layers are drawn through their own ``ANIM`` slot (§2.11.e).
Synthetic worlds only."""

from __future__ import annotations

from pathlib import Path

from lomax_modern.engine import load_level
from lomax_modern.engine.lemming import _blit_pose, _mirrored_layer
from lomax_modern.engine.level import load_lemming_clips
from lomax_modern.engine.render import slot_palettes
from lomax_modern.renderer import Framebuffer, head_palette565
from tests.fixtures.synth import anim_frames_payload, backdrop_world

FILL = 0x1234
UMBRELLA, BODY = 8, 7


def _sprite(type_index: int, pixel: int, slot: int) -> bytes:
    return anim_frames_payload(
        type_index, (bytes([pixel]),), width=1, height=1, flags=slot
    )


def _main(tmp_path: Path) -> Path:
    # CLA6: 0x80 on the second keyframe only -> one pose of two layers.
    records = (
        (
            "Classic",
            0,
            (
                ("CLA1", ((3, 1, 0, 0, 0x80),)),
                ("CLA6", ((1, 1, 0, 0, 0), (2, 2, 3, 0, 0x80))),
            ),
        ),
    )
    sprites = (
        _sprite(0, 10, UMBRELLA),
        _sprite(1, 20, BODY),
        _sprite(2, 30, BODY),
    )
    path = tmp_path / "MAIN.WLD"
    path.write_bytes(
        backdrop_world([{"w": 4, "h": 4}], records=records, sprites=sprites)
    )
    return path


def _setup(tmp_path: Path):
    path = _main(tmp_path)
    clips = load_lemming_clips(path)
    level = load_level(path)
    head = level.sections[level.playfield].head
    return clips, head, slot_palettes(head, head_palette565(head, 0))


def _colours(fb: Framebuffer) -> set[int]:
    return set(fb.pixels) - {FILL}


def _word(head, slot: int, index: int) -> int:
    return head_palette565(head, slot).word(index)


def test_cla6_layers_carry_their_own_slot(tmp_path: Path) -> None:
    clips, _, _ = _setup(tmp_path)
    clip = clips["Classic.CLA6"]
    assert len(clip.poses) == 1 and len(clip.poses[0]) == 2
    got = {lay.indices[0]: lay.palette_slot for lay in clip.poses[0]}
    assert got == {10: UMBRELLA, 20: BODY}
    assert sorted(lay.palette_slot for lay in clip.poses[0]) == [BODY, UMBRELLA]
    assert clip.palette_slot == UMBRELLA  # clip-level stays the first keyframe's


def test_each_layer_is_drawn_through_its_slot(tmp_path: Path) -> None:
    clips, head, pals = _setup(tmp_path)
    layers = clips["Classic.CLA6"].poses[0]
    want = {_word(head, lay.palette_slot, lay.indices[0]) for lay in layers}
    assert len(want) == 2
    for mirrored in (False, True):
        fb = Framebuffer(64, 64, fill=FILL)
        _blit_pose(fb, clips["Classic.CLA6"], 0, pals, 20, 20, mirrored)
        assert _colours(fb) == want
    # a layer forced through the clip slot would change the colours
    body = next(lay for lay in layers if lay.palette_slot == BODY)
    assert _word(head, BODY, body.indices[0]) != _word(head, UMBRELLA, body.indices[0])


def test_mirrored_layer_keeps_slot(tmp_path: Path) -> None:
    clips, _, _ = _setup(tmp_path)
    for lay in clips["Classic.CLA6"].poses[0]:
        assert _mirrored_layer(lay).palette_slot == lay.palette_slot


def test_cla1_uses_slot_7(tmp_path: Path) -> None:
    clips, head, pals = _setup(tmp_path)
    clip = clips["Classic.CLA1"]
    assert clip.palette_slot == BODY
    assert clip.poses[0][0].palette_slot == BODY
    fb = Framebuffer(64, 64, fill=FILL)
    _blit_pose(fb, clip, 0, pals, 20, 20, False)
    assert _colours(fb) == {_word(head, BODY, clip.poses[0][0].indices[0])}
