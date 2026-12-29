"""FL13: the HUD (``docs/file-formats.md`` §2.12.d).  Synthetic fixtures only."""

from __future__ import annotations

import dataclasses
from pathlib import Path

from lomax_modern.engine import load_level, new_game_state, render_tiles, run_slice
from lomax_modern.engine.hud import (
    HUD_ELEMENTS,
    Hud,
    HudClip,
    HudElement,
    HudPart,
    HudSprite,
    digits,
    hud_report,
    load_hud,
)
from lomax_modern.renderer import Framebuffer, mix565
from tests.fixtures.synth import anim_payload, backdrop_world

# 1x1 sprites; sprite byte b -> ANIM type_index b - 1; palette index = the value
# tag below (so a drawn word identifies the sprite/pose).  KLEI digit d -> byte
# d + 1 (index 1 + d); GROS digit d -> byte 11 + d (index 11 + d).
KLEI_BASE, GROS_BASE = 1, 11
EINS_B, DREI_B, VIER_B, ZWEI_B, FUNF_B = 21, 22, 23, 25, 26


def _sprites() -> tuple[bytes, ...]:
    out = []
    for i in range(10):  # KLEI
        out.append(
            anim_payload(
                1,
                width=1,
                height=1,
                type_index=KLEI_BASE + i - 1,
                pixels=bytes([KLEI_BASE + i]),
            )
        )
    for i in range(10):  # GROS
        out.append(
            anim_payload(
                1,
                width=1,
                height=1,
                type_index=GROS_BASE + i - 1,
                pixels=bytes([GROS_BASE + i]),
            )
        )
    for byte in (EINS_B, DREI_B, VIER_B, VIER_B + 1, ZWEI_B, FUNF_B):
        out.append(
            anim_payload(
                1, width=1, height=1, type_index=byte - 1, pixels=bytes([byte])
            )
        )
    return tuple(out)


def _kfs(byte: int, n: int = 1):
    return tuple((byte + i, 1, 0, 0, 0) for i in range(n))


DISPLAY = (
    "Display",
    0,
    (
        ("EINS", _kfs(EINS_B)),
        ("ZWEI", _kfs(ZWEI_B)),
        ("DREI", _kfs(DREI_B)),
        ("VIER", _kfs(VIER_B, 2)),
        ("KLEI", _kfs(KLEI_BASE, 10)),
        ("GROS", _kfs(GROS_BASE, 10)),
    ),
)
ICONS = ("Icons", 0, (("FUNF", _kfs(FUNF_B)),))


def _write_main(tmp_path: Path, records=(DISPLAY, ICONS)) -> Path:
    path = tmp_path / "MAIN.WLD"
    path.write_bytes(
        backdrop_world([{"w": 40, "h": 30}], records=records, sprites=_sprites())
    )
    return path


def _level(tmp_path: Path, with_main: bool = True):
    if with_main:
        _write_main(tmp_path)
    path = tmp_path / "L.WLD"
    path.write_bytes(backdrop_world([{"w": 40, "h": 30}]))
    return load_level(path)


class _Pal:
    @staticmethod
    def word(i: int) -> int:
        return 0x1000 + i


def _draw(hud: Hud, state, backdrop=None) -> Framebuffer:
    """Draw the HUD over black, or over ``backdrop(x, y) -> word`` when given."""
    fb = Framebuffer(320, 240, fill=0)
    if backdrop is not None:
        for y in range(240):
            for x in range(320):
                fb.pixels[y * 320 + x] = backdrop(x, y)
    hud.draw(fb, state, _Pal())
    return fb


def _px(fb: Framebuffer, x: int, y: int) -> int:
    return fb.pixels[y * 320 + x]


def test_four_elements_three_live_and_extensible(tmp_path: Path) -> None:
    hud = load_hud(_write_main(tmp_path))
    assert hud is not None
    assert len(HUD_ELEMENTS) == 4
    # FL36: the Lemmings counter is live now (freed digits + thumbs-up).
    assert [e.name for e in hud.elements if e.live] == [
        "weapon",
        "lemmings",
        "coins",
        "lives",
    ]
    fifth = HudElement(
        "fifth",
        False,
        (HudPart(10, "Display.EINS", "sprite", (10, 10)),),
        lambda _s: 0,
    )
    bigger = Hud(hud.clips, (*hud.elements, fifth))
    assert len(bigger.elements) == 5
    assert bigger.report(new_game_state(_level(tmp_path))).splitlines()[0] == (
        "hud: 5 elements, 4 live"
    )
    assert (
        _px(_draw(bigger, new_game_state(_level(tmp_path))), 10, 10) == 0x1000 + EINS_B
    )


def test_digits_units_always_tens_when_nonzero_mod_100() -> None:
    assert digits(0) == (None, 0)
    assert digits(7) == (None, 7)
    assert digits(10) == (1, 0)
    assert digits(42) == (4, 2)
    assert digits(105) == (None, 5)
    assert digits(130) == (3, 0)


def test_live_lives_and_coins_change_the_drawn_output(tmp_path: Path) -> None:
    level = _level(tmp_path)
    hud = level.hud
    assert hud is not None
    state = new_game_state(level)
    state.lives, state.coins = 3, 0
    base = _draw(hud, state)
    # lives units (285, 43) GROS digit 3; coin units (184, 41) KLEI digit 0.
    assert _px(base, 285 + 0, 43 + 0) == 0x1000 + GROS_BASE + 3
    assert _px(base, 184, 41) == 0x1000 + KLEI_BASE + 0
    assert _px(base, 278, 43) == 0  # lives tens empty
    state.lives, state.coins = 12, 47
    moved = _draw(hud, state)
    assert _px(moved, 285, 43) == 0x1000 + GROS_BASE + 2
    assert _px(moved, 278, 43) == 0x1000 + GROS_BASE + 1
    assert _px(moved, 184, 41) == 0x1000 + KLEI_BASE + 7
    assert _px(moved, 179, 41) == 0x1000 + KLEI_BASE + 4
    # non-live: freed-lemming (138, 41) and weapon (35, 41) counts stay "0"
    for fb in (base, moved):
        assert _px(fb, 138, 41) == 0x1000 + KLEI_BASE
        assert _px(fb, 133, 41) == 0
        assert _px(fb, 35, 41) == 0x1000 + KLEI_BASE


def test_weapon_icon_is_dimmed_and_fixed_parts_stay(tmp_path: Path) -> None:
    level = _level(tmp_path)
    state = new_game_state(level)
    fb = _draw(level.hud, state)
    # count 0: the 0xA0 blend byte is a real alpha, out = (src*160 + dst*95) // 255 over the
    # frame (FL105; was the checker stipple); black backdrop here
    assert _px(fb, 27, 30) == mix565(0x1000 + FUNF_B, 0, 160)
    # box: the fixture's single EINS keyframe is layer 0 = the BONUS text [H],
    # drawn only with bonus_level (see test_box_*).
    assert _px(fb, 160, 51) == 0
    bonus = Hud(level.hud.clips, bonus_level=True)
    assert _px(_draw(bonus, state), 160, 51) == 0x1000 + EINS_B
    assert _px(fb, 130, 51) == 0x1000 + DREI_B  # figure pose 0
    assert _px(fb, 295, 51) == 0x1000 + ZWEI_B  # face
    state.tick_count = 4  # coin pose (tick >> 2) & 7 = 1 -> second keyframe
    assert _px(_draw(level.hud, state), 190, 51) == 0x1000 + VIER_B + 1
    state.tick_count = 0
    assert _px(_draw(level.hud, state), 190, 51) == 0x1000 + VIER_B


def test_hud_draws_last_and_ignores_camera(tmp_path: Path) -> None:
    level = _level(tmp_path)
    state = new_game_state(level)
    plain = dataclasses.replace(level, hud=None)
    base = render_tiles(plain, state)
    with_hud = render_tiles(level, state)
    changed = {
        i for i, (a, b) in enumerate(zip(base.pixels, with_hud.pixels)) if a != b
    }
    assert changed  # something drawn on top
    # every changed pixel is a HUD pixel, whatever the camera: move the player.
    state.player.x += 400
    state.player.y += 100
    moved = render_tiles(level, state)
    moved_base = render_tiles(plain, state)
    moved_changed = {
        i for i, (a, b) in enumerate(zip(moved_base.pixels, moved.pixels)) if a != b
    }
    assert moved_changed == changed  # same screen positions, any camera


def test_missing_records_draw_nothing_and_report(tmp_path: Path) -> None:
    level = _level(tmp_path, with_main=False)
    assert level.hud is None
    state = new_game_state(level)
    assert render_tiles(level, state).pixels == render_tiles(level, state).pixels
    assert hud_report(None, state) == "hud: not drawn (no Display/Icons record)"
    only_display = _write_main(tmp_path, records=(DISPLAY,))
    assert load_hud(only_display) is None


def test_slice_reports_hud_block(tmp_path: Path) -> None:
    (tmp_path / "WORLDS").mkdir()
    main = _write_main(tmp_path / "WORLDS")
    assert main.is_file()
    (tmp_path / "WORLDS" / "L.WLD").write_bytes(backdrop_world([{"w": 40, "h": 30}]))
    report, _frame = run_slice(tmp_path, worlds=("L",), max_ticks=3)
    lines = report.format().splitlines()
    i = lines.index("hud: 4 elements, 4 live")
    block = lines[i + 1 : i + 5]
    assert [b.split(":")[0].strip() for b in block] == [
        "weapon",
        "lemmings",
        "coins",
        "lives",
    ]
    assert all("live" in b.split(";")[0] for b in block)
    assert "hud: weapon FUNF, count 0" in lines
    assert "hud: spare helmet 0" in lines
    assert "lives: 3, coins: 0" in lines  # existing line unchanged


def test_slice_without_main_reports_fallback(tmp_path: Path) -> None:
    (tmp_path / "WORLDS").mkdir()
    (tmp_path / "WORLDS" / "L.WLD").write_bytes(backdrop_world([{"w": 40, "h": 30}]))
    report, _frame = run_slice(tmp_path, worlds=("L",), max_ticks=3)
    assert "hud: not drawn (no Display/Icons record)" in report.format().splitlines()


def _box_hud(bonus_level: bool = False) -> Hud:
    """A synthetic three-layer EINS: 0 = text strip, 1 = bottom half, 2 = top."""
    text = HudSprite(-10, -22, 2, 1, (1, 2))
    bottom = HudSprite(-16, -16, 3, 2, (3, 4, 5, 0, 6, 7))  # asymmetric
    top = HudSprite(-16, -37, 3, 1, (8, 9, 10))
    clip = HudClip("Display", "EINS", ((text,), (bottom,), (top,)))
    part = HUD_ELEMENTS[1].parts[1]
    assert part.clip == "Display.EINS"
    el = HudElement("box", False, (part,), lambda _s: 0)
    clips = {"Display.EINS": clip}
    return Hud(clips, (el,), bonus_level=bonus_level)


def _row(fb: Framebuffer, y: int, x0: int, n: int) -> list[int]:
    return [_px(fb, x, y) for x in range(x0, x0 + n)]


def test_box_bottom_half_is_flipped_vertically_top_is_not(tmp_path: Path) -> None:
    state = new_game_state(_level(tmp_path))
    fb = _draw(_box_hud(), state)
    ox, oy = 160, 51
    # bottom: rows reversed in place, columns and dx unchanged (0 = transparent)
    assert _row(fb, oy - 16, ox - 16, 3) == [0, 0x1000 + 6, 0x1000 + 7]
    assert _row(fb, oy - 15, ox - 16, 3) == [0x1000 + 3, 0x1000 + 4, 0x1000 + 5]
    assert _row(fb, oy - 16, ox + 13, 3) == [0, 0, 0]  # no horizontal shift
    # top: unchanged at dx = -16
    assert _row(fb, oy - 37, ox - 16, 3) == [0x1000 + 8, 0x1000 + 9, 0x1000 + 10]


def test_box_bonus_text_only_when_bonus_level(tmp_path: Path) -> None:
    state = new_game_state(_level(tmp_path))
    ox, oy = 160, 51
    assert _row(_draw(_box_hud(), state), oy - 22, ox - 10, 2) == [0, 0]
    on = _draw(_box_hud(bonus_level=True), state)
    assert _row(on, oy - 22, ox - 10, 2) == [0x1000 + 1, 0x1000 + 2]
    assert _row(on, oy - 16, ox - 16, 3) == [0, 0x1000 + 6, 0x1000 + 7]
    assert Hud({}).bonus_level is False


# -- FL15e: weapon icon/count by selection, spare-helmet box ------------------

# Extra synthetic sprites: Icons VIER/SECH/EINS/ZWEI/DREI (one byte each) and 16
# Display.HELM keyframes; the palette index equals the byte.
ICON_B = {"VIER": 40, "SECH": 41, "EINS": 42, "ZWEI": 43, "DREI": 44}
HELM_B = 60


def _extra_sprites() -> tuple[bytes, ...]:
    bytes_ = [*ICON_B.values(), *range(HELM_B, HELM_B + 16)]
    return tuple(
        anim_payload(1, width=1, height=1, type_index=b - 1, pixels=bytes([b]))
        for b in bytes_
    )


def _full_hud(tmp_path: Path) -> Hud:
    helm = tuple(
        (HELM_B + i, 1, 0, i % 2, 0x80 if i % 2 else 0) for i in range(16)
    )  # 8 poses, each a top layer + a bottom layer closed by 0x80
    display = (*DISPLAY[:2], (*DISPLAY[2], ("HELM", helm)))
    icons = (
        "Icons",
        0,
        (("FUNF", _kfs(FUNF_B)), *((n, _kfs(b)) for n, b in ICON_B.items())),
    )
    path = tmp_path / "MAIN.WLD"
    path.write_bytes(
        backdrop_world(
            [{"w": 40, "h": 30}],
            records=(display, icons),
            sprites=(*_sprites(), *_extra_sprites()),
        )
    )
    hud = load_hud(path)
    assert hud is not None
    return hud


def _icon_word(byte: int, dim: bool) -> int:
    # dim = the 0xA0 alpha blend (160) over the black test backdrop
    return mix565(0x1000 + byte, 0, 160) if dim else 0x1000 + byte


def test_weapon_icon_clip_follows_selection(tmp_path: Path) -> None:
    hud = _full_hud(tmp_path)
    state = new_game_state(_level(tmp_path))
    expected = {
        0: ICON_B["VIER"],
        1: FUNF_B,
        2: ICON_B["SECH"],
        3: ICON_B["EINS"],
        4: ICON_B["ZWEI"],
        5: ICON_B["DREI"],
    }
    for sel, byte in expected.items():
        state.weapon_select = sel
        state.weapon_counts = [0] * 6
        assert _px(_draw(hud, state), 27, 30) == _icon_word(byte, True)


def test_weapon_count_and_dim_come_from_selected_counter(tmp_path: Path) -> None:
    hud = _full_hud(tmp_path)
    state = new_game_state(_level(tmp_path))
    state.weapon_counts = [0, 0, 7, 12, 0, 0]
    state.weapon_select = 3
    fb = _draw(hud, state)
    assert _px(fb, 27, 30) == _icon_word(ICON_B["EINS"], False)  # count > 0
    assert _px(fb, 35, 41) == 0x1000 + KLEI_BASE + 2
    assert _px(fb, 30, 41) == 0x1000 + KLEI_BASE + 1
    state.weapon_select = 2
    fb = _draw(hud, state)
    assert _px(fb, 27, 30) == _icon_word(ICON_B["SECH"], False)
    assert _px(fb, 35, 41) == 0x1000 + KLEI_BASE + 7
    assert _px(fb, 30, 41) == 0  # tens empty
    state.weapon_select = 1  # other counters do not leak in
    fb = _draw(hud, state)
    assert _px(fb, 27, 30) == _icon_word(FUNF_B, True)
    assert _px(fb, 35, 41) == 0x1000 + KLEI_BASE


def test_helmet_throw_changes_no_weapon_pixels(tmp_path: Path) -> None:
    hud = _full_hud(tmp_path)
    state = new_game_state(_level(tmp_path))
    state.weapon_select, state.weapon_counts = 3, [0, 0, 0, 5, 0, 0]

    def weapon_px(fb: Framebuffer) -> list[int]:
        return [_px(fb, x, y) for y in range(28, 44) for x in range(24, 40)]

    before = weapon_px(_draw(hud, state))
    state.spare_helmet = not state.spare_helmet  # a throw: flags, not counts
    state.tick_count += 8
    assert weapon_px(_draw(hud, state)) == before
    assert any(before)


def test_spare_helmet_drawn_only_with_flag_and_pose_follows_tick(
    tmp_path: Path,
) -> None:
    hud = _full_hud(tmp_path)
    state = new_game_state(_level(tmp_path))
    state.spare_helmet = False
    assert _px(_draw(hud, state), 160, 51) == 0  # box text layer off, no helmet
    state.spare_helmet = True
    for tick, pose in ((0, 0), (4, 2), (8, 4), (28, 14), (32, 0)):
        state.tick_count = tick
        assert _px(_draw(hud, state), 160, 51) == 0x1000 + HELM_B + pose


def test_spare_helmet_draws_every_layer_of_its_pose(tmp_path: Path) -> None:
    hud = _full_hud(tmp_path)
    assert len(hud.clips["Display.HELM"].poses) == 8
    state = new_game_state(_level(tmp_path))
    state.spare_helmet = True
    for phase in range(8):
        state.tick_count = phase * 4
        fb = _draw(hud, state)
        assert _px(fb, 160, 51) == 0x1000 + HELM_B + phase * 2
        assert _px(fb, 160, 52) == 0x1000 + HELM_B + phase * 2 + 1


def test_missing_optional_clips_are_skipped_not_fatal(tmp_path: Path) -> None:
    hud = load_hud(_write_main(tmp_path))  # only FUNF and no HELM
    assert hud is not None
    assert "Display.HELM" not in hud.clips and "Icons.SECH" not in hud.clips
    state = new_game_state(_level(tmp_path))
    state.spare_helmet = True
    state.weapon_select = 2
    state.weapon_counts = [0, 0, 9, 0, 0, 0]
    fb = _draw(hud, state)
    assert _px(fb, 27, 30) == 0  # SECH missing: icon skipped
    assert _px(fb, 35, 41) == 0x1000 + KLEI_BASE + 9  # digits still drawn
    assert _px(fb, 160, 51) == 0  # HELM missing: skipped


def test_report_lines_weapon_and_spare(tmp_path: Path) -> None:
    hud = _full_hud(tmp_path)
    state = new_game_state(_level(tmp_path))
    assert "hud: weapon FUNF, count 0" in hud.report(state).splitlines()
    assert "hud: spare helmet 0" in hud.report(state).splitlines()
    state.weapon_select, state.weapon_counts = 4, [0, 0, 0, 0, 13, 0]
    state.spare_helmet = True
    lines = hud.report(state).splitlines()
    assert "hud: weapon ZWEI, count 13" in lines
    assert "hud: spare helmet 1" in lines
    assert lines[-1].startswith("  digit -> pose")


# -- digits draw on top of icons/frame (maintainer direction, 2026-11-30) ------


def _overlap_hud(element: str) -> tuple[Hud, tuple[int, int], int]:
    """The real element's digits part with a 3x1 icon covering its units digit.

    Returns the HUD, the units-digit pixel and the digit's expected word.
    """
    el = next(e for e in HUD_ELEMENTS if e.name == element)
    digit = next(p for p in el.parts if p.kind == "digits")
    icon = next(p for p in el.parts if p.kind == "sprite")
    ox, oy = digit.origin
    cover = HudSprite(0, 0, 3, 1, (50, 50, 50))  # tag 50 around the digit pixel
    icon_part = dataclasses.replace(
        icon,
        origin=(ox - 1, oy),
        clip="Display.COVER",
        clip_of=None,
        dim_of=None,
        dim=False,
        stacked=False,
        when=None,
        optional=False,
        optional_clips=(),
    )
    base = GROS_BASE if digit.clip == "Display.GROS" else KLEI_BASE
    clips = {
        digit.clip: HudClip(
            "Display",
            digit.clip.split(".")[1],
            tuple((HudSprite(0, 0, 1, 1, (base + d,)),) for d in range(10)),
        ),
        "Display.COVER": HudClip("Display", "COVER", ((cover,),)),
    }
    # Digits listed first (as in the weapon element); the sprite must not win.
    hud = Hud(clips, (HudElement(element, True, (digit, icon_part), el.value),))
    return hud, (ox, oy), 0x1000 + base


def test_digits_draw_over_overlapping_icon_for_every_element(tmp_path: Path) -> None:
    state = new_game_state(_level(tmp_path))
    state.lives, state.coins = 0, 0
    state.weapon_select, state.weapon_counts = 3, [0, 0, 0, 0, 0, 0]
    for name in ("weapon", "lemmings", "coins", "lives"):
        hud, (x, y), word = _overlap_hud(name)
        fb = _draw(hud, state)
        assert _px(fb, x, y) == word, name  # digit "0" wins, not icon tag 50
        assert _px(fb, x - 1, y) == 0x1000 + 50, name  # icon still drawn around it
        assert _px(fb, x + 1, y) == 0x1000 + 50, name


def test_digit_parts_sort_after_all_sprite_parts_in_order() -> None:
    hud = Hud({})
    kinds = [p.kind == "digits" for p in hud.parts]
    assert kinds == sorted(kinds)  # all sprites first, then all digits
    assert [p.order for p in hud.parts if p.kind == "digits"] == [1, 2, 3, 9]
    sprites = [p.order for p in hud.parts if p.kind != "digits"]
    assert sprites == sorted(sprites)


def _icons_hud(tmp_path: Path) -> Hud:
    """The ``Icons.FUNF`` clip replaced by two 3x3 poses (all pixels set, index 40 / 50)."""
    base = _full_hud(tmp_path)
    poses = tuple(((HudSprite(0, 0, 3, 3, (b,) * 9),)) for b in (40, 50))
    clips = dict(base.clips)
    clips["Icons.FUNF"] = HudClip("Icons", "FUNF", poses)
    return Hud(clips)


def test_count_zero_icon_is_pose_0_and_blended_nonzero_animates(tmp_path: Path) -> None:
    hud = _icons_hud(tmp_path)
    state = new_game_state(_level(tmp_path))
    state.weapon_select = 1
    for tick in (0, 4, 8):  # count 0: never animated
        state.tick_count = tick
        fb = _draw(hud, state)
        for dy in range(3):
            for dx in range(3):
                want = mix565(0x1000 + 40, 0, 160)  # every pixel, alpha 160: no stipple holes
                assert _px(fb, 27 + dx, 30 + dy) == want, (tick, dx, dy)
    state.weapon_counts[1] = 3  # opaque, (tick >> 2) mod 2 poses
    for tick, byte in ((0, 40), (4, 50), (8, 40)):
        state.tick_count = tick
        fb = _draw(hud, state)
        assert all(_px(fb, 27 + dx, 30 + dy) == 0x1000 + byte for dx in range(3) for dy in range(3))


def test_count_100_shows_only_units_zero_and_stays_opaque(tmp_path: Path) -> None:
    hud = _icons_hud(tmp_path)
    state = new_game_state(_level(tmp_path))
    state.weapon_select, state.weapon_counts = 1, [0, 100, 0, 0, 0, 0]
    fb = _draw(hud, state)
    assert _px(fb, 35, 41) == 0x1000 + KLEI_BASE and _px(fb, 30, 41) == 0
    assert _px(fb, 27, 30) == 0x1000 + 40 and _px(fb, 28, 30) == 0x1000 + 40  # the raw count is read


def test_count_zero_icon_shows_the_backdrop_through_no_checker(tmp_path: Path) -> None:
    """FL105: the faded weapon icon is out = (src*160 + dst*95) // 255 over what is drawn."""
    hud = _icons_hud(tmp_path)
    state = new_game_state(_level(tmp_path))
    state.weapon_select = 1

    def backdrop(x: int, y: int) -> int:  # asymmetric: every pixel a different word
        return 0x0820 + 37 * x + 1031 * y

    fb = _draw(hud, state, backdrop)
    for dy in range(3):
        for dx in range(3):
            under = backdrop(27 + dx, 30 + dy)
            assert _px(fb, 27 + dx, 30 + dy) == mix565(0x1000 + 40, under, 160), (dx, dy)
    # the pixels left and right of the icon keep the backdrop (nothing else changed)
    assert _px(fb, 26, 30) == backdrop(26, 30) and _px(fb, 30, 30) == backdrop(30, 30)
    # a counted weapon is opaque again
    state.weapon_counts[1] = 3
    fb = _draw(hud, state, backdrop)
    assert all(_px(fb, 27 + dx, 30 + dy) == 0x1000 + 40 for dx in range(3) for dy in range(3))
