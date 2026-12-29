"""``Turm`` and ``Tumble`` (§2.54.e, §2.54.l): the 3-D towers of 1.0 and 1.1.

``Turm`` is two towers one behind the other with a walkway between them; the hero passes between
the two.  ``Tumble`` is a tower that topples and sinks when the hero comes past it.  Both are
scenery: neither carries, stops nor hurts the hero.  They are textured quads (:mod:`quad`) whose
model lists are read from the user's install.  Tags: [V] an instruction carries it, [M] emulated,
[H] a guess.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from ..anim_nmy import placement_role
from ..renderer import StampCache
from . import quad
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
SCREEN_W = 320  # the original's screen; the trigger's literal 0xA0 is its centre [V]
TRIGGER_RANGE = 16  # [V] |x - cam_x - 160| < 16
RELEASE_DY = 350  # [V] released when y > cam_y + 0x15E
LOCKED_WINDOW = 3  # [V] +0x62 := 3 at the trigger
MIN_WINDOW = 1  # [V] +0x62 := max(+0x62, 1)

RULES_LINE = (
    "tower rules [V §2.54.e, §2.54.l, M]: drawn as textured 3-D quads (§2.65), the front Turm "
    "tower and the near half of its walkway before the hero, the rest and Tumble behind the tiles. "
    "Turm = class >= 1, entity y = placement y + 10, never updated, no hero interaction. "
    "Tumble = class >= 1, three random draws at init (-(r & 0x40), r & 7, r & 0x20), triggers "
    "when |x - cam_x - 160| < 16 with the camera a 320 px screen would have, then class 3; "
    "each later tick y += 1, "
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


def screen_centre(state: GameState) -> int:
    """The level x in the middle of the original's 320 px screen (its camera x + 160).

    A wider view stops at the level's edges earlier, so there its own centre is not that place:
    the last ``Tumble`` of 1.0 stands 147 px before the end of the level and would never fall.
    """
    view_w, cam = state.view_w, state.camera
    if view_w == SCREEN_W:
        return cam.cam_x + view_w // 2
    p, half = state.player, SCREEN_W // 2
    feet_x = int(p.x + p.width / 2)
    return max(half, min(feet_x, max(half, state.level.width_px - half)))


def update_tumble(state: GameState, t: Tumble) -> None:
    cam = state.camera
    if cam is None:
        return
    if not t.triggered:
        if abs(t.x - screen_centre(state)) < TRIGGER_RANGE:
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


# --- the draw (§2.54.f, §2.54.l) -----------------------------------------------------------------

#: [V] ``0x432730``: the model base is ``(x - cam x - 110, y - cam y - 232, -120)`` and the node
#: pipeline adds the screen centre, so this is the base relative to the object's place on the screen.
TURM_BASE = (50, -232, -120)
#: [V] ``0x432B30``: ``(x - cam x - 160, y - cam y + 20, 150)``, the same way.
TUMBLE_BASE = (0, 20, 150)
TUMBLE_BIAS = 13  # [V] 0x59C714 during the draw
STOREYS = (0, 48, 96, 144)  # [V] the first list, drawn at these heights
LEDGE_Y = -48  # the plane between the storeys and the battlements
WALKWAY_DZ, BACK_DZ = (0, 110), 268  # [V] the walkway's two halves, the back tower

#: Pictures kept: a standing camera asks for the same ones every frame.
_PICTURES = StampCache(24)
#: Queued models: neither tower changes shape while the camera moves; a falling one does every tick.
_MODELS = StampCache(8)


def turm_nodes(art, sine, below_ledge: bool) -> list[quad.Node]:
    """The quads of a ``Turm`` standing at (0, 0), farthest first (what :func:`quad.paint` needs).

    ``below_ledge``: the viewer's eye is lower than the ledge under the battlements, so the shaft
    hides part of the top; from above it is the reverse.
    """
    storey, crown, ledge, walkway = art.lists

    def queue(*parts) -> list[quad.Node]:
        return quad.queue_model(parts, (0, 0, 0), TURM_BASE, 0, sine, centre_x=0)

    def tower(dz: int) -> list[quad.Node]:
        first, *others = [(storey, dy, dz) for dy in STOREYS]
        nodes = queue(first, (crown, 0, dz), (ledge, 0, dz), *others)
        a, b = len(storey), len(storey) + len(crown) + len(ledge)
        top, shaft = nodes[a:b], nodes[:a] + nodes[b:]
        return top + shaft if below_ledge else shaft + top

    near, far = (queue((walkway, 0, dz)) for dz in WALKWAY_DZ)
    return [*tower(BACK_DZ), *far, *near, *tower(0)]


def tumble_nodes(art, sine, rot: tuple[int, int, int]) -> list[quad.Node]:
    """The quads of a ``Tumble`` at (0, 0): a convex column, so any order is back to front."""
    parts = [(quads, 0, 0) for quads in art.lists]
    return quad.queue_model(parts, rot, TUMBLE_BASE, 0, sine, bias=TUMBLE_BIAS, centre_x=0)


def has_towers(level: Level) -> bool:
    return level.turm_art is not None or level.tumble_art is not None


def tower_pictures(state: GameState, cam_x: int, cam_y: int, view_w: int, scale: int = 1):
    """``[(bucket, runs)]`` of the towers in the view, back to front, for :func:`quad.draw_wide`."""
    level, ents = state.level, state.entities
    sine = level.wheel_sine or level.sine_table
    if not sine:
        return []
    out = []
    for things, art, nodes_of in (
        (ents.turms, level.turm_art, turm_nodes),
        (ents.tumbles, level.tumble_art, tumble_nodes),
    ):
        for t in things if art is not None else ():
            if not t.spawned:
                continue
            at = (t.x - cam_x, t.y - cam_y)
            shape = t.rot if nodes_of is tumble_nodes else at[1] + TURM_BASE[1] + LEDGE_Y < 0
            refs, model = (art, sine), (id(art), id(sine), shape)

            def nodes(art=art, nodes_of=nodes_of, shape=shape):
                return nodes_of(art, sine, shape)

            def picture(refs=refs, model=model, nodes=nodes, at=at, art=art):
                queued = _MODELS.get(model, refs, nodes)
                return quad.paint(queued, art.textures, view_w, shift=at, scale=scale)

            out += _PICTURES.get((*model, view_w, scale, *at), refs, picture)
    return sorted(out, key=lambda picture: picture[0])


# --- report and snapshot -----------------------------------------------------------------------


def tower_report(state: GameState) -> str:
    """The ``tower:`` block of the slice report; empty without a ``Turm`` / ``Tumble``."""
    turms, tumbles = state.entities.turms, state.entities.tumbles
    if not turms and not tumbles:
        return ""
    head = (
        f"tower: {len(turms)} Turm, {len(tumbles)} Tumble placements, "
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
