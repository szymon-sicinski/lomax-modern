"""FIX-V: a keyframe's mirror flags (``0x08`` horizontal, ``0x10`` vertical) on a *placement's*
pose layers must mirror that layer's pixels in place (dx/dy unchanged, own palette slot kept).

Retail case: the ``Loose tree`` record for the bough to the right (``0x188``) holds the same
sprite as the left-bough record (``0x180``); only the flag makes it point right.  Synthetic
fixture: a three-layer pose, each layer from its own chunk, asymmetric pixels and offsets.
"""

from __future__ import annotations

from tests.fixtures.seesaw import POSE_LAYERS, seesaw_level

SEESAW = (1, 200, 100, 0x100, (), None)


def _expected(raw: bytes, width: int, flags: int) -> tuple[int, ...]:
    rows = [tuple(raw[i : i + width]) for i in range(0, len(raw), width)]
    if flags & 0x08:
        rows = [tuple(reversed(r)) for r in rows]
    if flags & 0x10:
        rows.reverse()
    return tuple(v for r in rows for v in r)


def _layers(tmp_path, flags):
    level = seesaw_level(tmp_path, [SEESAW], layer_flags=flags)
    (art,) = level.tree_art.values()
    return {(lay.dx, lay.dy): lay for lay in art.layers}


def test_each_layer_is_mirrored_by_its_own_flags_in_place(tmp_path) -> None:
    flags = (0x08, 0x10, 0x18)
    got = _layers(tmp_path, flags)
    assert len(got) == 3
    for (_s, dx, dy, w, h, slot, px), fl in zip(POSE_LAYERS, flags):
        lay = got[(dx, dy)]  # offsets unchanged
        assert (lay.width, lay.height, lay.palette_slot) == (w, h, slot)
        assert lay.indices == _expected(px, w, fl)


def test_unflagged_layers_are_untouched(tmp_path) -> None:
    got = _layers(tmp_path, (0, 0, 0))
    for _s, dx, dy, _w, _h, _slot, px in POSE_LAYERS:
        assert got[(dx, dy)].indices == tuple(px)


def test_only_the_flagged_layer_changes(tmp_path) -> None:
    got = _layers(tmp_path, (0, 0x08, 0))
    _s, dx, dy, w, _h, _slot, px = POSE_LAYERS[1]
    assert got[(dx, dy)].indices == _expected(px, w, 0x08)
    assert got[(dx, dy)].indices != tuple(px)  # asymmetric: the flag is observable
    _s, dx, dy, _w, _h, _slot, px = POSE_LAYERS[2]
    assert got[(dx, dy)].indices == tuple(px)


def test_static_placement_layers_honour_the_flags_in_place(tmp_path) -> None:
    from types import SimpleNamespace

    from lomax_modern import anim_clip, wld
    from lomax_modern.engine.level import _placement_layers
    from tests.fixtures.synth import anim_frames_payload, backdrop_world

    flagged = bytes([1, 2, 3, 4, 5, 6])  # 3x2, asymmetric
    plain = bytes([9, 8, 7, 6])  # 2x2
    sprites = (
        anim_frames_payload(1, (flagged,), width=3, height=2, flags=1),
        anim_frames_payload(2, (plain,), width=2, height=2, flags=1),
    )
    path = tmp_path / "MAIN.WLD"
    path.write_bytes(backdrop_world([dict(w=4, h=4)], records=(), sprites=sprites))
    smap = anim_clip.sprite_map(wld.parse_file(path))
    # sprite byte n selects chunk type_index n - 1; the last keyframe closes the pose.
    anim = SimpleNamespace(frames=((2, 1, 5, 7, 0x18), (3, 1, -4 & 0xFFFF, 2, 0x80)))
    entry = SimpleNamespace(name="Loose tree", params=())

    layers = _placement_layers(entry, anim, smap)
    got = {(dx, dy): (px, y) for dx, dy, px, y, _slot in layers}
    px, y_off = got[(5, 7)]  # offsets unchanged
    assert (px.width, px.height, y_off) == (3, 2, 0)
    assert tuple(px.indices) == _expected(flagged, 3, 0x18)
    assert tuple(px.indices) != tuple(flagged)
    assert tuple(got[(-4, 2)][0].indices) == tuple(plain)
