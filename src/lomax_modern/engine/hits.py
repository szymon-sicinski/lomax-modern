"""Attack hits (FL15d, FL19): Henchlemming defeat, Pots, Generators, hanging Moneybags.

Implements ``docs/file-formats.md`` §2.12.b (``Generator``/``Pots`` rows),
§2.14.c/g/h (what hits and what a hit does).  Tags: [V] verified in the exe, [M]
measured, [H] hypothesis, [derived] computed from cited numbers.  The attack boxes
come from :func:`attack.attack_sources` (the one box query) read on a snapshot taken at
the start of the tick, i.e. the hero's clip of the *previous* tick, the convention
``spin_seen_by_targets`` uses for contact.  Only living ``Henchlemming``s and ``Pots``
and hanging ``Moneybag``s are tested (FL19: D9 and §2.16.a reverse D8, "bags are not affected by
attacks"; a bag that is not hanging ignores hits); no random number is drawn.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from ..anim_nmy import placement_role
from .attack import attack_sources
from .barrel import Barrel, group_chain
from .barrel import spawn_by_generator as spawn_barrel_by_generator
from .boom import spawn_boom, trunc_div
from .contact import boxes_overlap, boxes_touch, enemy_box, hero_box
from .enemies import init_enemy
from .entities import (
    Generator,
    Henchlemming,
    Pot,
)
from .lemming import COIN_VY16, spawn_corpse, spawn_freed
from .level import GENERATOR_SPAWNED_FLAG
from .megaplatform import spawn_by_generator as spawn_mega_by_generator
from .moneybag import (
    COIN_DELAY_TICKS,
    COIN_POOL,
    COIN_VELOCITIES16,
    HANG_BOX,
    Coin,
    hit_bag,
)
from .pot_hop import spawn_lid, start_hop
from .pot_items import HELM, UP, WEAPON, WEAPON_ITEM, spawn_item
from .rock import spawn_rock
from .flower import spawn_by_generator as spawn_flower_by_generator
from .sound import (
    SND_HELMHIT1,
    SND_POTBREAK,
)
from .swing import spawn_by_generator as spawn_swing_by_generator
from .thief import generate_thief
from .trees import spawn_by_generator as spawn_trees_by_generator

if TYPE_CHECKING:
    from .level import Level
    from .state import GameState, Snapshot

# --- Henchlemming defeat (0x42CD00, §2.14.h) ------------------------------------
FREED_BONUS_AT = 50  # [V] 0x42CD1B-0x42CD37: at 50 the bonus flag is set, counter 0
FLASH_TICKS = 60  # [V] HUD flash timer 0x52C700 := 60

# --- Pots (0x42C067, §2.14.h) ---------------------------------------------------
#: [V] 0x42C0A0-0x42C0BF: the *shatter* delay (+0x80) only; the release is the landing (FL40)
POT_DELAY_TICKS = 40
POT_GRAVITY = 0x6000  # [V] 0.375, the post-hit update 0x42C2E0
POT_COIN_DY = -16  # [V] 0x42C240: coin y := pot y - 16
POT_EMPTY = -200  # [V] 0x42C56B
POT_CLOSED, POT_OPENING, POT_OPEN, POT_SHATTERED = 0, 1, 2, 3

# --- hit boxes of the targets: not read from the exe [H] -----------------------
POT_BOX = (-14, -30, 14, 0)  # [H] standing on the placement, bottom-anchored; FL38: not on the hop [H]

GENERATOR_DEFAULT_HEIGHT = 64  # [V] 0x42D10A-0x42D11E: p1 == 0 -> 64

RULES_LINE = (
    "hit rules: SPIN/TUMB/helmet boxes vs living Henchlemming, Pots and hanging Moneybags "
    "and the free Thief (knocked away only: no kill or reward, box [H]; a clinging Thief cannot be hit) "
    "(a falling, landing or released bag ignores hits; D9/§2.16.a reverse D8); Pots box, TUMB trigger, Pots "
    "released on landing (vy >= 0 and y >= rest, 7-26 ticks after the hit): HELM and UP are flying "
    "items picked up by touch after 40 ticks (helmet = pick_up_helmet, UP = +1 life), pot coins "
    "are coin entities (table 0x4645E8), weapon icons ignored; a second hit shatters only 40 ticks "
    "after the first; bag and lemming coins are entities (FL19, FL36), the freed "
    "lemming is FL36 (lemming.RULES_LINE), the 50th freed lemming only sets the bonus flag "
    "(bonus section 21 not modelled), Generator firing box and re-spawn windows [H]; no score [V]"
)


def _signed16(value: int) -> int:
    return value - 0x10000 if value >= 0x8000 else value


#: Pot content p1 -> ``weapon_counts`` index.  The jump table ``0x42C048`` gives the count
#: word per p1 (§2.31.c); ``weapon_counts`` is in the order of ``0x466830`` (§2.14.f).
ONE_TIME_WEAPON_SLOT = {2: 3, 3: 4, 4: 5, 5: 0, 6: 1, 7: 2}


def new_pots(level: Level) -> list[Pot]:
    """One :class:`Pot` per ``Pots`` placement; flag ``0x2000`` ones start nonexistent."""
    out: list[Pot] = []
    for gnmy_index, entry in enumerate(level.gnmy):
        if placement_role(entry.name) != "pots":
            continue
        p1 = _signed16(entry.params[0]) if entry.params else 0
        out.append(
            Pot(
                index=len(out),
                gnmy_index=gnmy_index,
                x=entry.x,
                y=entry.y,
                p1=p1,
                exists=not entry.flags & GENERATOR_SPAWNED_FLAG,
                rising=bool(entry.flags & GENERATOR_SPAWNED_FLAG),
                one_time=bool(entry.flags & 1),
            )
        )
    return out


def new_generators(level: Level) -> list[Generator]:
    """One :class:`Generator` per ``Generator`` placement (§2.12.b row ``Generator``)."""
    out: list[Generator] = []
    for gnmy_index, entry in enumerate(level.gnmy):
        if placement_role(entry.name) != "generator":
            continue
        p1 = entry.params[0] if entry.params else 0
        out.append(
            Generator(
                gnmy_index=gnmy_index,
                x=entry.x,
                y=entry.y,
                height=p1 or GENERATOR_DEFAULT_HEIGHT,
                repeat=bool(entry.flags & 1),
                target=entry.extra,
            )
        )
    return out


def pot_withheld(state: GameState, pot: Pot) -> bool:
    """§2.31.c: a one-time pot created before is not created while its item is owned."""
    if not (pot.one_time and pot.persist_bit):
        return False
    if pot.p1 == 0:
        return state.helmet or state.helmet_flying
    slot = ONE_TIME_WEAPON_SLOT.get(pot.p1)
    return slot is not None and state.weapon_counts[slot] != 0


# --- Generators ----------------------------------------------------------------


def _spawn_placement(state: GameState, index: int) -> None:
    ents = state.entities
    ents.generated.add(index)
    for pot in ents.pots:
        if pot.gnmy_index == index and not pot_withheld(state, pot):
            if not pot.exists and pot.rising:
                spawn_rock(state, pot)  # 0x42BFFE: the ROCK burst of a Generator pot
            pot.exists = True
    for e in ents.enemies:
        if e.gnmy_index == index and not e.killed:
            e.static_fallback = False
            init_enemy(e)
    generate_thief(state, index)  # FL50
    spawn_mega_by_generator(state, index)  # S0-05: a 0x2000 Mega platform (§2.39.h)
    spawn_trees_by_generator(state, index)  # S0-07: a 0x2000 Loose tree (§2.40.d)
    spawn_swing_by_generator(state, index)  # LV-08: a 0x2000 Swing (§2.56.g)
    spawn_flower_by_generator(state, index)  # LV-09: a 0x2000 Flower (§2.56.g)
    spawn_barrel_by_generator(state, index)  # LV-14a: a 0x2000 Barrel (§2.57.c)


def step_generators(state: GameState) -> None:
    """Fire every unfired Generator whose x the hero's box spans and whose y-range it overlaps."""
    from .state import _feet, select_clip

    ents = state.entities
    if not ents.generators or state.death_timer > 0 or state.game_over:
        return
    player = state.player
    fx, fy = _feet(player)
    left, top, right, bottom = hero_box(select_clip(player)[0], player.facing)
    for g in ents.generators:
        if g.fired:
            continue
        # [H] the box edges are inclusive; the original's edge convention is unread.
        if not (fx + left <= g.x <= fx + right):
            continue
        if not (fy + top <= g.y and fy + bottom >= g.y - g.height):
            continue
        chain: list[int] = []
        seen: set[int] = set()
        index = g.target
        gnmy = state.level.gnmy
        while index is not None and 0 <= index < len(gnmy) and index not in seen:
            seen.add(index)
            if index not in ents.generated:
                _spawn_placement(state, index)
                chain.append(index)
            elif spawn_barrel_by_generator(state, index):
                chain.append(index)  # LV-14a: a released Barrel comes back (0x42D228)
            index = gnmy[index].extra
        if chain:
            group_chain(state, g.target, chain)
        if not g.repeat:
            g.fired = True
        state.hit_log.append(
            f"fired: generator at ({g.x}, {g.y}) at tick {state.tick_count}, "
            f"spawned placements {chain}"
        )


# --- defeat, bags, pots ----------------------------------------------------------


def kill_enemy(
    state: GameState, e: Henchlemming | Barrel, source: str, name: str = "henchlemming"
) -> None:
    """``0x42CD00`` + ``0x430320`` (§2.14.h, §2.23.b): gone for good, counters, flash, the freed
    lemming with its sounds and odd-x coin entity (:mod:`lemming`), then the corpse.  Shared by
    the ``Henchlemming`` and the ``Barrel`` (``name`` is for the log)."""
    e.spawned = False
    e.released = False
    e.killed = True  # +0x4 := 0: never respawns
    state.freed_lemmings += 1
    if state.freed_lemmings >= FREED_BONUS_AT:
        state.bonus_flag = True
        state.freed_lemmings = 0
    state.flash_timer = FLASH_TICKS
    hero_vx16 = int(state.player.vx * 65536)  # C truncation; the hero's vx even for a helmet kill
    coin_line = spawn_freed(state, e, hero_vx16)  # lemming, DIEXPLOS, YIPPEE, odd-x coin entity
    spawn_corpse(state, e, hero_vx16)
    effect = "freed lemming +1" + (", coin entity" if coin_line and "coin at" in coin_line else "")
    state.hit_log.append(
        f"kill at tick {state.tick_count}: {name} {e.index} by {source}, effect {effect}"
    )
    if coin_line is not None:
        state.hit_log.append(
            f"lemming: freed at tick {state.tick_count} ({name} {e.index}), "
            f"counter {state.freed_lemmings}, thumbs-up until tick {state.tick_count + FLASH_TICKS}"
        )
        state.hit_log.append(coin_line)


def _content_text(pot: Pot) -> str:
    if pot.p1 == POT_EMPTY:
        return "+0 (empty)"
    if pot.p1 < 0:
        return f"+{-pot.p1}"
    if pot.p1 == 0:
        return "+helmet"
    if pot.p1 == 1:
        return "+up [H: +1 life]"
    return f"+weapon {pot.p1 - 2} [H: ignored]"


def _hit_pot(state: GameState, pot: Pot, source: str, hitter_vx16: int = 0) -> None:
    not_hero = source in ("helmet", "bomb")  # S0-13: the bomb's marker sets +0x54 := its vx
    if not_hero:  # 0x42C07A-0x42C087: only a hitter that is not the hero
        state.emit_sound(SND_HELMHIT1, (pot.x, pot.y))
    # +0x54 is written by a hero overlap only (0x413F43); C truncation
    hero_vx16 = None if source == "helmet" else int(state.player.vx * 65536)
    if source == "bomb":
        hero_vx16 = hitter_vx16
    if pot.state == POT_CLOSED:
        pot.hit_vx = hero_vx16 or 0
        start_hop(pot)  # a pot hit before its first update keeps the init v0 / rise
        pot.state, pot.timer, pot.hop_pose = POT_OPENING, POT_DELAY_TICKS, 0
        spawn_lid(state, pot)  # FL38 (§2.24.b): the lid flies off
        state.hit_log.append(
            f"opened: pots {pot.index} at tick {state.tick_count}, {_content_text(pot)}"
        )
    elif pot.state == POT_OPEN and pot.timer <= 0:  # shatter (0x42C575-0x42C5DB)
        pot.state = POT_SHATTERED
        state.emit_sound(SND_POTBREAK, (pot.x, pot.y))  # 0x42C5CD
        hvx16 = pot.hit_vx if hero_vx16 is None else hero_vx16
        coin = _drop_shatter_coin(state, pot, hvx16) if pot.x & 1 else 0
        spawn_boom(state, pot, hvx16)  # 0x42C5DB: after the coin
        if state.boom_tick < 0:
            state.boom_tick, state.boom_coined = state.tick_count, bool(coin)
        state.hit_log.append(
            f"shattered: pots {pot.index} at tick {state.tick_count}, coins +{coin}"
        )


def _drop_shatter_coin(state: GameState, pot: Pot, hvx16: int) -> int:
    """The odd-x coin entity of ``0x42C59D`` (§2.29.a); returns the number made (0: pool full)."""
    coins = state.entities.coins
    if len(coins) >= COIN_POOL:
        return 0
    coins.append(
        Coin(
            pot.x << 16,
            (pot.y + POT_COIN_DY) << 16,
            trunc_div(2 * hvx16, 3),
            COIN_VY16,
            COIN_DELAY_TICKS,
            source="pots",
        )
    )
    return 1


def _release_pot(state: GameState, pot: Pot) -> None:
    """The content on the landing tick (``0x42C359``-``0x42C56B``), as entities (§2.25.c)."""
    pot.release_tick = state.tick_count
    if pot.p1 < 0 and pot.p1 != POT_EMPTY:
        coins = state.entities.coins
        for n in range(min(-pot.p1, len(COIN_VELOCITIES16)) - 1, -1, -1):  # n - 1 down to 0
            if len(coins) >= COIN_POOL:
                continue
            vx16, vy16 = COIN_VELOCITIES16[n]
            coins.append(
                Coin(
                    pot.x << 16,
                    (pot.y + POT_COIN_DY) << 16,
                    vx16,
                    vy16,
                    COIN_DELAY_TICKS,
                    source="pots",
                )
            )
    elif pot.p1 == 0:
        spawn_item(state, pot, HELM)
    elif pot.p1 == 1:
        spawn_item(state, pot, UP)
    elif pot.p1 in WEAPON_ITEM:
        spawn_item(state, pot, WEAPON)  # §2.44.c
    pot.state = POT_OPEN


def step_pots(state: GameState) -> None:
    """The post-hit update ``0x42C2E0`` of an opened pot and the shatter-delay countdown."""
    for pot in state.entities.pots:
        if pot.state not in (POT_OPENING, POT_OPEN):
            continue
        if pot.timer > 0:
            pot.timer -= 1
        if pot.state != POT_OPENING:
            continue
        pot.hop_vy += POT_GRAVITY
        pot.hop_dy += pot.hop_vy
        if pot.hop_vy >= 0 and pot.hop_dy >= 0:
            pot.hop_dy = pot.hop_vy = 0
            _release_pot(state, pot)


def step_attack_hits(state: GameState) -> None:
    """Test every active attack box against the living targets, at the start of a tick."""
    player = state.player
    if state.complete or state.game_over or state.death_timer > 0:
        return
    if not (player.spin_active or player.tumb_active or state.projectile is not None):
        return
    from .state import capture

    apply_attack_sources(state, attack_sources(capture(state)))


def apply_attack_sources(
    state: GameState, sources: list[tuple[str, tuple[int, int, int, int], float]]
) -> None:
    """Hit every living target a ``(source, absolute box, hitter vx)`` overlaps (the body of
    :func:`step_attack_hits`; S0-13 adds the balloon bomb's marker ``0x414130`` as source
    ``"bomb"``, §2.42.e)."""
    ents = state.entities
    for source, box, hitter_vx in sources:
        for e in ents.enemies:
            if (
                e.spawned
                and not e.static_fallback
                and not e.killed
                and boxes_overlap(box, (0, 0), enemy_box(e), (e.x, e.y))
            ):
                state.helmet_marked |= source == "helmet"
                kill_enemy(state, e, source)
        for b in ents.barrels:  # 0x413E40 / 0x414130: closed boxes
            if b.living and boxes_touch(box, (0, 0), b.box, (b.x, b.y)):
                state.helmet_marked |= source == "helmet"
                kill_enemy(state, b, source, "barrel")
        for pot in ents.pots:
            if (
                pot.exists
                and pot.state != POT_SHATTERED
                and boxes_overlap(box, (0, 0), POT_BOX, (pot.x, pot.y))
            ):
                state.helmet_marked |= source == "helmet"
                _hit_pot(state, pot, source, int(hitter_vx * 65536))
        for bag in ents.moneybags:
            if bag.can_be_hit and boxes_overlap(box, (0, 0), HANG_BOX, (bag.x, bag.y)):
                state.helmet_marked |= source == "helmet"
                hit_bag(state, bag, hitter_vx)


# --- report and snapshot ---------------------------------------------------------


def hits_report(state: GameState) -> str:
    """The ``hits:`` block of the slice report; event lines are unindented."""
    ents = state.entities
    killed = sum(e.killed for e in (*ents.enemies, *ents.barrels))
    head = (
        f"hits: {killed} killed, "
        f"{sum(p.state >= POT_OPENING for p in ents.pots)} pots opened, "
        f"{sum(p.state == POT_SHATTERED for p in ents.pots)} shattered; "
        f"freed lemmings {state.freed_lemmings}, bonus flag {int(state.bonus_flag)}, "
        f"flash timer {state.flash_timer}, coins {state.coins}"
    )
    return "\n".join([head, *state.hit_log, f"  {RULES_LINE}"])


def capture_hits(state: GameState) -> dict:
    """The FL15d fields of a :class:`Snapshot`."""
    ents = state.entities
    return {
        "killed": tuple(e.index for e in ents.enemies if e.killed),
        "generated": tuple(sorted(ents.generated)),
        "generators_fired": tuple(g.gnmy_index for g in ents.generators if g.fired),
        "pots": tuple((int(p.exists), p.state, p.timer) for p in ents.pots),
        "freed_lemmings": state.freed_lemmings,
        "bonus_flag": state.bonus_flag,
        "flash_timer": state.flash_timer,
        "pot_persist": tuple(p.gnmy_index for p in ents.pots if p.persist_bit),
    }


def restore_hits(state: GameState, snapshot: Snapshot) -> None:
    """Rebuild pots/generators from the level, then apply the snapshot's FL15d fields."""
    ents = state.entities
    ents.pots = new_pots(state.level)
    if len(snapshot.pots) == len(ents.pots):
        for pot, (exists, pstate, timer) in zip(ents.pots, snapshot.pots):
            pot.exists, pot.state, pot.timer = bool(exists), pstate, timer
    for pot in ents.pots:
        pot.persist_bit = pot.gnmy_index in snapshot.pot_persist
    ents.generators = new_generators(state.level)
    fired = set(snapshot.generators_fired)
    for g in ents.generators:
        g.fired = g.gnmy_index in fired
    ents.generated = set(snapshot.generated)
    killed = set(snapshot.killed)
    for e in ents.enemies:
        e.killed = e.index in killed
        if e.gnmy_index in ents.generated:
            e.static_fallback = False
    state.freed_lemmings = snapshot.freed_lemmings
    state.bonus_flag = snapshot.bonus_flag
    state.flash_timer = snapshot.flash_timer
