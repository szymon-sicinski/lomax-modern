"""Controller binding: hot-plug, pad events, rumble, ``doctor`` lines.

A fake library stands in for ``libSDL2`` under the real ``_SDL2`` wrapper and the
events are synthetic 56-byte buffers: no SDL, no device, no game data.
"""

from __future__ import annotations

import ctypes
import struct
from types import SimpleNamespace

import pytest

from lomax_modern import doctor, sdl_window
from lomax_modern.pad import PAD_FLAG
from lomax_modern.sdl_window import PadInfo, Window, probe_pads

_REAL_PROBE = doctor._probe_pads  # captured before conftest's autouse stub

XBOX_ONE, PS5, SWITCH_PRO = 2, 7, 5


class _Device:
    def __init__(self, instance, name=b"Fake Pad", kind=XBOX_ONE, rumble=1):
        self.instance, self.name, self.kind, self.rumble = instance, name, kind, rumble


class _FakeLib:
    """The SDL calls the controller code makes; every other call succeeds."""

    def __init__(self, *, init_rc=0):
        self.init_rc = init_rc
        self.devices: dict[int, _Device] = {}  # device index -> device
        self.queue: list[bytes] = []
        self.handles: dict[int, _Device] = {}
        self.opened: list[int] = []
        self.closed: list[int] = []
        self.rumbles: list[tuple[int, int, int, int]] = []
        self.inits: list[int] = []
        self.quits = 0

    def __getattr__(self, name):  # video/render calls
        if not name.startswith("SDL_"):
            raise AttributeError(name)
        if name in ("SDL_CreateWindow", "SDL_CreateRenderer", "SDL_CreateTexture"):
            return lambda *a: 1
        return lambda *a: 0

    def SDL_GetError(self):
        return b"nope"

    def SDL_Quit(self):
        self.quits += 1

    def SDL_InitSubSystem(self, flags):
        self.inits.append(flags)
        return self.init_rc

    def SDL_PollEvent(self, ref):
        if not self.queue:
            return 0
        ctypes.memmove(ref, self.queue.pop(0), 56)
        return 1

    def SDL_GameControllerOpen(self, index):
        device = self.devices.get(index)
        if device is None:
            return None
        handle = 1000 + len(self.opened)
        self.opened.append(handle)
        self.handles[handle] = device
        return handle

    def SDL_GameControllerClose(self, handle):
        self.closed.append(handle)

    def SDL_GameControllerGetJoystick(self, handle):
        return handle

    def SDL_JoystickInstanceID(self, handle):
        return self.handles[handle].instance

    def SDL_GameControllerName(self, handle):
        return self.handles[handle].name

    def SDL_GameControllerGetType(self, handle):
        return self.handles[handle].kind

    def SDL_GameControllerHasRumble(self, handle):
        return self.handles[handle].rumble

    def SDL_GameControllerRumble(self, handle, low, high, ms):
        self.rumbles.append((handle, low, high, ms))
        return 0

    # -- scripting ---------------------------------------------------------
    def plug(self, device, index=0):
        self.devices[index] = device
        self.queue.append(_ev(sdl_window.SDL_CONTROLLERDEVICEADDED, index))

    def unplug(self, instance):
        self.queue.append(_ev(sdl_window.SDL_CONTROLLERDEVICEREMOVED, instance))


def _ev(event_type, which=0, code=0, value=0):
    raw = bytearray(56)
    struct.pack_into("<I", raw, 0, event_type)
    struct.pack_into("<i", raw, 8, which)
    raw[12] = code
    struct.pack_into("<h", raw, 16, value)
    return bytes(raw)


def _button(instance, code, down=True):
    kind = sdl_window.SDL_CONTROLLERBUTTONDOWN if down else sdl_window.SDL_CONTROLLERBUTTONUP
    return _ev(kind, instance, code)


def _axis(instance, code, value):
    return _ev(sdl_window.SDL_CONTROLLERAXISMOTION, instance, code, value)


def _focus(gained):
    raw = bytearray(_ev(sdl_window.SDL_WINDOWEVENT))
    raw[12] = 12 if gained else 13
    return bytes(raw)


def _key(sym):
    raw = bytearray(_ev(sdl_window.SDL_KEYDOWN))
    struct.pack_into("<i", raw, 20, sym)
    return bytes(raw)


def _wrapper(lib):
    sdl = object.__new__(sdl_window._SDL2)
    sdl._lib = lib
    return sdl


def _window(monkeypatch, lib=None):
    lib = lib or _FakeLib()
    monkeypatch.setattr(sdl_window, "load_sdl2", lambda finder=None: _wrapper(lib))
    return Window((320, 240), (320, 240)), lib


# -- hot-plug ------------------------------------------------------------------


def test_subsystem_is_initialised(monkeypatch):
    _, lib = _window(monkeypatch)
    assert lib.inits == [0x2000]


def test_added_opens_once(monkeypatch):
    window, lib = _window(monkeypatch)
    lib.plug(_Device(5))
    window.poll_input()
    window.poll_input()
    assert lib.opened == [1000] and lib.closed == []
    assert window.pads() == [PadInfo(5, "Fake Pad", "xbox", "yes")]
    assert not window.pads_changed  # the signal lasts one poll


def test_second_added_of_an_open_pad_gives_the_reference_back(monkeypatch):
    window, lib = _window(monkeypatch)
    lib.plug(_Device(5))
    lib.plug(_Device(5))
    window.poll_input()
    assert lib.closed == [1001] and len(window.pads()) == 1


def test_removed_closes_and_signals_release(monkeypatch):
    window, lib = _window(monkeypatch)
    lib.plug(_Device(5))
    window.poll_input()
    assert window.pads_changed and not window.pad_release_all
    lib.queue.append(_button(5, 0))
    lib.unplug(5)
    window.poll_input()
    assert lib.closed == [1000] and window.pads() == []
    assert window.pads_removed == [5] and window.pads_changed and window.pad_release_all
    assert window.pad_events == []  # the press queued before the unplug is void
    window.poll_input()
    assert window.pads_removed == [] and not window.pad_release_all


def test_replug_works_again(monkeypatch):
    window, lib = _window(monkeypatch)
    lib.plug(_Device(5))
    window.poll_input()
    lib.unplug(5)
    window.poll_input()
    lib.plug(_Device(6))  # SDL gives a replugged pad a new instance id
    lib.queue.append(_button(6, 3))
    window.poll_input()
    assert window.pad_events == [("button", 6, 3, 1)]
    assert window.rumble(1, 2, 3) is True
    assert lib.rumbles == [(1001, 1, 2, 3)]


def test_add_remove_churn_never_raises(monkeypatch):
    window, lib = _window(monkeypatch)
    for i in range(20):
        lib.plug(_Device(i))
        if i % 2:
            lib.unplug(i)
            lib.unplug(i)  # twice
        lib.unplug(999)  # never seen
        lib.queue.append(_button(999, 0))
        lib.queue.append(_ev(sdl_window.SDL_CONTROLLERDEVICEADDED, 77))  # open fails
        window.poll_input()
        assert window.pad_events == []
    assert len(window.pads()) == 10


def test_a_pad_that_breaks_while_being_read_is_closed_and_skipped(monkeypatch):
    window, lib = _window(monkeypatch)

    def broken(handle):
        raise OSError("gone")

    lib.SDL_JoystickInstanceID = broken
    lib.plug(_Device(5))
    window.poll_input()
    assert window.pads() == [] and lib.closed == [1000]


def test_close_closes_pads(monkeypatch):
    window, lib = _window(monkeypatch)
    lib.plug(_Device(5))
    window.poll_input()
    window.close()
    assert lib.closed == [1000] and lib.quits == 1
    assert window.pads() == [] and window.rumble(1, 1, 1) is False


def test_poll_quit_does_not_lose_hot_plug(monkeypatch):
    window, lib = _window(monkeypatch)
    lib.plug(_Device(5))
    lib.queue.append(_button(5, 0))
    assert window.poll_quit() is False
    assert len(window.pads()) == 1
    window.poll_input()
    # Dropped input is replaced by "release all".
    assert window.pad_events == [] and window.pads_changed and window.pad_release_all


# -- events --------------------------------------------------------------------


def test_button_and_axis_events_are_exposed_and_add_no_keys(monkeypatch):
    window, lib = _window(monkeypatch)
    lib.plug(_Device(5))
    lib.queue += [_button(5, 2), _button(5, 2, down=False), _axis(5, 1, -32768)]
    held, pressed, quit_ = window.poll_input()
    assert all(ident >= PAD_FLAG for ident in held | pressed) and not quit_
    assert window.pad_events == [("button", 5, 2, 1), ("button", 5, 2, 0), ("axis", 5, 1, -32768)]
    window.poll_input()
    assert window.pad_events == []


def test_focus_loss_releases_all(monkeypatch):
    window, lib = _window(monkeypatch)
    lib.plug(_Device(5))
    lib.queue += [_button(5, 0), _focus(False), _focus(True), _button(5, 1)]
    window.poll_input()
    assert window.pad_release_all
    assert window.pad_events == [("button", 5, 1, 1)]  # only what came afterwards
    assert window.focus_events == [False, True]


def test_one_pad_leaving_keeps_the_others_input(monkeypatch):
    window, lib = _window(monkeypatch)
    lib.plug(_Device(5), 0)
    lib.plug(_Device(6), 1)
    lib.queue += [_button(5, 0), _button(6, 1)]
    lib.unplug(5)
    window.poll_input()
    assert window.pads_removed == [5]
    assert window.pad_events == [("button", 6, 1, 1)]


@pytest.mark.parametrize("init_rc, method", [(-1, None), (0, "raise")])
def test_subsystem_failure_only_disables_pads(monkeypatch, init_rc, method):
    lib = _FakeLib(init_rc=init_rc)
    if method:

        def missing(flags):
            raise AttributeError("SDL_InitSubSystem")

        lib.SDL_InitSubSystem = missing
    window, _ = _window(monkeypatch, lib)
    lib.plug(_Device(5))
    lib.queue.append(_key(ord("a")))
    held, pressed, quit_ = window.poll_input()
    assert ord("a") in held and ord("a") in pressed and not quit_
    assert lib.opened == [] and window.pads() == [] and not window.pad_events
    assert window.rumble(1, 1, 1) is False and window.stop_rumble() is False


# -- rumble --------------------------------------------------------------------


def test_rumble_without_a_pad(monkeypatch):
    window, lib = _window(monkeypatch)
    assert window.rumble(1, 1, 1) is False and lib.rumbles == []


@pytest.mark.parametrize("capability", [0, None])
def test_no_rumble_call_without_known_motors(monkeypatch, capability):
    lib = _FakeLib()
    if capability is None:
        lib.SDL_GameControllerHasRumble = None  # an SDL older than 2.0.18
    window, _ = _window(monkeypatch, lib)
    lib.plug(_Device(5, rumble=capability))
    lib.queue.append(_button(5, 0))
    window.poll_input()
    assert window.pad_events == [("button", 5, 0, 1)]  # input does not need rumble
    assert window.rumble(1, 1, 1) is False and window.stop_rumble() is False
    assert lib.rumbles == []


def test_rumble_goes_to_the_pad_used_last_and_stop_to_all(monkeypatch):
    window, lib = _window(monkeypatch)
    lib.plug(_Device(5), 0)
    lib.plug(_Device(6), 1)
    window.poll_input()
    window.rumble(10, 20, 30)  # the newest until one is used
    lib.queue += [_button(5, 0), _axis(6, 0, 2000)]  # stick drift is not "use"
    window.poll_input()
    window.rumble(70000, -1, 40)  # clamped
    assert lib.rumbles == [(1001, 10, 20, 30), (1000, 65535, 0, 40)]
    lib.queue.append(_axis(6, 0, 20000))
    window.poll_input()
    window.rumble(1, 1, 1)
    assert lib.rumbles[-1] == (1001, 1, 1, 1)
    lib.unplug(6)
    window.poll_input()
    window.rumble(2, 2, 2)
    assert lib.rumbles[-1] == (1000, 2, 2, 2)
    lib.plug(_Device(7), 1)
    window.poll_input()
    del lib.rumbles[:]
    assert window.stop_rumble() is True
    assert lib.rumbles == [(1000, 0, 0, 0), (1002, 0, 0, 0)]


def test_rumble_never_raises(monkeypatch):
    window, lib = _window(monkeypatch)
    lib.plug(_Device(5))
    window.poll_input()
    assert window.rumble("loud", 0, 1) is False

    def broken(*args):
        raise OSError("gone")

    lib.SDL_GameControllerRumble = broken
    assert window.rumble(1, 1, 1) is False and window.stop_rumble() is False
    lib.SDL_GameControllerRumble = lambda *a: -1
    assert window.rumble(1, 1, 1) is False


# -- binding -------------------------------------------------------------------


def test_bind_declares_pointer_sized_pad_handles():
    class Lib:
        def __init__(self):
            self.functions = {}

        def __getattr__(self, name):
            return self.functions.setdefault(name, SimpleNamespace())

    lib = Lib()
    _wrapper(lib)._bind()
    assert lib.SDL_GameControllerOpen.restype is ctypes.c_void_p
    assert lib.SDL_GameControllerGetJoystick.restype is ctypes.c_void_p
    assert lib.SDL_GameControllerRumble.argtypes == [
        ctypes.c_void_p,
        ctypes.c_uint16,
        ctypes.c_uint16,
        ctypes.c_uint32,
    ]


# -- doctor --------------------------------------------------------------------


def _doctor_lines(monkeypatch, *devices, lib=None):
    lib = lib or _FakeLib()
    for index, device in enumerate(devices):
        lib.plug(device, index)
    monkeypatch.setattr(sdl_window, "load_sdl2", lambda finder=None: _wrapper(lib))
    monkeypatch.setattr(doctor, "_probe_pads", _REAL_PROBE)
    lines = doctor.controller_lines()
    assert lib.quits == 1 and sorted(lib.closed) == sorted(lib.opened)
    return lines


def test_doctor_no_pad(monkeypatch):
    assert _doctor_lines(monkeypatch) == ["no controller seen"]


def test_doctor_pad_with_rumble(monkeypatch):
    assert _doctor_lines(monkeypatch, _Device(1)) == [
        "controller: Fake Pad  type: xbox  rumble: yes"
    ]


def test_doctor_pad_without_rumble(monkeypatch):
    assert _doctor_lines(monkeypatch, _Device(1, kind=PS5, rumble=0)) == [
        "controller: Fake Pad  type: ps  rumble: no",
        doctor.RUMBLE_HINT,
    ]


def test_doctor_pad_with_unknown_rumble(monkeypatch):
    lib = _FakeLib()
    lib.SDL_GameControllerHasRumble = None
    assert _doctor_lines(monkeypatch, _Device(1, b"", kind=99), lib=lib) == [
        "controller: unnamed controller  type: unknown  rumble: unknown",
        doctor.RUMBLE_HINT,
    ]


def test_doctor_lists_every_pad(monkeypatch):
    lines = _doctor_lines(monkeypatch, _Device(1), _Device(2, b"Other", kind=SWITCH_PRO))
    assert lines[1] == "controller: Other  type: switch  rumble: yes"
    assert "\n" not in doctor.RUMBLE_HINT


def test_doctor_subsystem_failure(monkeypatch):
    lines = _doctor_lines(monkeypatch, lib=_FakeLib(init_rc=-1))
    assert lines == ["no controller seen (SDL2 controller support failed: SDL_InitSubSystem: nope)"]


def test_probe_without_sdl2():
    assert probe_pads(finder=lambda: None) == ([], "SDL2 not installed")


def test_report_carries_the_controller_line_before_the_verdict(monkeypatch):
    monkeypatch.setattr(doctor, "_probe_pads", lambda: ([], None))
    lines = doctor.format_report([], []).splitlines()
    assert "no controller seen" in lines
    assert lines[-1].startswith("verdict:")
