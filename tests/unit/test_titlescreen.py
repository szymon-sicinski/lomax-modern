"""TTL-T2: the title loop, its menu, input and drawing.  Synthetic data only.

The loop tests run the real :func:`run_title` over the real ``Window.poll_input``, fed with
raw SDL key events; only SDL itself, the presentation and the art are fakes.
"""

from __future__ import annotations

import ctypes
import struct
from dataclasses import replace
from types import SimpleNamespace

import pytest

from lomax_modern import __version__, confirm, music, sdl_window
from lomax_modern.audio import SoundMixer
from lomax_modern.engine import mapscreen
from lomax_modern.engine import titlescene as ts
from lomax_modern.engine import titlescreen as title
from lomax_modern.engine.hud import HudSprite
from lomax_modern.engine.level import SpriteClip
from lomax_modern.engine.mapscreen import HeroClips
from lomax_modern.engine.render import pack_rgb565
from lomax_modern.input import scancode_key
from lomax_modern.renderer import Framebuffer, Palette565, new_framebuffer
from tests.unit.test_audio import FakeBackend, _write_wav
from tests.unit.test_music_levels import DiscFake, _disc
from tests.unit.test_titlescene import NAMES, _install, _title_world

ENTER, ESC, UP, DOWN, F11 = 0x0D, sdl_window.SDLK_ESCAPE, 0x40000052, 0x40000051, 0x40000044
Y, N, A = ord("y"), ord("n"), ord("a")
KP_ENTER, SPACE = 0x40000058, 0x20
PACER = SimpleNamespace(wait=lambda: None)


def _clip(poses: int = 2, size: int = 4) -> SpriteClip:
    pose = (HudSprite(-2, -2, size, size, (1,) * size * size),)
    return SpriteClip(64, (pose,) * poses)


ART = title.TitleArt(
    logo=HudSprite(-8, -4, 16, 8, (1,) * 128),
    logo_points=((0, 0),) * ts.STAR_KEYFRAMES,
    stars={"Flash": _clip(), "Flash2": _clip()},
    copyright=_clip(1),
    lemming=_clip(),
    crate=(_clip(), _clip()),
    puff=_clip(),
    hero=HeroClips(_clip(), _clip(1), _clip(), _clip()),
)


@pytest.fixture(scope="module")
def scene(tmp_path_factory) -> ts.TitleScene:
    world = _title_world(names=(*NAMES, "Copyright"))
    return ts.load_title_scene(_install(tmp_path_factory.mktemp("title"), world))


@pytest.fixture(scope="module")
def wide_scene(tmp_path_factory) -> ts.TitleScene:
    """A world as wide as the title's (2112 px)."""
    world = _title_world(names=(*NAMES, "Copyright"), cells=(264, 72))
    return ts.load_title_scene(_install(tmp_path_factory.mktemp("wide"), world))


def down(sym: int, *, repeat: int = 0, scancode: int = 0) -> tuple:
    return (sdl_window.SDL_KEYDOWN, sym, repeat, scancode)


def up(sym: int, *, scancode: int = 0) -> tuple:
    return (sdl_window.SDL_KEYUP, sym, 0, scancode)


def tap(sym: int) -> list[tuple]:
    return [down(sym), up(sym)]


CLOSE = [(sdl_window.SDL_QUIT, 0, 0, 0)]


class _Window(sdl_window.Window):
    """``script[n]``: the SDL events the ``n``-th poll (0-based) drains."""

    def __init__(self, script: dict | None = None, limit: int = 1200) -> None:
        self.script, self.limit = script or {}, limit
        self.polls = 0
        self.frames: list[tuple[int, ...]] = []
        self.size = None
        self.fullscreen_toggles = 0
        self._queue: list[tuple] = []
        self._sdl = SimpleNamespace(poll_event=self._poll_event)
        self._event_buf = ctypes.create_string_buffer(sdl_window._SDL_EVENT_SIZE)
        self._held = set()
        self.close_requested = self.esc_pressed = False

    def _poll_event(self, _buffer) -> int:
        if not self._queue:
            return 0
        event_type, sym, repeat, scancode = self._queue.pop(0)
        raw = bytearray(sdl_window._SDL_EVENT_SIZE)
        struct.pack_into("<I", raw, 0, event_type)
        struct.pack_into("<i", raw, sdl_window._KEY_SYM_OFFSET, sym)
        struct.pack_into("<i", raw, sdl_window._KEY_SCANCODE_OFFSET, scancode)
        raw[sdl_window._KEY_REPEAT_OFFSET] = repeat
        ctypes.memmove(self._event_buf, bytes(raw), len(raw))
        return 1

    def poll_input(self):
        assert self.polls < self.limit, "the title loop did not end"
        self._queue = list(self.script.get(self.polls, ()))
        self.polls += 1
        return super().poll_input()

    def _toggle_fullscreen(self) -> None:
        self.fullscreen_toggles += 1

    def set_source_size(self, size) -> None:
        self.size = size

    def present(self, frame) -> None:
        self.frames.append(frame)


@pytest.fixture
def seen(monkeypatch) -> list[tuple[str, int, int]]:
    """``(mode, scene tick, cursor)`` of every frame the loop drew."""
    out = []
    real = title.draw_title

    def spy(renderer, state):
        out.append((state.mode, renderer.tick, state.cursor))
        return real(renderer, state)

    monkeypatch.setattr(title, "draw_title", spy)
    return out


@pytest.fixture
def levels(monkeypatch) -> list[int]:
    """The brightness of every frame."""
    out = []
    monkeypatch.setattr(title, "_apply_fade", lambda fb, level: out.append(level))
    return out


def _run(scene, window, save_exists=True, **kwargs):
    return title.run_title(window, scene, save_exists, art=ART, pacer=PACER, **kwargs)


def _keys(*presses, start: int = 100, gap: int = 2) -> dict:
    return {start + i * gap: tap(sym) for i, sym in enumerate(presses)}


def test_scene_then_any_key_jumps_to_the_held_picture_and_the_menu(scene, seen) -> None:
    window = _Window({100: tap(A), 130: CLOSE})

    assert _run(scene, window) is title.TitleOutcome.QUIT
    assert window.size == (320, 240)
    assert seen[99] == ("scene", 100, 0)
    assert seen[100] == ("menu", ts.TITLE_SCENE_END_TICK, 0)
    assert seen[-1] == ("menu", ts.TITLE_SCENE_END_TICK + 29, 0)


@pytest.mark.parametrize(
    ("save", "presses", "outcome"),
    [
        (True, (A, ENTER), title.TitleOutcome.CONTINUE),
        (True, (A, UP, ENTER), title.TitleOutcome.CONTINUE),  # stops at the top
        (True, (A, DOWN, ENTER, UP, ENTER), title.TitleOutcome.NEW_GAME),
        (True, (A, DOWN, ENTER, ENTER, ENTER, UP, ENTER), title.TitleOutcome.NEW_GAME),  # NO first
        (True, (A, DOWN, DOWN, ENTER), title.TitleOutcome.QUIT),
        (True, (A, DOWN, DOWN, DOWN, UP, ENTER, UP, ENTER), title.TitleOutcome.NEW_GAME),
        (False, (A, ENTER), title.TitleOutcome.NEW_GAME),  # no question
        (False, (A, DOWN, ENTER), title.TitleOutcome.QUIT),
        (True, (ENTER, ENTER), title.TitleOutcome.CONTINUE),  # the first only opens the menu
    ],
)
def test_menu_outcomes(scene, save, presses, outcome) -> None:
    assert _run(scene, _Window(_keys(*presses)), save) is outcome


def test_entries_and_starting_cursor() -> None:
    outcome = title.TitleOutcome
    saved, fresh = title.TitleState(True), title.TitleState(False)

    assert saved.entries == (outcome.CONTINUE, outcome.NEW_GAME, outcome.QUIT)
    assert fresh.entries == (outcome.NEW_GAME, outcome.QUIT)
    assert saved.cursor == fresh.cursor == 0


@pytest.mark.parametrize("no", [ESC, ENTER, KP_ENTER, SPACE])  # the cursor starts on NO
def test_new_game_with_a_save_can_be_refused(scene, seen, no) -> None:
    window = _Window(_keys(A, DOWN, ENTER, no, UP, ENTER))

    assert _run(scene, window) is title.TitleOutcome.CONTINUE
    modes = [mode for mode, _tick, _cursor in seen]
    assert "ask-new" in modes
    assert modes[-1] == "menu"


@pytest.mark.parametrize("no", [ESC, ENTER, SPACE])
def test_esc_on_the_scene_asks_and_no_goes_back_where_it_was(scene, seen, no) -> None:
    window = _Window({100: tap(ESC), 140: tap(no), 160: CLOSE})

    assert _run(scene, window) is title.TitleOutcome.QUIT
    assert seen[100:140] == [("ask-quit", 101, 0)] * 40  # the scene stands still
    assert seen[140] == ("scene", 101, 0)
    assert seen[150] == ("scene", 111, 0)


def test_esc_in_the_menu_returns_to_the_menu(scene, seen) -> None:
    window = _Window(_keys(A, DOWN, ESC, ESC, ENTER, UP, ENTER))

    assert _run(scene, window) is title.TitleOutcome.NEW_GAME
    assert any(mode == "ask-quit" and cursor == 1 for mode, _tick, cursor in seen)


@pytest.mark.parametrize("yes", [ENTER, KP_ENTER, SPACE])
@pytest.mark.parametrize("presses", [(ESC,), (A, ESC)])
def test_esc_then_yes_quits_at_once(scene, presses, yes) -> None:
    window = _Window(_keys(*presses, UP, yes))

    assert _run(scene, window) is title.TitleOutcome.QUIT
    assert window.polls == 100 + 2 * len(presses) + 3


@pytest.mark.parametrize(
    "script", [{5: CLOSE}, {100: tap(ESC), 105: CLOSE}, {100: tap(A), 102: tap(ENTER), 110: CLOSE}]
)
def test_the_close_button_quits_at_once(scene, script) -> None:
    window = _Window(script)

    assert _run(scene, window) is title.TitleOutcome.QUIT
    assert window.polls == max(script) + 1


def test_the_menu_opens_by_itself_when_the_scene_has_played(scene, seen) -> None:
    window = _Window({900: tap(ENTER)})

    assert _run(scene, window) is title.TitleOutcome.CONTINUE
    first = next(i for i, frame in enumerate(seen) if frame[0] == "menu")
    assert seen[first][1] == ts.TITLE_AUTO_MENU_TICKS == 745
    assert first == 744
    assert seen[899][:2] == ("menu", 900)  # the loops go on


def test_the_auto_menu_follows_the_constant(scene, seen, monkeypatch) -> None:
    monkeypatch.setattr(title, "TITLE_AUTO_MENU_TICKS", 40)

    assert _run(scene, _Window(_keys(ENTER, start=60))) is title.TitleOutcome.CONTINUE
    assert [frame[0] for frame in seen[38:40]] == ["scene", "menu"]
    assert seen[50][:2] == ("menu", 51)  # it opened; the scene was not skipped


def test_fade_in_and_fade_out(scene, levels) -> None:
    window = _Window(_keys(A, ENTER, start=200))

    assert _run(scene, window) is title.TitleOutcome.CONTINUE
    assert levels[: ts.PAN_START_TICK - 1] == [0] * 29  # black
    assert levels[29:93] == list(range(1, 65))  # ticks 30-93
    assert set(levels[93:202]) == {64}
    assert levels[202:] == list(range(63, -1, -1))  # 64 frames to black
    assert len(window.frames) == len(levels) == 202 + 64
    assert window.polls == len(levels)


def test_a_key_in_the_black_opens_the_menu_and_fades_in_from_there(scene, levels, seen) -> None:
    window = _Window({4: tap(A), 100: CLOSE})

    _run(scene, window)

    assert seen[4][:2] == ("menu", 745)
    assert levels[:70] == [0] * 4 + list(range(1, 65)) + [64, 64]


def test_keys_during_the_fade_out_change_nothing(scene) -> None:
    window = _Window(_keys(A, ENTER, DOWN, ENTER, ESC, Y))

    assert _run(scene, window) is title.TitleOutcome.CONTINUE
    assert window.polls == 102 + 64


def test_a_key_held_since_the_start_counts_only_after_release(scene, seen) -> None:
    window = _Window(
        {0: [down(A)], 5: [down(A, repeat=1)], 10: [down(A)], 20: [up(A)], 30: tap(A), 40: CLOSE}
    )

    _run(scene, window)

    assert [seen[i][0] for i in (5, 10, 29, 30)] == ["scene", "scene", "scene", "menu"]


def test_the_held_key_rule_is_one_constant(scene, seen, monkeypatch) -> None:
    monkeypatch.setattr(title, "TITLE_IGNORE_HELD_KEYS", False)

    _run(scene, _Window({0: [down(A)], 10: CLOSE}))

    assert seen[0][0] == "menu"


def test_repeats_and_the_window_key_do_not_open_the_menu(scene, seen) -> None:
    f11 = [down(F11, scancode=68), up(F11, scancode=68)]
    window = _Window({5: f11, 8: [down(A, repeat=1)], 10: CLOSE})

    _run(scene, window)

    assert {frame[0] for frame in seen} == {"scene"}
    assert window.fullscreen_toggles == 1
    assert scancode_key(68) in title._WINDOW_KEYS


def test_a_fake_input_drives_the_whole_loop(scene) -> None:
    """The loop needs nothing but :class:`TitleAction` values: no key is ever read."""
    act = title.TitleAction
    script = {50: {act.ANY}, 52: {act.DOWN}, 54: {act.ACCEPT}, 56: {act.BACK}, 58: {act.DOWN}}
    script |= {60: {act.ACCEPT}, 62: {act.ACCEPT}}
    asked = []

    class Pad:
        def poll(self, asking):
            asked.append(asking)
            return frozenset(script.get(len(asked) - 1, ()))

    frames = []
    window = SimpleNamespace(
        close_requested=False, set_source_size=lambda _s: None, present=frames.append
    )

    assert _run(scene, window, title_input=Pad()) is title.TitleOutcome.QUIT
    # 54 asked "erase?", 56 said no, 58 moved to Quit, 60 chose it.
    assert asked[54:58] == [False, True, True, False]
    assert len(asked) == 61


@pytest.mark.parametrize(
    ("view_w", "scale", "size"), [(320, 1, (320, 240)), (426, 1, (426, 240)), (426, 2, (852, 480))]
)
def test_frame_size(scene, view_w, scale, size) -> None:
    window = _Window({100: tap(ESC), 101: CLOSE})

    _run(scene, window, view_w=view_w, sprite_scale=scale)

    assert window.size == size
    assert {len(frame.pixels) for frame in window.frames} == {size[0] * size[1]}


# -- music (TTL-T3) --------------------------------------------------------------

TITLE_TRACK = 21  # cue 20; the fake disc's sectors hold their track number


class _Sink(DiscFake):
    """Also notes the frame count at every ``play`` and ``stop`` of the music channel."""

    window: _Window

    def __init__(self) -> None:
        super().__init__()
        self.at: list[tuple[str, int]] = []

    def play_raw(self, channel, pcm, *, loop, volume) -> bool:
        self.at.append(("play", len(self.window.frames)))
        return super().play_raw(channel, pcm, loop=loop, volume=volume)

    def halt(self, channel: int) -> None:
        self.at.append(("stop", len(self.window.frames)))
        super().halt(channel)


def _open(tmp_path, sink) -> music.MusicDirector:
    return music.open_director(tmp_path, cd_image=_disc(tmp_path / "disc"), backend=sink)


def _titled(scene, tmp_path, script, *, before: int | None = None):
    """The real loop with a real director: ``(outcome, sink, window, director)``."""
    sink = _Sink()
    window = sink.window = _Window(script)
    director = _open(tmp_path, sink)
    if before is not None:
        director.request(before)
    outcome = _run(scene, window, music=director)
    return outcome, sink, window, director


@pytest.mark.parametrize(("polls", "played"), [(239, []), (240, [TITLE_TRACK])])
def test_the_title_cue_comes_at_tick_240_not_before(scene, tmp_path, seen, polls, played) -> None:
    _outcome, sink, _window, _director = _titled(scene, tmp_path, {polls: CLOSE})

    assert sink.tracks == played
    if played:  # requested in the 240th frame, before it is shown: scene tick 240
        assert sink.at[0] == ("play", 239)
        assert seen[239][:2] == ("scene", 240)


def test_the_load_stops_what_was_playing(scene, tmp_path) -> None:
    _outcome, sink, _window, director = _titled(scene, tmp_path, {10: CLOSE}, before=1)

    assert sink.log == [("play", 2), ("stop",)]
    assert sink.at[-1] == ("stop", 0)
    assert director.cue is None


@pytest.mark.parametrize(
    ("presses", "expected"),
    [
        ((A, ENTER), title.TitleOutcome.CONTINUE),
        ((A, DOWN, ENTER, UP, ENTER), title.TitleOutcome.NEW_GAME),
        ((A, DOWN, DOWN, ENTER), title.TitleOutcome.QUIT),
        ((ESC, UP, ENTER), title.TitleOutcome.QUIT),
        ((A, ESC, UP, SPACE), title.TitleOutcome.QUIT),
    ],
)
def test_leaving_the_title_stops_the_cue(scene, tmp_path, presses, expected) -> None:
    outcome, sink, window, director = _titled(scene, tmp_path, _keys(*presses, start=300))

    assert outcome is expected
    assert sink.log == [("play", TITLE_TRACK), ("stop",)]
    assert sink.at[-1] == ("stop", len(window.frames))  # after the last frame, fade included
    assert director.cue is None


def test_the_close_button_stops_the_cue(scene, tmp_path) -> None:
    _outcome, sink, _window, _director = _titled(scene, tmp_path, {300: CLOSE})

    assert sink.log == [("play", TITLE_TRACK), ("stop",)]


def test_no_to_quit_keeps_the_cue(scene, tmp_path) -> None:
    script = {300: tap(ESC), 340: tap(ESC), 360: CLOSE}

    _outcome, sink, _window, _director = _titled(scene, tmp_path, script)

    assert sink.log == [("play", TITLE_TRACK), ("stop",)]
    assert sink.at[-1] == ("stop", 360)  # only the close stopped it


def test_the_silence_does_not_run_behind_a_question(scene, tmp_path, seen) -> None:
    script = {100: tap(ESC), 400: tap(ENTER), 700: CLOSE}

    _outcome, sink, _window, _director = _titled(scene, tmp_path, script)

    assert sink.at[0] == ("play", 539)  # 300 question frames later
    assert seen[539][:2] == ("scene", 240)


def test_skipping_the_scene_does_not_shorten_the_silence(scene, tmp_path) -> None:
    _outcome, sink, _window, _director = _titled(scene, tmp_path, {20: tap(A), 300: CLOSE})

    assert sink.at[0] == ("play", 239)


@pytest.mark.parametrize("leave", [20, 200])  # 200: the fade-out runs past tick 240
def test_left_before_the_cue_it_never_starts(scene, tmp_path, leave) -> None:
    script = _keys(A, ENTER, start=leave)

    outcome, sink, _window, director = _titled(scene, tmp_path, script)

    assert outcome is title.TitleOutcome.CONTINUE
    assert sink.log == []
    assert director.last_cue is None


def test_no_disc_is_silent(scene) -> None:
    director = music.MusicDirector(None)

    assert _run(scene, _Window({300: tap(A), 302: tap(ENTER)}), music=director) is (
        title.TitleOutcome.CONTINUE
    )
    assert director.cue is None and director.last_cue == music.TITLE_CUE


def test_losing_focus_pauses_the_title_music(scene, tmp_path) -> None:
    paused = []
    sink = _Sink()

    class Focus(_Window):
        def poll_input(self):
            result = super().poll_input()
            self.focus_events = {301: [False], 311: [True]}.get(self.polls, [])
            return result

        def present(self, frame) -> None:
            paused.append(sink.is_paused)
            super().present(frame)

    window = sink.window = Focus({320: CLOSE})

    _run(scene, window, music=_open(tmp_path, sink))

    assert paused[299:311] == [False] + [True] * 10 + [False]


# -- drawing --------------------------------------------------------------------


@pytest.mark.parametrize("scale", [1, 2])
def test_the_scene_draws_over_the_whole_run(wide_scene, scale) -> None:
    # The crate where the real one is, so the camera sees it.
    renderer = title.TitleRenderer(
        replace(wide_scene, crate=(984, 400)), ART, sprite_scale=scale
    )
    white = Palette565(0, (0, *(0xFFFF,) * 255))
    renderer.palettes = lambda _slot: white  # the synthetic world's palette is black
    seen = {}
    while renderer.tick < ts.TITLE_SCENE_END_TICK:
        renderer.advance()
        if renderer.tick in (20, 300, 660, 730, 745):
            seen[renderer.tick] = renderer.picture().to_bytes()

    assert all(len(data) == 320 * 240 * 2 * scale * scale for data in seen.values())
    assert len(set(seen.values())) == 5  # lemmings, logo, crate, the falling and standing hero


# -- after the landing the loops go on (roadmap 59 §15) --------------------------


def _tagged(index: int, poses: int) -> SpriteClip:
    """``poses`` 4x4 poses, each one column further right than the one before."""
    return SpriteClip(
        64, tuple((HudSprite(n, -2, 4, 4, (index,) * 16),) for n in range(poses))
    )


#: Every looping thing with poses that can be told apart.
MOVING = replace(
    ART,
    crate=(_tagged(1, 2), _tagged(2, 4)),
    hero=HeroClips(_tagged(3, 2), _tagged(4, 1), _tagged(5, 7), _tagged(6, 10)),
)


def _colours() -> Palette565:
    return Palette565(0, (0, *range(1, 256)))


def _moving_renderer(wide_scene, **kwargs) -> title.TitleRenderer:
    renderer = title.TitleRenderer(replace(wide_scene, crate=(984, 400)), MOVING, **kwargs)
    renderer.palettes = lambda _slot: _colours()
    return renderer


def _advance_to(renderer, tick: int) -> None:
    for _ in range(tick - renderer.tick):
        renderer.advance()
    assert renderer.tick == tick  # it never stops


def test_pixels_still_change_long_after_the_landing(wide_scene) -> None:
    renderer = _moving_renderer(wide_scene)
    for start in (800, 2000, 20000):
        _advance_to(renderer, start)
        crate, hero = set(), set()
        for _ in range(600):
            renderer.advance()
            pixels = renderer.picture().pixels
            crate.add(tuple(i for i, v in enumerate(pixels) if v == 2))
            hero.add(tuple((i, v) for i, v in enumerate(pixels) if v in (5, 6)))
        assert renderer.tick == start + 600
        assert len(crate) == 4, start  # ZWEI round and round
        assert len(hero) > 7, start  # STA1 frozen, then STA1 or STA2 once
        assert renderer.camera == ts.camera_at(ts.TITLE_SCENE_END_TICK)


def test_the_cost_of_a_tick_does_not_grow(wide_scene, monkeypatch) -> None:
    drawn = []

    class Counting(mapscreen.MsvcRand):
        def __call__(self) -> int:
            drawn.append(None)
            return super().__call__()

    monkeypatch.setattr(mapscreen, "MsvcRand", Counting)
    renderer = _moving_renderer(wide_scene)
    blits = []
    real = renderer._layers
    renderer._layers = lambda *a, **k: (blits.append(None), real(*a, **k))

    def cost(start: int) -> tuple[int, int]:
        _advance_to(renderer, start)
        drawn.clear()
        blits.clear()
        for _ in range(2000):
            renderer.advance()
            if renderer.tick % 100 == 0:
                renderer.picture()
        return len(drawn), len(blits)

    early, late = cost(1000), cost(30000)
    assert 0 < late[0] < 1.3 * early[0]  # idle rand draws per 2000 ticks
    assert late[1] == early[1]
    assert not renderer.model._lemmings and not renderer._stars
    assert len(renderer._born) == ts.LEMMING_COUNT


def test_the_idle_cycle_by_tick_is_idle_pose() -> None:
    clips = MOVING.hero
    poses = mapscreen.idle_poses(clips)
    assert [next(poses) for _ in range(2000)] == [
        mapscreen.idle_pose(clips, t) for t in range(2000)
    ]


def test_input_does_not_move_the_hero(wide_scene, monkeypatch) -> None:
    scene = replace(wide_scene, crate=(984, 400))
    real = title.draw_title

    def pictures(script) -> list[bytes]:
        out = []

        def spy(renderer, state):
            renderer.palettes = lambda _slot: _colours()
            renderer._picture = None
            out.append(renderer.picture().to_bytes())
            return real(renderer, state)

        monkeypatch.setattr(title, "draw_title", spy)
        title.run_title(_Window(script), scene, True, art=MOVING, pacer=PACER)
        return out

    left, right = 0x40000050, 0x4000004F
    idle = pictures({5: tap(A), 300: CLOSE})
    moved = pictures(
        {5: tap(A), 20: [down(right)], 120: [up(right), down(left), down(ord(" "))], 300: CLOSE}
    )
    assert moved == idle
    assert len(set(idle[6:])) > 1


@pytest.mark.parametrize(("skip_at", "goes_on"), [(100, False), (800, True)])
def test_a_question_holds_the_scene_only_before_the_landing(
    scene, seen, skip_at, goes_on
) -> None:
    window = _Window({skip_at: tap(ESC), skip_at + 50: CLOSE})

    _run(scene, window)

    ticks = [frame[1] for frame in seen[skip_at:]]
    assert seen[-1][0] == "ask-quit"
    assert len(set(ticks)) == (len(ticks) if goes_on else 1)


def test_the_bottom_line_is_the_name_and_the_package_version() -> None:
    assert title.PROJECT_LINE == f"lomax-modern {__version__}"
    for ch in title.PROJECT_LINE.replace(" ", ""):
        assert ch in title.FONT, ch


def test_prompt_menu_and_project_line(scene) -> None:
    renderer = title.TitleRenderer(scene, ART)
    while renderer.tick < 64:  # the prompt is lit
        renderer.advance()

    def band(fb, y: int) -> list[int]:
        return fb.pixels[(y - 1) * 320 : (y + 8) * 320]

    base = renderer.picture()
    on_scene = title.draw_title(renderer, title.TitleState(True))
    menu = title.draw_title(renderer, title.TitleState(True, mode=title.MENU))

    assert band(on_scene, title.PROMPT_Y) != band(base, title.PROMPT_Y)
    assert band(menu, title.PROMPT_Y) != band(on_scene, title.PROMPT_Y)
    for fb in (on_scene, menu):
        assert band(fb, title.PROJECT_Y) != band(base, title.PROJECT_Y)
    for row in range(3):
        y = title.MENU_Y + row * title.MENU_PITCH
        assert band(menu, y) != band(base, y)
    assert renderer.picture() is base  # painted on a copy
    assert title.centred_x(title.PROJECT_LINE) >= 0


@pytest.mark.parametrize("question", [title.ERASE_PROGRESS, confirm.QUIT_GAME])
def test_the_dialog_has_a_project_glyph_for_every_character(question) -> None:
    for line in (question, *title.ANSWERS):
        for ch in line.replace(" ", ""):
            assert title.DIALOG_FONT[title.glyph_index(ord(ch))], ch


# -- the current choice is yellow (no hand) --------------------------------------

YELLOW = pack_rgb565(*title.CURRENT_RGB)
WHITE = pack_rgb565(*title.TEXT_RGB)


def _lit(renderer) -> None:
    while renderer.tick < 64:
        renderer.advance()


def _inks(fb, y: int, rows: int = 7) -> set[int]:
    """Which of the two inks are in the logical rows ``y .. y + rows - 1``."""
    k = getattr(fb, "scale", 1)
    pw = len(fb.pixels) // (240 * k)
    return set(fb.pixels[y * k * pw : (y + rows) * k * pw]) & {YELLOW, WHITE}


@pytest.mark.parametrize(("view_w", "scale"), [(320, 1), (426, 1), (512, 2)])
@pytest.mark.parametrize("save", [True, False])
def test_only_the_current_menu_entry_is_yellow(scene, view_w, scale, save) -> None:
    renderer = title.TitleRenderer(scene, ART, sprite_scale=scale, view_w=view_w)
    _lit(renderer)
    entries = title.TitleState(save).entries
    for cursor in range(len(entries)):
        fb = title.draw_title(renderer, title.TitleState(save, mode=title.MENU, cursor=cursor))
        rows = [_inks(fb, title.MENU_Y + i * title.MENU_PITCH) for i in range(len(entries))]

        assert rows == [{YELLOW} if i == cursor else {WHITE} for i in range(len(entries))]


@pytest.mark.parametrize("save", [True, False])
def test_nothing_is_drawn_beside_the_menu_entries(scene, save) -> None:
    """No hand: outside each word and its outline the row is the scene's own."""
    renderer = title.TitleRenderer(scene, ART, view_w=426)
    _lit(renderer)
    base = renderer.picture()
    fb = title.draw_title(renderer, title.TitleState(save, mode=title.MENU))
    for i, entry in enumerate(title.TitleState(save).entries):
        label = title.ENTRY_LABELS[entry]
        x0 = title.centred_x(label, 426) - 1
        x1 = x0 + len(label) * title.ADVANCE + 2
        for y in range(title.MENU_Y + i * title.MENU_PITCH - 1, title.MENU_Y + i * 14 + 8):
            for a, b in ((0, x0), (x1, 426)):
                assert fb.pixels[y * 426 + a : y * 426 + b] == base.pixels[y * 426 + a : y * 426 + b]


@pytest.mark.parametrize(
    ("presses", "question"),
    [((A, DOWN, ENTER), title.ERASE_PROGRESS), ((ESC,), confirm.QUIT_GAME)],
)
@pytest.mark.parametrize(
    ("moves", "current"),
    [((), "NO"), ((UP,), "YES"), ((UP, UP), "YES"), ((UP, DOWN), "NO"), ((DOWN,), "NO")],
)
def test_a_question_shows_yes_and_no_and_only_the_current_is_yellow(
    scene, monkeypatch, presses, question, moves, current
) -> None:
    drawn = []
    real = title.draw_confirm

    def spy(frame, asked, font, palettes, keys, **how):
        drawn.append((asked, keys))
        return real(frame, asked, font, palettes, keys, **how)

    monkeypatch.setattr(title, "draw_confirm", spy)
    window = _Window(_keys(*presses, *moves) | {120: CLOSE})

    _run(scene, window, view_w=426)

    assert drawn[-1] == (question, ("YES", "NO"))
    frame = window.frames[-1]
    top = (240 - (4 * confirm.LINE_PITCH + 2 * confirm.PAD)) // 2 + confirm.PAD
    # question, blank, yes, no; glyphs sit at the line's top + GLYPH_DY + 4
    rows = [_inks(frame, top + i * confirm.LINE_PITCH) for i in (0, 2, 3)]
    yes = current == "YES"
    assert rows == [{WHITE}, {YELLOW if yes else WHITE}, {WHITE if yes else YELLOW}]


@pytest.mark.parametrize("mode", [title.ASK_NEW, title.ASK_QUIT])
def test_state_a_question_opens_on_no_and_up_down_choose(mode) -> None:
    act = title.TitleAction
    menu = title.TitleState(True, mode=title.MENU, cursor=1)
    asked = menu.step({act.ACCEPT if mode == title.ASK_NEW else act.BACK}, 0)
    assert asked.mode == mode and title.ANSWERS[asked.choice] == "NO"

    yes = asked.step({act.UP}, 0)
    assert title.ANSWERS[yes.choice] == "YES" and yes.step({act.UP}, 0) == yes
    assert yes.step({act.DOWN}, 0) == asked
    assert yes.step({act.UP, act.ACCEPT}, 0).outcome is None  # a move wins over choosing
    assert yes.step({act.ACCEPT}, 0).outcome is not None
    # No, by either way, and the next question opens on NO again.
    for no in (asked.step({act.ACCEPT}, 0), yes.step({act.BACK, act.ACCEPT}, 0)):
        assert (no.mode, no.outcome) == (title.MENU, None)
        assert title.ANSWERS[no.step({act.ACCEPT}, 0).choice] == "NO"


@pytest.mark.parametrize("key", [Y, N])
def test_y_and_n_no_longer_answer(scene, seen, key) -> None:
    window = _Window(_keys(ESC, UP, key) | {140: CLOSE})

    _run(scene, window)

    assert seen[-1][0] == "ask-quit"


@pytest.mark.parametrize("opener", [ENTER, ESC])
def test_the_key_that_opened_a_question_does_not_answer_it(scene, seen, opener) -> None:
    lead = _keys(A, DOWN) if opener == ENTER else {}
    repeats = {n: [down(opener, repeat=1)] for n in range(111, 130)}
    window = _Window(lead | {110: [down(opener)]} | repeats | {130: [up(opener)], 140: CLOSE})

    _run(scene, window)

    assert {frame[0] for frame in seen[110:]} == {"ask-new" if opener == ENTER else "ask-quit"}


# -- widescreen ------------------------------------------------------------------


@pytest.mark.parametrize("view_w", [320, 384, 426, 512])
def test_the_wider_camera_keeps_the_centre_of_the_pan(view_w) -> None:
    offset = (view_w - 320) // 2
    for tick in (1, 30, 200, 412, ts.TITLE_SCENE_END_TICK):
        x, y = ts.camera_at(tick)
        assert ts.view_camera((x, y), view_w, 2112) == (x - offset, y)
    assert ts.view_camera(ts.camera_at(745), view_w, 2112) == (824 - offset, 336)


def test_the_wider_camera_stays_inside_the_world() -> None:
    assert ts.view_camera((10, 16), 426, 2112) == (0, 16)
    assert ts.view_camera((1790, 16), 426, 2112) == (2112 - 426, 16)
    assert ts.view_camera((824, 336), 426, 400) == (0, 336)  # narrower than the view


@pytest.mark.parametrize(("view_w", "scale"), [(384, 1), (426, 1), (426, 2), (512, 1)])
def test_the_wider_view_shows_the_world_not_a_border(wide_scene, view_w, scale) -> None:
    """A thing in the world just left of the 320 view is on the wider screen, at its world
    place; the logo keeps its place from the middle."""
    offset = (view_w - 320) // 2
    crate = (824 - offset + 10, 400)  # 10 px inside the wide view, left of the narrow one
    scene = replace(wide_scene, crate=crate)
    white = Palette565(0, (0, *(0xFFFF,) * 255))
    renderers = {}
    for width in (320, view_w):
        renderer = renderers[width] = title.TitleRenderer(
            scene, ART, view_w=width, sprite_scale=scale
        )
        renderer.palettes = lambda _slot: white
        renderer.skip_to_end()
    wide, narrow = renderers[view_w], renderers[320]

    assert wide.camera == (824 - offset, 336)
    assert narrow.camera == (824, 336)
    picture = wide.picture()
    assert (picture.width, picture.height) == (view_w, 240)
    at = (crate[1] - 336) * scale * view_w * scale + 10 * scale
    assert picture.pixels[at] == 0xFFFF
    x0, y0, x1, y1 = _logo_box(narrow)
    assert _logo_box(wide) == (x0 + offset, y0, x1 + offset, y1)


def _logo_box(renderer) -> tuple[int, int, int, int]:
    """Logical bounds of the logo, as ``_draw_screen`` paints it without its neighbours."""
    k = renderer.sprite_scale
    fb = new_framebuffer(renderer.view_w, 240, 0, k)
    stars, scene = renderer._stars, renderer.scene
    renderer._stars = []
    renderer.scene = SimpleNamespace(level=SimpleNamespace(gnmy=()))
    renderer._draw_screen(fb)
    renderer._stars, renderer.scene = stars, scene
    on = [divmod(i, renderer.view_w * k) for i, value in enumerate(fb.pixels) if value]
    ys, xs = [p[0] // k for p in on], [p[1] // k for p in on]
    return min(xs), min(ys), max(xs), max(ys)


@pytest.mark.parametrize("view_w", [320, 426, 512])
def test_wide_lemmings_come_and_go_outside_the_view(view_w) -> None:
    offset = (view_w - 320) // 2
    model = ts.TitleModel(400, lambda: 0, offset)
    born: dict[int, int] = {}
    last: dict[int, int] = {}
    for _ in range(ts.TITLE_SCENE_END_TICK):
        frame = model.advance()
        left = ts.view_camera(frame.camera, view_w, 2112)[0]
        for lemming in frame.lemmings:
            born.setdefault(lemming.number, lemming.x - left)
            last[lemming.number] = lemming.x - left
        gone = set(last) - {lemming.number for lemming in frame.lemmings}
        for number in gone:
            assert last.pop(number) < -ts.LEMMING_EXIT_PX + 8  # it walked out, far off screen
    assert len(born) == ts.LEMMING_COUNT
    assert min(born.values()) >= view_w + 80  # as far past the right edge as at 320


@pytest.mark.parametrize("view_w", [320, 426])
def test_the_copyright_line_and_the_words_are_in_the_middle(scene, view_w) -> None:
    renderer = title.TitleRenderer(scene, ART, view_w=view_w)
    _lit(renderer)
    drawn = []
    renderer._clip = lambda _fb, clip, _pose, x, y: drawn.append((clip, x, y))
    renderer._draw_screen(new_framebuffer(view_w, 240, 0))
    entry = next(e for e in scene.level.gnmy if e.name == "Copyright")

    assert (ART.copyright, entry.x + (view_w - 320) // 2, entry.y) in drawn

    fb = title.draw_title(renderer, title.TitleState(True))
    for text, y in ((title.PROMPT, title.PROMPT_Y), (title.PROJECT_LINE, title.PROJECT_Y)):
        row = fb.pixels[y * view_w : (y + 7) * view_w]
        xs = [i % view_w for i, value in enumerate(row) if value == WHITE]
        assert abs((min(xs) + max(xs)) / 2 - view_w / 2) <= 3, text


def _blit(**how) -> set[tuple[int, int]]:
    fb = Framebuffer(32, 32)
    layer = HudSprite(1, 0, 4, 2, (1,) * 8)
    title.blit_scaled(fb, layer, Palette565(0, (0, 5) + (0,) * 254), 16, 16, **how)
    return {(i % 32, i // 32) for i, value in enumerate(fb.pixels) if value}


def _box(x0: int, y0: int, x1: int, y1: int) -> set[tuple[int, int]]:
    return {(x, y) for x in range(x0, x1) for y in range(y0, y1)}


@pytest.mark.parametrize(
    ("how", "expected"),
    [
        ({}, _box(17, 16, 21, 18)),
        ({"scale": 2000}, _box(18, 16, 26, 20)),
        ({"scale": 500}, _box(16, 16, 18, 17)),
        ({"mirrored": True}, _box(11, 16, 15, 18)),
        ({"angle": 256}, _box(16, 11, 18, 15)),  # a quarter turn, counter-clockwise
    ],
)
def test_blit_scaled(how, expected) -> None:
    assert _blit(**how) == expected


def test_art_needs_the_installs_files(scene) -> None:
    with pytest.raises(ts.TitleSceneError):
        title.load_title_art(scene)  # the synthetic install has no MAIN.WLD


# -- sound (§2.70.l) ---------------------------------------------------------------

CRIES = {0x48, 0x49}
SCENE_SOUNDS = [(600, 0x2F), (721, 0x45), (744, 0x0C), (745, 0x1A)]


@pytest.fixture
def title_scene(wide_scene) -> ts.TitleScene:
    """With the crate where the original's is: in the middle of the view at rest."""
    return replace(wide_scene, crate=(984, 400))


class _Mixer:
    """A sound sink: every event it was given, and how often it was asked."""

    def __init__(self) -> None:
        self.events: list = []
        self.updates = 0

    def update(self, state) -> None:
        self.updates += 1
        self.events += state.sounds
        state.sounds.clear()

    def ids(self) -> list[tuple[int, int]]:
        return [(e.tick, e.id) for e in self.events if e.id not in CRIES]


def _heard(scene, script, *, limit: int = 1200, **kwargs) -> _Mixer:
    mixer = _Mixer()
    _run(scene, _Window(script, limit=limit), sound=mixer, **kwargs)
    return mixer


def test_the_scene_sounds_once_each_at_the_originals_ticks(title_scene) -> None:
    mixer = _heard(title_scene, {2500: CLOSE}, limit=2600)
    assert mixer.ids() == SCENE_SOUNDS
    cries = [e for e in mixer.events if e.id in CRIES]
    assert 15 <= len(cries) <= 40
    assert {e.id for e in cries} == CRIES
    assert all(34 <= e.tick < 600 and 224 <= e.rate <= 287 for e in cries)
    # 1,755 frames of idling after the landing add nothing.
    assert mixer.events[-1].tick == 745 and mixer.updates == 2500


def test_each_cry_starts_at_most_once_in_ten_ticks(title_scene) -> None:
    sounds = title.TitleSounds(title_scene, 320)
    x, y = 984, 456  # the middle of the view at rest
    ticks = []
    for tick in range(100, 131):
        cries = (ts.TitleCry(0x48, 230, x, y),) * 2
        sounds.step(SimpleNamespace(tick=tick, cries=cries, events=()), (824, 336), 64)
        ticks += [e.tick for e in sounds.sounds]
        sounds.sounds.clear()
    assert ticks == [100, 110, 120, 130]


def test_an_unheard_cry_is_not_requested_and_does_not_arm_the_lock(title_scene) -> None:
    sounds = title.TitleSounds(title_scene, 320)
    far, near = ts.TitleCry(0x48, 230, 1400, 456), ts.TitleCry(0x48, 250, 984, 456)
    sounds.step(SimpleNamespace(tick=100, cries=(far, near), events=()), (824, 336), 64)
    assert [e.rate for e in sounds.sounds] == [250]
    sounds.sounds.clear()
    # almost black: nothing is heard either
    sounds.step(SimpleNamespace(tick=120, cries=(near,), events=()), (824, 336), 4)
    assert not sounds.sounds


def test_a_key_skips_the_sounds_with_the_scene(title_scene) -> None:
    mixer = _heard(title_scene, {200: tap(A), 1000: CLOSE})
    assert mixer.ids() == []
    assert mixer.events and max(e.tick for e in mixer.events) <= 200


def test_a_question_repeats_nothing_and_the_scene_sounds_on_after_it(title_scene) -> None:
    # Poll 599 comes in scene tick 600, the puff's: the question holds that very tick.
    script = {599: tap(ESC), 700: tap(ESC), 900: CLOSE}
    assert _heard(title_scene, script).ids() == SCENE_SOUNDS


def _sound_mixer(folder, stems, **kwargs):
    (folder / "SFX").mkdir(parents=True)
    for stem in stems:
        _write_wav(folder / "SFX" / f"{stem}.WAV", 2560)
    backend, warnings = FakeBackend(), []
    backend.playing = lambda _channel: False  # every sound is short
    return SoundMixer(backend, folder / "SFX", warn=warnings.append, **kwargs), backend, warnings


TITLE_STEMS = ("WOOAAH", "YIPPEE", "TDOREXPL", "TDOROPEN", "FALL1", "LETSGO")


def test_through_the_real_mixer_with_its_volume(title_scene, tmp_path) -> None:
    mixer, backend, warnings = _sound_mixer(tmp_path / "full", TITLE_STEMS)
    _run(title_scene, _Window({800: CLOSE}), sound=mixer)
    played = [(p["id"], p["volume"]) for p in backend.plays]
    # table volumes 200, 200, 80, 200 on the mixer's 0..128 scale
    assert played[-4:] == [(0x2F, 100), (0x45, 100), (0x0C, 40), (0x1A, 100)]
    assert {i for i, _ in played[:-4]} == CRIES
    assert max(v for _, v in played[:-4]) == 60 * 128 // 255
    # each cry was loaded at its own rate: 2560 frames at rate r are 2560 * 256 // r
    lengths = {n for i, n in backend.loads if i in CRIES}
    assert len(lengths) > 5 and all(2560 * 256 // 287 <= n <= 2560 * 256 // 224 for n in lengths)
    assert warnings == []

    muted, backend, _ = _sound_mixer(tmp_path / "muted", TITLE_STEMS, master=0)
    _run(title_scene, _Window({800: CLOSE}), sound=muted)
    assert backend.plays == []


def test_missing_sound_files_are_silent_not_an_error(title_scene, tmp_path) -> None:
    mixer, backend, warnings = _sound_mixer(tmp_path, ())
    outcome = _run(title_scene, _Window({800: CLOSE}), sound=mixer)
    assert outcome is title.TitleOutcome.QUIT and backend.plays == []
    assert len(warnings) == len(TITLE_STEMS)  # one line per file, however often it is asked


@pytest.mark.parametrize("view_w", [426, 560])
def test_wide_views_hear_the_same_events(title_scene, view_w) -> None:
    mixer = _heard(title_scene, {800: CLOSE}, view_w=view_w)
    assert mixer.ids() == SCENE_SOUNDS
    assert 15 <= sum(e.id in CRIES for e in mixer.events) <= 45


def test_the_music_is_the_same_with_and_without_sound(scene) -> None:
    logs = []
    for sound in (None, _Mixer()):
        calls: list = []
        director = SimpleNamespace(
            stop=lambda c=calls: c.append("stop"),
            request=lambda cue, c=calls: c.append(cue),
            set_focus=lambda focused: None,
        )
        _run(scene, _Window({800: CLOSE}), music=director, sound=sound)
        logs.append(calls)
    assert logs[0] == logs[1] == ["stop", music.TITLE_CUE, "stop"]
