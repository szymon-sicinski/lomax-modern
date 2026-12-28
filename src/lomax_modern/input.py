"""Pure key and pad id → :class:`~lomax_modern.engine.entities.Input` mapping.

The input part of M5 (``docs/roadmap/10-milestones.md`` §M5).  A :class:`Keymap` is a pure
function of two id sets: it reads no SDL events and depends on no SDL library,
so it is unit-testable with no display and no pad attached.  Both layouts also
list the controller's ids (:mod:`lomax_modern.pad`), one fixed pad layout
(``docs/roadmap/60-controller-and-rumble.md`` §4); rebinding does not exist.

The keycodes are SDL *keysym* values (``SDL_keycode.h``) — the same values
``sdl_window._decode_event`` already yields — plus, for the letter bindings,
:func:`scancode_key` ids of the physical keys.  A caller maintains two sets per
tick:

* ``held`` — every keycode currently down, and
* ``pressed`` — the keycodes whose non-repeat ``SDL_KEYDOWN`` arrived *this
  tick* (the press edge).

:meth:`Keymap.update` folds those two sets into one
:class:`~lomax_modern.engine.entities.Input`.  ``left``/``right`` are
level-triggered and mutually exclusive (both held ⇒ neutral), ``down`` is
level-triggered too (true while any down key is held), as are ``up`` and
``run``.  ``throw``, ``jump`` and ``spare`` (the spare-helmet drop, FL79) are set while the
key is held *or* when it was pressed this tick, so a key tapped within one poll (down and
up together) still registers for one tick.  ``jump`` is the held button (the original's
``0x464434``, ``docs/file-formats.md`` §2.17).  A held jump key does not re-jump
on landing because the engine's hold counter gates the launch, not the keymap —
the ``Input.jump`` contract (``engine/entities.py``).  The engine likewise
derives the throw's press edge itself, as it does the weapon key's (``weapon``, ``Q`` in both
layouts, S0-20) from the raw previous tick.

Two layouts exist (:func:`keymap_for`, ``play --keys``): ``default`` (arrows and
A/D/W, Space jumps) and ``original`` (the retail defaults the engine has inputs
for, §2.28.a: arrows only, ``W`` jumps).  Both throw the helmet with ``E`` and drop the spare
with ``S`` (§2.28.b).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Iterable

from .engine.entities import Input
from .engine.wheel import CLOSING
from .pad import (
    PAD_A,
    PAD_B,
    PAD_DOWN,
    PAD_L1,
    PAD_LEFT,
    PAD_R1,
    PAD_R2,
    PAD_RIGHT,
    PAD_UP,
    PAD_X,
    PAD_Y,
    last_device,
)

if TYPE_CHECKING:
    from .engine.state import GameState

#: SDL keysym values for the keys the mappings bind.  These are
#: SDL2's public ``SDL_keycode.h`` constants (a system library, not game
#: data); letters are their ASCII values and the arrows are the scancode
#: ``| 0x40000000`` encoding.  Pinned here as plain ints so the mapping stays
#: free of any SDL import.
SDLK_TAB = 0x09  # 9; the weapon wheel (S0-18, §2.43.n B1)
SDLK_SPACE = 0x20  # 32
SDLK_a = 0x61  # 97
SDLK_d = 0x64  # 100
SDLK_e = 0x65  # 101
SDLK_p = 0x70  # 112; music pause (FL57), no engine action
SDLK_q = 0x71  # 113; the weapon key (S0-20, §2.45.b)
SDLK_s = 0x73  # 115
SDLK_w = 0x77  # 119
SDLK_UP = 0x40000052  # 1073741906
SDLK_DOWN = 0x40000051  # 1073741905
SDLK_LEFT = 0x40000050  # 1073741904
SDLK_RIGHT = 0x4000004F  # 1073741903
SDLK_RCTRL = 0x400000E4  # 1073742052; the original's held bit 0x0008 (§2.17.d)

#: Letters bind the physical key too (SDL2's public ``SDL_scancode.h`` values), so
#: a layout or IME that reports another keysym still works.  The flag keeps
#: scancode ids apart from every 32-bit keysym.
SCANCODE_FLAG = 1 << 32
SDL_SCANCODE_A = 4
SDL_SCANCODE_D = 7
SDL_SCANCODE_E = 8
SDL_SCANCODE_Q = 20
SDL_SCANCODE_S = 22
SDL_SCANCODE_TAB = 43
SDL_SCANCODE_W = 26


def scancode_key(scancode: int) -> int:
    """The held-set id of a physical key."""
    return SCANCODE_FLAG | scancode


__all__ = [
    "DEFAULT_KEYMAP",
    "Keymap",
    "ORIGINAL_KEYMAP",
    "PadWheelClose",
    "SCANCODE_FLAG",
    "SDLK_DOWN",
    "SDLK_LEFT",
    "SDLK_RCTRL",
    "SDLK_RIGHT",
    "SDLK_SPACE",
    "SDLK_TAB",
    "SDLK_UP",
    "SDLK_a",
    "SDLK_d",
    "SDLK_e",
    "SDLK_p",
    "SDLK_q",
    "SDLK_s",
    "SDLK_w",
    "SDL_SCANCODE_A",
    "SDL_SCANCODE_D",
    "SDL_SCANCODE_E",
    "SDL_SCANCODE_Q",
    "SDL_SCANCODE_S",
    "SDL_SCANCODE_TAB",
    "SDL_SCANCODE_W",
    "controls_hint",
    "keymap_for",
    "scancode_key",
]


#: The one pad layout (roadmap 60 §4) as ``(action, pad id)`` pairs, in both key layouts.
PAD_LAYOUT = frozenset(
    {
        ("left", PAD_LEFT),
        ("right", PAD_RIGHT),
        ("up", PAD_UP),
        ("down", PAD_DOWN),
        ("jump", PAD_A),
        ("throw", PAD_X),
        ("weapon", PAD_B),
        ("spare", PAD_Y),
        ("select", PAD_L1),
        ("run", PAD_R1),
        ("run", PAD_R2),
    }
)


@dataclass(frozen=True)
class Keymap:
    """Bindings from keycodes and pad ids to the ``Input`` axes.

    Every action field is a keycode set and ``pad`` holds the pad ids;
    :meth:`bound` is both together.  ``update`` is level-triggered, with ``jump``
    and ``throw`` also set by a press, as documented at the module level.
    Constructing one with lists or sets coerces them to ``frozenset`` so the
    value stays hashable and immutable.
    """

    left: frozenset[int] = field(default_factory=frozenset)
    right: frozenset[int] = field(default_factory=frozenset)
    jump: frozenset[int] = field(default_factory=frozenset)
    down: frozenset[int] = field(default_factory=frozenset)
    up: frozenset[int] = field(default_factory=frozenset)
    run: frozenset[int] = field(default_factory=frozenset)
    throw: frozenset[int] = field(default_factory=frozenset)
    spare: frozenset[int] = field(default_factory=frozenset)
    #: The original's ``Select`` (0x0100, §2.43): the weapon wheel; Tab in both layouts.
    select: frozenset[int] = field(default_factory=frozenset)
    #: The original's ``Ability`` key (0x0080, DIK 16 = Q, §2.28.a): the selected weapon (S0-20).
    weapon: frozenset[int] = field(default_factory=frozenset)
    #: ``(action name, pad id)`` pairs, next to the key sets above.
    pad: frozenset[tuple[str, int]] = field(default_factory=frozenset)

    def bound(self, action: str) -> frozenset[int]:
        """Every id, key or pad, that drives ``action``."""
        return getattr(self, action) | {ident for name, ident in self.pad if name == action}

    def __post_init__(self) -> None:
        for name in ("left", "right", "jump", "down", "up", "run", "throw", "spare", "select", "weapon"):
            binding = getattr(self, name)
            if not isinstance(binding, frozenset):
                object.__setattr__(self, name, frozenset(binding))

    @classmethod
    def default(cls) -> "Keymap":
        """Arrow keys and WASD: Space jumps, Up / W climb a rope, Down ducks or descends.

        Up / W are the original's held ``Up`` (a rope climb, FL17 §2.15.i), not jump: a jump
        press on a rope releases it.  Right Ctrl is the run button, ``E`` throws the
        helmet (§2.28.b) and ``S`` drops the spare helmet (FL79, §2.14.f).
        """
        return cls(
            left=(SDLK_LEFT, SDLK_a, scancode_key(SDL_SCANCODE_A)),
            right=(SDLK_RIGHT, SDLK_d, scancode_key(SDL_SCANCODE_D)),
            jump=(SDLK_SPACE,),
            down=(SDLK_DOWN,),
            up=(SDLK_UP, SDLK_w, scancode_key(SDL_SCANCODE_W)),
            run=(SDLK_RCTRL,),
            throw=(SDLK_e, scancode_key(SDL_SCANCODE_E)),
            spare=(SDLK_s, scancode_key(SDL_SCANCODE_S)),
            select=(SDLK_TAB, scancode_key(SDL_SCANCODE_TAB)),
            weapon=(SDLK_q, scancode_key(SDL_SCANCODE_Q)),
            pad=PAD_LAYOUT,
        )

    @classmethod
    def original(cls) -> Keymap:
        """The retail defaults (§2.28.a): arrows move, ``W`` jumps, ``E`` throws."""
        return cls(
            left=(SDLK_LEFT,),
            right=(SDLK_RIGHT,),
            jump=(SDLK_w, scancode_key(SDL_SCANCODE_W)),
            down=(SDLK_DOWN,),
            up=(SDLK_UP,),
            run=(SDLK_RCTRL,),
            throw=(SDLK_e, scancode_key(SDL_SCANCODE_E)),
            spare=(SDLK_s, scancode_key(SDL_SCANCODE_S)),
            select=(SDLK_TAB, scancode_key(SDL_SCANCODE_TAB)),
            weapon=(SDLK_q, scancode_key(SDL_SCANCODE_Q)),
            pad=PAD_LAYOUT,
        )

    def update(self, held: Iterable[int], pressed: Iterable[int]) -> Input:
        """One tick of :class:`Input` from the held and pressed keycodes.

        ``held`` is every keycode currently down; ``pressed`` is the subset
        whose press landed this tick.  ``left``/``right`` are set when only
        one side is held (both ⇒ neutral); ``down``, ``up`` and ``run`` are
        level-triggered: set while any such key is in ``held``.  ``jump`` and
        ``throw`` are set while any such key is in ``held`` or ``pressed``.
        """
        held_keys = frozenset(held)
        pressed_keys = frozenset(pressed)
        last_device.note(pressed_keys)
        left_held = bool(self.bound("left") & held_keys)
        right_held = bool(self.bound("right") & held_keys)
        return Input(
            left=left_held and not right_held,
            right=right_held and not left_held,
            jump=bool(self.bound("jump") & held_keys) or bool(self.bound("jump") & pressed_keys),
            down=bool(self.bound("down") & held_keys),
            up=bool(self.bound("up") & held_keys),
            run=bool(self.bound("run") & held_keys),
            throw=bool(self.bound("throw") & held_keys) or bool(self.bound("throw") & pressed_keys),
            spare=bool(self.bound("spare") & held_keys) or bool(self.bound("spare") & pressed_keys),
            select=bool(self.bound("select") & held_keys) or bool(self.bound("select") & pressed_keys),
            weapon=bool(self.bound("weapon") & held_keys) or bool(self.bound("weapon") & pressed_keys),
        )


class PadWheelClose:
    """While the weapon wheel is open, pad A or B closes it, as a second L1 press does.

    :meth:`filter` rewrites one tick's id sets before :meth:`Keymap.update`, so the
    simulation only ever sees ``select``.  A button that closed the wheel (or was
    pressed while it was open) stays hidden until it is released, so it neither
    jumps nor uses the weapon.  Keyboard ids are never touched by a tick without
    such a press.
    """

    def __init__(self) -> None:
        self._swallowed: frozenset[int] = frozenset()
        self._due = False

    def filter(
        self, keymap: Keymap, state: GameState, held: Iterable[int], pressed: Iterable[int]
    ) -> tuple[frozenset[int], frozenset[int]]:
        """``(held, pressed)`` for this tick; ``state`` is the state about to be ticked."""
        held, pressed = frozenset(held), frozenset(pressed)
        wheel = None if state is None else state.wheel
        # A new press edge means the button was let go in between.
        self._swallowed = (self._swallowed & held) - pressed
        fresh = pressed & {PAD_A, PAD_B} if wheel is not None else frozenset()
        self._swallowed |= fresh & held
        hidden = self._swallowed | fresh  # ``fresh`` also holds a tap, down and up in one poll
        held, pressed = held - hidden, pressed - hidden
        if wheel is None or wheel.turn == CLOSING:
            # Never press Select on a closing ring: on its last tick that would reopen it.
            self._due = False
        elif self._due:
            self._due = False
            pressed |= {PAD_L1}
        elif fresh:
            if state.prev_select_raw:
                # L1 (or Tab) is still down, so there is no edge: let go for one tick first.
                self._due = True
                held, pressed = held - keymap.bound("select"), pressed - keymap.bound("select")
            else:
                pressed |= {PAD_L1}
        return held, pressed


#: The arrow-keys-and-WASD layout, ``play``'s default (P4).
DEFAULT_KEYMAP = Keymap.default()
#: The retail layout, ``play --keys original``.
ORIGINAL_KEYMAP = Keymap.original()


def keymap_for(name: str) -> Keymap:
    """The layout named ``"default"`` or ``"original"``; ``ValueError`` otherwise."""
    if name == "default":
        return DEFAULT_KEYMAP
    if name == "original":
        return ORIGINAL_KEYMAP
    raise ValueError(f"unknown key layout: {name!r}")


def controls_hint(keys: str, pad: str | None = None) -> str:
    """The one controls line ``play`` prints for the layout ``keys``.

    ``pad`` is the layout (``PadInfo.layout``) of the pad used last, ``None`` for the keyboard.
    """
    layout = keymap_for(keys)  # also refuses an unknown name when a pad is in use
    if pad is not None:
        if pad == "ps":
            a, b, x, y, l1, r1, r2 = "CROSS", "CIRCLE", "SQUARE", "TRIANGLE", "L1", "R1", "R2"
        else:  # an unknown pad gets the Xbox names
            a, b, x, y, l1, r1, r2 = "A", "B", "X", "Y", "LB", "RB", "RT"
        return (
            f"controls (pad): stick/D-pad move, {a} jump (again in air = SPIN), {x} throw helmet, "
            f"{y} drop spare helmet, {l1} weapon wheel, {b} use weapon, {r2}/{r1} run, "
            "Down duck, Up climb rope, Back Esc"
        )
    if layout is ORIGINAL_KEYMAP:
        return (
            "controls (original layout): arrows move, W jump (again in air = SPIN), "
            "E throw helmet, S drop spare helmet, Tab weapon wheel, Q use weapon, Right Ctrl run, Down duck, Up climb rope, "
            "F11 fullscreen, Esc quit"
        )
    return (
        "controls: arrows/AD move, Space jump (again in air = SPIN), E throw helmet, "
        "S drop spare helmet, Tab weapon wheel, Q use weapon, Right Ctrl run, Down duck, Up/W climb rope, "
        "F11 fullscreen, Esc quit"
    )
