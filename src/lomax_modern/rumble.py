"""Controller vibration core: patterns, mixer, sinks and the director (roadmap 60 §5, §6).

Presentation only.  It imports no SDL and takes from ``engine`` only the sound ids
and the distance rule.  :class:`RumbleDirector` observes a ``GameState`` once per tick: it
never writes it and never draws from the engine's random generator.  :class:`SdlRumbleSink`
reaches SDL through the rumble methods of :mod:`lomax_modern.sdl_window`, and
:class:`PlayRumble` is what ``play`` hands the engine as its ``sound`` sink: it updates the
director **before** the sound mixer, which clears ``state.sounds``.

Sound id audit: emit callers of every id used by roadmap 60 §5
----------------------------------------------------------------

One meaning, so the id alone is the key: ``OUCH`` (``contact``), ``OHNO`` (``contact``, and the
pit death in ``state``), ``EXPLOS2`` (``ballon``), ``ROCKHITX`` (``boulders``), ``BOUNCE3``
(``contact``, the stomp), ``GRAB1`` (``hook``, both catches), ``AIRSHIP_BLAST`` and
``AIRSHIP_BOMB`` (``airship``), the jingles ``WORLDEND`` (``airship``), ``LEVELEND``
(``finish``) and ``GAMEOVER`` (``contact``, ``state``), ``1UP`` and ``FANFARE``
(``pot_items``), ``HELP2`` and ``DROWN`` (``water``), ``PICKUP4`` (``pot_items``).

Several callers, same row: ``EXPLOS1`` (``barrel``, and the Airship's blown-up ``Obstacle``),
``TREEFALL`` (``trees``, and the Airship's slam).

Ambiguous, so the key is (id, caller kind):

* ``WOOAAH``: ledge teeter (``state``, no rumble), jump pad, Magic box.  The pad and the box
  are read from their launch counters, not from the sound, so the retrigger lock that a
  teeter holds on the id cannot swallow or fake a launch.
* ``TDOREXPL`` (row 8's second id): also the entry puff, the Finish lift and ``lorock``.  Not
  used; the Magic box counter covers row 8.
* ``DIEXPLOS``: ``defeat`` (``lemming.spawn_freed``, with ``YIPPEE`` on the same spot) and
  ``death`` (the hero's burst in ``contact``; no rumble, ``OHNO`` already played).  ``defeat``
  fires at **every** enemy or barrel defeat (helmet, spin, tumble), not only the helmet's.
  How often that is in real play was not measured, so row 21 stays off.
* ``FALL1``: **every** touchdown of the hero, so it does not mean "from height" as §5 assumed.
  The director measures the drop itself (:data:`LANDING_MIN_DROP_PX`).
* ``TUMBLE``: the start of a roll, not a landing.  No rumble.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import NamedTuple, Protocol

from .engine import sound as snd

# -- tuning: every number is here ---------------------------------------------

#: The player's setting -> the multiplier on the table's strengths (§5) [H, question 4].
INTENSITY = {"off": 0.0, "low": 0.4, "medium": 0.7, "high": 1.0}
DEFAULT_INTENSITY = "medium"

#: Envelopes as steps ``(share of the length, level)``; level 0 is a gap between pulses.
#: Steps, not a curve: the sink is called once per step, never once per tick.
FLAT = ((1.0, 1.0),)
FAST_DECAY = ((0.4, 1.0), (0.3, 0.5), (0.3, 0.25))
LINEAR_DECAY = ((0.25, 1.0), (0.25, 0.75), (0.25, 0.5), (0.25, 0.25))
RISE_FALL = ((0.25, 0.5), (0.5, 1.0), (0.25, 0.5))
TWO_PULSES = ((0.4, 1.0), (0.2, 0.0), (0.4, 1.0))
THREE_PULSES = ((0.25, 1.0), (0.125, 0.0), (0.25, 1.0), (0.125, 0.0), (0.25, 1.0))


class Pattern(NamedTuple):
    """One row of §5: ``low`` (heavy) and ``high`` (light) motor, 0..1, and the length."""

    low: float
    high: float
    ms: int
    envelope: tuple[tuple[float, float], ...] = FLAT
    on: bool = True


#: The vibration table (§5).  Tuning is a one-line change here.
PATTERNS: dict[str, Pattern] = {
    "hurt": Pattern(0.50, 0.30, 250, FAST_DECAY),  # 1
    "death": Pattern(0.90, 0.60, 600, LINEAR_DECAY),  # 2
    "barrel_explosion": Pattern(0.80, 0.40, 350),  # 3
    "bomb_explosion": Pattern(0.70, 0.40, 300),  # 4
    "rock_bounce": Pattern(0.45, 0.00, 120),  # 5
    "hard_landing": Pattern(0.40, 0.10, 150),  # 6
    "stomp": Pattern(0.00, 0.30, 60),  # 7
    "magic_box": Pattern(0.60, 0.80, 400, RISE_FALL),  # 8
    "jump_pad": Pattern(0.35, 0.20, 100),  # 9
    "hook_catch": Pattern(0.30, 0.50, 90),  # 10
    "airship_hit": Pattern(0.85, 0.50, 400),  # 11
    "airship_bomb": Pattern(0.40, 0.00, 150),  # 12, also the falling tree
    "world_end": Pattern(0.70, 0.70, 1200, THREE_PULSES),  # 13
    "level_complete": Pattern(0.30, 0.50, 500, TWO_PULSES),  # 14
    "game_over": Pattern(0.60, 0.00, 800, LINEAR_DECAY),  # 15
    "extra_life": Pattern(0.20, 0.50, 250, TWO_PULSES),  # 16
    "bonus_won": Pattern(0.30, 0.50, 500, TWO_PULSES),  # 17
    "time_low": Pattern(0.00, 0.25, 80),  # 18
    "low_air": Pattern(0.25, 0.25, 120),  # 19
    "drowning": Pattern(0.45, 0.00, 200),  # 20
    "enemy_defeat": Pattern(0.00, 0.35, 70, on=False),  # 21
    "weapon_pickup": Pattern(0.00, 0.15, 40, on=False),  # 22
}

#: Ids whose meaning does not depend on the caller (see the audit above).
SOUND_ROWS: dict[int, str] = {
    snd.SND_OUCH: "hurt",
    snd.SND_OHNO: "death",
    snd.SND_EXPLOS1: "barrel_explosion",
    snd.SND_EXPLOSION: "bomb_explosion",
    snd.SND_ROCKHITX: "rock_bounce",
    snd.SND_BOUNCE3: "stomp",
    0x0E: "hook_catch",  # GRAB1 (engine.hook.SND_GRAB1)
    snd.SND_AIRSHIP_BLAST: "airship_hit",
    snd.SND_AIRSHIP_BOMB: "airship_bomb",
    snd.SND_TREEFALL: "airship_bomb",
    snd.SND_JINGLE_WORLDEND: "world_end",
    snd.SND_JINGLE_LEVELEND: "level_complete",
    snd.SND_JINGLE_GAMEOVER: "game_over",
    snd.SND_1UP: "extra_life",
    snd.SND_FANFARE: "extra_life",
    snd.SND_HELP2: "low_air",
    snd.SND_DROWN: "drowning",
    snd.SND_PICKUP4: "weapon_pickup",
}

#: Row 6: a landing rumbles from this drop (apex to floor, px).  A full held jump on flat
#: ground falls 81 px (measured on a synthetic level), so it stays silent [H].
LANDING_MIN_DROP_PX = 96
TIME_LOW_SECONDS = 10  # row 18

MAX_EFFECT_MS = 1200
RATE_WINDOW_MS = 1000
MAX_EFFECTS_PER_WINDOW = 4
DUTY_WINDOW_MS = 10_000
MAX_ON_MS_PER_WINDOW = 4000  # [H]
#: An effect below this power (low + high) may not use the last effect slot of a second nor
#: the last part of the duty budget, so the weakest are dropped first and a hurt still fits.
STRONG_POWER = 0.75
WEAK_MAX_EFFECTS = MAX_EFFECTS_PER_WINDOW - 1
WEAK_MAX_ON_MS = MAX_ON_MS_PER_WINDOW - 1000

TICKS_PER_SECOND = 60


# -- sinks -----------------------------------------------------------------


class RumbleSink(Protocol):
    def rumble(self, low: float, high: float, ms: int) -> bool:
        """Run the motors at ``low``/``high`` (0..1) for ``ms``, replacing what runs.

        ``False`` = there is no rumble (no pad, or a pad without motors).  Must not raise.
        """

    def stop(self) -> None: ...


class NullSink:
    def rumble(self, low: float, high: float, ms: int) -> bool:
        return False

    def stop(self) -> None:
        pass


class RecordingSink:
    """Lists ``(tick, low, high, ms)``; a stop is ``(tick, 0.0, 0.0, 0)``."""

    def __init__(self, clock: Callable[[], int] = lambda: 0, *, available: bool = True) -> None:
        self.clock = clock
        self.available = available
        self.calls: list[tuple[int, float, float, int]] = []

    def rumble(self, low: float, high: float, ms: int) -> bool:
        self.calls.append((self.clock(), low, high, ms))
        return self.available

    def stop(self) -> None:
        self.calls.append((self.clock(), 0.0, 0.0, 0))


class SdlRumbleSink:
    """A :class:`RumbleSink` over ``device.rumble``/``device.stop_rumble`` (0..65535).

    ``device`` is :class:`~lomax_modern.sdl_window.Window` or its open pad set: both send to
    the pad used last and answer ``False`` when it has no motors.
    """

    def __init__(self, device: object) -> None:
        self.device = device

    def rumble(self, low: float, high: float, ms: int) -> bool:
        try:
            return bool(self.device.rumble(round(low * 0xFFFF), round(high * 0xFFFF), ms))
        except Exception:  # noqa: BLE001 - vibration must never end a game
            return False

    def stop(self) -> None:
        try:
            self.device.stop_rumble()
        except Exception:  # noqa: BLE001, S110
            pass


def play_test(sink: RumbleSink, intensity: str, sleep: Callable[[float], None]) -> bool:
    """The Magic-box pattern once, in real time; ``False`` = the sink has no rumble."""
    pattern, scale = PATTERNS["magic_box"], INTENSITY[intensity]
    try:
        for step in envelope_steps(pattern):
            low, high = (power * scale * step.level for power in (pattern.low, pattern.high))
            if not sink.rumble(low, high, step.ms):
                return False
            sleep(step.ms / 1000)
        return True
    finally:
        sink.stop()


# -- mixer -----------------------------------------------------------------


class Step(NamedTuple):
    start: int  # ms from the effect's start
    ms: int
    level: float


def envelope_steps(pattern: Pattern) -> tuple[Step, ...]:
    total = min(pattern.ms, MAX_EFFECT_MS)
    steps, share, start = [], 0.0, 0
    for part, level in pattern.envelope:
        share += part
        end = round(total * share)
        steps.append(Step(start, end - start, level))
        start = end
    return tuple(steps)


class _Effect(NamedTuple):
    start: int  # ms
    low: float  # already scaled by distance, not by the intensity
    high: float
    steps: tuple[Step, ...]

    @property
    def power(self) -> float:
        return self.low + self.high

    @property
    def end(self) -> int:
        return self.start + self.steps[-1].start + self.steps[-1].ms


class Mixer:
    """Strongest wins, nothing stacks or queues, with the rate and duty caps (§5)."""

    def __init__(self) -> None:
        self.active: _Effect | None = None
        self._starts: list[int] = []
        self._on: list[tuple[int, int]] = []  # intervals the motors run
        self._step = -1

    def offer(self, now: int, low: float, high: float, pattern: Pattern) -> bool:
        """Start an effect at ``now`` (ms); ``False`` = dropped."""
        effect = _Effect(now, low, high, envelope_steps(pattern))
        if self.active is not None and now < self.active.end and effect.power < self.active.power:
            return False
        strong = effect.power >= STRONG_POWER
        self._starts = [t for t in self._starts if now - t < RATE_WINDOW_MS]
        if len(self._starts) >= (MAX_EFFECTS_PER_WINDOW if strong else WEAK_MAX_EFFECTS):
            return False
        self._cut(now)
        since = now - DUTY_WINDOW_MS
        self._on = [(a, b) for a, b in self._on if b > since]
        used = sum(b - max(a, since) for a, b in self._on)
        intervals = [(now + s.start, now + s.start + s.ms) for s in effect.steps if s.level > 0]
        budget = MAX_ON_MS_PER_WINDOW if strong else WEAK_MAX_ON_MS
        if used + sum(b - a for a, b in intervals) > budget:
            # Nothing changed for the caller: give the running effect its intervals back.
            self._restore(now)
            return False
        self._starts.append(now)
        self._on += intervals
        self.active, self._step = effect, -1
        return True

    def _cut(self, now: int) -> None:
        """Forget the motor time after ``now``."""
        self._on = [(a, min(b, now)) for a, b in self._on if a < now]

    def _restore(self, now: int) -> None:
        effect = self.active
        if effect is None:
            return
        for step in effect.steps:
            a, b = effect.start + step.start, effect.start + step.start + step.ms
            if step.level > 0 and b > now:
                self._on.append((max(a, now), b))

    def next_change(self, now: int) -> tuple[float, float, int] | None:
        """``(low, high, ms)`` when a new step begins (``(0, 0, 0)`` = a gap), else ``None``."""
        effect = self.active
        if effect is None:
            return None
        if now >= effect.end:
            self.active = None
            return None
        age = now - effect.start
        index = max(i for i, s in enumerate(effect.steps) if s.start <= age)
        if index == self._step:
            return None
        self._step = index
        step = effect.steps[index]
        if step.level == 0:
            return 0.0, 0.0, 0
        return effect.low * step.level, effect.high * step.level, step.ms

    def clear(self, now: int) -> bool:
        """Drop the running effect; ``True`` if the motors may still have been running."""
        running = self.active is not None and now < self.active.end
        self._cut(now)
        self.active = None
        return running


# -- director --------------------------------------------------------------


def _full_depth(state: object, plane: int | None) -> int:
    return snd.DEPTH_FULL


def distance_scale(state, event, depth: int) -> float:
    """0..1 by the rule of ``sound_volume_pan`` (§2.21.g.3); 0 = too far to be heard."""
    if event.x is None or event.y is None:
        return 1.0
    camera = state.camera
    scroll = (camera.cam_x, camera.cam_y) if camera is not None else (0, 0)
    player = state.player
    heard = snd.sound_volume_pan(
        event.id,
        (event.x, event.y),
        depth,
        scroll,
        int(player.x + player.width / 2),
        view_w=state.view_w,
    )
    return 0.0 if heard is None else heard[0] / snd.sound_record(event.id).volume


class RumbleDirector:
    """Turns ticks into at most one sink call each.

    ``update(state)`` once per 60 Hz tick.  The owner reports what the state does not know with
    :meth:`set_blocked` (dialog, map, title, focus, music pause) and :meth:`pad_removed` /
    :meth:`pad_changed`.  ``depth_of(state, plane)`` is the sound mixer's plane depth.
    """

    def __init__(
        self,
        sink: RumbleSink,
        intensity: str = DEFAULT_INTENSITY,
        *,
        depth_of: Callable[[object, int | None], int] = _full_depth,
    ) -> None:
        if intensity not in INTENSITY:
            raise ValueError(f"rumble intensity must be one of {', '.join(INTENSITY)}")
        self.scale = INTENSITY[intensity]
        self.sink: RumbleSink = sink if self.scale else NullSink()
        self.depth_of = depth_of
        self.available = bool(self.scale)
        self.tick = 0
        self.mixer = Mixer()
        self._blocked: set[str] = set()
        self._state: object | None = None
        self._apex: float | None = None
        self._player: object | None = None
        self._pads = self._boxes = self._seconds = 0
        self._bonus_flag = False
        self._bonus_end = ""

    @property
    def _now(self) -> int:
        return self.tick * 1000 // TICKS_PER_SECOND

    def stop(self) -> None:
        """Silence at once; nothing is kept for later."""
        if self.mixer.clear(self._now):
            self.sink.stop()

    def set_blocked(self, reason: str, blocked: bool) -> None:
        if blocked:
            self._blocked.add(reason)
            self.stop()
        else:
            self._blocked.discard(reason)

    def pad_removed(self) -> None:
        self.stop()
        self.available = False

    def pad_changed(self) -> None:
        """A pad arrived or another one is now used: ask it again."""
        self.available = bool(self.scale)

    def update(self, state) -> None:
        self.tick += 1
        rows = self._observe(state)
        if state.paused or self._blocked:
            self.stop()
            return
        if not self.available:
            return
        now = self._now
        wanted = [(PATTERNS[name], scale) for name, scale in rows if PATTERNS[name].on]
        if wanted:
            pattern, scale = max(wanted, key=lambda w: (w[0].low + w[0].high) * w[1])
            if scale > 0:
                self.mixer.offer(now, pattern.low * scale, pattern.high * scale, pattern)
        change = self.mixer.next_change(now)
        if change is None:
            return
        low, high, ms = change
        if ms == 0:
            self.sink.stop()
        elif not self.sink.rumble(low * self.scale, high * self.scale, ms):
            self.available = False
            self.mixer.clear(now)

    # -- observation (reads only) -------------------------------------------

    def _observe(self, state) -> list[tuple[str, float]]:
        """This tick's ``(row, distance scale)`` pairs; also moves the baselines on."""
        first = state is not self._state  # a new level: its counters are no events
        self._state = state
        rows: list[tuple[str, float]] = []

        player = state.player
        fresh = first or player is not self._player  # a respawn makes a new hero: no fall
        self._player = player
        feet = player.y + player.height
        drop = 0.0 if fresh or self._apex is None else feet - self._apex
        held = player.on_ground or player.on_rope or player.in_water or player.hook_active
        if fresh or held or self._apex is None:
            self._apex = feet
        else:
            self._apex = min(self._apex, feet)

        freed = {(e.x, e.y) for e in state.sounds if e.id == snd.SND_YIPPEE}
        for event in state.sounds:
            if event.action != snd.PLAY:
                continue
            if event.id == snd.SND_FALL1:
                name = "hard_landing" if drop >= LANDING_MIN_DROP_PX else None
            elif event.id == snd.SND_DIEXPLOS:
                name = "enemy_defeat" if (event.x, event.y) in freed else None
            else:
                name = SOUND_ROWS.get(event.id)
            if name is not None:
                depth = self.depth_of(state, event.plane)
                rows.append((name, distance_scale(state, event, depth)))

        entities = state.entities
        pads = sum(p.launches for p in entities.jumppads)
        boxes = sum(b.launches for b in entities.magic_boxes)
        left = min((t.ticks for t in entities.timers if t.ticks > 0), default=0)
        seconds = -(-left // TICKS_PER_SECOND)
        if not first:
            if pads > self._pads:
                rows.append(("jump_pad", 1.0))
            if boxes > self._boxes:
                rows.append(("magic_box", 1.0))
            if 0 < seconds < self._seconds and seconds <= TIME_LOW_SECONDS:
                rows.append(("time_low", 1.0))
            if state.bonus_flag and not self._bonus_flag:
                rows.append(("extra_life", 1.0))  # a bonus level was earned
            if state.bonus_end == "lift" and self._bonus_end != "lift":
                rows.append(("bonus_won", 1.0))
        self._pads, self._boxes, self._seconds = pads, boxes, seconds
        self._bonus_flag, self._bonus_end = state.bonus_flag, state.bonus_end
        return rows


# -- play ------------------------------------------------------------------

NO_RUMBLE_LINE = "rumble: this controller reports no vibration; playing without it"


class PlayRumble:
    """``play``'s wiring: the director beside the sound mixer, and what the loop tells it.

    ``update(state)`` is the engine's once-per-tick sound call; ``sound`` is the real mixer or
    ``None``.  :meth:`polled` runs after every level tick's ``poll_input``.  Levels are the
    only callers of either, so the title, the map and their dialogs never vibrate.
    """

    def __init__(
        self,
        window: object,
        intensity: str,
        *,
        sound: object = None,
        music: object = None,
        depth_of: Callable[[object, int | None], int] = _full_depth,
        info: Callable[[str], None] = print,
    ) -> None:
        self.window = window
        self.sound = sound
        self.music = music
        self.info = info
        self.director = RumbleDirector(SdlRumbleSink(window), intensity, depth_of=depth_of)
        self._told = False

    def update(self, state) -> None:
        self.director.update(state)  # first: the mixer consumes state.sounds
        if self.sound is not None:
            self.sound.update(state)

    def polled(self) -> None:
        """Take over what the last poll saw: hot-plug, focus and the music pause."""
        window, director = self.window, self.director
        if getattr(window, "pads_removed", ()):
            director.pad_removed()  # silence first; another pad is asked afresh below
        # A button or stick can make another pad the one used last, motors or not.
        if getattr(window, "pads_changed", False) or getattr(window, "pad_events", ()):
            director.pad_changed()
        director.set_blocked("focus", not getattr(window, "focused", True))
        director.set_blocked("pause", getattr(self.music, "paused", False))
        if not self._told:
            pads = getattr(window, "pads", list)()
            if pads and all(pad.rumble != "yes" for pad in pads):
                self._told = True
                self.info(NO_RUMBLE_LINE)

    def set_dialog(self, open_: bool) -> None:
        self.director.set_blocked("dialog", open_)

    def resume(self) -> None:
        """A level starts or a question closed: other screens' polls may have moved the pads."""
        self.set_dialog(False)
        self.director.pad_changed()

    def stop(self) -> None:
        self.director.stop()
