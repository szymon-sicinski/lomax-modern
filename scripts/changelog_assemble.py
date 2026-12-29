#!/usr/bin/env python3
"""Assemble ``changelog.d/`` fragments into ``CHANGELOG.md`` (FL84).

A fragment is ``<dir>/<id>.<category>.md`` holding the text of one bullet.
``--check`` validates, ``--dry-run`` (default) prints what would change,
``--write --version X --date YYYY-MM-DD`` moves the current ``## [Unreleased]``
text under a new ``## [X] - DATE`` heading, merges the fragment bullets into it
and deletes the folded fragments. Existing changelog text is moved verbatim.
"""

from __future__ import annotations

import argparse
import re
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# (category, heading) in canonical order.
CATEGORIES = [
    ("added", "Added"),
    ("changed", "Changed"),
    ("fixed", "Fixed"),
    ("removed", "Removed"),
    ("docs", "Documentation"),
    ("security", "Security"),
]
HEADINGS = dict(CATEGORIES)
NAME_RE = re.compile(r"^([A-Za-z0-9_-]+)\.([^.]+)\.md$")
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
UNRELEASED = "## [Unreleased]"


def _read(path: Path) -> str:
    with open(path, encoding="utf-8", newline="") as fh:
        return fh.read()


def _write(path: Path, text: str) -> None:
    with open(path, "w", encoding="utf-8", newline="") as fh:
        fh.write(text)


def collect(frag_dir: Path):
    """Return (fragments, problems); fragments are (category, id, filename, body)."""
    problems: list[str] = []
    frags = []
    seen: dict[tuple[str, str], str] = {}
    if not frag_dir.is_dir():
        return [], [f"{frag_dir}: not a directory"]
    for path in sorted(frag_dir.glob("*.md")):
        name = path.name
        if name == "README.md" or not path.is_file():
            continue
        m = NAME_RE.match(name)
        if not m:
            problems.append(f"{name}: bad name (expected <id>.<category>.md)")
            continue
        frag_id, category = m.groups()
        if category not in HEADINGS:
            problems.append(f"{name}: unknown category {category!r}")
            continue
        key = (frag_id.lower(), category)
        if key in seen:
            problems.append(f"{name}: duplicate id+category (also {seen[key]})")
            continue
        seen[key] = name
        body = _read(path).replace("\r\n", "\n").strip()
        if not body:
            problems.append(f"{name}: empty body")
            continue
        if body.startswith("- "):
            problems.append(f"{name}: body must not start with a leading '- '")
            continue
        frags.append((category, frag_id, name, body))
    return frags, problems


def bullet(body: str) -> list[str]:
    lines = body.split("\n")
    out = ["- " + lines[0]]
    out += [("  " + ln) if ln.strip() else "" for ln in lines[1:]]
    return out


def grouped(frags) -> dict[str, list[list[str]]]:
    result: dict[str, list[list[str]]] = {}
    for category, _ in CATEGORIES:
        items = sorted(
            (f for f in frags if f[0] == category), key=lambda f: (f[1], f[2])
        )
        if items:
            result[category] = [bullet(f[3]) for f in items]
    return result


def assemble(changelog: str, frags, version: str, date: str) -> str:
    """Return the new CHANGELOG text. Raises ValueError if no Unreleased header."""
    lines = changelog.splitlines(keepends=True)
    start = next(
        (i for i, ln in enumerate(lines) if ln.rstrip("\r\n") == UNRELEASED), None
    )
    if start is None:
        raise ValueError(f"no '{UNRELEASED}' line in changelog")
    end = next(
        (i for i in range(start + 1, len(lines)) if lines[i].startswith("## [")),
        len(lines),
    )
    nl = "\r\n" if lines[start].endswith("\r\n") else "\n"

    block = lines[start + 1 : end]
    groups = grouped(frags)

    def render(category: str) -> list[str]:
        return [
            ln.rstrip("\r\n") + nl if ln else nl for b in groups[category] for ln in b
        ]

    def last_content(lo: int, hi: int) -> int:
        """Index just after the last non-blank line in block[lo:hi]."""
        j = hi
        while j > lo and not block[j - 1].strip():
            j -= 1
        return j

    headings = [i for i, ln in enumerate(block) if ln.startswith("### ")]
    existing: dict[str, tuple[int, int]] = {}
    for n, i in enumerate(headings):
        hi = headings[n + 1] if n + 1 < len(headings) else len(block)
        existing[block[i].rstrip("\r\n")[4:].strip()] = (i, hi)

    inserts: list[tuple[int, list[str]]] = []
    missing: list[str] = []
    for category, _ in CATEGORIES:
        if category not in groups:
            continue
        heading = HEADINGS[category]
        if heading in existing:
            i, hi = existing[heading]
            pos = last_content(i + 1, hi)
            add = [nl] + render(category)
            if hi < len(block) and pos == hi:  # next heading follows with no blank line
                add.append(nl)
            inserts.append((pos, add))
        else:
            missing.append(category)

    if missing:
        add = []
        for category in missing:
            add += [nl, f"### {HEADINGS[category]}{nl}", nl] + render(category)
        inserts.append((last_content(0, len(block)), add))

    for pos, add in sorted(inserts, key=lambda t: t[0], reverse=True):
        if pos > 0 and not block[pos - 1].endswith(("\n", "\r")):
            block[pos - 1] += nl
        block[pos:pos] = add
    if block and not block[-1].endswith(("\n", "\r")):
        block[-1] += nl

    head = "".join(lines[:start])
    rest = "".join(lines[end:])
    return (
        f"{head}{UNRELEASED}{nl}{nl}## [{version}] - {date}{nl}" + "".join(block) + rest
    )


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Assemble changelog.d fragments into CHANGELOG.md."
    )
    p.add_argument(
        "--dir", type=Path, default=ROOT / "changelog.d", help="fragment directory"
    )
    p.add_argument("--changelog", type=Path, default=ROOT / "CHANGELOG.md")
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="validate fragments only")
    mode.add_argument(
        "--dry-run", action="store_true", help="print what would change (default)"
    )
    mode.add_argument(
        "--write", action="store_true", help="fold fragments into CHANGELOG.md"
    )
    p.add_argument("--version", help="version for --write")
    p.add_argument("--date", help="release date YYYY-MM-DD for --write")
    return p


def main(argv=None) -> int:
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return int(exc.code) if isinstance(exc.code, int) else 2
    if args.write:
        if not args.version or not args.date:
            print("--write requires --version and --date", file=sys.stderr)
            return 2
        try:
            if not DATE_RE.match(args.date):
                raise ValueError
            datetime.strptime(args.date, "%Y-%m-%d")
        except ValueError:
            print("--date must be a valid YYYY-MM-DD date", file=sys.stderr)
            return 2
        if re.search(r"\s", args.version):
            print("--version must not contain whitespace", file=sys.stderr)
            return 2

    frags, problems = collect(args.dir)
    if problems:
        for msg in problems:
            print(msg, file=sys.stderr)
        return 1
    if args.check:
        print(f"ok: {len(frags)} fragment(s)")
        return 0

    if not frags:
        print("no fragments", file=sys.stderr)
        return 1

    if args.write:
        try:
            text = assemble(_read(args.changelog), frags, args.version, args.date)
        except (OSError, ValueError) as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1
        _write(args.changelog, text)
        for f in frags:
            (args.dir / f[2]).unlink()
        print(f"wrote {args.changelog} ({len(frags)} fragment(s) folded)")
        return 0

    print(f"dry run: {len(frags)} fragment(s); nothing written")
    for category, items in grouped(frags).items():
        print(f"### {HEADINGS[category]}")
        for item in items:
            print("\n".join(item))
    return 0


if __name__ == "__main__":
    sys.exit(main())
