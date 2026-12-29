"""The original title screen as a pure, input-free scene model (TTL-T1).

``docs/file-formats.md`` §2.70 (tick table §2.70.b, formulas §2.70.c) is the source.
Tick 1 is the first tick after the level is built; the original runs 59.88 ticks/s.
Scope: sub-level 1 of ``TITLE.WLD`` (planes 0-3).  The script ends at
:data:`TITLE_SCENE_END_TICK`; the recorded play that follows it and sub-level 0 (a language
menu nothing loads) are not built, and the model then only keeps the loops running.
Nothing here draws, plays a sound or reads a key; the sounds are only named (§2.70.l).

The camera, the logo, the credit-line counts, the prompt and the crate events are
functions of the tick alone.  Stars and lemmings are random: :class:`TitleModel` steps
them with the ``rand`` it is given (``0 .. 0x7FFF``, as the C runtime's).  The original's
random *sequence* is not reproduced: the lemmings' cries, which draw from it too, have a
stream of their own here, so that they do not change the picture.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from .. import art, wld
from ..install import _child
from .confetti import MsvcRand
from .level import Level, load_level
from .sound import (
    SND_CRY_WOOAAH,
    SND_CRY_YIPPEE,
    SND_FALL1,
    SND_LETSGO,
    SND_TDOREXPL,
    SND_TDOROPEN,
)

TITLE_WORLD_NAME = "TITLE.WLD"
#: Sub-level 1 = planes 0-3; plane 4 is sub-level 0 (§2.70.a item 1).
TITLE_PLAYFIELD = 0
TITLE_BACKDROP_PLANES = (1, 2, 3)

#: Last tick of the script: the hero has landed and has control (Q26).
TITLE_SCENE_END_TICK = 745
#: The menu opens by itself when the scene has played once (Q25).
TITLE_AUTO_MENU_TICKS = 745

#: First tick of the pan and of the dissolve in; before it the screen is black.
PAN_START_TICK = 30
#: The logo appears; also the tick of the music request.
LOGO_FIRST_TICK = 240
_LOGO_REST_TICK = 299
_SHRINK_FIRST_TICK = 538
_SHRINK_LAST_TICK = 581
LOGO_FULL_SCALE = 1000

#: Lengths of the two credit lines and the tick in which each is complete.
CREDIT_1_LENGTH, CREDIT_1_DONE_TICK = 9, 420
CREDIT_2_LENGTH, CREDIT_2_DONE_TICK = 26, 470

#: Attachment keyframes of the ``LOGO`` clip; each calls the star routine once a tick.
STAR_KEYFRAMES = 12
#: No new star in the last 30 ticks before the shrink.
_STAR_LAST_TICK = _SHRINK_FIRST_TICK - 31

LEMMING_COUNT = 24
LEMMING_PERIOD = 12
#: A lemming is deleted once it is further than this left of the camera.
LEMMING_EXIT_PX = 80
#: A lemming cries when it is made, then every 30 + (rand & 63) ticks, at a rate of
#: 224 + (rand & 63) (0x41CE05-0x41CE50) [V].
_CRY_TICKS, _CRY_RATE = 30, 0xE0
#: [H] any seed will do: the original's state here is not known.
_CRY_SEED = 1
#: The lemmings' water surface is the ``Water`` placement's y minus this (§2.41.d).
_WATER_SURFACE_ABOVE_PX = 20

#: Where the hero lands in tick 744 (world pixels).
HERO_LANDING = (984, 496)

Rand = Callable[[], int]


class TitleSceneError(Exception):
    """The title cannot be loaded from this installation (the caller skips it)."""


@dataclass(frozen=True)
class LogoPose:
    """Screen position, per-mille scale and the blit's turn argument."""

    x: int
    y: int
    scale: int
    angle: int


@dataclass(frozen=True)
class TitleEvent:
    """A step of the crate / hero drop; ``sound`` is the original's effect number."""

    tick: int
    name: str
    sound: int | None = None


CRATE_EVENTS = (
    TitleEvent(600, "crate_puff", SND_TDOREXPL),  # four star bursts and a puff
    TitleEvent(616, "crate_shown"),
    TitleEvent(721, "crate_opens", SND_TDOROPEN),  # the hero falls
    TitleEvent(744, "hero_lands", SND_FALL1),
    TitleEvent(745, "hero_ready", SND_LETSGO),  # input lock off
)


@dataclass(frozen=True)
class TitleStar:
    """A one-pass ``STAR`` clip made this tick at a logo attachment keyframe."""

    record: str  # "Flash" or "Flash2"
    keyframe: int  # 0 .. STAR_KEYFRAMES - 1


@dataclass(frozen=True)
class TitleCry:
    """One lemming's request for a cry, heard or not (that is the listener's rule)."""

    sound: int  # SND_CRY_WOOAAH or SND_CRY_YIPPEE
    rate: int  # 224 .. 287, of 256
    x: int  # world pixels
    y: int


@dataclass(frozen=True)
class TitleLemming:
    """One umbrella lemming; world pixels."""

    number: int  # 0 .. 23, in spawn order
    x: int
    y: int
    scale: int  # per mille
    mirrored: bool

    @property
    def layer(self) -> int:
        """0 behind (small), 1 full size, 2 in front (large)."""
        return (self.scale >= LOGO_FULL_SCALE) + (self.scale > LOGO_FULL_SCALE)


@dataclass(frozen=True)
class TitleFrame:
    """Everything that moves, after one tick."""

    tick: int
    camera: tuple[int, int]
    logo: LogoPose | None
    credit_1_chars: int  # revealed from the left
    credit_2_chars: int  # revealed from the right
    prompt_lit: bool
    new_stars: tuple[TitleStar, ...]
    lemmings: tuple[TitleLemming, ...]
    events: tuple[TitleEvent, ...]
    cries: tuple[TitleCry, ...]


def camera_at(tick: int) -> tuple[int, int]:
    """Plane 0's camera.  Before :data:`PAN_START_TICK` (black) it is the pan's start."""
    k = max(1, tick - PAN_START_TICK + 1)
    # 319 ticks at speed 64, then the speed drops by one per tick to 0.
    slowing = min(max(0, k - 319), 63)
    travelled = 64 * min(k, 319) + 64 * slowing - slowing * (slowing + 1) // 2
    return 123 + (travelled >> 5), min(max((travelled // 2) >> 5, 16), 336)


def view_camera(camera: tuple[int, int], view_w: int, world_w: int) -> tuple[int, int]:
    """:func:`camera_at`'s 320 px camera for a ``view_w`` wide view: the same centre, kept
    inside a world ``world_w`` wide."""
    x = camera[0] - (view_w - 320) // 2
    return max(0, min(x, world_w - view_w)), camera[1]


def logo_at(tick: int) -> LogoPose | None:
    """The logo in screen space; ``None`` before it appears."""
    if tick < LOGO_FIRST_TICK:
        return None
    if tick <= _LOGO_REST_TICK:
        k = _LOGO_REST_TICK + 1 - tick  # 60 .. 1
        return LogoPose(4 * k + 156, 100, 8 * (5 * (k - 1) + 125), 10 * (k - 1))
    if tick < _SHRINK_FIRST_TICK:
        return LogoPose(160, 100, LOGO_FULL_SCALE, 0)
    n = 50 - (min(tick, _SHRINK_LAST_TICK) - _SHRINK_FIRST_TICK)  # 50 .. 7
    return LogoPose(2 * n + 58, n + 49, 10 * (n + 49), 0)


def credit_chars_at(tick: int) -> tuple[int, int]:
    """Characters of the two credit lines on screen; both vanish when the logo shrinks."""
    if tick >= _SHRINK_FIRST_TICK:
        return 0, 0

    def shown(length: int, done: int) -> int:
        return max(0, length - max(0, done - tick) // 2)

    return (
        shown(CREDIT_1_LENGTH, CREDIT_1_DONE_TICK),
        shown(CREDIT_2_LENGTH, CREDIT_2_DONE_TICK),
    )


def prompt_lit(tick: int) -> bool:
    """The start prompt's blink."""
    return tick % 64 < 32


def crate_events_at(tick: int) -> tuple[TitleEvent, ...]:
    return tuple(event for event in CRATE_EVENTS if event.tick == tick)


@dataclass
class _Lemming:
    number: int
    x: int  # 16.16
    y: int  # 16.16
    vx: int
    vy: int
    scale: int
    grows: bool
    mirrored: bool
    cry_in: int = 0  # ticks to the next cry

    def view(self) -> TitleLemming:
        return TitleLemming(self.number, self.x >> 16, self.y >> 16, self.scale, self.mirrored)


class TitleModel:
    """The scene tick by tick; :meth:`advance` returns tick 1, 2, 3 ...

    It goes on for ever past :data:`TITLE_SCENE_END_TICK` without new events: the camera
    rests and the prompt blinks.  Start again by making a new model.

    ``margin``: the pixels a wider view shows on each side of the original 320.  The
    camera stays the original's; lemmings come in and leave that much further out, so none
    appears or vanishes on screen [H].  0 is the original.
    """

    def __init__(self, water_surface: int, rand: Rand, margin: int = 0) -> None:
        self.water_surface = water_surface
        self.margin = margin
        self._rand = rand
        self.tick = 0
        self._star_countdown = self._star_interval()
        self._spawned = 0
        self._lemmings: list[_Lemming] = []
        self._cry_rand = MsvcRand(_CRY_SEED)

    def _star_interval(self) -> int:
        return 100 + (self._rand() & 127)

    def advance(self) -> TitleFrame:
        self.tick += 1
        tick = self.tick
        camera = camera_at(tick)
        logo = logo_at(tick)
        credit_1, credit_2 = credit_chars_at(tick)
        # [H] the order of the objects' updates within a tick was not read: the
        # lemmings see this tick's camera and a new one first moves next tick.
        cries = self._cries()  # as the original: before the move
        self._move_lemmings(camera)
        if self._spawned < LEMMING_COUNT and (tick - 1) % LEMMING_PERIOD == 0:
            self._spawn_lemming(camera)
            cries += (self._cry(self._lemmings[-1]),)
        return TitleFrame(
            tick=tick,
            camera=camera,
            logo=logo,
            credit_1_chars=credit_1,
            credit_2_chars=credit_2,
            prompt_lit=prompt_lit(tick),
            new_stars=self._stars(logo),
            lemmings=tuple(lemming.view() for lemming in self._lemmings),
            events=crate_events_at(tick),
            cries=cries,
        )

    def _cries(self) -> tuple[TitleCry, ...]:
        due = []
        for lemming in self._lemmings:
            lemming.cry_in -= 1
            if lemming.cry_in == 0:
                due.append(self._cry(lemming))
        return tuple(due)

    def _cry(self, lemming: _Lemming) -> TitleCry:
        rand = self._cry_rand
        lemming.cry_in = _CRY_TICKS + (rand() & 63)
        sound = SND_CRY_WOOAAH if rand() & 1 else SND_CRY_YIPPEE
        return TitleCry(sound, _CRY_RATE + (rand() & 63), lemming.x >> 16, lemming.y >> 16)

    def _stars(self, logo: LogoPose | None) -> tuple[TitleStar, ...]:
        if logo is None:
            return ()
        made = []
        for keyframe in range(STAR_KEYFRAMES):
            if self._star_countdown > 0:
                self._star_countdown -= 1
                if self._star_countdown:
                    continue
            # A countdown that ran out during the zoom waits at 0 for full size.
            if logo.scale != LOGO_FULL_SCALE or self.tick > _STAR_LAST_TICK:
                continue
            self._star_countdown = self._star_interval()
            made.append(TitleStar("Flash2" if self._rand() & 1 else "Flash", keyframe))
        return tuple(made)

    def _spawn_lemming(self, camera: tuple[int, int]) -> None:
        rand = self._rand
        number = self._spawned
        self._spawned += 1
        x = camera[0] + 400 + self.margin + (rand() & 255)
        y = camera[1] - 60 + (rand() & 127)
        vy = 0x18000 + ((rand() & 15) << 12)
        vx = -((rand() & 31) << 11)
        mirrored = bool(rand() & 1)
        grows = number % 4 == 0
        scale = 400 + 2 * (rand() & 255) if grows else LOGO_FULL_SCALE
        self._lemmings.append(
            _Lemming(number, x << 16, y << 16, vx, vy, scale, grows, mirrored)
        )

    def _move_lemmings(self, camera: tuple[int, int]) -> None:
        for lemming in self._lemmings:
            lemming.vy = max(
                lemming.vy + self.water_surface - 700 - (lemming.y >> 16), -0x10000
            )
            lemming.vx = max(lemming.vx - 0x400, -0x30000)
            lemming.x += lemming.vx
            lemming.y += lemming.vy
            if lemming.grows:
                lemming.scale += 3
        left = camera[0] - LEMMING_EXIT_PX - self.margin
        self._lemmings = [lm for lm in self._lemmings if (lm.x >> 16) >= left]


@dataclass(frozen=True)
class TitleScene:
    """Sub-level 1 of the user's ``TITLE.WLD``; game data stays in memory only."""

    level: Level
    #: The ``TitTrapdoor`` placement (the crate), world pixels.
    crate: tuple[int, int]
    water_surface: int

    def model(self, rand: Rand, margin: int = 0) -> TitleModel:
        return TitleModel(self.water_surface, rand, margin)


def load_title_scene(game_dir: str | Path) -> TitleScene:
    """Read ``WORLDS/TITLE.WLD`` under ``game_dir`` (read-only).

    Raises :class:`TitleSceneError` when the file is missing, unreadable or is not the
    title world.
    """
    root = Path(game_dir)
    try:
        worlds = _child(root, "WORLDS") or root / "WORLDS"
        path = _child(worlds, TITLE_WORLD_NAME) or worlds / TITLE_WORLD_NAME
        if not path.is_file():
            raise TitleSceneError(f"no {TITLE_WORLD_NAME} in {worlds}")
        level = load_level(
            path, playfield=TITLE_PLAYFIELD, backdrop_planes=TITLE_BACKDROP_PLANES
        )
    except (OSError, wld.WLDError, art.ArtError, ValueError) as error:
        raise TitleSceneError(f"cannot read {TITLE_WORLD_NAME}: {error}") from error
    placements = {entry.name: entry for entry in level.gnmy}
    missing = [n for n in ("TitleControl", "Logo", "TitTrapdoor", "Water") if n not in placements]
    if missing:
        raise TitleSceneError(
            f"{TITLE_WORLD_NAME} is not the title world: no {', '.join(missing)}"
        )
    crate = placements["TitTrapdoor"]
    return TitleScene(
        level=level,
        crate=(crate.x, crate.y),
        water_surface=placements["Water"].y - _WATER_SURFACE_ABOVE_PX,
    )
