"""CTL-C3: the rumble core (roadmap 60 §5, §6).  Synthetic events and levels only."""

from __future__ import annotations

import ast
import hashlib
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from lomax_modern import rumble
from lomax_modern.engine import Input, run_slice
from lomax_modern.engine import sound as snd
from lomax_modern.engine.sound import SoundEvent
from lomax_modern.engine.state import capture
from lomax_modern.rumble import (
    INTENSITY,
    PATTERNS,
    NullSink,
    RecordingSink,
    RumbleDirector,
)

SRC = Path(rumble.__file__).resolve().parents[1]


def _state(**over):
    player = SimpleNamespace(
        x=150.0, y=100.0, width=14, height=30, on_ground=True, on_rope=False,
        in_water=False, hook_active=False,
    )
    entities = SimpleNamespace(jumppads=[], magic_boxes=[], timers=[])
    state = SimpleNamespace(
        player=player, entities=entities, sounds=[], camera=None, view_w=320,
        paused=False, bonus_flag=False, bonus_end="",
    )
    for name, value in over.items():
        setattr(state, name, value)
    return state


def _event(sound_id, xy=None, action=snd.PLAY):
    x, y = xy if xy else (None, None)
    return SoundEvent(0, sound_id, x, y, None if x is None else 0, action=action)


class Rig:
    def __init__(self, intensity="high", **over):
        self.sink = RecordingSink(lambda: self.director.tick, **over)
        self.director = RumbleDirector(self.sink, intensity)
        self.state = _state()

    def tick(self, *events):
        self.state.sounds = list(events)
        self.director.update(self.state)

    def run(self, ticks):
        for _ in range(ticks):
            self.tick()

    @property
    def calls(self):
        return self.sink.calls


# -- the table -------------------------------------------------------------

#: §5 as written in the roadmap: row -> (low, high, total ms).
ROADMAP = {
    "hurt": (0.50, 0.30, 250),
    "death": (0.90, 0.60, 600),
    "barrel_explosion": (0.80, 0.40, 350),
    "bomb_explosion": (0.70, 0.40, 300),
    "rock_bounce": (0.45, 0.00, 120),
    "hard_landing": (0.40, 0.10, 150),
    "stomp": (0.00, 0.30, 60),
    "magic_box": (0.60, 0.80, 400),
    "jump_pad": (0.35, 0.20, 100),
    "hook_catch": (0.30, 0.50, 90),
    "airship_hit": (0.85, 0.50, 400),
    "airship_bomb": (0.40, 0.00, 150),
    "world_end": (0.70, 0.70, 1200),
    "level_complete": (0.30, 0.50, 500),
    "game_over": (0.60, 0.00, 800),
    "extra_life": (0.20, 0.50, 250),
    "bonus_won": (0.30, 0.50, 500),
    "time_low": (0.00, 0.25, 80),
    "low_air": (0.25, 0.25, 120),
    "drowning": (0.45, 0.00, 200),
}
OFF_ROWS = {"enemy_defeat", "weapon_pickup"}


def test_table_is_the_roadmap_table() -> None:
    assert {n for n, p in PATTERNS.items() if p.on} == set(ROADMAP)
    assert {n for n, p in PATTERNS.items() if not p.on} == OFF_ROWS
    for name, row in ROADMAP.items():
        p = PATTERNS[name]
        assert (p.low, p.high, p.ms) == row, name
        assert sum(s.ms for s in rumble.envelope_steps(p)) == p.ms <= 1200, name
    assert INTENSITY == {"off": 0.0, "low": 0.4, "medium": 0.7, "high": 1.0}


def _jump_pad(rig):
    pad = SimpleNamespace(launches=0)
    rig.state.entities.jumppads = [pad]
    rig.tick()
    pad.launches = 1
    rig.tick(_event(snd.SND_WOOAAH, (157, 130)))


def _magic_box(rig):
    box = SimpleNamespace(launches=0)
    rig.state.entities.magic_boxes = [box]
    rig.tick()
    box.launches = 1
    rig.tick(_event(snd.SND_WOOAAH, (157, 130)), _event(snd.SND_TDOREXPL, (157, 130)))


def _landing(rig, drop=rumble.LANDING_MIN_DROP_PX):
    player = rig.state.player
    player.y, player.on_ground = 100.0, True
    rig.tick()
    player.on_ground = False
    for y in (80.0, 100.0 - 20, 60.0 + drop / 2):
        player.y = y
        rig.tick()
    player.y, player.on_ground = 80.0 + drop, True
    rig.tick(_event(snd.SND_FALL1, (157, 130)))


def _time_low(rig):
    timer = SimpleNamespace(ticks=10 * 60 + 1)
    rig.state.entities.timers = [timer]
    rig.tick()
    timer.ticks -= 1
    rig.tick()


def _bonus_earned(rig):
    rig.tick()
    rig.state.bonus_flag = True
    rig.tick()


def _bonus_won(rig):
    rig.tick()
    rig.state.bonus_end = "lift"
    rig.tick()


def _sound(sound_id):
    return lambda rig: rig.tick(_event(sound_id))


TRIGGERS = {
    "hurt": _sound(snd.SND_OUCH),
    "death": _sound(snd.SND_OHNO),
    "barrel_explosion": _sound(snd.SND_EXPLOS1),
    "bomb_explosion": _sound(snd.SND_EXPLOSION),
    "rock_bounce": _sound(snd.SND_ROCKHITX),
    "hard_landing": _landing,
    "stomp": _sound(snd.SND_BOUNCE3),
    "magic_box": _magic_box,
    "jump_pad": _jump_pad,
    "hook_catch": _sound(0x0E),
    "airship_hit": _sound(snd.SND_AIRSHIP_BLAST),
    "airship_bomb": _sound(snd.SND_AIRSHIP_BOMB),
    "world_end": _sound(snd.SND_JINGLE_WORLDEND),
    "level_complete": _sound(snd.SND_JINGLE_LEVELEND),
    "game_over": _sound(snd.SND_JINGLE_GAMEOVER),
    "extra_life": _sound(snd.SND_1UP),
    "bonus_won": _bonus_won,
    "time_low": _time_low,
    "low_air": _sound(snd.SND_HELP2),
    "drowning": _sound(snd.SND_DROWN),
}


def test_every_on_row_has_a_trigger() -> None:
    assert set(TRIGGERS) == set(ROADMAP)


@pytest.mark.parametrize("name", sorted(TRIGGERS))
@pytest.mark.parametrize("intensity", ["low", "medium", "high"])
def test_on_row_produces_its_strength_times_intensity(name, intensity) -> None:
    rig = Rig(intensity)
    TRIGGERS[name](rig)
    start = rig.director.tick
    rig.run(90)
    low, high, _ms = ROADMAP[name]
    k = INTENSITY[intensity]
    steps = rumble.envelope_steps(PATTERNS[name])
    expected = [
        (low * k * s.level, high * k * s.level, s.ms if s.level else 0) for s in steps
    ]
    assert [c[1:] for c in rig.calls] == [pytest.approx(e) for e in expected]
    assert rig.calls[0][0] == start  # the same tick as the event
    assert max(c[1] for c in rig.calls) == pytest.approx(low * k)
    assert max(c[2] for c in rig.calls) == pytest.approx(high * k)
    # one call per step, at the step's time
    for call, step in zip(rig.calls, steps):
        assert abs((call[0] - start) * 1000 / 60 - step.start) <= 1000 / 60 + 1


def test_other_extra_life_sources() -> None:
    for act in (_sound(snd.SND_FANFARE), _bonus_earned):
        rig = Rig()
        act(rig)
        assert rig.calls[0][1:] == (0.20, 0.50, 100)


@pytest.mark.parametrize(
    "events",
    [
        [_event(snd.SND_PICKUP4)],  # row 22
        [_event(snd.SND_DIEXPLOS, (157, 130)), _event(snd.SND_YIPPEE, (157, 130))],  # row 21
        [_event(snd.SND_DIEXPLOS, (157, 130))],  # the hero's death burst
        [_event(snd.SND_THROW1)],  # rows 23, 24
        [_event(snd.SND_HELMHIT1)],
        [_event(snd.SND_SPIN02)],
        [_event(snd.SND_COINS)],
        [_event(snd.SND_HUP)],
        [_event(snd.SND_SPLASH3)],
        [_event(snd.SND_TUMBLE)],  # the start of a roll, not a landing
        [_event(snd.SND_WOOAAH)],  # the ledge teeter: no launch counter moved
        [_event(snd.SND_TDOREXPL)],  # a puff, a lift, a lorock
        [_event(snd.SND_OUCH, action=snd.STOP_LOOP)],
    ],
)
def test_off_rows_and_other_callers_are_silent(events) -> None:
    rig = Rig()
    rig.tick()
    rig.tick(*events)
    rig.run(30)
    assert rig.calls == []


def test_defeat_row_is_one_line_from_on(monkeypatch) -> None:
    monkeypatch.setitem(PATTERNS, "enemy_defeat", PATTERNS["enemy_defeat"]._replace(on=True))
    rig = Rig()
    rig.tick(_event(snd.SND_DIEXPLOS, (157, 130)))  # death burst: still nothing
    assert rig.calls == []
    rig.tick(_event(snd.SND_DIEXPLOS, (157, 130)), _event(snd.SND_YIPPEE, (157, 130)))
    assert rig.calls[0][1:] == (0.0, 0.35, 70)


@pytest.mark.parametrize("drop", [20, 81, rumble.LANDING_MIN_DROP_PX - 1])
def test_a_landing_from_no_height_is_silent(drop) -> None:
    rig = Rig()
    _landing(rig, drop)
    assert rig.calls == []


@pytest.mark.parametrize("held", ["on_rope", "in_water", "hook_active"])
def test_a_rope_water_or_hook_resets_the_fall_height(held) -> None:
    rig = Rig()
    player = rig.state.player
    rig.tick()
    player.on_ground, player.y = False, 0.0
    rig.tick()
    setattr(player, held, True)
    player.y = 180.0
    rig.tick()
    setattr(player, held, False)
    player.y, player.on_ground = 200.0, True
    rig.tick(_event(snd.SND_FALL1))
    assert rig.calls == []


def test_a_respawn_in_mid_air_is_not_a_fall() -> None:
    rig = Rig()
    rig.state.player.on_ground, rig.state.player.y = False, 0.0
    rig.tick()
    rig.state.player = _state().player  # the rebuild's new hero, far below the old one
    rig.state.player.y, rig.state.player.on_ground = 500.0, True
    rig.tick(_event(snd.SND_FALL1))
    assert rig.calls == []


def test_time_low_pulses_once_a_second_for_ten_seconds() -> None:
    rig = Rig()
    timer = SimpleNamespace(ticks=13 * 60)
    rig.state.entities.timers = [timer]
    while timer.ticks > 0:
        rig.tick()
        timer.ticks -= 1
    rig.run(60)
    assert [c[1:] for c in rig.calls] == [(0.0, 0.25, 80)] * 10
    gaps = {b[0] - a[0] for a, b in zip(rig.calls, rig.calls[1:])}
    assert gaps == {60}


def test_a_new_level_state_is_no_event() -> None:
    rig = Rig()
    rig.tick()
    rig.state = _state(bonus_flag=True, bonus_end="lift")
    rig.state.entities.jumppads = [SimpleNamespace(launches=3)]
    rig.run(5)
    assert rig.calls == []


# -- distance ----------------------------------------------------------------


def test_positional_event_follows_the_sound_distance_rule() -> None:
    far = Rig()
    far.tick(_event(snd.SND_EXPLOS1, (3000, 120)))
    assert far.calls == []
    half = Rig()
    half.tick(_event(snd.SND_EXPLOS1, (320, 120)))  # inside the fall-off
    heard = snd.sound_volume_pan(snd.SND_EXPLOS1, (320, 120), hero_x=157)
    assert heard is not None
    scale = heard[0] / snd.sound_record(snd.SND_EXPLOS1).volume
    assert 0 < scale < 1
    assert half.calls[0][1:] == pytest.approx((0.80 * scale, 0.40 * scale, 350))


def test_the_camera_scroll_brings_a_far_event_near() -> None:
    rig = Rig()
    rig.state.camera = SimpleNamespace(cam_x=2840, cam_y=0)
    rig.tick(_event(snd.SND_EXPLOS1, (3000, 120)))
    assert rig.calls[0][1:] == (0.80, 0.40, 350)


def test_a_back_plane_is_silent() -> None:
    sink = RecordingSink()
    director = RumbleDirector(sink, "high", depth_of=lambda state, plane: 0)
    director.update(_state(sounds=[_event(snd.SND_EXPLOS1, (157, 130))]))
    assert sink.calls == []


# -- the mixer ----------------------------------------------------------------


def test_strongest_wins_and_nothing_queues() -> None:
    rig = Rig()
    rig.tick(_event(snd.SND_ROCKHITX), _event(snd.SND_OHNO), _event(snd.SND_OUCH))
    assert [c[1:3] for c in rig.calls] == [(0.90, 0.60)]  # one call, the strongest
    rig.tick(_event(snd.SND_OUCH))  # weaker than the running death: dropped
    rig.run(60)
    assert [c[1] for c in rig.calls] == pytest.approx([0.9, 0.675, 0.45, 0.225])


def test_stronger_and_equal_power_replace() -> None:
    rig = Rig()
    rig.tick(_event(snd.SND_EXPLOSION))
    rig.tick(_event(snd.SND_EXPLOS1))  # stronger
    rig.tick(_event(snd.SND_EXPLOS1))  # equal
    assert [c[1] for c in rig.calls] == [0.70, 0.80, 0.80]
    assert len(rig.calls) == 3


def _starts_per_second(calls):
    ticks = [c[0] for c in calls]
    return max(sum(t <= u < t + 60 for u in ticks) for t in ticks)


def test_cap_of_four_effects_a_second_holds_and_keeps_a_slot_for_the_strong() -> None:
    rig = Rig()
    for _ in range(12):
        rig.tick(_event(snd.SND_ROCKHITX))
        rig.run(4)
    assert len(rig.calls) == 3  # weak: the fourth slot is not theirs
    rig.tick(_event(snd.SND_OUCH))
    assert rig.calls[-1][1] == 0.50
    rig = Rig()
    for _ in range(30):
        rig.tick(_event(snd.SND_EXPLOS1))  # flat and strong: one call per effect
    assert len(rig.calls) == 4
    assert _starts_per_second(rig.calls) == 4
    rig.run(40)
    rig.tick(_event(snd.SND_EXPLOS1))
    assert len(rig.calls) == 5  # the window moved on


def _on_time(calls, ticks):
    """Motor time per tick from the recorded calls (a new call replaces the running one)."""
    on = [False] * (ticks * 1000 // 60 + 2000)
    for tick, low, high, ms in calls:
        now = tick * 1000 // 60
        on[now:] = [False] * (len(on) - now)
        if low or high:
            on[now : now + ms] = [True] * len(on[now : now + ms])
    return on


@pytest.mark.parametrize("sound_id", [snd.SND_EXPLOS1, snd.SND_ROCKHITX, snd.SND_OHNO])
def test_duty_bound_holds_on_a_long_burst(sound_id) -> None:
    rig = Rig()
    ticks = 40 * 60
    for t in range(ticks):
        rig.tick(*([_event(sound_id)] if t % 16 == 0 else []))
    on = _on_time(rig.calls, ticks)
    worst = max(sum(on[a : a + 10_000]) for a in range(0, len(on), 100))
    assert worst <= rumble.MAX_ON_MS_PER_WINDOW
    assert sum(on) > rumble.WEAK_MAX_ON_MS  # not silent altogether
    assert rig.calls[-1][0] > ticks - 12 * 60  # and it comes back


def test_the_duty_budget_keeps_room_for_a_strong_effect() -> None:
    rig = Rig()
    for _ in range(40):
        rig.tick(_event(snd.SND_DROWN))  # weak (0.45), 200 ms
        rig.run(20)
    before = len(rig.calls)
    rig.tick(_event(snd.SND_OHNO))
    assert len(rig.calls) == before + 1


# -- stop, pause, no rumble, off ------------------------------------------------


@pytest.mark.parametrize("reason", ["dialog", "focus", "pause", "title", "map"])
def test_blocking_stops_once_and_queues_nothing(reason) -> None:
    rig = Rig()
    rig.tick(_event(snd.SND_OHNO))
    rig.director.set_blocked(reason, True)
    rig.director.set_blocked(reason, True)
    rig.tick(_event(snd.SND_OHNO))
    rig.run(10)
    rig.director.set_blocked(reason, False)
    rig.run(60)
    assert [c[1:] for c in rig.calls] == [(0.90, 0.60, 150), (0.0, 0.0, 0)]


def test_two_reasons_both_have_to_clear() -> None:
    rig = Rig()
    rig.director.set_blocked("focus", True)
    rig.director.set_blocked("dialog", True)
    rig.director.set_blocked("focus", False)
    rig.tick(_event(snd.SND_OHNO))
    assert rig.calls == []


def test_a_paused_state_stops_and_keeps_its_changes_quiet() -> None:
    rig = Rig()
    pad = SimpleNamespace(launches=0)
    rig.state.entities.jumppads = [pad]
    rig.tick(_event(snd.SND_OHNO))
    rig.state.paused = True
    pad.launches = 1
    rig.tick()
    rig.tick()
    rig.state.paused = False
    rig.run(60)
    assert [c[1:] for c in rig.calls] == [(0.90, 0.60, 150), (0.0, 0.0, 0)]


def test_pad_removed_stops_and_stays_silent_until_a_pad_is_back() -> None:
    rig = Rig()
    rig.tick(_event(snd.SND_OHNO))
    rig.director.pad_removed()
    rig.tick(_event(snd.SND_OHNO))
    assert len(rig.calls) == 2 and rig.calls[-1][3] == 0
    rig.director.pad_changed()
    rig.tick(_event(snd.SND_OHNO))
    assert len(rig.calls) == 3


def test_no_rumble_is_a_normal_state() -> None:
    rig = Rig(available=False)
    rig.tick(_event(snd.SND_OHNO))
    for _ in range(10):
        rig.tick(_event(snd.SND_OHNO))
        rig.run(30)
    rig.director.stop()
    assert len(rig.calls) == 1  # asked once, never again
    rig.sink.available = True
    rig.director.pad_changed()
    rig.tick(_event(snd.SND_OHNO))
    assert len(rig.calls) == 2


def test_intensity_off_uses_the_null_sink_and_makes_no_call() -> None:
    rig = Rig("off")
    assert isinstance(rig.director.sink, NullSink)
    rig.tick(_event(snd.SND_OHNO))
    rig.director.set_blocked("dialog", True)
    rig.director.pad_removed()
    rig.director.pad_changed()
    rig.director.set_blocked("dialog", False)
    rig.tick(_event(snd.SND_OHNO))
    assert rig.calls == []


def test_an_unknown_intensity_is_refused() -> None:
    with pytest.raises(ValueError, match="off, low, medium, high"):
        RumbleDirector(NullSink(), "loud")


def test_the_default_intensity_is_medium() -> None:
    assert RumbleDirector(NullSink()).scale == 0.7


# -- the same game with and without -----------------------------------------


class _Tap:
    """``run_slice``'s ``sound``: the director (or nothing), and the state seen last."""

    def __init__(self, director=None) -> None:
        self.director, self.state = director, None

    def update(self, state) -> None:
        if self.director is not None:
            self.director.update(state)
        self.state = state


def _script(tick, state):
    # Walk, jump now and then, throw the helmet: hero sounds on a flat synthetic level.
    return Input(right=tick % 200 < 90, left=tick % 200 > 140, jump=tick % 70 < 30,
                 throw=tick % 110 == 5)


def test_same_sound_lines_and_final_state_with_rumble_off_and_on(tmp_path) -> None:
    from tests.unit.test_jump_physics import _world_bytes

    rows = 30  # tall: the hero starts high, so the first touchdown is from height
    grid = [[0] * 40 for _ in range(rows)]
    grid[rows - 1] = [1] * 40
    world = tmp_path / "RUMBLE.WLD"
    world.write_bytes(_world_bytes(40, rows, grid))

    def play(director):
        tap = _Tap(director)
        report, _frame = run_slice(
            tmp_path, world_path=world, max_ticks=600, script=_script, sound=tap,
            start_helmet=True,
        )
        lines = [line for line in str(report).splitlines() if "sound:" in line]
        digest = hashlib.sha256(repr(capture(tap.state)).encode()).hexdigest()
        return lines, digest, str(report)

    off_sink, on_sink = RecordingSink(), RecordingSink()
    off = play(RumbleDirector(off_sink, "off"))
    on = play(RumbleDirector(on_sink, "high"))
    none = play(None)
    assert off == on == none
    assert off[0], "the script must make sounds"
    assert off_sink.calls == []
    assert on_sink.calls, "the run must rumble, or the comparison says nothing"


# -- imports ---------------------------------------------------------------------


def test_importing_the_module_loads_no_sdl_code() -> None:
    code = (
        "import sys, lomax_modern.rumble\n"
        "bad = [m for m in sys.modules if 'sdl' in m.lower()\n"
        "       or m in ('lomax_modern.audio', 'lomax_modern.music', 'pygame')]\n"
        "sys.exit(','.join(bad) if bad else 0)\n"
    )
    done = subprocess.run(
        [sys.executable, "-c", code],
        check=False,
        env={"PYTHONPATH": str(SRC)},
        capture_output=True,
        text=True,
    )
    assert done.returncode == 0, done.stderr


def test_the_module_takes_only_the_sound_module_from_the_engine() -> None:
    tree = ast.parse(Path(rumble.__file__).read_text(encoding="utf-8"))
    found = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            found += [f"{'.' * node.level}{node.module}:{a.name}" for a in node.names]
        elif isinstance(node, ast.Import):
            found += [a.name for a in node.names]
    assert sorted(found) == [
        ".engine:sound",
        "__future__:annotations",
        "collections.abc:Callable",
        "typing:NamedTuple",
        "typing:Protocol",
    ]
