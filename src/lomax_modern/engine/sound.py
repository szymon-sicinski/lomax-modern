"""Sound effects as data: the id table, the volume/pan rule and the event record (§2.21).

Pure and silent: no I/O, no audio import.  The rules append :class:`SoundEvent` records to
``GameState.sounds`` (unfiltered); a player applies :func:`sound_volume_pan` at playback time
(``docs/file-formats.md`` §2.21.g.3).  Names and numbers come from the table of §2.21.a only;
no sample data is in this repository.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import NamedTuple


class SoundRecord(NamedTuple):
    """One row of the table at ``0x461D08`` (§2.21.a)."""

    id: int
    stem: str  # the file stem; an alias shows its target's stem
    volume: int  # 0..255
    rate: int  # 1/256 of the file's rate (256 = as recorded)
    loop: bool
    alias: int | None  # the target record of an alias, else None


# (stem or alias target id, volume, rate); ids are the row index.  [V] §2.21.a
_RAW: tuple[tuple[str | int, int, int], ...] = (
    ("BOUNCE1", 200, 256), ("BOUNCE2", 200, 256), ("BOUNCE3", 200, 256),
    ("1UP", 200, 256), ("COINBNCE", 200, 256), ("COINS", 200, 256),
    ("DIG01", 200, 230), ("DIZZY", 200, 256), ("DROWN", 200, 256),
    ("DUCK1", 200, 256), ("EXPLOS1", 200, 180), ("EXPLOS2", 200, 150),
    ("FALL1", 80, 256), ("FALL2", 80, 256), ("GRAB1", 200, 256),
    (0x00, 200, 256), ("GRSTEP02", 200, 256), ("HELMHIT1", 100, 220),
    ("HELMRETN", 200, 128), ("HELMSPN2", 60, 200), ("FANFARE", 200, 256),
    ("HELP2", 200, 256), ("HUP", 200, 256), ("ICONIN", 200, 256),
    ("ICONOUT", 200, 256), ("JUMPX", 150, 256), ("LETSGO", 200, 256),
    ("LOROKZIP", 200, 300), ("POTBREAK", 200, 256), ("MTLBNCE1", 200, 300),
    ("MTLBNCE2", 200, 256), ("MTLBNCE3", 200, 256), ("OHNO", 200, 256),
    ("OK", 200, 256), ("OUCH", 200, 256), (0x00, 200, 256),
    (0x00, 200, 256), ("PUSH", 200, 256), ("ROCKHITX", 200, 256),
    ("ROPECLIM", 200, 256), (0x00, 200, 256), ("SNDSTEP1", 200, 256),
    ("SNDSTEP2", 100, 300), ("SPIN02", 120, 200), ("SPLASH3", 200, 256),
    ("STRETCH1", 200, 320), ("STRETCH2", 200, 320), ("TDOREXPL", 200, 256),
    ("THROW1", 200, 256), ("THROW2", 200, 360), ("THROW4", 200, 256),
    ("TUMBLE", 200, 256), ("SKID", 50, 256), ("WOOAAH", 200, 256),
    ("WOODBNC1", 200, 180), ("WOODSTP1", 200, 220), ("WOODSTP2", 200, 256),
    ("YIPPEE", 200, 256), ("ZAP1", 200, 256), ("ZAP2", 200, 256),
    ("ZOOM1", 200, 360), ("ZOMBIE1", 200, 256), ("POTBNCE2", 200, 256),
    ("POTBNCE1", 200, 256), ("PICKUP4", 200, 256), ("ICONSLCT", 200, 256),
    ("HELILOOP", 140, 256), ("DIEXPLOS", 200, 256), ("BOMBWHIS", 200, 256),
    ("TDOROPEN", 200, 256), ("TREECRK1", 200, 256), (0x46, 200, 180),
    (0x35, 60, 256), (0x39, 60, 256), (0x3E, 200, 300),
    (0x0B, 255, 80), (0x0A, 100, 276), (0x0A, 100, 180),
    (0x35, 100, 280), (0x01, 200, 280), (0x06, 200, 100),
    (0x3F, 100, 180), (0x1D, 200, 220), (0x46, 200, 280),
    (0x46, 200, 400), (0x31, 200, 300), (0x1C, 200, 400),
    (0x11, 200, 300), (0x0B, 180, 80), (0x01, 200, 310),
    (0x0A, 200, 320), (0x27, 200, 256), (0x1D, 200, 380),
    (0x46, 200, 144), (0x31, 200, 320), (0x44, 200, 170),
    (0x22, 200, 200), (0x26, 255, 256), (0x1E, 200, 132),
)  # fmt: skip

#: The two looped records (§2.21.d) [V].
LOOPED_IDS = frozenset({0x13, 0x42})


def _build() -> tuple[SoundRecord, ...]:
    rows: list[SoundRecord] = []
    for i, (name, volume, rate) in enumerate(_RAW):
        if isinstance(name, int):
            # Aliases point at lower, named records (§2.21.b).
            target = rows[name]
            rows.append(
                SoundRecord(i, target.stem, volume, rate, i in LOOPED_IDS, name)
            )
        else:
            rows.append(SoundRecord(i, name, volume, rate, i in LOOPED_IDS, None))
    return tuple(rows)


SOUND_TABLE: tuple[SoundRecord, ...] = _build()

# §2.34.f: the three jingles are a separate table (``0x4624C8``, ids 0..2, volume 255,
# files under ``JINGLES/``).  Here they are 0x100 + that id, so they share ``state.sounds``.
SND_JINGLE_GAMEOVER = 0x100
SND_JINGLE_LEVELEND = 0x101
SND_JINGLE_WORLDEND = 0x102  # banner kind 6: the Airship's defeat (§2.64.d, engine.airship)
JINGLES: dict[int, SoundRecord] = {
    i: SoundRecord(i, stem, 255, 256, False, None)
    for i, stem in enumerate(("GAMEOVER", "LEVELEND", "WORLDEND"), SND_JINGLE_GAMEOVER)
}


def sound_record(sound_id: int) -> SoundRecord:
    """The effect or jingle record of ``sound_id``."""
    return JINGLES[sound_id] if sound_id in JINGLES else SOUND_TABLE[sound_id]


# Named ids used by the engine's emit sites (§2.21.e).
SND_BOUNCE2 = 0x01  # [V] §2.41.i: the fish's trigger, positional
SND_BOUNCE3 = 0x02
SND_1UP = 0x03
SND_COINBNCE = 0x04
SND_COINS = 0x05
SND_DIZZY = 0x07
SND_DROWN = 0x08  # [V] §2.41.f: every 64th tick at breath 0
SND_DUCK1 = 0x09
SND_EXPLOS1 = 0x0A  # [V] §2.57.c: a Barrel's explosion (EINS), positional
SND_EXPLOSION = 0x0B  # [V] §2.42.e: the balloon bomb's explosion (ZWEI), positional
SND_FALL1 = 0x0C
SND_FALL2 = 0x0D
SND_HELMHIT1 = 0x11
SND_HELMSPN2 = 0x13
SND_HELP2 = 0x15  # [V] §2.41.f: breath 100 / 60 / 20
SND_FANFARE = 0x14
SND_HUP = 0x16
SND_JUMPX = 0x19
SND_LETSGO = 0x1A
SND_LOROKZIP = 0x1B
SND_POTBREAK = 0x1C
SND_ITEMBNCE = 0x1F  # [V] floor bounce of a flying pot item
SND_OHNO = 0x20
SND_OK = 0x21
SND_OUCH = 0x22
SND_PUSH = 0x25  # [V] §2.46.d: the tree push, every 32nd tick of the clock
SND_ROPECLIM = 0x27
SND_ROCKHITX = 0x61  # [V] §2.57.e: a Boulders rock's bounce (alias of file 0x26), positional
SND_SPIN02 = 0x2B
SND_SPLASH3 = 0x2C  # [V] §2.41.h: the splash, positional
SND_TDOREXPL = 0x2F
SND_THROW1 = 0x30
SND_TUMBLE = 0x33
SND_WOOAAH = 0x35
SND_ZOMBIE1 = 0x3D
SND_WOODSTP1 = 0x37
SND_YIPPEE = 0x39
SND_POTBNCE0 = 0x3E
SND_POTBNCE1 = 0x3F
SND_PICKUP4 = 0x40  # [V] §2.44.e: the weapon icon's pickup, positional at the item
SND_DIEXPLOS = 0x43
SND_BOMBDROP = 0x44  # [V] §2.42.e: the balloon drops its bomb, positional
SND_TDOROPEN = 0x45
#: [V] §2.70.l: the title's lemmings, WOOAAH and YIPPEE at volume 60, each at a random rate.
SND_CRY_WOOAAH = 0x48
SND_CRY_YIPPEE = 0x49
SND_BAGLAND = 0x4A  # alias of POTBNCE2 at rate 300
SND_TREECRK1 = 0x46  # the Loose tree's creak (§2.40.d)
SND_TREECRK2 = 0x47  # alias of TREECRK1 at rate 180: the Falling tree's creak (§2.40.e)
SND_TREEFALL = 0x4B  # alias of EXPLOS2 255/80: the Falling tree's landing (§2.40.e)
SND_AIRSHIP_BOMB = 0x4C  # [V] §2.63.g: the Airship releases a bomb, positional (alias of EXPLOS1)
SND_AIRSHIP_BLAST = 0x4D  # [V] §2.64.b: a hit explosion of the Airship (EXPLOS1; rate 164 + rnd & 31)

#: The hero's actions and voice that are requested at another object's position (the thrown
#: helmet, the touched item, the hook).  Requests for the hero himself need no entry (§2.21.h).
HERO_SOUND_IDS = frozenset(
    {
        SND_THROW1,
        SND_WOODSTP1,  # helmet caught
        SND_COINS,
        SND_1UP,
        SND_FANFARE,
        SND_PICKUP4,
        0x2D,  # STRETCH1, the hook
        0x2E,  # STRETCH2
        0x0E,  # GRAB1
        SND_LETSGO,
        SND_OHNO,
        SND_OK,
    }
)

#: Retrigger locks (``0x40D570``) of the modelled emit sites, in ticks (§2.21.e).
LOCK_SPIN = 30
LOCK_TUMBLE = 30
LOCK_DIZZY = 60
LOCK_COINS = 10
LOCK_PAD_LAUNCH = 40
LOCK_WOOAAH = 40  # the ledge teeter (§2.33.b)

#: Loop keys used instead of mixer channels (§2.21.g.4).
LOOP_HELMET = "helmet"
LOOP_HELI = "heli"

# §2.21.c constants.
DEPTH_MIN, DEPTH_MAX = 77, 176  # 0x4D..0xB0
DEPTH_FULL = 144
SCREEN_CX = 160  # the 320-wide view's centre; ``view_w // 2`` otherwise
SCREEN_CY = 240 // 2  # 0x464424 / 2
FALLOFF_START = 12
DX_SPAN = 15
DY_SPAN = 10
PAN_CENTRE = 15
FADE_SPAN = 64
MIN_VOLUME = 10


def sound_file(sound_id: int) -> str:
    """The file stem of ``sound_id`` (an alias resolves to its target's stem)."""
    return sound_record(sound_id).stem


def sound_volume_pan(
    sound_id: int,
    entity_xy: tuple[int, int] | None,
    plane_depth: int = DEPTH_FULL,
    scroll: tuple[int, int] = (0, 0),
    hero_x: int = 0,
    fade: int = 0,
    master: int = 100,
    view_w: int = 320,
    own: bool = False,
) -> tuple[int, int, int] | None:
    """§2.21.c steps 2-7 with integer truncation: ``(volume, pan, rate)`` or ``None``.

    ``entity_xy`` ``None`` is the unpositioned request (entity −1: steps 3-4 skipped).
    ``plane_depth`` is the entity's plane depth, ``scroll`` that plane's scroll,
    ``hero_x`` the hero's x (pan side), ``fade`` the transition counter ``0x52C5F4`` and
    ``master`` the ``Effects-Volume`` 0..100, ``view_w`` the view width (centre ``view_w // 2``).
    ``None`` = not played (back plane, or v < 10).

    ``own`` marks the hero's own sounds.  They skip both distance falloffs and stay centred:
    a deliberate deviation (§2.21.h), because the original fades them once the camera clamps.
    """
    rec = sound_record(sound_id)
    v, p = rec.volume, PAN_CENTRE
    if entity_xy is not None:
        if not DEPTH_MIN <= plane_depth <= DEPTH_MAX:
            return None
        x, y = entity_xy
        dx = 0 if own else abs(x - scroll[0] - view_w // 2) >> 3
        if dx > FALLOFF_START:
            k = min(dx - FALLOFF_START, DX_SPAN)
            v = v * (DX_SPAN - k) // DX_SPAN
            p = PAN_CENTRE + k if hero_x < x else PAN_CENTRE - k
        v = v * min(plane_depth, DEPTH_FULL) // DEPTH_FULL
        dy = 0 if own else abs(y - scroll[1] - SCREEN_CY) >> 3
        if dy > FALLOFF_START:
            k = min(dy - FALLOFF_START, DY_SPAN)
            v = v * (DY_SPAN - k) // DY_SPAN
    if sound_id == SND_OHNO:
        v = rec.volume  # step 5: never attenuated (keeps its pan)
    if fade > 0:
        v = v * (FADE_SPAN - fade) // FADE_SPAN
    elif fade < 0:
        v = v * -fade // FADE_SPAN
    v = v * master // 100
    if v < MIN_VOLUME:
        return None
    return v, p, rec.rate


#: ``SoundEvent.action`` values.
PLAY, START_LOOP, STOP_LOOP = "play", "start_loop", "stop_loop"


@dataclass(frozen=True)
class SoundEvent:
    """One sound request of a tick, logged unfiltered (§2.21.g.3).

    ``x``/``y``/``plane`` are ``None`` for an unpositioned request (entity −1).
    """

    tick: int
    id: int
    x: int | None
    y: int | None
    plane: int | None
    key: str | None = None
    action: str = PLAY
    own: bool = False  # the hero's own sound: not attenuated by distance (§2.21.h)
    rate: int | None = None  # this request's rate (1/256) where the original rolls one

    def line(self) -> str:
        """The ``slice`` line: ``sound: tick N id 0xNN FILE`` (+ loop marker)."""
        suffix = {START_LOOP: " loop-start", STOP_LOOP: " loop-stop"}.get(
            self.action, ""
        )
        return (
            f"sound: tick {self.tick} id 0x{self.id:02X} {sound_file(self.id)}{suffix}"
        )
