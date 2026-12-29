"""Weapon selection 4 — the hero's ``BUI1`` use and clip (S0-20 part A, §2.45.b-d).

The use (gate + effects) lives in :func:`lomax_modern.engine.state.step_player` next to the
helmet throw; this module holds the numbers and the two clip steps of the hero tick:

* :func:`head_advance` — the head of the hero's tick (``0x40FC91``) advances the hero's clip
  once, **before** the weapon block; the "finished" result is kept for the selector;
* :func:`select_row` — selector row 5 (``0x4115FD``-``0x41164C``), the last thing of the tick.

Nothing here spawns the bubble (part B reads :attr:`Player.bui1_spawn_tick`).
"""

from __future__ import annotations

from .entities import Player

#: The hero's clip (``Hero`` ``BUI1``, ``level.PLAYER_BUI1_ANIM``): one-shot, 6 poses, rate 64
#: (a pose per 4 ticks).
BUI1_RATE = 64
BUI1_POSES = 6
#: [V] ``0x4161B0``: the one-shot hold; the position word stays here and "finished" is returned.
BUI1_HOLD = 0x5FF
#: [V] ``0x41093B``-``0x410951``: the tick the position word is exactly this, the bubble is made.
BUI1_SPAWN_POS = 0x480
#: [V] ``0x410936``: the use's launch (the plain hop, ducking included).
BUI1_HOP_VY = -4.0
#: [V] ``0x4108EF``: sound ``0x31`` (``THROW2``), positional at the hero (entity 0).
SND_BUI1 = 0x31
#: The weapon selection that is ``BUI1`` (§2.44.b).
BUI1_SELECTION = 4


def head_advance(player: Player) -> None:
    """The head's advance of the hero's clip, when that clip is ``BUI1`` (``0x4161B0``).

    Each tick ``pos += 64``; at pose >= 6 the one-shot holds at ``0x5FF`` and reports
    "finished" — on that tick and every later one.  Also arms :attr:`~Player.bui1_spawn_tick`
    (clip ``BUI1`` and ``pos == 0x480`` after the advance).
    """
    player.bui1_fin = False
    player.bui1_spawn_tick = False
    if not player.bui1_tag:
        return
    player.bui1_pos += BUI1_RATE
    if player.bui1_pos >= BUI1_POSES << 8:
        player.bui1_pos = BUI1_HOLD
        player.bui1_fin = True
    player.bui1_spawn_tick = player.bui1_pos == BUI1_SPAWN_POS


def select_row(player: Player, outranked: bool) -> None:
    """Selector row 5 at the end of the hero's tick.

    ``outranked``: a row above it (the throw, ``JPAD``) won, so the clip is something else
    this tick.  Otherwise, with the state bit set: if the head reported "finished" while the
    clip was ``BUI1``, the bit is cleared and no clip is set (the drawn clip stays ``BUI1``);
    else the clip is set — a restart at pose 0 unless it already is ``BUI1`` (``0x416110``).
    Without the bit a lower row replaces the clip.
    """
    if outranked or not player.bui1_active:
        player.bui1_tag = False
        return
    if player.bui1_fin and player.bui1_tag:
        player.bui1_active = False
    elif not player.bui1_tag:
        player.bui1_tag = True
        player.bui1_pos = 0


def idle_tick(player: Player) -> None:
    """The clip's two steps in a tick whose hero branch is not :func:`step_player` (hurt, rope).

    The use is not available there (the hero's input is zeroed, §2.45.b) but the clip keeps
    running and keeps outranking the hurt and rope clips (§2.45.d).
    """
    head_advance(player)
    select_row(player, outranked=player.throw_active)
