"""``Turm`` and ``Tumble`` (§2.54.e): scenery logic only.  **Modelled, not drawn** (K5 option a):
both are textured 3-D quads under a Direct3D camera the repository has not read (Q107 a), so
nothing is drawn; the entities, their windows, their motion and their release are exact.
Neither touches the hero.  Tags: [V] an instruction carries it, [M] emulated, [H] a guess.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from ..anim_nmy import placement_role
from .level import GENERATOR_SPAWNED_FLAG
from .megaplatform import (
    DESPAWN_PERIOD,
    MEGA_MARGINS,
    SPAWN_PERIOD,
    _inside,
    _s16,
)
from .platforms import Family, register_family

if TYPE_CHECKING:
    from .level import Level
    from .state import GameState, Snapshot

TURM_DY = 10  # [V] +0x40 += 10
TUMBLE_CENTRE = (
    160  # [V] the literal 0xA0: the 320-wide screen centre (NOT view_w // 2)
)
TRIGGER_RANGE = 16  # [V] |x - cam_x - 160| < 16
RELEASE_DY = 350  # [V] released when y > cam_y + 0x15E
LOCKED_WINDOW = 3  # [V] +0x62 := 3 at the trigger
MIN_WINDOW = 1  # [V] +0x62 := max(+0x62, 1)

RULES_LINE = (
    "tower rules [V §2.54.e, M]: MODELLED, NOT DRAWN (K5 a; the quad primitive is Q107 a). "
    "Turm = class >= 1, entity y = placement y + 10, never updated, no hero interaction. "
    "Tumble = class >= 1, three random draws at init (-(r & 0x40), r & 7, r & 0x20), triggers "
    "when |x - cam_x - 160| < 16 (the literal 160), then class 3; each later tick y += 1, "
    "rates (+4 if > 0 else -2; middle +1 if > 0 else -2), 16-bit rotation words += rate >> 5 / "
    ">> 6 / >> 5 (arithmetic), released (spent, not back until a level rebuild) when "
    "y > cam_y + 350; "
    "[H]: the wake phase (tick % 4 == class spawns, tick % 3 == class despawns), no pause "
    "gate, the random stream is state.rand (the original's seed is unknown), a camera that is "
    "not yet placed does not trigger"
)


@dataclass
class _Tower:
    index: int = 0
    gnmy_index: int = -1
    place_x: int = 0
    place_y: int = 0
    flags: int = 0
    window: int = MIN_WINDOW  # +0x62
    x: int = 0
    y: int = 0
    spawned: bool = False


@dataclass
class Turm(_Tower):
    """``0x432620``: a still model; ``y`` is the placement's + 10."""


@dataclass
class Tumble(_Tower):
    """``0x432950`` / ``0x432A20``: ``rate`` = (``+0xF4``, ``+0xF8``, ``+0xFC``), ``rot`` = the
    three 16-bit words ``+0x88``/``+0x8A``/``+0x8C``, ``spent`` the persistent node bit."""

    triggered: bool = False
    rate: tuple[int, int, int] = (0, 0, 0)
    rot: tuple[int, int, int] = (0, 0, 0)
    spent: bool = False


def _window(flags: int) -> int:
    return max((flags >> 8) & 3, MIN_WINDOW)


def init_turm(t: Turm) -> None:
    t.x, t.y = t.place_x, t.place_y + TURM_DY
    t.window = _window(t.flags)


def init_tumble(t: Tumble, rand) -> None:
    """Three draws of the shared random source, in the order of ``0x432950``."""
    t.x, t.y = t.place_x, t.place_y
    t.window = _window(t.flags)
    t.triggered = False
    a = -(rand() & 0x40)
    b = rand() & 7
    c = rand() & 0x20
    t.rate, t.rot = (a, b, c), (0, 0, 0)


def _new(level: Level, role: str, cls) -> list:
    out = []
    for gnmy_index, entry in enumerate(level.gnmy):
        if placement_role(entry.name) != role:
            continue
        out.append(
            cls(
                index=len(out),
                gnmy_index=gnmy_index,
                place_x=entry.x,
                place_y=entry.y,
                flags=entry.flags,
                window=_window(entry.flags),
                x=entry.x,
                y=entry.y + (TURM_DY if cls is Turm else 0),
            )
        )
    return out


def new_turms(level: Level) -> list[Turm]:
    return _new(level, "turm", Turm)


def new_tumbles(level: Level) -> list[Tumble]:
    return _new(level, "tumble", Tumble)


# --- the Tumble update (§2.54.e) ---------------------------------------------------------------


def _step_rate(v: int, up: int) -> int:
    return v + up if v > 0 else v - 2


def update_tumble(state: GameState, t: Tumble) -> None:
    cam = state.camera
    if cam is None:
        return
    if not t.triggered:
        if abs(t.x - cam.cam_x - TUMBLE_CENTRE) < TRIGGER_RANGE:
            t.triggered, t.window = True, LOCKED_WINDOW
        return  # the trigger tick does nothing else
    t.y += 1
    a, b, c = t.rate
    a, b, c = _step_rate(a, 4), _step_rate(b, 1), _step_rate(c, 4)
    t.rate = (a, b, c)
    r0, r1, r2 = t.rot
    t.rot = (_s16(r0 + (a >> 5)), _s16(r1 + (b >> 6)), _s16(r2 + (c >> 5)))
    if t.y > cam.cam_y + RELEASE_DY:
        t.spawned, t.spent = False, True  # 0x412C50: the node's bit is kept


def _step(state: GameState, towers: list, init, update) -> None:
    tick = state.tick_count
    for t in towers:
        if (
            tick % SPAWN_PERIOD == t.window  # [H] phase
            and not t.spawned
            and not getattr(t, "spent", False)
            and not t.flags & GENERATOR_SPAWNED_FLAG
            and _inside(state, t.place_x, t.place_y, MEGA_MARGINS[t.window])
        ):
            init(t)
            t.spawned = True
    if update is not None:
        for t in towers:
            if t.spawned:
                update(state, t)
    for t in towers:
        if (
            t.spawned
            and t.window != 3
            and tick % DESPAWN_PERIOD == t.window  # [H] phase
            and not _inside(state, t.x, t.y, MEGA_MARGINS[t.window])
        ):
            t.spawned = False  # a despawn re-runs the init at the next spawn


def step_turms(state: GameState, support) -> None:
    if state.entities.turms:
        _step(state, state.entities.turms, init_turm, None)


def step_tumbles(state: GameState, support) -> None:
    if state.entities.tumbles:
        _step(
            state,
            state.entities.tumbles,
            lambda t: init_tumble(t, state.rand),
            update_tumble,
        )


register_family(Family("turm", step_turms, lambda s: ()))
register_family(Family("tumble", step_tumbles, lambda s: ()))


# --- report and snapshot -----------------------------------------------------------------------


def tower_report(state: GameState) -> str:
    """The ``tower:`` block of the slice report; empty without a ``Turm`` / ``Tumble``."""
    turms, tumbles = state.entities.turms, state.entities.tumbles
    if not turms and not tumbles:
        return ""
    head = (
        f"tower: {len(turms)} Turm, {len(tumbles)} Tumble placements (modelled, not drawn), "
        f"{sum(t.spawned for t in (*turms, *tumbles))} spawned, "
        f"{sum(t.triggered for t in tumbles)} triggered, {sum(t.spent for t in tumbles)} spent"
    )
    lines = [head]
    for t in tumbles:
        if t.triggered:
            lines.append(
                f"tumble {t.index}: at ({t.x}, {t.y}), rate {t.rate}, rot {t.rot}, "
                f"{'spent' if t.spent else 'falling'}"
            )
    lines.append(f"  {RULES_LINE}")
    return "\n".join(lines)


def capture_towers(state: GameState) -> dict:
    ents = state.entities
    return {
        "turms": tuple((int(t.spawned), t.y) for t in ents.turms),
        "tumbles": tuple(
            (
                int(t.spawned),
                int(t.triggered),
                int(t.spent),
                t.y,
                t.window,
                *t.rate,
                *t.rot,
            )
            for t in ents.tumbles
        ),
    }


def restore_towers(state: GameState, snapshot: Snapshot) -> None:
    ents = state.entities
    ents.turms, ents.tumbles = new_turms(state.level), new_tumbles(state.level)
    if len(snapshot.turms) == len(ents.turms):
        for t, d in zip(ents.turms, snapshot.turms):
            t.spawned, t.y = bool(d[0]), d[1]
    if len(snapshot.tumbles) == len(ents.tumbles):
        for t, d in zip(ents.tumbles, snapshot.tumbles):
            t.spawned, t.triggered, t.spent = bool(d[0]), bool(d[1]), bool(d[2])
            t.y, t.window = d[3], d[4]
            t.rate, t.rot = tuple(d[5:8]), tuple(d[8:11])
