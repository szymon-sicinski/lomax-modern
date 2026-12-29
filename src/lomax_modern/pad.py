"""Pure controller state: C0's pad events -> pad ids (``docs/roadmap/60-controller-and-rumble.md`` §4).

A pad id is ``PAD_FLAG | button``.  It joins the keyboard's ``held`` / ``pressed``
sets, so :class:`~lomax_modern.input.Keymap` and the screens read one set.  No SDL
here: the input is the ``(kind, instance id, button or axis, value)`` tuples of
:attr:`lomax_modern.sdl_window.Window.pad_events`.

The left stick reports the D-pad's four ids, so the two are one direction source.
The right trigger has its own id.  State is kept per pad and merged (OR), so a pad
that leaves releases only what it held.
"""

from __future__ import annotations

import math
from collections.abc import Iterable

__all__ = [
    "PAD_A",
    "PAD_ARRIVAL_TICKS",
    "PAD_B",
    "PAD_BACK",
    "PAD_DOWN",
    "PAD_FLAG",
    "PAD_L1",
    "PAD_LEFT",
    "PAD_R1",
    "PAD_R2",
    "PAD_R3",
    "PAD_RIGHT",
    "PAD_START",
    "PAD_UP",
    "PAD_X",
    "PAD_Y",
    "STICK_ENGAGE",
    "STICK_RELEASE",
    "TRIGGER_ENGAGE",
    "TRIGGER_RELEASE",
    "LastDevice",
    "PadState",
    "last_device",
    "pad_id",
]

#: Keysyms are below 2**32 and scancode ids use bit 32, so bit 33 is free.
PAD_FLAG = 1 << 33

#: [H] Ticks after a pad comes (or goes) in which a press is taken as held since before:
#: SDL reports a held button of a newly opened pad as a press.
PAD_ARRIVAL_TICKS = 15

#: Stick travel (the radius, of 32767) that engages / releases it: 40 % / 30 %.
STICK_ENGAGE = 13107
STICK_RELEASE = 9830
#: Trigger travel (of 32767): 50 % / 35 %.
TRIGGER_ENGAGE = 16384
TRIGGER_RELEASE = 11469
#: An engaged stick holds an axis when that component is at least this share of
#: the radius: 8-way sectors, so a slightly tilted full push stays on one axis.
#: The smaller release share keeps a stick on a sector edge from flickering.
AXIS_ENGAGE_SHARE = math.sin(math.radians(22.5))
AXIS_RELEASE_SHARE = math.sin(math.radians(17.5))


def pad_id(button: int) -> int:
    """The held-set id of a ``SDL_GameControllerButton``."""
    return PAD_FLAG | button


# ``SDL_GameControllerButton`` values (``SDL_gamecontroller.h``).
PAD_A = pad_id(0)
PAD_B = pad_id(1)
PAD_X = pad_id(2)
PAD_Y = pad_id(3)
PAD_BACK = pad_id(4)
PAD_START = pad_id(6)
PAD_R3 = pad_id(8)
PAD_L1 = pad_id(9)
PAD_R1 = pad_id(10)
PAD_UP = pad_id(11)
PAD_DOWN = pad_id(12)
PAD_LEFT = pad_id(13)
PAD_RIGHT = pad_id(14)
#: The right trigger; above the ``Uint8`` range of real buttons.
PAD_R2 = pad_id(0x100)

# ``SDL_GameControllerAxis`` values.
_LEFT_X, _LEFT_Y, _TRIGGER_RIGHT = 0, 1, 5


class LastDevice:
    """Which device the player used last, for the on-screen words only (never the game)."""

    def __init__(self) -> None:
        self.pad = False

    def note(self, pressed: Iterable[int], *, esc: bool = False) -> None:
        """One tick's press edges; a tick without any keeps the answer.

        A pad id wins, because a pad's Start also raises ``esc`` and its R3 also presses ``P``.
        The keyboard's Esc is in no set, so the caller passes it as ``esc``.
        """
        keys = frozenset(pressed)
        if any(ident & PAD_FLAG for ident in keys):
            self.pad = True
        elif keys or esc:
            self.pad = False


#: The one tracker: the level, the map and the dialogs write it, the prompts read it.
last_device = LastDevice()


class _Pad:
    def __init__(self) -> None:
        self.buttons: set[int] = set()
        self.axes: dict[int, int] = {}
        self.stick: frozenset[int] = frozenset()
        self.trigger = False

    def ids(self) -> set[int]:
        found = self.buttons | self.stick
        if self.trigger:
            found.add(PAD_R2)
        return found

    def settle(self) -> None:
        """Apply the thresholds to the latest axis values."""
        x, y = self.axes.get(_LEFT_X, 0), self.axes.get(_LEFT_Y, 0)
        radius = math.hypot(x, y)
        stick = set()
        if radius >= (STICK_RELEASE if self.stick else STICK_ENGAGE):
            # SDL: +x is right, +y is down.
            for ident, along in ((PAD_LEFT, -x), (PAD_RIGHT, x), (PAD_UP, -y), (PAD_DOWN, y)):
                share = AXIS_RELEASE_SHARE if ident in self.stick else AXIS_ENGAGE_SHARE
                if along >= radius * share:
                    stick.add(ident)
        self.stick = frozenset(stick)
        travel = self.axes.get(_TRIGGER_RIGHT, 0)
        self.trigger = travel >= (TRIGGER_RELEASE if self.trigger else TRIGGER_ENGAGE)


def _without_opposites(ids: set[int], held: set[int]) -> frozenset[int]:
    """Drop up and down when both are held: ``Keymap`` only neutralises left/right."""
    if PAD_UP in held and PAD_DOWN in held:
        return frozenset(ids - {PAD_UP, PAD_DOWN})
    return frozenset(ids)


class PadState:
    """What every pad holds.  A pad is known from its first event."""

    def __init__(self) -> None:
        self._pads: dict[int, _Pad] = {}

    def _merged(self) -> set[int]:
        return set().union(*(pad.ids() for pad in self._pads.values()))

    @property
    def held(self) -> frozenset[int]:
        merged = self._merged()
        return _without_opposites(merged, merged)

    def update(self, events: Iterable[tuple[str, int, int, int]]) -> frozenset[int]:
        """Fold one tick's events in; return the ids pressed during it.

        A button tapped within the tick counts.  Axes are judged once, on their
        last values, so the gap between an X and a Y event presses nothing.
        """
        pressed: set[int] = set()
        moved: dict[int, _Pad] = {}
        for kind, instance, code, value in events:
            pad = self._pads.setdefault(instance, _Pad())
            if kind == "axis":
                pad.axes[code] = value
                moved[instance] = pad
            elif value:
                if pad_id(code) not in pad.ids():
                    pressed.add(pad_id(code))
                pad.buttons.add(pad_id(code))
            else:
                pad.buttons.discard(pad_id(code))
        for pad in moved.values():
            before = pad.ids()
            pad.settle()
            pressed |= pad.ids() - before
        return _without_opposites(pressed, self._merged())

    def remove(self, instance: int) -> None:
        """A pad left: forget all of its state."""
        self._pads.pop(instance, None)

    def release_all(self) -> None:
        """Focus lost or a dialog opened: nothing is held on any pad."""
        self._pads.clear()
