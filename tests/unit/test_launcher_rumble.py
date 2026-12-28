"""CTL-C4: the launcher's "Vibration" setting and its "Test vibration" action.

The core only, so no tkinter.  The button's SDL side runs over the fake library of
``test_controller``: no SDL, no device.
"""

from __future__ import annotations

import pytest
from test_controller import _Device, _FakeLib, _wrapper

from lomax_modern import cli, config, sdl_window
from lomax_modern.launcher import core


def test_the_default_is_medium_and_is_not_written() -> None:
    settings = core.LauncherSettings(game_dir="/g")
    assert settings.rumble == "medium"
    assert "rumble" not in settings.to_mapping()
    assert "--rumble" not in core.play_argv(settings, frozen=False)


@pytest.mark.parametrize("value", ["off", "low", "high"])
def test_the_choice_is_passed_and_saved(value, tmp_path) -> None:
    settings = core.LauncherSettings(game_dir="/g", rumble=value)
    argv = core.play_argv(settings, frozen=False, executable="PY")
    assert argv[argv.index("--rumble") + 1] == value
    assert cli.build_parser().parse_args(argv[3:]).rumble == value

    path = tmp_path / "config.json"
    core.save_launcher(path, settings)
    assert core.load_launcher(path).rumble == value
    assert config.load_config(path)  # the shared file stays valid, no version change


def test_the_authentic_profile_passes_no_rumble() -> None:
    settings = core.LauncherSettings(game_dir="/g", rumble="high", modern=False)
    assert "--rumble" not in core.play_argv(settings, frozen=False)


@pytest.mark.parametrize("bad", ["loud", 1, None])
def test_an_invalid_stored_value_is_refused(bad) -> None:
    with pytest.raises(core.ConfigError, match="rumble"):
        core.LauncherSettings.from_mapping({"rumble": bad})


def _test(monkeypatch, lib, intensity="high"):
    monkeypatch.setattr(sdl_window, "load_sdl2", lambda finder=None: _wrapper(lib))
    slept: list[float] = []
    return core.test_vibration(intensity, sleep=slept.append), slept


def _plugged(motors: bool = True) -> _FakeLib:
    lib = _FakeLib()
    lib.plug(_Device(7, rumble=int(motors)), 0)
    return lib


def test_the_button_plays_the_magic_box_pattern_and_cleans_up(monkeypatch) -> None:
    lib = _plugged()
    message, slept = _test(monkeypatch, lib)
    assert message == "Vibration test sent."
    # 0.60 / 0.80, 400 ms, rising then falling; then the stop
    assert [call[1:] for call in lib.rumbles] == [
        (19660, 26214, 100),
        (39321, 52428, 200),
        (19660, 26214, 100),
        (0, 0, 0),
    ]
    assert slept == [0.1, 0.2, 0.1]
    assert lib.closed == lib.opened and lib.quits == 1


def test_the_button_with_a_pad_that_reports_no_vibration(monkeypatch) -> None:
    lib = _plugged(motors=False)
    message, _ = _test(monkeypatch, lib)
    assert "this controller reports no vibration" in message
    assert lib.rumbles == [] and lib.quits == 1


def test_the_button_without_a_controller(monkeypatch) -> None:
    lib = _FakeLib()
    assert _test(monkeypatch, lib)[0] == "No controller found."
    assert lib.quits == 1


def test_the_button_with_vibration_off_asks_nothing(monkeypatch) -> None:
    lib = _plugged()
    assert _test(monkeypatch, lib, "off")[0] == "Vibration is off."
    assert lib.inits == [] and lib.rumbles == []


def test_the_button_without_sdl2_or_with_a_broken_one(monkeypatch) -> None:
    monkeypatch.setattr(sdl_window, "_find_sdl2", lambda: None)

    def missing():
        raise sdl_window.SDL2MissingError("no")

    assert core.test_vibration("low", opener=missing) == (
        "Cannot test vibration: SDL2 is not installed."
    )
    broken = _FakeLib(init_rc=-1)
    assert _test(monkeypatch, broken)[0].startswith("Cannot test vibration: ")
