"""The ``Mega platform`` (§2.39.g-h): init ``0x429A90``, update ``0x429BB0``, draw ``0x429ED0``.

The only Mega-specific code of S0-05; standing on it, being carried and the floor choice live in
:mod:`lomax_modern.engine.platforms`.  Tags as there; the [H]s are in :data:`RULES_LINE`.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from ..anim_nmy import placement_role
from .entities import VIEW_H
from .level import GENERATOR_SPAWNED_FLAG, PlacedSprite
from .platforms import Family, ObjectSupport, Platform, claim, move_to, register_family

if TYPE_CHECKING:
    from .level import Level, MegaLayer
    from .state import GameState, Snapshot

#: Wake/despawn window margins (mx, my) by the 2-bit field (flags >> 8 & 3), §2.13.f.
MEGA_MARGINS = ((80, 80), (160, 110), (340, 140), (340, 140))
SPAWN_PERIOD = 4  # [V] phases 0-3; the tick-to-phase alignment is [H]
DESPAWN_PERIOD = 3  # [V] phases 0-2; field 3 never despawns; alignment [H]
#: ``655 = 65536 / 100`` rounded: sink speed is p3 * 655 in 16.16 (§2.39.g).
SINK_UNIT = 655

RULES_LINE = (
    "mega rules [V §2.39.g-h]: path mode = sine table offset trunc(T[phase] * amp / 32768) from "
    "the phase before this tick's advance, a touch starts a waiting platform and keeps a "
    "stopping one going, flag 2 eases out and parks at phase 0 once the hero is off; sink mode "
    "= p3 * 655 / 65536 px per tick down while ridden (back up when flag 2); "
    "[H]: the wake phase (tick % 4 == field spawns, tick % 3 == field despawns); the object "
    "pass has no pause / hero-state gate; the stop test sits inside the ease-out branch (a step "
    "of -1..1 never stops); a ridden platform that leaves the window releases the hero; "
    "the wobble and the 0x400000 flag are never set in section 0; "
    + "the slope term is not implemented"
)


@dataclass
class MegaPlatform(Platform):
    """One ``Mega`` placement (§2.39.g).  Phases are the original's table indices (1024/turn)."""

    index: int = 0
    gnmy_index: int = -1
    place_x: int = 0
    place_y: int = 0
    flags: int = 0
    p: tuple[int, int, int, int, int] = (0, 0, 0, 0, 0)
    field: int = 0
    w_a: int = 0
    # init fields (§2.39.g table)
    ph_x: int = 0
    ph_y: int = 0
    step_x: int = 0
    amp_x: int = 0
    step_y: int = 0
    amp_y: int = 0
    origin_x: int = 0
    origin_y: int = 0
    running: bool = False
    once: bool = False
    sink: bool = False
    spacing: int = 0
    wobble: bool = False
    wobble_cnt: int = 0
    #: The up-hook anchor mask ``0x400000`` (§2.60.g): **not inert** since LV-21 — selection 0's
    #: hook A latches on a platform that has it.
    flag400000: bool = False
    spawned: bool = False
    released: bool = False
    rides: int = 0  # report: ticks on which the hero was claimed

    @property
    def hook_mask(self) -> int:
        """The ``+0x58`` bits the hook search reads: ``0x400000`` for an up-hook anchor."""
        return 0x400000 if self.flag400000 else 0

    @property
    def hook_key(self) -> list:
        return ["mega", self.index]


def _s16(v: int) -> int:
    v &= 0xFFFF
    return v - 0x10000 if v & 0x8000 else v


def _tdiv(a: int, b: int) -> int:
    """Integer division truncating toward zero (``cdq; and edx, 0x7FFF; add; sar 15``)."""
    q = abs(a) // b
    return q if a >= 0 else -q


def init_mega(m: MegaPlatform) -> None:
    """Init ``0x429A90`` (and the spawn pass' zeros): every row of the §2.39.g table."""
    p0, p1, p2, p3, p4 = m.p
    m.x16, m.y16 = m.place_x << 16, m.place_y << 16
    m.vx16 = m.vy16 = 0
    m.ph_x = m.ph_y = 0
    m.step_x, m.amp_x = p2, p0
    m.step_y, m.amp_y = p3, p1
    m.origin_x, m.origin_y = m.place_x, m.place_y
    m.running = not (m.flags & 1)
    if m.flags & 4:
        m.running = False
    m.once = bool(m.flags & 2)
    if m.running:
        m.once = False
    m.sink = bool(m.flags & 4)
    m.spacing = p4
    m.wobble = (m.w_a & 0xF) >= 4 and bool(m.flags & 8)
    m.wobble_cnt = 0
    m.flag400000 = (m.w_a & 0xF) >= 5 and bool(m.flags & 0x10)


def new_megas(level: Level) -> list[MegaPlatform]:
    """One platform per ``Mega`` placement whose art resolved (``level.mega_art``)."""
    out: list[MegaPlatform] = []
    for gnmy_index, entry in enumerate(level.gnmy):
        art = level.mega_art.get(gnmy_index)
        if placement_role(entry.name) != "mega" or art is None:
            continue
        raw = tuple(entry.params)[:5]
        p = tuple(_s16(v) for v in raw) + (0,) * (5 - len(raw))
        m = MegaPlatform(
            box=art.box,
            index=len(out),
            gnmy_index=gnmy_index,
            place_x=entry.x,
            place_y=entry.y,
            flags=entry.flags,
            p=p,  # type: ignore[arg-type]
            field=(entry.flags >> 8) & 3,
            w_a=art.w_a,
        )
        init_mega(m)
        out.append(m)
    return out


def update_mega(
    state: GameState,
    support: ObjectSupport,
    m: MegaPlatform,
    table: tuple[int, ...] | None,
) -> None:
    """Update ``0x429BB0``, sink mode or path mode (§2.39.g)."""
    p3 = m.p[3]
    if m.sink:
        if claim(support, state, m, None):
            m.vy16 = p3 * SINK_UNIT
            m.rides += 1
        elif m.once and m.y > m.origin_y:
            m.vy16 = -p3 * SINK_UNIT
        else:
            m.vy16 = 0
        return
    ph_x, ph_y = m.ph_x & 0x3FF, m.ph_y & 0x3FF
    m.ph_x, m.ph_y = ph_x, ph_y
    if table is None:  # [H] no table: the platform stays at its origin
        tx, ty = m.origin_x, m.origin_y
    else:
        tx = m.origin_x + _tdiv(table[ph_x] * m.amp_x, 32768)
        ty = m.origin_y + _tdiv(table[ph_y] * m.amp_y, 32768)
    if m.wobble:
        m.wobble_cnt += 1
        ty += abs((m.wobble_cnt & 0x1F) - 16) >> 2
    e_x, e_y = ph_x & 0x1FF, ph_y & 0x1FF
    if m.running:  # the advance, after the targets
        m.ph_x = ph_x + m.step_x
        m.ph_y = ph_y + m.step_y
    if move_to(support, state, m, tx, ty, None):
        m.running = True  # a touch starts it / keeps it going
        m.rides += 1
        return
    if not (m.once and m.running):
        return
    if m.amp_x != 0:
        s = m.step_x
        c = 8 * abs(s)
        if s > 1 and 512 - c < e_x:
            m.ph_x += _tdiv((512 - e_x - c) * s, c)
            if e_x > 500 and (m.ph_x & 0x1FF) < 10:
                m.ph_x, m.running = 0, False
        elif s < -1 and e_x < c:
            m.ph_x += _tdiv((e_x - c + 1) * s, c)
            if e_x < 10 and (m.ph_x & 0x1FF) > 500:
                m.ph_x, m.running = 0, False
    if m.amp_y != 0:
        s = m.step_y
        c = 8 * abs(s)
        if s > 1 and 512 - c < e_y:
            m.ph_y += _tdiv((512 - e_y - c) * s, c)
            if e_y > 500 and (m.ph_y & 0x1FF) < 10:
                m.ph_y, m.running = 0, False
                return
        elif s < -1 and e_y < c:
            m.ph_y += _tdiv((e_y - c + 1) * s, c)
            if e_y < 10 and (m.ph_y & 0x1FF) > 500:
                m.ph_y, m.running = 0, False
                return


def _inside(state: GameState, x: int, y: int, margin: tuple[int, int]) -> bool:
    cam = state.camera
    mx, my = margin
    return (
        cam.cam_x - mx <= x <= cam.cam_x + state.view_w + mx
        and cam.cam_y - my <= y <= cam.cam_y + VIEW_H + my
    )


def step_megas(state: GameState, support: ObjectSupport) -> None:
    """The family step: spawn (window), update in slot order, despawn (window)."""
    megas = state.entities.megas
    if not megas:
        return
    tick = state.tick_count
    for m in megas:
        if (
            tick % SPAWN_PERIOD == m.field  # [H] phase
            and not m.spawned
            and not m.flags & GENERATOR_SPAWNED_FLAG
            and _inside(state, m.place_x, m.place_y, MEGA_MARGINS[m.field])
        ):
            init_mega(m)
            m.spawned, m.released = True, False
    table = state.level.sine_table
    for m in megas:
        if m.spawned:
            update_mega(state, support, m, table)
    for m in megas:
        if (
            m.spawned
            and m.field != 3
            and tick % DESPAWN_PERIOD == m.field  # [H] phase
            and not _inside(state, m.x, m.y, MEGA_MARGINS[m.field])
        ):
            m.spawned, m.released = False, True
            if support.rider is m:
                support.rider = None  # [H] Q92 i


def spawn_by_generator(state: GameState, gnmy_index: int) -> None:
    """The ``Generator`` hook (``hits._spawn_placement``): init and spawn."""
    for m in state.entities.megas:
        if m.gnmy_index == gnmy_index:
            init_mega(m)
            m.spawned, m.released = True, False


register_family(Family("mega", step_megas, lambda state: state.entities.megas))


# --- draw (§2.39.g "Draw", B4) -------------------------------------------------------------


def _layers(entry, layers: tuple[MegaLayer, ...], x: int, y: int) -> list[PlacedSprite]:
    return [
        PlacedSprite(
            entry,
            x + lay.dx,
            y + lay.dy,
            lay.width,
            lay.height,
            lay.indices,
            lay.palette_slot,
        )
        for lay in layers
    ]


def mega_draw_sprites(level: Level, state: GameState, sprites, cam_y: int):
    """The placed sprites with every ``Mega`` placement replaced by its live platform.

    Per spawned platform: ``MAIN`` at its integer (x, y), then, when ``p4 > 0`` and ``PART``
    resolved, ``PART`` at y, y + p4, ... ``do ... while y < cam_y + VIEW_H``.
    """
    megas = state.entities.megas
    if not megas:
        return sprites
    hidden = {id(level.gnmy[m.gnmy_index]) for m in megas}
    out = [sp for sp in sprites if id(sp.entry) not in hidden]
    bottom = cam_y + VIEW_H
    for m in megas:
        if not m.spawned:
            continue
        art = level.mega_art[m.gnmy_index]
        entry = level.gnmy[m.gnmy_index]
        out.extend(_layers(entry, art.main, m.x, m.y))
        if m.spacing > 0 and art.part:
            y = m.y
            while True:  # do ... while
                out.extend(_layers(entry, art.part, m.x, y))
                y += m.spacing
                if y >= bottom:
                    break
    return out


# --- report and snapshot -------------------------------------------------------------------


def megas_report(state: GameState) -> str:
    """The ``megas:`` block of the slice report; empty without a ``Mega`` platform."""
    megas = state.entities.megas
    if not megas:
        return ""
    head = (
        f"megas: {len(megas)} placements, {sum(m.spawned for m in megas)} spawned, "
        f"{sum(m.rides for m in megas)} ride ticks"
    )
    lines = [head]
    for m in megas:
        if m.rides:
            lines.append(
                f"mega {m.index}: at ({m.x}, {m.y}), {m.rides} ride ticks, "
                f"{'sink' if m.sink else 'path'} mode"
            )
    rules = RULES_LINE
    if state.level.sine_table is None and any(not m.sink for m in megas):
        rules += "; sine table not available (no LOMAX.EXE beside the world), path platforms stay at their origin [H]"
    lines.append(f"  {rules}")
    return "\n".join(lines)


def capture_megas(state: GameState) -> dict:
    return {
        "megas": tuple(
            (
                int(m.spawned),
                int(m.released),
                m.x16,
                m.y16,
                m.vx16,
                m.vy16,
                m.ph_x,
                m.ph_y,
                int(m.running),
                m.wobble_cnt,
                m.rides,
            )
            for m in state.entities.megas
        )
    }


def restore_megas(state: GameState, snapshot: Snapshot) -> None:
    ents = state.entities
    ents.megas = new_megas(state.level)
    if len(snapshot.megas) == len(ents.megas):
        for m, d in zip(ents.megas, snapshot.megas):
            m.spawned, m.released = bool(d[0]), bool(d[1])
            m.x16, m.y16, m.vx16, m.vy16 = d[2], d[3], d[4], d[5]
            m.ph_x, m.ph_y, m.running = d[6], d[7], bool(d[8])
            m.wobble_cnt, m.rides = d[9], d[10]
