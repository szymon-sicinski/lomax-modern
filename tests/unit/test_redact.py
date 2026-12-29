"""L2: the privacy filter of the run log (61 §2.6).  Synthetic names and paths only."""

from __future__ import annotations

import logging
import platform
import socket
import threading
from pathlib import Path

import pytest

from lomax_modern import cli, redact, runlog
from tests.fixtures.install import build_install

WINDOWS = {
    "USERPROFILE": r"C:\Users\Zelda Quux",
    "LOCALAPPDATA": r"D:\Profiles\Zelda Quux\AppData\Local",
    "USERNAME": "Zelda Quux",
    "COMPUTERNAME": "QUUXBOX",
}
POSIX = {"HOME": "/home/zquux", "USER": "zquux", "HOSTNAME": "quuxbox.lan.example"}
HEX = "0123456789abcdef" * 2
B64 = "q9Zr2LmX0aVb7TnK4pWc8YdF1sHj6GuE3iOo"
PAT = "github_pat_" + "11ABCDE_fake0fake0"


@pytest.fixture(autouse=True)
def _no_real_identity(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(redact.getpass, "getuser", lambda: "")
    monkeypatch.setattr(socket, "gethostname", lambda: "")
    monkeypatch.setattr(platform, "node", lambda: "")
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: cls("/")))


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        (r"C:\Users\Zelda Quux\save.json", r"~\save.json"),
        ("c:/users/zelda quux/save.json", "~/save.json"),
        (r"[Errno 2] 'C:\\Users\\Zelda Quux\\x'", r"[Errno 2] '~\\x'"),
        (r"d:\profiles\zelda quux\appdata\local\lomax", r"%LOCALAPPDATA%\lomax"),
        (r"E:\backup\ZELDA QUUX.old", r"E:\backup\<user>.old"),
        (r"C:\Users\ZeldaQ~1\x", "C:\\Users\\<user>\\x"),
        (r"\\quuxbox\share", r"\\<host>\share"),
        ("by zelda quux on QuuxBox", "by <user> on <host>"),
    ],
)
def test_windows_forms(text: str, expected: str) -> None:
    assert redact.Redactor(WINDOWS)(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("/home/zquux/.config/x.json", "~/.config/x.json"),
        ("open '/home/zquux'.", "open '~'."),
        ("/home/zquux2/a", "/home/<user>2/a"),
        ("/media/ZQUUX/usb", "/media/<user>/usb"),
        ("xzquuxx", "x<user>x"),
        ("quuxbox.lan.example and quuxbox:0", "<host> and <host>:0"),
        ("push ghp_FAKE1234abcd now", "push <redacted> now"),
        (f"{PAT}.", "<redacted>."),
        ("Authorization: Bearer abc.def-ghi", "Authorization: Bearer <redacted>"),
        (
            "https://x-access-token:s3cret@github.com/a",
            "https://x-access-token:<redacted>@github.com/a",
        ),
        (f"md5 {HEX}", "md5 <redacted>"),
        (f"key={B64}==", "key=<redacted>"),
        (f"{B64[:16]}/{B64[16:]}+x", "<redacted>"),
    ],
)
def test_posix_forms_and_secrets(text: str, expected: str) -> None:
    assert redact.Redactor(POSIX)(text) == expected


@pytest.mark.parametrize(
    "text",
    [
        "/usr/lib/x86_64-linux-gnu/libSDL2-2.0.so.0",
        "/opt/Python312/Lib/SitePackages/pygame/Display.py",
        "test_raise_logs_the_traceback_without_run_end",
        "lomax-20261229-101010-1234567.log",
        "commit dc1b49b, 1280x800 at 60 Hz",
    ],
)
def test_ordinary_long_text_is_kept(text: str) -> None:
    assert redact.Redactor(POSIX)(text) == text


@pytest.mark.parametrize(
    ("game", "text", "expected"),
    [
        ("/home/zquux/games/LOMAX (1)", "read /home/zquux/games/LOMAX (1)/WORLDS/MAP.WLD",
         "read <game>/WORLDS/MAP.WLD"),
        (r"D:\Games\Lomax", r"d:\games\lomax\WORLDS\MAP.WLD", "<game>/WORLDS/MAP.WLD"),
        ("/srv/lomax", "/srv/lomax-old/a /srv/lomax", "/srv/lomax-old/a <game>"),
        ("/", "/usr/bin", "/usr/bin"),
    ],
)  # fmt: skip
def test_game_folder(game: str, text: str, expected: str) -> None:
    assert redact.Redactor(POSIX, game_dirs=[game, None])(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("al: /home/al/x, al@pc", "<user>: ~/x, <user>@<host>"),
        ("all values are final; cpcheck pcm", "all values are final; cpcheck pcm"),
    ],
)
def test_short_names_only_as_whole_words(text: str, expected: str) -> None:
    env = {"HOME": "/home/al", "USER": "al", "HOSTNAME": "pc"}
    assert redact.Redactor(env)(text) == expected


def test_a_drive_letter_is_not_a_one_letter_user() -> None:
    assert redact.Redactor({"USER": "c"})(r"C:\x by c") == r"C:\x by <user>"


def test_names_that_occur_in_a_placeholder_and_a_second_pass() -> None:
    hide = redact.Redactor({"USER": "user", "HOSTNAME": "host"})
    once = hide("user@host")
    assert once == "<user>@<host>"
    assert hide(once) == once


def test_every_source_of_the_machine_name(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(socket, "gethostname", lambda: "from-socket")
    monkeypatch.setattr(platform, "node", lambda: "from-node.example")
    hide = redact.Redactor({"COMPUTERNAME": "FROM-COMPUTER", "HOSTNAME": "from-env"})
    text = "from-socket from-node.example from-node from-computer from-env"
    assert hide(text) == " ".join(["<host>"] * 5)


def test_allowed_env() -> None:
    env = {"DISPLAY": ":0", "LOMAX_LOG_LEVEL": "debug", "GITHUB_TOKEN": "t", "PATH": "/bin"}
    assert redact.allowed_env(env) == [("DISPLAY", ":0"), ("LOMAX_LOG_LEVEL", "debug")]


def test_nothing_private_reaches_the_log(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    home = tmp_path / "MARKHOME"
    game = home / "MARKGAMEPARENT" / "install"
    build_install(game)
    token = "ghp_MARKTOKEN0123456789"
    env_token = "github_pat_MARKENVTOKEN_abc"
    for name, value in {
        "HOME": str(home),
        "USERPROFILE": str(home),
        "USER": "markuser",
        "USERNAME": "markwinuser",
        "LOGNAME": "markuser",
        "COMPUTERNAME": "markcomputer",
        "HOSTNAME": "markhostenv",
        "DISPLAY": "markhostenv:0",
        "GITHUB_TOKEN": env_token,
        "LOMAX_SECRET": env_token,
        "UNLISTED": "MARKUNLISTED",
        "LOMAX_LOG_DIR": str(tmp_path / "logs"),
    }.items():
        monkeypatch.setenv(name, value)
    monkeypatch.setattr(socket, "gethostname", lambda: "marksocket")
    monkeypatch.setattr(platform, "node", lambda: "marknode")
    private = (
        f"{home}/x markuser MarkWinUser markcomputer markhostenv marksocket marknode "
        f"{token} {game}/LOMAX.EXE"
    )

    def command() -> int:
        logger = logging.getLogger("lomax_modern.child")
        logger.warning("%s", private)
        logger.info("%s", "x" * 1995 + " " + token)  # across the line cap
        logger.handle(
            logger.makeRecord(logger.name, 30, "f", 1, "m", (), None, sinfo=f"Stack {private}")
        )

        def die() -> None:
            raise ValueError(private)

        thread = threading.Thread(target=die, name="markuser-thread")
        thread.start()
        thread.join()
        raise OSError(2, private, str(home / "file"))

    monkeypatch.setattr(threading, "excepthook", lambda args: None)
    with pytest.raises(OSError):
        runlog.run(
            command,
            ["play", str(game), "--token", token, str(home)],
            config_path=home / "config.json",
            game_dirs=[str(game)],
        )
    assert cli.main(["doctor", str(game)]) in (0, 1)

    text = "".join(
        path.read_text(encoding="utf-8") for path in (tmp_path / "logs").iterdir()
    )
    assert "mark" not in text.lower()
    for kept in ("<game>/LOMAX.EXE", "<user>", "<host>", "<redacted>", "~", "env: DISPLAY=<host>:0"):
        assert kept in text
    assert "RUN CRASH (main)" in text and "RUN CRASH (thread <user>-thread)" in text


@pytest.mark.parametrize("name", ["run", "end", "lomax_modern", "info"])
def test_a_name_that_is_in_our_markers_does_not_fake_a_crash(
    name: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("USER", name)
    monkeypatch.setenv("LOMAX_LOG_DIR", str(tmp_path))
    assert runlog.run(lambda: 0, []) == 0
    assert runlog.crashed_previous_run(tmp_path) is None
    assert "RUN END ok" in runlog.run_logs(tmp_path)[0].read_text(encoding="utf-8")


def test_fault_dump_is_redacted_and_a_live_one_is_left(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(runlog, "_pid_alive", lambda pid: pid == 2)
    for pid in (1, 2, 3):
        (tmp_path / f"lomax-20260101-000000-{pid}.fault").write_text(
            'File "/home/zquux/a.py"\n'
        )
    for pid in (1, 2):
        (tmp_path / f"lomax-20260101-000000-{pid}.log").write_text("start\n")
    runlog.recover_faults(tmp_path, redact.Redactor(POSIX))
    assert (tmp_path / "lomax-20260101-000000-1.log").read_text() == (
        'start\nnative crash dump (faulthandler):\nFile "~/a.py"\n'
    )
    assert (tmp_path / "lomax-20260101-000000-2.log").read_text() == "start\n"
    assert [path.name for path in tmp_path.glob("*.fault")] == [
        "lomax-20260101-000000-2.fault"
    ]


def test_a_quoted_flag_does_not_split_a_name(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("USER", "o'markbrien")
    monkeypatch.setenv("LOMAX_LOG_DIR", str(tmp_path))
    runlog.run(lambda: 0, ["play", "/x/o'markbrien"])
    text = runlog.run_logs(tmp_path)[0].read_text(encoding="utf-8")
    assert "markbrien" not in text and "<user>" in text
