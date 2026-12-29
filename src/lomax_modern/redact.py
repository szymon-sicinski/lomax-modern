"""Privacy filter for the run log (docs/roadmap/61-logging-plan.md §2.6).

A :class:`Redactor` is built once per run and called on the log writer thread.
It hides the game folder (``<game>/…``), the home folder (``~``), the OS user
name (``<user>``), the machine name (``<host>``) and anything that looks like a
secret (``<redacted>``).
"""

from __future__ import annotations

import getpass
import itertools
import ntpath
import os
import platform
import re
import socket
from collections.abc import Iterable, Mapping
from pathlib import Path

#: The only environment variables that are ever logged (plus ``LOMAX_*``).
ENV_ALLOWED = ("DISPLAY", "XDG_SESSION_TYPE", "SDL_VIDEODRIVER")
ENV_PREFIX = "LOMAX_"
#: A shorter user or machine name is only replaced as a whole word.
SHORT_NAME = 3

_RUN = re.compile(r"[A-Za-z0-9+/_-]{32,}={0,2}")
_SEPARATORS = re.compile(r"[\\/]+")
_TOKENS = (
    r"(?P<keep>Bearer[ \t]+)[A-Za-z0-9._~+/=-]{8,}",
    r"(?P<keep2>x-access-token:)[^@\s'\"]+",
    r"gh[pousr]_[A-Za-z0-9]{4,}",
    r"github_pat_[A-Za-z0-9_]{4,}",
)


def allowed_env(env: Mapping[str, str] | None = None) -> list[tuple[str, str]]:
    """The allow-listed variables that are set, sorted by name."""
    env = os.environ if env is None else env
    return sorted(
        (name, value)
        for name, value in env.items()
        if name.upper() in ENV_ALLOWED or name.upper().startswith(ENV_PREFIX)
    )


def _looks_random(run: str) -> bool:
    """A base64 or hex secret, as opposed to a long path or identifier."""
    pieces = [piece for piece in re.split(r"[+/_=-]+", run) if piece]
    if any(len(piece) >= 32 for piece in pieces):
        return True
    text = "".join(pieces)
    if not (re.search(r"\d", text) and re.search(r"[A-Za-z]", text)):
        return False
    # words switch between letters, capitals and digits rarely; secrets often
    switches = 0
    for piece in pieces:
        for a, b in itertools.pairwise(piece):
            kinds = (a.isdigit(), a.isupper()), (b.isdigit(), b.isupper())
            capitalised = a.isupper() and b.islower()
            switches += kinds[0] != kinds[1] and not capitalised
    return switches >= len(text) / 4


def _hide_run(match: re.Match) -> str:
    return "<redacted>" if _looks_random(match.group()) else match.group()


def _path_forms(path: str | None) -> set[str]:
    """``path`` as given, absolute and with links resolved; roots are left out."""
    if not path:
        return set()
    forms = {path}
    # a Windows path is not resolvable elsewhere, so it is only taken as given
    if not ntpath.splitdrive(path)[0] or os.name == "nt":
        try:
            expanded = os.path.expanduser(path)
            forms = {os.path.abspath(expanded), os.path.realpath(expanded)}
            if os.path.isabs(path):
                forms.add(path)
        except (OSError, ValueError):
            pass
    # "/" or "C:\" would swallow every path
    return {
        form.rstrip("\\/")
        for form in forms
        if _SEPARATORS.sub("", ntpath.splitdrive(form)[1])
    }


def _path_pattern(path: str) -> str:
    """Either slash, repeated (``repr`` doubles backslashes); a whole last component."""
    body = r"[\\/]+".join(re.escape(part) for part in _SEPARATORS.split(path))
    return rf"(?<![\w.-]){body}(?![\w-]|\.\w)"


def _name_pattern(name: str) -> str:
    escaped = re.escape(name)
    if len(name) >= SHORT_NAME:
        return escaped
    return rf"(?<!\w){escaped}(?!\w|:[\\/])"  # not the drive letter of "C:\"


def _user_names(env: Mapping[str, str], homes: Iterable[str]) -> set[str]:
    names = {env.get(key, "") for key in ("USER", "USERNAME", "LOGNAME")}
    try:
        names.add(getpass.getuser())
    except (OSError, KeyError, ImportError):
        pass
    names.update(_SEPARATORS.split(home)[-1] for home in homes)
    return {name for name in names if name}


def _host_names(env: Mapping[str, str]) -> set[str]:
    names = {env.get(key, "") for key in ("COMPUTERNAME", "HOSTNAME")}
    for ask in (socket.gethostname, platform.node):
        try:
            names.add(ask())
        except OSError:
            pass
    for name in list(names):
        short = name.split(".")[0]
        if not short.isdigit():  # an address is not a name plus a domain
            names.add(short)
    return {name for name in names if name}


class Redactor:
    """``redactor(text)`` returns ``text`` without the private parts."""

    def __init__(
        self,
        env: Mapping[str, str] | None = None,
        game_dirs: Iterable[str | None] = (),
    ) -> None:
        env = os.environ if env is None else env
        home_values = [env.get("HOME"), env.get("USERPROFILE")]
        if env.get("HOMEDRIVE") and env.get("HOMEPATH"):
            home_values.append(env["HOMEDRIVE"] + env["HOMEPATH"])
        try:
            home_values.append(str(Path.home()))
        except (RuntimeError, OSError):
            pass

        paths: dict[str, str] = {}
        for value, label in (
            *((value, "~") for value in home_values),
            (env.get("LOCALAPPDATA"), "%LOCALAPPDATA%"),
            *((value, "<game>") for value in (*game_dirs, env.get("LOMAX_GAME_DIR"))),
        ):
            for form in _path_forms(value):
                paths[form] = label  # the game folder wins over the home folder

        homes = [path for path, label in paths.items() if label == "~"]
        names: dict[str, str] = {}
        for name in _user_names(env, homes):
            names[name] = "<user>"
            if len(name) > 6:  # Windows 8.3 form of a profile folder, JOHNSM~1
                names[name.replace(" ", "").replace(".", "")[:6] + "~1"] = "<user>"
        for name in _host_names(env):
            names[name] = "<host>"

        # one pass, longest first, so a replacement is never rewritten
        parts = [r"(?P<done><(?:user|host|game|redacted)>)", *_TOKENS]
        self._labels: dict[str, str] = {}
        for found, pattern in ((paths, _path_pattern), (names, _name_pattern)):
            for value in sorted(found, key=len, reverse=True):
                group = f"x{len(self._labels)}"
                self._labels[group] = found[value]
                tail = ""
                if found[value] == "<game>":
                    tail = rf"(?P<{group}t>(?:[\\/]+[^\\/\s'\"<>:|*?]+)*)"
                parts.append(f"(?P<{group}>{pattern(value)}){tail}")
        self._pattern = re.compile("|".join(parts), re.IGNORECASE)

    def _replace(self, match: re.Match) -> str:
        groups = match.groupdict()
        if groups["done"]:
            return groups["done"]
        for group, label in self._labels.items():
            if groups[group] is not None:
                return label + _SEPARATORS.sub("/", groups.get(f"{group}t") or "")
        return (groups["keep"] or groups["keep2"] or "") + "<redacted>"

    def __call__(self, text: str) -> str:
        return self._pattern.sub(self._replace, _RUN.sub(_hide_run, text))
