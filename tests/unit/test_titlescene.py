"""TTL-T1: the title scene model against the known answers of ``file-formats.md`` §2.70.i.

Synthetic data only.
"""

from __future__ import annotations

import itertools

import pytest

from lomax_modern.engine import titlescene as ts
from lomax_modern.engine.confetti import MsvcRand
from tests.fixtures import synth

WATER = 530


@pytest.mark.parametrize(
    ("tick", "camera"),
    [
        (30, (125, 16)),
        (34, (133, 16)),
        (60, (185, 31)),
        (94, (253, 65)),
        (200, (465, 171)),
        (240, (545, 211)),
        (300, (665, 271)),
        (350, (764, 320)),
        (380, (808, 336)),
        (400, (821, 336)),
        (412, (824, 336)),
        (745, (824, 336)),
        (1, (125, 16)),  # black: held at the pan's start
    ],
)
def test_pan(tick, camera) -> None:
    assert ts.camera_at(tick) == camera


@pytest.mark.parametrize(
    ("tick", "pose"),
    [
        (240, (396, 100, 3360, 590)),
        (255, (336, 100, 2760, 440)),
        (270, (276, 100, 2160, 290)),
        (285, (216, 100, 1560, 140)),
        (299, (160, 100, 1000, 0)),
        (537, (160, 100, 1000, 0)),
        (540, (154, 97, 970, 0)),
        (560, (114, 77, 770, 0)),
        (581, (72, 56, 560, 0)),
        (745, (72, 56, 560, 0)),
    ],
)
def test_logo(tick, pose) -> None:
    assert ts.logo_at(tick) == ts.LogoPose(*pose)


def test_logo_is_hidden_before_tick_240() -> None:
    assert ts.logo_at(239) is None


@pytest.mark.parametrize(
    ("tick", "counts"),
    [
        (402, (0, 0)),
        (403, (1, 0)),
        (418, (8, 0)),
        (419, (9, 1)),
        (420, (9, 1)),
        (469, (9, 26)),
        (470, (9, 26)),
        (537, (9, 26)),
        (538, (0, 0)),
    ],
)
def test_credit_lines(tick, counts) -> None:
    assert ts.credit_chars_at(tick) == counts


@pytest.mark.parametrize(
    ("tick", "lit"), [(64, True), (95, True), (128, True), (96, False), (127, False), (1700, False)]
)
def test_prompt(tick, lit) -> None:
    assert ts.prompt_lit(tick) is lit


def _run(model: ts.TitleModel, ticks: int) -> list[ts.TitleFrame]:
    return [model.advance() for _ in range(ticks)]


def test_crate_events_up_to_the_end_tick_and_none_after() -> None:
    frames = _run(ts.TitleModel(WATER, MsvcRand(1)), 800)
    seen = [(f.tick, e.name, e.sound) for f in frames for e in f.events]
    assert seen == [
        (600, "crate_puff", 0x2F),
        (616, "crate_shown", None),
        (721, "crate_opens", 0x45),
        (744, "hero_lands", 0x0C),
        (745, "hero_ready", 0x1A),
    ]
    assert ts.TITLE_SCENE_END_TICK == 745
    assert ts.TITLE_AUTO_MENU_TICKS == 745


def test_frame_carries_the_tick_formulas() -> None:
    frame = _run(ts.TitleModel(WATER, MsvcRand(1)), 540)[-1]
    assert frame.tick == 540
    assert frame.camera == (824, 336)
    assert frame.logo == ts.LogoPose(154, 97, 970, 0)
    assert (frame.credit_1_chars, frame.credit_2_chars) == (0, 0)
    assert frame.prompt_lit is True


def test_same_seed_same_scene() -> None:
    a = _run(ts.TitleModel(WATER, MsvcRand(7)), 500)
    b = _run(ts.TitleModel(WATER, MsvcRand(7)), 500)
    assert a == b
    assert a != _run(ts.TitleModel(WATER, MsvcRand(8)), 500)


def test_lemmings_spawn_every_12_ticks_24_times() -> None:
    # A rand of 0: slowest, unmirrored lemmings.
    frames = _run(ts.TitleModel(WATER, lambda: 0), 700)
    born: dict[int, int] = {}
    for frame in frames:
        for lemming in frame.lemmings:
            born.setdefault(lemming.number, frame.tick)
    assert born == {n: 1 + 12 * n for n in range(24)}
    first = frames[0].lemmings[0]
    assert (first.x, first.y) == (125 + 400, 16 - 60)


def test_every_fourth_lemming_is_scaled_and_grows_to_the_front() -> None:
    frames = _run(ts.TitleModel(WATER, lambda: 0), 250)
    by_number = {lm.number: lm for lm in frames[48].lemmings}
    assert [by_number[n].scale for n in range(5)] == [400 + 3 * 48, 1000, 1000, 1000, 400]
    assert [by_number[n].layer for n in range(2)] == [0, 1]
    # rand 200: it starts at 800 per mille and passes full size after 67 ticks.
    frames = _run(ts.TitleModel(WATER, lambda: 200), 100)
    first = [f.lemmings[0] for f in frames]
    assert (first[0].scale, first[0].layer) == (800, 0)
    assert (first[-1].scale, first[-1].layer) == (800 + 3 * 99, 2)


def test_lemming_speeds_change_before_the_position() -> None:
    frames = _run(ts.TitleModel(WATER, lambda: 0), 2)
    # vy = 1.5 + (530 - 700 - (-44)) / 65536, vx = 0 - 1/64.
    lemming = frames[1].lemmings[0]
    assert (lemming.x, lemming.y) == (524, -43)
    # After 9 moves x has lost 45/64 px, still inside pixel 524.
    assert _run(ts.TitleModel(WATER, lambda: 0), 10)[-1].lemmings[0].x == 524
    assert _run(ts.TitleModel(WATER, lambda: 0), 12)[-1].lemmings[0].x == 523


def test_lemming_leaves_80_px_left_of_the_camera() -> None:
    frames = _run(ts.TitleModel(WATER, lambda: 0), 700)
    path = [(f.camera, lm) for f in frames for lm in f.lemmings if lm.number == 0]
    assert all(lm.x >= camera[0] - 80 for camera, lm in path)
    camera, last = path[-1]
    assert last.x - (camera[0] - 80) < 6  # gone only when it crosses that line
    assert frames[-1].lemmings == ()


def test_lemming_fall_is_braked_and_the_rise_is_capped_at_1_px_a_tick() -> None:
    # A far-off "surface" makes the pull large enough to reach the cap at once.
    frames = _run(ts.TitleModel(-200_000, lambda: 0), 10)
    ys = [f.lemmings[0].y for f in frames]
    assert [b - a for a, b in itertools.pairwise(ys[1:])] == [-1] * 8


def test_stars_only_on_the_full_size_logo_and_at_the_random_interval() -> None:
    # rand 0: an interval of 100 calls, 12 calls a tick, always "Flash".
    frames = _run(ts.TitleModel(WATER, lambda: 0), 745)
    stars = [(f.tick, s.record, s.keyframe) for f in frames for s in f.new_stars]
    assert stars[0] == (299, "Flash", 0)
    assert stars[1] == (307, "Flash", 4)  # 100 calls later
    assert stars[2] == (315, "Flash", 8)
    assert 490 < stars[-1][0] <= 507


def test_star_record_follows_the_odd_even_draw() -> None:
    frames = _run(ts.TitleModel(WATER, lambda: 1), 320)
    assert {s.record for f in frames for s in f.new_stars} == {"Flash2"}


# -- loading -------------------------------------------------------------------

NAMES = ("TitleControl", "Logo", "TitTrapdoor", "Water")


def _title_world(
    names: tuple[str, ...] = NAMES, planes: int = 4, cells: tuple[int, int] = (4, 4)
) -> bytes:
    chunks: list[tuple[str, bytes]] = [
        ("WRLD", b"PS-X" + b"\0" * 4),
        ("NMY", synth.nmy_payload([(n, 0) for n in names], trailer=2)),
        ("PARA", b"\0" * 8),
    ]
    for plane in range(planes):
        entries = (
            [(i, 100 + i, 200 + 10 * i, 0, (0,), None) for i in range(len(names))]
            if plane == 0
            else []
        )
        chunks += [
            ("HEAD", synth.head_payload(*cells, endian=">")),
            ("TTAB", synth.ttab_payload([[0] * 8])),
            ("MAP", synth.map_payload(*cells)),
            ("GNMY", synth.gnmy_entries_payload(entries)),
        ]
    chunks += [
        ("MACR", b"\0" * 8),
        ("PAGE", b"\0" * 8),
        ("CELL", synth.cell_payload([[0] * 64])),
        ("ANIM", b"\0" * 20),
        ("END", b""),
    ]
    return synth.build_container(chunks, endian=">")


def _install(tmp_path, data: bytes):
    (tmp_path / "WORLDS").mkdir()
    (tmp_path / "WORLDS" / "TITLE.WLD").write_bytes(data)
    return tmp_path


def test_load_reads_sub_level_1(tmp_path) -> None:
    scene = ts.load_title_scene(_install(tmp_path, _title_world()))
    assert scene.level.playfield == 0
    assert [b.plane for b in scene.level.backdrops] == [1, 2, 3]
    assert scene.crate == (102, 220)
    assert scene.water_surface == 230 - 20
    assert scene.model(MsvcRand(1)).water_surface == 210


@pytest.mark.parametrize(
    "data",
    [None, b"not a world", _title_world(planes=1), _title_world(names=NAMES[:3])],
    ids=["missing", "garbage", "too-few-planes", "no-water"],
)
def test_load_raises_the_typed_error(tmp_path, data) -> None:
    root = tmp_path if data is None else _install(tmp_path, data)
    message = "no TITLE.WLD" if data is None else "TITLE.WLD"
    with pytest.raises(ts.TitleSceneError, match=message):
        ts.load_title_scene(root)


@pytest.mark.parametrize("error", [OSError, ValueError])
def test_a_read_or_decode_error_becomes_the_typed_error(tmp_path, monkeypatch, error) -> None:
    def fail(*args, **kwargs):
        raise error("boom")

    monkeypatch.setattr(ts, "load_level", fail)
    with pytest.raises(ts.TitleSceneError, match="boom"):
        ts.load_title_scene(_install(tmp_path, b""))


# -- the lemmings' cries (§2.70.l) -------------------------------------------------


@pytest.mark.parametrize(("roll", "gap"), [(0, 30), (63, 93)])
def test_a_lemming_cries_when_made_and_again_after_its_gap(roll, gap) -> None:
    model = ts.TitleModel(WATER, lambda: 0)
    model._cry_rand = lambda: roll
    frames = _run(model, 1 + gap)
    assert len(frames[0].cries) == 1
    cry = frames[0].cries[0]
    assert (cry.sound, cry.rate) == (0x48 if roll & 1 else 0x49, 224 + roll)
    assert (cry.x, cry.y) == (125 + 400, 16 - 60)  # where it is made
    # Every new lemming (one per 12 ticks) cries; the first cry beyond those is lemming 0's.
    extra = [f.tick for f in frames if len(f.cries) > ((f.tick - 1) % 12 == 0)]
    assert extra == [1 + gap]


def test_no_lemming_no_cry() -> None:
    model = ts.TitleModel(WATER, MsvcRand(5))
    for frame in _run(model, 5000):
        assert len(frame.cries) <= len(frame.lemmings) + 1
        if frame.tick > 745:
            assert not frame.cries and not frame.events


def test_cries_do_not_change_the_picture() -> None:
    a, b = ts.TitleModel(WATER, MsvcRand(7)), ts.TitleModel(WATER, MsvcRand(7))
    b._cry_rand = MsvcRand(99)
    one, two = _run(a, 500), _run(b, 500)
    assert [(f.lemmings, f.new_stars) for f in one] == [(f.lemmings, f.new_stars) for f in two]
    assert [f.cries for f in one] != [f.cries for f in two]
