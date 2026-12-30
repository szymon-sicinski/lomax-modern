"""SDL2 window backend: show a 16-bit ``B5G6R5`` frame, paced at 60 Hz.

This is the presentation half of demo option **C-animated**
(``docs/roadmap/43-demo-plan.md`` §6.1; ``docs/roadmap/44-presenter-options.md``
§1.1 picks **ctypes + SDL2** as the default).  It opens a window at the
configured surface, uploads a 320x240 ``B5G6R5`` buffer to an
``SDL_PIXELFORMAT_RGB565`` streaming texture, and lets SDL2 do the
integer-scale blit to the letterboxed destination rectangle.

The per-frame path is SDL2-native, **never** ``scaler.nearest`` or
``scaler.epx_aa``: those cost ~40 ms / ~142 ms per 4x frame while the SDL2 blit
is ~1.18 ms against a 16.67 ms budget (measured, ``44-presenter-options.md``
§2).  Only ``scaler.fit_scale`` is imported, for the *geometry* (integer
factor + offsets), and only once at open time — it never runs per frame.

Game controllers (``docs/roadmap/60-controller-and-rumble.md``) are opened and
closed here as SDL reports them, so plugging in, unplugging, sleeping and waking
need no restart.  :meth:`Window.poll_input` turns their events into pad ids
(:mod:`lomax_modern.pad`) and adds them to the key sets it returns.

SDL2 is a *system* library located with ``ctypes.util.find_library("SDL2")``,
so ``pyproject.toml`` keeps ``dependencies = []``.  When it is absent the entry
point prints one line and exits 1 instead of raising a traceback.
"""

from __future__ import annotations

import contextlib
import ctypes
import ctypes.util
import logging
import math
import struct
import sys
import time
from dataclasses import dataclass
from fractions import Fraction
from typing import Callable, Iterable, Iterator, Sequence

from . import _sdl_lib, scaler
from .input import SDLK_p, scancode_key
from .pad import PAD_R3, PAD_START, STICK_ENGAGE, PadState

__all__ = [
    "MISSING_SDL2_MESSAGE",
    "PadInfo",
    "SDL2Error",
    "SDL2MissingError",
    "Window",
    "clamp_to_display",
    "fold_key_events",
    "load_sdl2",
    "open_window",
    "plan_layout",
    "plan_resize_layout",
    "probe_pads",
]

#: The one line printed (and exit 1) when SDL2 is not installed.
MISSING_SDL2_MESSAGE = "install libsdl2 (e.g. apt install libsdl2-2.0-0)"

#: Window title used when the caller does not pass one.
DEFAULT_TITLE = "lomax-modern"

#: Frames the standalone ``open_window(size, size)`` runs before closing, so the
#: loop terminates with no input (and no display, under the dummy driver).
DEFAULT_MAX_FRAMES = 60

# --- SDL2 constants (``SDL_video.h`` / ``SDL_render.h`` / ``SDL_events.h``) --

SDL_INIT_VIDEO = 0x00000020
SDL_INIT_GAMECONTROLLER = 0x00002000
SDL_WINDOW_SHOWN = 0x00000004
SDL_WINDOW_RESIZABLE = 0x00000020
SDL_WINDOW_FULLSCREEN_DESKTOP = 0x00001001
SDL_WINDOWPOS_CENTERED = 0x2FFF0000
SDL_RENDERER_SOFTWARE = 0x00000001
SDL_RENDERER_ACCELERATED = 0x00000002
SDL_TEXTUREACCESS_STREAMING = 1
SDL_TEXTUREACCESS_TARGET = 2

#: ``SDL_DEFINE_PIXELFORMAT(SDL_PIXELTYPE_PACKED16, SDL_PACKEDORDER_XRGB,
#: SDL_PACKEDLAYOUT_565, 16, 2)`` == 0x15151002.  ``B5G6R5``: the same word
#: layout as :func:`lomax_modern.engine.render.pack_rgb565`.
SDL_PIXELFORMAT_RGB565 = 0x15151002
#: ``SDL_PIXELFORMAT_ARGB8888`` (bytes B, G, R, A on little-endian): the
#: scanline overlay texture.
SDL_PIXELFORMAT_ARGB8888 = 0x16362004
#: ``SDL_BLENDMODE_BLEND`` (``SDL_SetTextureBlendMode``).
SDL_BLENDMODE_BLEND = 1
#: Alpha of a darkened scanline row (black at ~38 % opacity).
SCANLINE_ALPHA = 0x60

SDL_QUIT = 0x100
SDL_KEYDOWN = 0x300
SDL_KEYUP = 0x301
SDL_WINDOWEVENT = 0x200
#: ``SDL_WindowEvent.event`` (byte 12) -> has focus.
_FOCUS_EVENTS = {12: True, 13: False}
#: ``SDL_WindowEvent.event`` (byte 12) -> the window size changed; ``data1`` /
#: ``data2`` (``int32`` at 16 / 20) are the new width / height.
SDL_WINDOWEVENT_SIZE_CHANGED = 6
_WINDOW_DATA_OFFSET = 16
#: ``SDL_CONTROLLER*`` event types.  ``which`` (``int32`` at 8) is the device
#: index for ``ADDED`` and the joystick instance id for all the others.
SDL_CONTROLLERAXISMOTION = 0x650
SDL_CONTROLLERBUTTONDOWN = 0x651
SDL_CONTROLLERBUTTONUP = 0x652
SDL_CONTROLLERDEVICEADDED = 0x653
SDL_CONTROLLERDEVICEREMOVED = 0x654
_PAD_WHICH_OFFSET = 8
#: ``button`` / ``axis`` (``Uint8``) and the axis ``value`` (``Sint16``).
_PAD_CODE_OFFSET = 12
_PAD_VALUE_OFFSET = 16
#: ``SDL_GameControllerType`` -> the layout name we report.
_PAD_LAYOUTS = {
    1: "xbox", 2: "xbox",
    3: "ps", 4: "ps", 7: "ps",
    5: "switch", 11: "switch", 12: "switch", 13: "switch",
}
SDLK_ESCAPE = 0x1B
SDLK_F11 = 0x40000044

#: ``SDL_Event`` is a fixed 56-byte union (compile-time asserted in SDL2).
_SDL_EVENT_SIZE = 56
#: ``SDL_KeyboardEvent.keysym.sym``: type(4)+timestamp(4)+windowID(4)+
#: state/repeat/padding(4) = 16, then ``SDL_Keysym`` scancode(4) -> sym at 20.
_KEY_SYM_OFFSET = 20
#: ``SDL_KeyboardEvent.keysym.scancode`` (``int32``), the physical key.
_KEY_SCANCODE_OFFSET = 16
#: ``SDL_KeyboardEvent.repeat`` — the ``Uint8`` immediately after ``state`` and
#: just before ``keysym``; non-zero for a synthetic key-repeat, so a caller can
#: keep a held key from re-edging the press set.
_KEY_REPEAT_OFFSET = 13


log = logging.getLogger(__name__)

SDL_RENDERER_PRESENTVSYNC_FLAG = 0x00000004


class _Version(ctypes.Structure):
    _fields_ = [("major", ctypes.c_uint8), ("minor", ctypes.c_uint8), ("patch", ctypes.c_uint8)]


class _Guid(ctypes.Structure):
    _fields_ = [("data", ctypes.c_uint8 * 16)]


class _RendererInfo(ctypes.Structure):
    _fields_ = [
        ("name", ctypes.c_char_p),
        ("flags", ctypes.c_uint32),
        ("num_texture_formats", ctypes.c_uint32),
        ("texture_formats", ctypes.c_uint32 * 16),
        ("max_texture_width", ctypes.c_int),
        ("max_texture_height", ctypes.c_int),
    ]


class SDL2Error(RuntimeError):
    """An SDL2 call failed; ``str`` carries ``SDL_GetError``."""


class SDL2MissingError(RuntimeError):
    """SDL2 is not installed; ``str`` is the one-line install hint."""


def _find_sdl2() -> str | None:
    """The SDL2 shared library name, or ``None`` when it is not installed."""
    return _sdl_lib.find_library_path("SDL2")


class _SDL2:
    """A thin ctypes binding to the SDL2 entry points this backend uses.

    Every method raises :class:`SDL2Error` (with ``SDL_GetError``) on failure,
    so callers never have to translate raw SDL return codes.  Creation calls
    return the opaque handle; ``SDL_QUIT``/cleanup are explicit methods.
    """

    def __init__(self, libname: str) -> None:
        self._lib = ctypes.CDLL(libname)
        self._bind()

    def _bind(self) -> None:
        lib = self._lib
        lib.SDL_Init.argtypes = [ctypes.c_uint32]
        lib.SDL_Init.restype = ctypes.c_int
        lib.SDL_CreateWindow.argtypes = [
            ctypes.c_char_p,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_uint32,
        ]
        lib.SDL_CreateWindow.restype = ctypes.c_void_p
        lib.SDL_CreateRenderer.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_uint32]
        lib.SDL_CreateRenderer.restype = ctypes.c_void_p
        lib.SDL_CreateTexture.argtypes = [
            ctypes.c_void_p,
            ctypes.c_uint32,
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_int,
        ]
        lib.SDL_CreateTexture.restype = ctypes.c_void_p
        lib.SDL_UpdateTexture.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int]
        lib.SDL_UpdateTexture.restype = ctypes.c_int
        lib.SDL_RenderClear.argtypes = [ctypes.c_void_p]
        lib.SDL_RenderClear.restype = ctypes.c_int
        lib.SDL_RenderCopy.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
        lib.SDL_RenderCopy.restype = ctypes.c_int
        lib.SDL_SetRenderTarget.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        lib.SDL_SetRenderTarget.restype = ctypes.c_int
        if hasattr(lib, "SDL_SetTextureBlendMode"):
            lib.SDL_SetTextureBlendMode.argtypes = [ctypes.c_void_p, ctypes.c_int]
            lib.SDL_SetTextureBlendMode.restype = ctypes.c_int
        lib.SDL_RenderPresent.argtypes = [ctypes.c_void_p]
        lib.SDL_RenderPresent.restype = None
        lib.SDL_PollEvent.argtypes = [ctypes.c_void_p]
        lib.SDL_PollEvent.restype = ctypes.c_int
        lib.SDL_SetHint.argtypes = [ctypes.c_char_p, ctypes.c_char_p]
        lib.SDL_SetHint.restype = ctypes.c_int
        lib.SDL_SetWindowTitle.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
        lib.SDL_SetWindowTitle.restype = None
        lib.SDL_PixelFormatEnumToMasks.argtypes = [
            ctypes.c_uint32,
            ctypes.POINTER(ctypes.c_int),
            ctypes.POINTER(ctypes.c_uint32),
            ctypes.POINTER(ctypes.c_uint32),
            ctypes.POINTER(ctypes.c_uint32),
            ctypes.POINTER(ctypes.c_uint32),
        ]
        lib.SDL_PixelFormatEnumToMasks.restype = ctypes.c_int
        lib.SDL_DestroyTexture.argtypes = [ctypes.c_void_p]
        lib.SDL_DestroyTexture.restype = None
        lib.SDL_DestroyRenderer.argtypes = [ctypes.c_void_p]
        lib.SDL_DestroyRenderer.restype = None
        lib.SDL_DestroyWindow.argtypes = [ctypes.c_void_p]
        lib.SDL_DestroyWindow.restype = None
        lib.SDL_GetDesktopDisplayMode.argtypes = [ctypes.c_int, ctypes.c_void_p]
        lib.SDL_GetDesktopDisplayMode.restype = ctypes.c_int
        lib.SDL_SetWindowFullscreen.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        lib.SDL_SetWindowFullscreen.restype = ctypes.c_int
        lib.SDL_Quit.argtypes = []
        lib.SDL_Quit.restype = None
        lib.SDL_GetError.argtypes = []
        lib.SDL_GetError.restype = ctypes.c_char_p
        if hasattr(lib, "SDL_GetKeyName"):
            lib.SDL_GetKeyName.argtypes = [ctypes.c_int32]
            lib.SDL_GetKeyName.restype = ctypes.c_char_p
        # Guarded: an SDL without one of these only loses that controller feature.
        for name, argtypes, restype in (
            ("SDL_InitSubSystem", [ctypes.c_uint32], ctypes.c_int),
            ("SDL_GameControllerOpen", [ctypes.c_int], ctypes.c_void_p),
            ("SDL_GameControllerClose", [ctypes.c_void_p], None),
            ("SDL_GameControllerGetJoystick", [ctypes.c_void_p], ctypes.c_void_p),
            ("SDL_JoystickInstanceID", [ctypes.c_void_p], ctypes.c_int32),
            ("SDL_GameControllerName", [ctypes.c_void_p], ctypes.c_char_p),
            ("SDL_GameControllerGetType", [ctypes.c_void_p], ctypes.c_int),
            ("SDL_GameControllerHasRumble", [ctypes.c_void_p], ctypes.c_int),
            (
                "SDL_GameControllerRumble",
                [ctypes.c_void_p, ctypes.c_uint16, ctypes.c_uint16, ctypes.c_uint32],
                ctypes.c_int,
            ),
            # facts for the run log
            ("SDL_JoystickNumButtons", [ctypes.c_void_p], ctypes.c_int),
            ("SDL_JoystickGetGUID", [ctypes.c_void_p], _Guid),
            ("SDL_NumJoysticks", [], ctypes.c_int),
            ("SDL_GetVersion", [ctypes.POINTER(_Version)], None),
            ("SDL_GetCurrentVideoDriver", [], ctypes.c_char_p),
            ("SDL_GetWindowSize", [ctypes.c_void_p] + [ctypes.POINTER(ctypes.c_int)] * 2, None),
            (
                "SDL_GetRendererOutputSize",
                [ctypes.c_void_p] + [ctypes.POINTER(ctypes.c_int)] * 2,
                ctypes.c_int,
            ),
            ("SDL_GetRendererInfo", [ctypes.c_void_p, ctypes.POINTER(_RendererInfo)], ctypes.c_int),
            ("SDL_GetWindowDisplayIndex", [ctypes.c_void_p], ctypes.c_int),
            ("SDL_GetCurrentDisplayMode", [ctypes.c_int, ctypes.c_void_p], ctypes.c_int),
        ):
            function = getattr(lib, name, None)
            if function is not None:
                function.argtypes = argtypes
                function.restype = restype

    # -- error / lifecycle ---------------------------------------------------

    def error(self) -> str:
        message = self._lib.SDL_GetError()
        return message.decode("utf-8", "replace") if message else "unknown SDL2 error"

    def _check(self, name: str, rc: int) -> None:
        if rc != 0:
            raise SDL2Error(f"{name}: {self.error()}")

    def init_video(self) -> None:
        self._check("SDL_Init", self._lib.SDL_Init(SDL_INIT_VIDEO))

    def set_scale_quality_nearest(self) -> None:
        # Nearest for integer factors is exact block replication (no shimmer).
        self._lib.SDL_SetHint(b"SDL_RENDER_SCALE_QUALITY", b"nearest")

    def quit(self) -> None:
        self._lib.SDL_Quit()

    # -- game controllers ----------------------------------------------------

    def init_gamecontroller(self) -> None:
        self._check("SDL_InitSubSystem", self._lib.SDL_InitSubSystem(SDL_INIT_GAMECONTROLLER))

    def pad_open(self, device_index: int) -> int:
        handle = self._lib.SDL_GameControllerOpen(device_index)
        if not handle:
            raise SDL2Error(f"SDL_GameControllerOpen: {self.error()}")
        return handle

    def pad_close(self, pad: int) -> None:
        self._lib.SDL_GameControllerClose(pad)

    def pad_instance_id(self, pad: int) -> int:
        joystick = self._lib.SDL_GameControllerGetJoystick(pad)
        return int(self._lib.SDL_JoystickInstanceID(joystick))

    def pad_name(self, pad: int) -> str:
        name = self._lib.SDL_GameControllerName(pad)
        return name.decode("utf-8", "replace") if name else ""

    def pad_layout(self, pad: int) -> str:
        """``xbox`` / ``ps`` / ``switch`` / ``unknown``."""
        get_type = getattr(self._lib, "SDL_GameControllerGetType", None)
        return "unknown" if get_type is None else _PAD_LAYOUTS.get(get_type(pad), "unknown")

    def pad_has_rumble(self, pad: int) -> bool | None:
        """``None`` when this SDL (< 2.0.18) cannot say."""
        has_rumble = getattr(self._lib, "SDL_GameControllerHasRumble", None)
        return None if has_rumble is None else bool(has_rumble(pad))

    def pad_rumble(self, pad: int, low: int, high: int, ms: int) -> bool:
        return self._lib.SDL_GameControllerRumble(pad, low, high, ms) == 0

    def pad_buttons(self, pad: int) -> int:
        joystick = self._lib.SDL_GameControllerGetJoystick(pad)
        return int(self._lib.SDL_JoystickNumButtons(joystick))

    def pad_guid_prefix(self, pad: int) -> str:
        """Bus, name CRC and vendor of the joystick GUID; no serial number is read."""
        joystick = self._lib.SDL_GameControllerGetJoystick(pad)
        return bytes(self._lib.SDL_JoystickGetGUID(joystick).data)[:6].hex()

    # -- facts for the run log -----------------------------------------------

    def joystick_count(self) -> int:
        return int(self._lib.SDL_NumJoysticks())

    def video_facts(self, window: int, renderer: int) -> dict[str, str]:
        """What SDL says about the open window; ``unknown`` for what it cannot say."""
        lib = self._lib
        facts = dict.fromkeys(
            ("sdl", "driver", "renderer", "window", "surface", "vsync", "refresh"), "unknown"
        )
        version = _Version()
        lib.SDL_GetVersion(ctypes.byref(version))
        if version.major:
            facts["sdl"] = f"{version.major}.{version.minor}.{version.patch}"
        driver = lib.SDL_GetCurrentVideoDriver()
        if driver:
            facts["driver"] = driver.decode("utf-8", "replace")
        width, height = ctypes.c_int(), ctypes.c_int()
        lib.SDL_GetWindowSize(window, ctypes.byref(width), ctypes.byref(height))
        if width.value:
            facts["window"] = f"{width.value}x{height.value}"
        rc = lib.SDL_GetRendererOutputSize(renderer, ctypes.byref(width), ctypes.byref(height))
        if rc == 0 and width.value:
            facts["surface"] = f"{width.value}x{height.value}"
        info = _RendererInfo()
        if lib.SDL_GetRendererInfo(renderer, ctypes.byref(info)) == 0 and info.name:
            facts["renderer"] = info.name.decode("utf-8", "replace")
            facts["vsync"] = "on" if info.flags & SDL_RENDERER_PRESENTVSYNC_FLAG else "off"
        # SDL_DisplayMode: u32 format, int w, int h, int refresh_rate, void* data.
        mode = (ctypes.c_int * 8)()
        display = lib.SDL_GetWindowDisplayIndex(window)
        if lib.SDL_GetCurrentDisplayMode(max(0, display), mode) == 0 and mode[3] > 0:
            facts["refresh"] = f"{mode[3]}Hz"
        return facts

    # -- creation ------------------------------------------------------------

    def display_size(self) -> tuple[int, int] | None:
        """Desktop size of display 0, or ``None`` when SDL cannot say."""
        # SDL_DisplayMode: u32 format, int w, int h, int refresh_rate, void* data.
        buf = (ctypes.c_int * 8)()
        if self._lib.SDL_GetDesktopDisplayMode(0, buf) != 0:
            return None
        width, height = int(buf[1]), int(buf[2])
        if width <= 0 or height <= 0:
            return None
        return width, height

    def set_fullscreen(self, window: int, on: bool) -> None:
        flags = SDL_WINDOW_FULLSCREEN_DESKTOP if on else 0
        self._check("SDL_SetWindowFullscreen", self._lib.SDL_SetWindowFullscreen(window, flags))

    def create_window(
        self,
        title: str,
        width: int,
        height: int,
        *,
        resizable: bool = False,
        fullscreen: bool = False,
    ) -> int:
        handle = self._lib.SDL_CreateWindow(
            title.encode("utf-8"),
            SDL_WINDOWPOS_CENTERED,
            SDL_WINDOWPOS_CENTERED,
            width,
            height,
            SDL_WINDOW_SHOWN
            | (SDL_WINDOW_RESIZABLE if resizable else 0)
            | (SDL_WINDOW_FULLSCREEN_DESKTOP if fullscreen else 0),
        )
        if not handle:
            raise SDL2Error(f"SDL_CreateWindow: {self.error()}")
        return handle

    def create_renderer(self, window: int) -> int:
        handle = self._lib.SDL_CreateRenderer(window, -1, SDL_RENDERER_ACCELERATED)
        if not handle:
            handle = self._lib.SDL_CreateRenderer(window, -1, SDL_RENDERER_SOFTWARE)
        if not handle:
            raise SDL2Error(f"SDL_CreateRenderer: {self.error()}")
        return handle

    #: How a texture's filter is set: always ``"hint"`` (``SDL_RENDER_SCALE_QUALITY``
    #: read at ``SDL_CreateTexture``).  ``SDL_SetTextureScaleMode`` is deliberately
    #: never called: SDL 2.0.20's OpenGL renderer segfaults inside it on a real X11
    #: display, and the hint gives identical pixels on 2.0.20 and 2.32 (FIX-S).
    scale_mode_path = "hint"

    def create_texture(
        self,
        renderer: int,
        pixel_format: int,
        width: int,
        height: int,
        *,
        target: bool = False,
        linear: bool = False,
    ) -> int:
        # Every SDL reads the hint at creation (see ``scale_mode_path``).
        self._lib.SDL_SetHint(b"SDL_RENDER_SCALE_QUALITY", b"linear" if linear else b"nearest")
        access = SDL_TEXTUREACCESS_TARGET if target else SDL_TEXTUREACCESS_STREAMING
        try:
            handle = self._lib.SDL_CreateTexture(renderer, pixel_format, access, width, height)
            if not handle:
                raise SDL2Error(f"SDL_CreateTexture: {self.error()}")
        finally:
            self._lib.SDL_SetHint(b"SDL_RENDER_SCALE_QUALITY", b"nearest")
        return handle

    def set_texture_blend(self, texture: int) -> None:
        """Alpha-blend ``texture`` when copied (``SDL_BLENDMODE_BLEND``)."""
        self._check(
            "SDL_SetTextureBlendMode",
            self._lib.SDL_SetTextureBlendMode(texture, SDL_BLENDMODE_BLEND),
        )

    def set_render_target(self, renderer: int, texture: int | None) -> None:
        self._check("SDL_SetRenderTarget", self._lib.SDL_SetRenderTarget(renderer, texture))

    # -- per-frame -----------------------------------------------------------

    def update_texture(self, texture: int, pixels: object, pitch: int) -> None:
        self._check("SDL_UpdateTexture", self._lib.SDL_UpdateTexture(texture, None, pixels, pitch))

    def render_clear(self, renderer: int) -> None:
        self._check("SDL_RenderClear", self._lib.SDL_RenderClear(renderer))

    def render_copy(self, renderer: int, texture: int, dst_rect: SDL_Rect | None) -> None:
        dst = None if dst_rect is None else ctypes.byref(dst_rect)
        self._check("SDL_RenderCopy", self._lib.SDL_RenderCopy(renderer, texture, None, dst))

    def render_present(self, renderer: int) -> None:
        self._lib.SDL_RenderPresent(renderer)

    def poll_event(self, event_buf: object) -> int:
        return self._lib.SDL_PollEvent(event_buf)

    def key_name(self, key_sym: int) -> str:
        """``SDL_GetKeyName``, or ``""`` when SDL has no name for the key."""
        get_name = getattr(self._lib, "SDL_GetKeyName", None)
        name = get_name(key_sym) if get_name is not None else None
        return name.decode("utf-8", "replace") if name else ""

    def set_window_title(self, window: int, title: str) -> None:
        self._lib.SDL_SetWindowTitle(window, title.encode("utf-8"))

    def pixel_format_masks(self, pixel_format: int) -> tuple[int, int, int, int, int]:
        """``(bpp, rmask, gmask, bmask, amask)`` for a pixel format enum value."""
        bpp = ctypes.c_int()
        rmask = ctypes.c_uint32()
        gmask = ctypes.c_uint32()
        bmask = ctypes.c_uint32()
        amask = ctypes.c_uint32()
        ok = self._lib.SDL_PixelFormatEnumToMasks(
            pixel_format,
            ctypes.byref(bpp),
            ctypes.byref(rmask),
            ctypes.byref(gmask),
            ctypes.byref(bmask),
            ctypes.byref(amask),
        )
        if not ok:
            raise SDL2Error(f"SDL_PixelFormatEnumToMasks(0x{pixel_format:08x}): {self.error()}")
        return bpp.value, rmask.value, gmask.value, bmask.value, amask.value

    # -- teardown ------------------------------------------------------------

    def destroy_texture(self, texture: int) -> None:
        if texture:
            self._lib.SDL_DestroyTexture(texture)

    def destroy_renderer(self, renderer: int) -> None:
        if renderer:
            self._lib.SDL_DestroyRenderer(renderer)

    def destroy_window(self, window: int) -> None:
        if window:
            self._lib.SDL_DestroyWindow(window)


class SDL_Rect(ctypes.Structure):
    """``SDL_Rect`` as SDL expects it (x, y, w, h, all ``int``)."""

    _fields_ = [
        ("x", ctypes.c_int),
        ("y", ctypes.c_int),
        ("w", ctypes.c_int),
        ("h", ctypes.c_int),
    ]


def load_sdl2(finder: Callable[[], str | None] = _find_sdl2) -> _SDL2:
    """Load the SDL2 library, or raise :class:`SDL2MissingError` when absent.

    ``finder`` is injectable so the missing-library path is unit-testable
    without uninstalling SDL2.
    """
    name = finder()
    if name is None:
        raise SDL2MissingError(MISSING_SDL2_MESSAGE)
    return _SDL2(name)


@dataclass(frozen=True)
class Layout:
    """Destination rectangle for the integer-scaled content on the surface."""

    scale: int
    x: int
    y: int
    width: int
    height: int


def plan_layout(
    source_size: tuple[int, int], surface_size: tuple[int, int]
) -> Layout:
    """Integer fit + letterbox geometry for one source frame on one surface.

    Reuses :func:`scaler.fit_scale` (pure, unit-tested) for the geometry only;
    the actual pixel scaling is SDL2's, never ``scaler.nearest``/``epx_aa``.
    """
    fit = scaler.fit_scale(
        source_size[0], source_size[1], surface_size[0], surface_size[1]
    )
    return Layout(
        scale=fit.scale,
        x=fit.offset_x,
        y=fit.offset_y,
        width=fit.content_width,
        height=fit.content_height,
    )


def plan_resize_layout(
    source_size: tuple[int, int],
    window_size: tuple[int, int],
    scale_mode: int | str = "auto",
) -> Layout:
    """Integer fit of the source in a (resized) window; never raises.

    ``scale_mode`` is ``"auto"``/``"fit"`` (largest integer fit) or a positive
    int N (a cap: the scale only shrinks below N when the window is too small).
    A window smaller than the source (or empty) gets scale 1 with the centred,
    possibly negative, offsets.
    """
    cap = scale_mode if isinstance(scale_mode, int) else None
    try:
        fit = scaler.fit_scale(
            source_size[0], source_size[1], window_size[0], window_size[1], max_scale=cap
        )
    except ValueError:
        width, height = source_size
        return Layout(
            scale=1,
            x=(window_size[0] - width) // 2,
            y=(window_size[1] - height) // 2,
            width=width,
            height=height,
        )
    return Layout(
        scale=fit.scale,
        x=fit.offset_x,
        y=fit.offset_y,
        width=fit.content_width,
        height=fit.content_height,
    )


@dataclass(frozen=True)
class SharpLayout:
    """Sharp-bilinear plan: integer ``prescale`` then a linear pass to the rect."""

    prescale: int
    x: int
    y: int
    width: int
    height: int
    linear_pass: bool


def plan_sharp_layout(
    source_size: tuple[int, int],
    window_size: tuple[int, int],
    scale_mode: int | str = "auto",
    *,
    fill: bool = False,
) -> SharpLayout:
    """Fractional fit of the source in the window plus its integer prescale.

    Exact (``Fraction``) math; never raises.  ``scale_mode`` an int N caps the
    scale at N.  ``linear_pass`` is False exactly when the rect is a whole multiple
    of the source.  ``fill`` (fullscreen) stretches an axis that falls short of the
    window by 0.5 % or less: 426x240 is not exactly 16:9, and must not leave
    slivers on a 16:9 screen.
    """
    w = max(1, int(source_size[0]))
    h = max(1, int(source_size[1]))
    win_w, win_h = int(window_size[0]), int(window_size[1])
    s = min(Fraction(win_w, w), Fraction(win_h, h))
    if isinstance(scale_mode, int) and not isinstance(scale_mode, bool) and scale_mode > 0:
        s = min(s, Fraction(scale_mode))
    rect_w = max(1, math.floor(w * s))
    rect_h = max(1, math.floor(h * s))
    prescale = max(1, math.floor(s))
    if fill:
        if 0 <= win_w - rect_w <= win_w // 200:
            rect_w = win_w
        if 0 <= win_h - rect_h <= win_h // 200:
            rect_h = win_h
    return SharpLayout(
        prescale=prescale,
        x=(win_w - rect_w) // 2,
        y=(win_h - rect_h) // 2,
        width=rect_w,
        height=rect_h,
        linear_pass=(rect_w, rect_h) != (w * prescale, h * prescale),
    )


def make_dpi_aware(windll: object | None = None) -> None:
    """Tell Windows this process handles DPI itself; a no-op elsewhere.

    Without it a display scaled to 125 % looks 1536x864 to SDL and Windows
    stretches the window, so call this before ``SDL_Init``.  The newest call the
    system has is used (per-monitor v2, Windows 8.1, Vista); never raises.
    ``windll`` is injectable for tests.
    """
    if windll is None:
        windll = getattr(ctypes, "windll", None)
    if windll is None:
        return
    with contextlib.suppress(AttributeError, OSError):
        # DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 == (HANDLE)-4; returns BOOL.
        if windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)):
            return
    with contextlib.suppress(AttributeError, OSError):
        if windll.shcore.SetProcessDpiAwareness(2) == 0:  # per monitor; S_OK
            return
    with contextlib.suppress(AttributeError, OSError):
        windll.user32.SetProcessDPIAware()


def clamp_to_display(
    size: tuple[int, int], display: tuple[int, int] | None
) -> tuple[int, int]:
    """``size`` shrunk to fit ``display``; unchanged when the display is unknown."""
    if display is None:
        return size
    return (min(size[0], display[0]), min(size[1], display[1]))


def scanline_rows(k: int) -> tuple[int, ...]:
    """Rows within each ``k``-row period that the overlay darkens.

    The last row of every source pixel's ``k`` output rows; none below 3x,
    where a dark row would be a third or more of the picture.
    """
    return (k - 1,) if k >= 3 else ()


def scanline_scale(source_size: tuple[int, int], rect_size: tuple[int, int]) -> int | None:
    """The integer scale ``k >= 3`` when ``rect_size`` is exactly ``source * k``."""
    sw, sh = source_size
    rw, rh = rect_size
    if sw <= 0 or sh <= 0 or rw % sw or rh % sh or rw // sw != rh // sh:
        return None
    k = rw // sw
    return k if k >= 3 else None


def scanline_refusal(source_size: tuple[int, int], rect_size: tuple[int, int]) -> str | None:
    """Why scanlines cannot be drawn on this rect, or ``None`` when they can."""
    if scanline_scale(source_size, rect_size) is not None:
        return None
    sw, sh = source_size
    rw, rh = rect_size
    if sw <= 0 or sh <= 0 or rw % sw or rh % sh or rw // sw != rh // sh:
        scale = rw / sw if sw > 0 else 0.0
        return f"non-integer scale {scale:.2f}x (needs an integer window scale; it would moiré)"
    return f"{rw // sw}x (needs an integer scale of 3 or more)"


def scanline_mask(width: int, height: int, k: int) -> bytes:
    """``ARGB8888`` overlay pixels: darkened rows black at ``SCANLINE_ALPHA``, rest clear."""
    clear = bytes(width * 4)
    dark = bytes((0, 0, 0, SCANLINE_ALPHA)) * width
    rows = frozenset(scanline_rows(k))
    return b"".join(dark if k > 0 and y % k in rows else clear for y in range(height))


def _decode_key_event(raw: bytes) -> tuple[int, int, int]:
    """``(event_type, key_sym, repeat)`` from a 56-byte ``SDL_Event``.

    ``repeat`` is ``SDL_KeyboardEvent.repeat``: non-zero for a synthetic
    ``SDL_KEYDOWN`` repeat, so a caller can keep a held key from re-edging.
    ``key_sym`` is only meaningful for ``SDL_KEYDOWN``/``SDL_KEYUP``.
    """
    event_type = struct.unpack_from("<I", raw, 0)[0]
    key_sym = struct.unpack_from("<i", raw, _KEY_SYM_OFFSET)[0]
    repeat = raw[_KEY_REPEAT_OFFSET]
    return event_type, key_sym, repeat


def _decode_key_scancode(raw: bytes) -> int:
    """``keysym.scancode`` of a key ``SDL_Event``."""
    return struct.unpack_from("<i", raw, _KEY_SCANCODE_OFFSET)[0]


def _decode_event(raw: bytes) -> tuple[int, int]:
    """``(event_type, key_sym)`` from a 56-byte ``SDL_Event``.

    ``key_sym`` is only meaningful for ``SDL_KEYDOWN``/``SDL_KEYUP``; it is
    returned regardless so callers can decide.
    """
    event_type, key_sym, _repeat = _decode_key_event(raw)
    return event_type, key_sym


def fold_key_events(
    events: Iterable[tuple[int, int, int]],
    held: Iterable[int] = (),
) -> tuple[frozenset[int], frozenset[int]]:
    """Fold ``(event_type, key_sym, repeat)`` events into held + pressed sets.

    ``held`` carries the keycodes already down; each ``SDL_KEYDOWN`` adds its
    key (and, when ``repeat`` is falsy, also records a fresh press) and each
    ``SDL_KEYUP`` removes it.  Pure and SDL-free, so the play-loop wiring is
    unit-tested without a display or an event queue.
    """
    current: set[int] = set(held)
    pressed: set[int] = set()
    for event_type, key_sym, repeat in events:
        if event_type == SDL_KEYDOWN:
            current.add(key_sym)
            if not repeat:
                pressed.add(key_sym)
        elif event_type == SDL_KEYUP:
            current.discard(key_sym)
    return frozenset(current), frozenset(pressed)


@dataclass(frozen=True)
class PadInfo:
    """One open controller, as plain data."""

    instance: int
    name: str
    layout: str  # "xbox" | "ps" | "switch" | "unknown"
    rumble: str  # "yes" | "no" | "unknown"
    guid: str = ""  # a prefix only
    buttons: int = 0


def _clamped(value: int, top: int) -> int:
    return max(0, min(top, int(value)))


class _PadSet:
    """The open controllers and what happened to them since the last :meth:`take`.

    Nothing here raises on a failing device: a pad that cannot be opened or
    asked is skipped, never an error.
    """

    def __init__(self, sdl: _SDL2) -> None:
        self._sdl = sdl
        #: instance id -> ``(handle, info)``, in the order they were added.
        self._pads: dict[int, tuple[int, PadInfo]] = {}
        self._last_used: int | None = None
        self._reset()

    def _reset(self) -> None:
        self._events: list[tuple[str, int, int, int]] = []
        self._removed: list[int] = []
        self._changed = False
        self._release_all = False
        #: Every pad's state is void (not only that of a pad that left).
        self.voided = False

    def take(self) -> tuple[list[tuple[str, int, int, int]], list[int], bool, bool]:
        """``(events, removed ids, changed, release_all)``, then start afresh."""
        result = (self._events, self._removed, self._changed, self._release_all)
        self._reset()
        return result

    def handle(self, event_type: int, raw: bytes, *, keep_input: bool = True) -> None:
        """One ``SDL_CONTROLLER*`` event.

        ``keep_input=False`` is for a drain that has no use for input: the input
        is dropped and "release all" is raised, so a lost release cannot stick.
        """
        which = struct.unpack_from("<i", raw, _PAD_WHICH_OFFSET)[0]
        if event_type == SDL_CONTROLLERDEVICEADDED:
            self._add(which)
        elif event_type == SDL_CONTROLLERDEVICEREMOVED:
            self._remove(which)
        elif which in self._pads:
            code = raw[_PAD_CODE_OFFSET]
            if event_type == SDL_CONTROLLERAXISMOTION:
                kind = "axis"
                value = struct.unpack_from("<h", raw, _PAD_VALUE_OFFSET)[0]
                active = abs(value) >= STICK_ENGAGE  # "the player is using this pad"
            elif event_type in (SDL_CONTROLLERBUTTONDOWN, SDL_CONTROLLERBUTTONUP):
                kind = "button"
                value = int(event_type == SDL_CONTROLLERBUTTONDOWN)
                active = bool(value)
            else:
                return
            if active:
                self._last_used = which
            if keep_input:
                self._events.append((kind, which, code, value))
            else:
                self.release_all()

    def release_all(self) -> None:
        """Everything held is void, including input not yet taken."""
        self._events = []
        self._release_all = self.voided = True

    def _add(self, device_index: int) -> None:
        try:
            handle = self._sdl.pad_open(device_index)
        except Exception:  # noqa: BLE001 - a broken pad must not stop the game
            return
        try:
            instance = self._sdl.pad_instance_id(handle)
            if instance < 0 or instance in self._pads:
                # SDL reference-counts opens: give a second one straight back.
                self._sdl.pad_close(handle)
                return
            info = PadInfo(
                instance,
                self._ask(self._sdl.pad_name, handle, "") or "unnamed controller",
                self._ask(self._sdl.pad_layout, handle, "unknown"),
                {True: "yes", False: "no", None: "unknown"}[
                    self._ask(self._sdl.pad_has_rumble, handle, None)
                ],
                self._ask(self._sdl.pad_guid_prefix, handle, ""),
                self._ask(self._sdl.pad_buttons, handle, 0),
            )
        except Exception:  # noqa: BLE001
            self._close(handle)
            return
        self._pads[instance] = (handle, info)
        self._last_used = instance
        self._changed = True
        log.info(
            "controller: name=%s guid=%s buttons=%d layout=%s rumble=%s",
            info.name,
            info.guid or "unknown",
            info.buttons,
            info.layout,
            info.rumble,
        )

    @staticmethod
    def _ask(question: Callable, handle: int, otherwise):
        try:
            return question(handle)
        except Exception:  # noqa: BLE001
            return otherwise

    def _remove(self, instance: int) -> None:
        entry = self._pads.pop(instance, None)
        if entry is None:
            return
        self._close(entry[0])
        log.info("controller removed: name=%s", entry[1].name)
        if self._last_used == instance:
            self._last_used = next(reversed(self._pads), None)
        # Its queued input goes; other pads' input of this poll stays.
        self._events = [event for event in self._events if event[1] != instance]
        self._removed.append(instance)
        self._changed = True
        self._release_all = True

    def _close(self, handle: int) -> None:
        with contextlib.suppress(Exception):
            self._sdl.pad_close(handle)

    def infos(self) -> list[PadInfo]:
        return [info for _handle, info in self._pads.values()]

    def rumble(self, low: int, high: int, ms: int) -> bool:
        """Rumble the pad used last; False without one or without known motors."""
        entry = self._pads.get(self._last_used)
        if entry is None or entry[1].rumble != "yes":
            return False
        try:
            return self._sdl.pad_rumble(
                entry[0], _clamped(low, 0xFFFF), _clamped(high, 0xFFFF), _clamped(ms, 0xFFFFFFFF)
            )
        except Exception:  # noqa: BLE001
            return False

    def stop_rumble(self) -> bool:
        """Stop every pad with motors (the one used last may have changed)."""
        stopped = False
        for handle, info in self._pads.values():
            if info.rumble == "yes":
                with contextlib.suppress(Exception):
                    stopped = self._sdl.pad_rumble(handle, 0, 0, 0) or stopped
        return stopped

    def close(self) -> None:
        for handle, _info in self._pads.values():
            self._close(handle)
        self._pads = {}
        self._last_used = None


def _queued_pads(sdl: _SDL2) -> _PadSet:
    """Open the pads SDL has announced; those connected at the init are queued as ADDED."""
    pads = _PadSet(sdl)
    buf = ctypes.create_string_buffer(_SDL_EVENT_SIZE)
    while sdl.poll_event(ctypes.byref(buf)) != 0:
        event_type = _decode_key_event(buf.raw)[0]
        if event_type in (SDL_CONTROLLERDEVICEADDED, SDL_CONTROLLERDEVICEREMOVED):
            pads.handle(event_type, buf.raw)
    return pads


@contextlib.contextmanager
def open_pads(finder: Callable[[], str | None] = _find_sdl2) -> Iterator[_PadSet]:
    """The controllers, opened without a window (the launcher's vibration test).

    Raises :class:`SDL2MissingError`, :class:`SDL2Error` or ``OSError``.  Like
    :func:`probe_pads` it ends with ``SDL_Quit``: never use it while a window is open.
    """
    sdl = load_sdl2(finder)
    try:
        sdl.init_gamecontroller()
        pads = _queued_pads(sdl)
        try:
            yield pads
        finally:
            pads.close()
    finally:
        with contextlib.suppress(Exception):
            sdl.quit()


def probe_pads(
    finder: Callable[[], str | None] = _find_sdl2,
) -> tuple[list[PadInfo], str | None]:
    """The controllers SDL sees right now, without a window: ``(pads, problem)``.

    ``problem`` says why SDL could not be asked (``None`` when it could).  It
    calls ``SDL_Quit`` when done, so never use it while a :class:`Window` is open.
    """
    try:
        sdl = load_sdl2(finder)
    except SDL2MissingError:
        return [], "SDL2 not installed"
    except Exception as exc:  # noqa: BLE001 - e.g. a library that will not load
        return [], f"SDL2 unusable: {exc}"
    try:
        sdl.init_gamecontroller()
        pads = _queued_pads(sdl)
        found = pads.infos()
        pads.close()
        return found, None
    except Exception as exc:  # noqa: BLE001
        return [], f"SDL2 controller support failed: {exc}"
    finally:
        with contextlib.suppress(Exception):
            sdl.quit()


def _sleep_to(tick_start: float, interval: float) -> None:
    """Sleep until ``interval`` has elapsed since ``tick_start``.

    A fixed 60 Hz pacing that sleeps the *remaining* budget rather than a busy
    spin; when a frame already overran the interval it returns immediately.
    """
    remaining = interval - (time.monotonic() - tick_start)
    if remaining > 0:
        time.sleep(remaining)


def _frame_bytes(frame: object, expected: int) -> bytes:
    """Coerce a frame to exactly ``expected`` bytes of ``B5G6R5`` LE words.

    Accepts ``bytes``/``bytearray`` or any object exposing ``to_bytes()`` (an
    :class:`lomax_modern.engine.Frame` does).  A wrong length is an error, not
    a silently truncated upload.
    """
    if isinstance(frame, (bytes, bytearray)):
        data = bytes(frame)
    else:
        # ``int`` has an unrelated ``to_bytes(length, byteorder)``; guard the
        # plain scalars out so duck-typing never reaches a wrong method.
        if isinstance(frame, (str, int, float, bool)) or frame is None:
            raise TypeError(
                f"frame must be bytes or expose to_bytes(), got {type(frame).__name__}"
            )
        to_bytes = getattr(frame, "to_bytes", None)
        if not callable(to_bytes):
            raise TypeError(
                f"frame must be bytes or expose to_bytes(), got {type(frame).__name__}"
            )
        data = to_bytes()
        if not isinstance(data, (bytes, bytearray)):
            raise TypeError("frame.to_bytes() must return bytes")
        data = bytes(data)
    if len(data) != expected:
        raise ValueError(f"frame is {len(data)} bytes; expected {expected}")
    return data


def _synthetic_frames(source_size: tuple[int, int]) -> Iterator[bytes]:
    """An endless animated test pattern (a sweeping bar), no game data.

    Used only when ``open_window`` is called without a frame source, so the
    standalone ``open_window(size, size)`` check visibly animates and then
    stops on its own.
    """
    width, height = source_size
    count = width * height
    sky = scaler.pack_rgb565(2, 3, 6)  # dark blue
    bar = scaler.pack_rgb565(31, 55, 0)  # bright yellow
    x = 0
    while True:
        pixels = [sky] * count
        bar_cols = min(8, width)
        for row in range(height):
            for col in range(bar_cols):
                px = (x + col) % width
                pixels[row * width + px] = bar
        yield struct.pack("<" + "H" * count, *pixels)
        x = (x + 2) % width


class Window:
    """An open SDL2 window + ``RGB565`` texture, ready to present frames.

    ``Window`` is the push-style building block the ``window`` command (card B)
    drives from ``run_slice``'s ``on_frame`` sink; :func:`open_window` is the
    pull-style convenience wrapper that the headless check exercises directly.
    """

    #: A :class:`lomax_modern.perf.PerfClock` while ``play --perf`` runs.
    perf = None
    #: Only a resizable window reacts to ``SDL_WINDOWEVENT_SIZE_CHANGED``.
    resizable = False
    #: True while the window is in desktop fullscreen (F11 toggles).
    fullscreen = False
    #: Keep the whole-number fit in fullscreen instead of filling the screen.
    integer_scale = False
    #: ``"nearest"`` or ``"sharp"`` (sharp-bilinear via a prescale target).
    filter_mode = "nearest"
    _target: int | None = None
    _target_size: tuple[int, int] | None = None
    #: Scanline overlay (``play --scanlines``): on/off, its texture and size.
    scanlines = False
    _overlay: int | None = None
    _overlay_size: tuple[int, int] | None = None
    _scan_refusal: str | None = None
    #: The last focus event of any poll: ``False`` while another window has the focus.
    focused = True
    #: ``None`` when controllers are unavailable.
    _pads: _PadSet | None = None
    #: Controller input of the last :meth:`poll_input`: ``(kind, instance id,
    #: button or axis, value)``; kind is ``"button"`` (value 1/0) or ``"axis"``.
    #: Apply :attr:`pad_release_all` / :attr:`pads_removed` first, then these.
    pad_events: Sequence[tuple[str, int, int, int]] = ()
    #: Instance ids unplugged (or asleep) since the previous :meth:`poll_input`.
    pads_removed: Sequence[int] = ()
    #: A pad came or went since the previous :meth:`poll_input`.
    pads_changed = False
    #: Release everything held on pads: one was removed or focus was lost.
    pad_release_all = False

    def __init__(
        self,
        source_size: tuple[int, int],
        surface_size: tuple[int, int],
        *,
        title: str = DEFAULT_TITLE,
        finder: Callable[[], str | None] = _find_sdl2,
        resizable: bool = False,
        scale_mode: int | str = "auto",
        fullscreen: bool = False,
        filter_mode: str = "nearest",
        scanlines: bool = False,
        integer_scale: bool = False,
    ) -> None:
        if filter_mode not in ("nearest", "sharp"):
            raise ValueError(f"unknown filter mode: {filter_mode!r}")
        self.filter_mode = filter_mode
        self.scanlines = bool(scanlines)
        self.resizable = resizable
        self.fullscreen = fullscreen
        self.integer_scale = bool(integer_scale)
        self.scale_mode = scale_mode
        self.source_size = (int(source_size[0]), int(source_size[1]))
        self.surface_size = (int(surface_size[0]), int(surface_size[1]))
        self._target: int | None = None
        self._target_size: tuple[int, int] | None = None
        self._overlay: int | None = None
        self._overlay_size: tuple[int, int] | None = None
        self._scan_refusal: str | None = None
        self.layout = plan_layout(self.source_size, self.surface_size)
        if self._smooth():
            self._plan()
        self._sdl = load_sdl2(finder)
        self._byte_count = self.source_size[0] * self.source_size[1] * 2
        self._pixels = ctypes.create_string_buffer(self._byte_count)
        self._event_buf = ctypes.create_string_buffer(_SDL_EVENT_SIZE)
        self._held: set[int] = set()
        self._pad_state = PadState()
        #: ``(event_type, sym, scancode, repeat)`` seen by the last ``poll_input``.
        self.last_key_events: list[tuple[int, int, int, int]] = []
        #: Focus gained (``True``) / lost (``False``) in the last :meth:`poll_input`.
        self.focus_events: list[bool] = []
        #: What the last :meth:`poll_input`'s ``quit`` was: the close button, or a fresh
        #: (not auto-repeated) Esc press.  The map tells them apart (MAP-08).
        self.close_requested = False
        self.esc_pressed = False
        self._title = title
        self._window: int | None = None
        self._renderer: int | None = None
        self._texture: int | None = None
        self._dst_rect: SDL_Rect | None = None
        self._open()

    def _open(self) -> None:
        sdl = self._sdl
        make_dpi_aware()  # before SDL reads any display size
        sdl.init_video()
        try:
            sdl.init_gamecontroller()
            self._pads = _PadSet(sdl)
        except Exception:  # noqa: BLE001 - only disables pads
            self._pads = None
        sdl.set_scale_quality_nearest()
        display = sdl.display_size()
        if self.fullscreen and display:
            target = display
        else:
            target = clamp_to_display(self.surface_size, display)
        if target != self.surface_size:
            self.surface_size = target
            self._plan()
        self._window = sdl.create_window(
            self._title,
            *self.surface_size,
            resizable=self.resizable,
            fullscreen=self.fullscreen,
        )
        self._renderer = sdl.create_renderer(self._window)
        self._texture = sdl.create_texture(
            self._renderer, SDL_PIXELFORMAT_RGB565, *self.source_size
        )
        self._dst_rect = SDL_Rect(
            self.layout.x, self.layout.y, self.layout.width, self.layout.height
        )
        self._sync_target()
        self._sync_overlay()
        self._log_video()

    def _log_video(self) -> None:
        """The run log's ``video:`` and ``controllers:`` lines; never fails the window."""
        try:
            facts = self._sdl.video_facts(self._window, self._renderer)
            log.info(
                "video: sdl=%s pygame-sdl2=not-used driver=%s renderer=%s window=%s surface=%s "
                "source=%dx%d scale_mode=%s scale=%s filter=%s fullscreen=%s vsync=%s refresh=%s",
                facts["sdl"],
                facts["driver"],
                facts["renderer"],
                facts["window"],
                facts["surface"],
                *self.source_size,
                self.scale_mode,
                self.layout.scale,
                self.filter_mode,
                self.fullscreen,
                facts["vsync"],
                facts["refresh"],
            )
        except Exception as exc:  # noqa: BLE001 - facts for the log only
            log.info("video: details unavailable (%s)", exc)
        try:
            log.info("controllers: %d joystick(s) connected", self._sdl.joystick_count())
        except Exception:  # noqa: BLE001
            log.info("controllers: unavailable")

    def _fills(self) -> bool:
        """True when the picture fills the screen at any scale (fullscreen).

        ``--scanlines`` with the nearest filter needs whole-number rows, so it
        keeps the whole-number fit.
        """
        if not self.fullscreen or self.integer_scale:
            return False
        return not (self.scanlines and self.filter_mode == "nearest")

    def _smooth(self) -> bool:
        """True when the layout is fractional (sharp-bilinear)."""
        return self.filter_mode == "sharp" or self._fills()

    def _plan(self) -> None:
        """Set ``layout`` for the current sizes, filter and fullscreen state."""
        if self._smooth():
            self._sharp = plan_sharp_layout(
                self.source_size, self.surface_size, self.scale_mode, fill=self._fills()
            )
            self.layout = self._sharp_as_layout(self._sharp)
        else:
            self.layout = plan_resize_layout(self.source_size, self.surface_size, self.scale_mode)

    @staticmethod
    def _sharp_as_layout(plan: SharpLayout) -> Layout:
        return Layout(
            scale=plan.prescale, x=plan.x, y=plan.y, width=plan.width, height=plan.height
        )

    def _sync_target(self) -> None:
        """Create / resize / destroy the prescale target to match the layout.

        On ``SDL2Error`` falls back to whole-number nearest geometry (one stderr line).
        """
        sdl = self._sdl
        needed = None
        if self._smooth() and self._sharp.linear_pass:
            k = self._sharp.prescale
            needed = (self.source_size[0] * k, self.source_size[1] * k)
        if needed == self._target_size:
            return
        if self._target is not None:
            sdl.destroy_texture(self._target)
            self._target = None
            self._target_size = None
        if needed is None:
            return
        try:
            self._target = sdl.create_texture(
                self._renderer, SDL_PIXELFORMAT_RGB565, *needed, target=True, linear=True
            )
        except SDL2Error as exc:
            what, instead = (
                ("--filter sharp", "nearest")
                if self.filter_mode == "sharp"
                else ("filling the screen", "whole-number scaling")
            )
            print(
                f"play: {what} unavailable on this renderer ({exc}); using {instead}",
                file=sys.stderr,
            )
            self.filter_mode = "nearest"
            self.integer_scale = True
            self._plan()
            self._dst_rect = SDL_Rect(
                self.layout.x, self.layout.y, self.layout.width, self.layout.height
            )
            return
        self._target_size = needed

    def present(self, frame: object) -> None:
        """Upload one ``B5G6R5`` frame and blit it to the letterboxed rect."""
        data = _frame_bytes(frame, self._byte_count)
        ctypes.memmove(self._pixels, data, self._byte_count)
        if self.perf is not None:
            self.perf.lap("convert")
        self._sdl.update_texture(self._texture, self._pixels, self.source_size[0] * 2)
        if self.perf is not None:
            self.perf.lap("upload")
        if self._target is not None:
            self._sdl.set_render_target(self._renderer, self._target)
            self._sdl.render_copy(self._renderer, self._texture, None)
            self._sdl.set_render_target(self._renderer, None)
            self._sdl.render_clear(self._renderer)
            self._sdl.render_copy(self._renderer, self._target, self._dst_rect)
        else:
            self._sdl.render_clear(self._renderer)
            self._sdl.render_copy(self._renderer, self._texture, self._dst_rect)
        if self._overlay is not None:
            self._sdl.render_copy(self._renderer, self._overlay, self._dst_rect)
        self._sdl.render_present(self._renderer)
        if self.perf is not None:
            self.perf.lap("flip")

    def _on_window_event(self, raw: bytes) -> None:
        """Re-fit the layout when a resizable window reports a new size."""
        if not self.resizable or raw[12] != SDL_WINDOWEVENT_SIZE_CHANGED:
            return
        width, height = struct.unpack_from("<ii", raw, _WINDOW_DATA_OFFSET)
        self.surface_size = (width, height)
        self._relayout()

    def _relayout(self) -> None:
        """Re-plan the layout for the current source and surface sizes."""
        self._plan()
        self._dst_rect = SDL_Rect(
            self.layout.x, self.layout.y, self.layout.width, self.layout.height
        )
        self._sync_target()
        self._sync_overlay()

    def set_source_size(self, size: tuple[int, int]) -> None:
        """Switch to a new source frame size (a level narrower than the view).

        Recreates the streaming texture and pixel buffer and re-fits the layout
        to the current surface; the same size is a no-op.
        """
        size = (int(size[0]), int(size[1]))
        if size == self.source_size:
            return
        texture = self._sdl.create_texture(self._renderer, SDL_PIXELFORMAT_RGB565, *size)
        if self._texture is not None:
            self._sdl.destroy_texture(self._texture)
        self._texture = texture
        self.source_size = size
        self._byte_count = size[0] * size[1] * 2
        self._pixels = ctypes.create_string_buffer(self._byte_count)
        # The prescale target and overlay are sized from the old source.
        if self._target is not None:
            self._sdl.destroy_texture(self._target)
            self._target = None
            self._target_size = None
        self._drop_overlay()
        self._relayout()

    def _sync_overlay(self) -> None:
        """Create / resize / destroy the scanline overlay for the final dst rect.

        Never raises: a refused or failed overlay prints one stderr line per
        transition and leaves the picture unchanged.
        """
        if not self.scanlines:
            return
        size = (self.layout.width, self.layout.height)
        reason = scanline_refusal(self.source_size, size)
        if reason is not None:
            self._drop_overlay()
            if reason != self._scan_refusal:
                print(f"play: --scanlines refused at {reason}; overlay off", file=sys.stderr)
            self._scan_refusal = reason
            return
        self._scan_refusal = None
        if self._overlay is not None and self._overlay_size == size:
            return
        self._drop_overlay()
        k = scanline_scale(self.source_size, size)
        sdl = self._sdl
        try:
            overlay = sdl.create_texture(self._renderer, SDL_PIXELFORMAT_ARGB8888, *size)
            self._overlay = overlay
            sdl.set_texture_blend(overlay)
            mask = scanline_mask(size[0], size[1], k or 0)
            sdl.update_texture(overlay, ctypes.create_string_buffer(mask, len(mask)), size[0] * 4)
        except SDL2Error as exc:
            self._drop_overlay()
            self.scanlines = False
            print(f"play: --scanlines unavailable on this renderer ({exc}); overlay off", file=sys.stderr)
            return
        self._overlay_size = size

    def _drop_overlay(self) -> None:
        if self._overlay is not None:
            self._sdl.destroy_texture(self._overlay)
        self._overlay = None
        self._overlay_size = None

    def _toggle_fullscreen(self) -> None:
        self.fullscreen = not self.fullscreen
        self._sdl.set_fullscreen(self._window, self.fullscreen)
        log.info("window: fullscreen=%s", self.fullscreen)
        # A window already at the display size gets no SIZE_CHANGED to re-fit on.
        self._relayout()

    def poll_quit(self) -> bool:
        """True when the window was closed (``SDL_QUIT``) or Esc was pressed."""
        while self._sdl.poll_event(ctypes.byref(self._event_buf)) != 0:
            event_type, key_sym, repeat = _decode_key_event(self._event_buf.raw)
            if event_type == SDL_QUIT or (event_type == SDL_KEYDOWN and key_sym == SDLK_ESCAPE):
                return True
            if event_type == SDL_KEYDOWN and key_sym == SDLK_F11 and not repeat:
                self._toggle_fullscreen()
            if event_type == SDL_WINDOWEVENT:
                self._on_window_event(self._event_buf.raw)
            # An ADDED is delivered once: it must not be lost to this drain.
            self._on_pad_event(event_type, self._event_buf.raw, keep_input=False)
        return False

    def _on_pad_event(self, event_type: int, raw: bytes, *, keep_input: bool = True) -> None:
        if self._pads is None:
            return
        if SDL_CONTROLLERAXISMOTION <= event_type <= SDL_CONTROLLERDEVICEREMOVED:
            self._pads.handle(event_type, raw, keep_input=keep_input)
        elif event_type == SDL_WINDOWEVENT and _FOCUS_EVENTS.get(raw[12]) is False:
            self._pads.release_all()

    def pads(self) -> list[PadInfo]:
        """The controllers open now."""
        return [] if self._pads is None else self._pads.infos()

    def rumble(self, low: int, high: int, ms: int) -> bool:
        """Rumble the pad used last (``low``/``high`` motor, 0..65535); never raises.

        ``False`` when there is no pad, it has no known motors, or SDL refuses.
        """
        try:
            return self._pads is not None and self._pads.rumble(low, high, ms)
        except Exception:  # noqa: BLE001
            return False

    def stop_rumble(self) -> bool:
        """Stop any rumble; never raises.  ``True`` when a pad accepted the stop."""
        try:
            return self._pads is not None and self._pads.stop_rumble()
        except Exception:  # noqa: BLE001
            return False

    def release_pads(self) -> None:
        """Void everything held on pads (a dialog opening), as of the next poll."""
        if self._pads is not None:
            self._pads.release_all()

    def poll_input(self) -> tuple[frozenset[int], frozenset[int], bool]:
        """Drain SDL events for one tick; return ``(held, pressed, quit)``.

        ``held`` is every keycode currently down (carried across polls);
        ``pressed`` is the subset whose ``SDL_KEYDOWN`` landed this tick (key
        repeats filtered out, so a held key never re-edges).  ``quit`` is
        ``True`` when the window was closed (``SDL_QUIT``) or Esc was pressed.
        Each key is in the sets twice: as its keysym and as its
        :func:`~lomax_modern.input.scancode_key`.

        The sets also carry the ids of what the pads hold and pressed
        (:mod:`lomax_modern.pad`).  A pad's Start acts as Esc; its right stick
        click also presses ``P`` (music pause).
        """
        events: list[tuple[int, int, int]] = []
        self.last_key_events = []
        self.focus_events = []
        self.close_requested = self.esc_pressed = False
        quit_ = False
        while self._sdl.poll_event(ctypes.byref(self._event_buf)) != 0:
            event_type, key_sym, repeat = _decode_key_event(self._event_buf.raw)
            if event_type == SDL_QUIT or (
                event_type == SDL_KEYDOWN and key_sym == SDLK_ESCAPE
            ):
                quit_ = True
                self.close_requested = event_type == SDL_QUIT
                self.esc_pressed = event_type == SDL_KEYDOWN and not repeat
                break
            if event_type == SDL_KEYDOWN and key_sym == SDLK_F11 and not repeat:
                self._toggle_fullscreen()
            if event_type == SDL_WINDOWEVENT:
                self._on_window_event(self._event_buf.raw)
                focused = _FOCUS_EVENTS.get(self._event_buf.raw[12])
                if focused is not None:
                    self.focus_events.append(focused)
                    self.focused = focused
            self._on_pad_event(event_type, self._event_buf.raw)
            if event_type in (SDL_KEYDOWN, SDL_KEYUP):
                scancode = _decode_key_scancode(self._event_buf.raw)
                events.append((event_type, key_sym, repeat))
                events.append((event_type, scancode_key(scancode), repeat))
                self.last_key_events.append((event_type, key_sym, scancode, repeat))
        held, pressed = fold_key_events(events, self._held)
        self._held = set(held)
        if self._pads is not None:
            voided = self._pads.voided  # ``take`` resets it
            (
                self.pad_events,
                self.pads_removed,
                self.pads_changed,
                self.pad_release_all,
            ) = self._pads.take()
            if voided:
                self._pad_state.release_all()
            for instance in self.pads_removed:
                self._pad_state.remove(instance)
            pad_pressed = self._pad_state.update(self.pad_events)
            if PAD_R3 in pad_pressed:
                pad_pressed |= {SDLK_p}
            if PAD_START in pad_pressed:
                quit_ = self.esc_pressed = True
            held |= self._pad_state.held
            pressed |= pad_pressed
        return held, pressed, quit_

    def key_name(self, key_sym: int) -> str:
        """SDL's name for a keysym (``""`` when it has none)."""
        return self._sdl.key_name(key_sym)

    def set_title(self, title: str) -> None:
        self._title = title
        if self._window:
            self._sdl.set_window_title(self._window, title)

    def close(self) -> None:
        sdl = self._sdl
        self._drop_overlay()
        if self._target is not None:
            sdl.destroy_texture(self._target)
            self._target = None
            self._target_size = None
        if self._texture is not None:
            sdl.destroy_texture(self._texture)
            self._texture = None
        if self._renderer is not None:
            sdl.destroy_renderer(self._renderer)
            self._renderer = None
        if self._window is not None:
            sdl.destroy_window(self._window)
            self._window = None
        if self._pads is not None:
            self._pads.close()
            self._pads = None
        sdl.quit()

    def __enter__(self) -> "Window":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()


def open_window(
    source_size: tuple[int, int],
    surface_size: tuple[int, int],
    *,
    frames: Iterator[object] | None = None,
    max_frames: int | None = DEFAULT_MAX_FRAMES,
    fps: float = 60.0,
    title: str = DEFAULT_TITLE,
    finder: Callable[[], str | None] = _find_sdl2,
) -> None:
    """Open a window and run the paced present loop until quit or exhaustion.

    ``frames`` is an iterable of ``B5G6R5`` buffers (bytes or ``.to_bytes()``
    objects); when omitted a synthetic animated pattern is shown.  The loop
    stops on a quit event (window close or Esc), when ``frames`` is exhausted,
    or after ``max_frames`` ticks — so it terminates even headless, where no
    input can arrive.  When SDL2 is missing it prints one line and exits 1.
    """
    try:
        window = Window(source_size, surface_size, title=title, finder=finder)
    except SDL2MissingError as exc:
        print(str(exc))
        raise SystemExit(1) from None

    frame_iter = iter(frames) if frames is not None else _synthetic_frames(source_size)
    interval = 1.0 / fps
    tick = 0
    try:
        while max_frames is None or tick < max_frames:
            tick_start = time.monotonic()
            try:
                frame = next(frame_iter)
            except StopIteration:
                break
            window.present(frame)
            if window.poll_quit():
                break
            _sleep_to(tick_start, interval)
            tick += 1
    finally:
        window.close()


def run_selftest(finder: Callable[[], str | None] | None = None) -> list[str]:
    """Open real windows and drive every SDL call ``play`` makes; no game data (FIX-S).

    Four presents (nearest / sharp + scanlines, each at 320x240 and widescreen 426x240),
    one resize relayout, fullscreen on and off, and event polling.  Returns the step
    names in order; any SDL failure raises :class:`SDL2Error`, a native crash kills the
    process.  CI runs it from the built bundle under a real X11 server, where the
    dummy video driver used by the other smoke steps cannot see window-system bugs.
    """

    def find() -> str | None:
        return (finder or _find_sdl2)()

    steps: list[str] = []
    wide = (426, 240)
    for label, mode, scan in (("nearest", "nearest", False), ("sharp+scanlines", "sharp", True)):
        with Window(
            (320, 240),
            (960, 720),  # 3x: an integer fit, so the scanline overlay is really created
            finder=find,
            resizable=True,
            filter_mode=mode,
            scanlines=scan,
        ) as window:
            frames = _synthetic_frames((320, 240))
            window.present(next(frames))
            window.poll_input()
            steps.append(f"{label} 320x240")
            window.set_source_size(wide)
            window.surface_size = (wide[0] * 3, wide[1] * 3)
            window._relayout()
            window.present(next(_synthetic_frames(wide)))
            window.poll_input()
            steps.append(f"{label} widescreen 426x240")
            if mode == "sharp":
                window.surface_size = (1000, 700)  # a non-integer fit: the prescale path
                window._relayout()
                window.present(next(_synthetic_frames(wide)))
                steps.append("resize")
                window._toggle_fullscreen()
                window.poll_input()
                window.present(next(_synthetic_frames(wide)))
                steps.append("fullscreen on")
                window._toggle_fullscreen()
                window.poll_input()
                window.present(next(_synthetic_frames(wide)))
                steps.append("fullscreen off")
    return steps


if __name__ == "__main__":  # pragma: no cover - manual smoke path
    if len(sys.argv) != 3:
        print(f"usage: {sys.argv[0]} <source_w>x<source_h> <surface_w>x<surface_h>")
        raise SystemExit(2)
    src = tuple(int(v) for v in sys.argv[1].lower().split("x"))
    surf = tuple(int(v) for v in sys.argv[2].lower().split("x"))
    open_window(src, surf)
