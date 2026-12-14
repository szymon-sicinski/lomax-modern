"""FL84: ``scripts/changelog_assemble.py`` on synthetic changelogs and fragments."""

from __future__ import annotations

import importlib.util
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def _load():
    path = ROOT / "scripts" / "changelog_assemble.py"
    spec = importlib.util.spec_from_file_location("changelog_assemble_under_test", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ca = _load()

OLD_UNRELEASED = """\
### Added

- Old added bullet one.
- Old added bullet two,
  continued here.

### Changed

- Old changed bullet.

"""

OLD_VERSIONS = """\
## [0.1.0] - 2026-01-01

### Added

- Ancient bullet.
"""

HEADER = "# Changelog\n\nIntro text.\n\n"


def _changelog(unreleased: str = OLD_UNRELEASED) -> str:
    return HEADER + "## [Unreleased]\n\n" + unreleased + OLD_VERSIONS


def _setup(tmp_path: Path, fragments: dict[str, str], changelog: str | None = None):
    frag_dir = tmp_path / "changelog.d"
    frag_dir.mkdir()
    (frag_dir / "README.md").write_text("readme\n")
    for name, body in fragments.items():
        (frag_dir / name).write_text(body)
    log = tmp_path / "CHANGELOG.md"
    with open(log, "w", encoding="utf-8", newline="") as fh:
        fh.write(changelog if changelog is not None else _changelog())
    return frag_dir, log


def _run(frag_dir, log, *extra):
    return ca.main(["--dir", str(frag_dir), "--changelog", str(log), *extra])


def _write(frag_dir, log):
    return _run(frag_dir, log, "--write", "--version", "1.0.0", "--date", "2027-01-02")


def _text(log: Path) -> str:
    with open(log, encoding="utf-8", newline="") as fh:
        return fh.read()


FRAGS = {
    "FL90.added.md": "**Ninety.** Second added.\n",
    "FL12.added.md": "**Twelve.** First added.\n",
    "FIX-Q.fixed.md": "Fixed a thing.\n",
    "pr7.docs.md": "Docs note.\n",
    "FL5.changed.md": "Changed note.\n",
    "S1.security.md": "Sec note.\n",
    "R1.removed.md": "Removed note.\n",
}


def test_write_groups_orders_and_sorts(tmp_path):
    frag_dir, log = _setup(tmp_path, FRAGS)
    assert _write(frag_dir, log) == 0
    out = _text(log)
    assert out.index("- **Twelve.**") < out.index("- **Ninety.**")
    order = [
        "### Added",
        "### Changed",
        "### Fixed",
        "### Removed",
        "### Documentation",
        "### Security",
    ]
    new_section = out[out.index("## [1.0.0]") : out.index("## [0.1.0]")]
    positions = [new_section.index(h) for h in order]
    assert positions == sorted(positions)
    assert new_section.count("### Added") == 1
    assert new_section.count("### Changed") == 1
    assert "- Fixed a thing." in new_section


def test_old_text_preserved_and_structure(tmp_path):
    frag_dir, log = _setup(tmp_path, FRAGS)
    _write(frag_dir, log)
    out = _text(log)
    assert out.startswith(HEADER + "## [Unreleased]\n\n## [1.0.0] - 2027-01-02\n")
    assert out.endswith(OLD_VERSIONS)
    new_section = out[out.index("## [1.0.0]") : out.index("## [0.1.0]")]
    new_lines = new_section.splitlines(keepends=True)
    pos = 0
    for old_line in OLD_UNRELEASED.splitlines(keepends=True):
        pos = new_lines.index(old_line, pos) + 1
    # Mutation guard: dropping old text must fail this.
    assert "- Old added bullet one.\n" in out
    assert "- Old added bullet two,\n  continued here.\n" in out
    assert "- Old changed bullet.\n" in out
    # Old bullets stay ahead of the new ones in the same section.
    assert out.index("- Old added bullet two") < out.index("- **Twelve.**")
    assert out.index("- Old changed bullet.") < out.index("- Changed note.")


def test_fragments_deleted_readme_kept(tmp_path):
    frag_dir, log = _setup(tmp_path, FRAGS)
    _write(frag_dir, log)
    assert sorted(p.name for p in frag_dir.iterdir()) == ["README.md"]


def test_multiline_bullet_indentation(tmp_path):
    frag_dir, log = _setup(
        tmp_path, {"A1.added.md": "\nTitle line\nsecond line\n\nthird para\n\n"}
    )
    _write(frag_dir, log)
    assert "- Title line\n  second line\n\n  third para\n" in _text(log)


def test_empty_unreleased_gets_new_headings(tmp_path):
    frag_dir, log = _setup(tmp_path, {"A1.added.md": "One.\n"}, _changelog(""))
    assert _write(frag_dir, log) == 0
    out = _text(log)
    assert "## [1.0.0] - 2027-01-02\n\n### Added\n\n- One.\n" in out
    assert out.endswith(OLD_VERSIONS)


def test_check_failures(tmp_path):
    cases = {
        "bad name": {"notes.md": "x\n"},
        "unknown category": {"A1.wibble.md": "x\n"},
        "empty body": {"A1.added.md": "  \n\n"},
        "leading dash": {"A1.added.md": "- already a bullet\n"},
    }
    for label, frags in cases.items():
        d = tmp_path / label.replace(" ", "_")
        d.mkdir()
        frag_dir, log = _setup(d, frags)
        assert _run(frag_dir, log, "--check") == 1, label
        assert _run(frag_dir, log, "--dry-run") == 1, label
        assert _write(frag_dir, log) == 1, label
        assert _text(log) == _changelog(), label


def test_check_duplicate_case_insensitive(tmp_path):
    frag_dir, log = _setup(tmp_path, {"FL84.added.md": "a\n", "fl84.added.md": "b\n"})
    names = {p.name for p in frag_dir.iterdir()}
    if len(names) < 3:  # case-insensitive filesystem: cannot create both
        return
    assert _run(frag_dir, log, "--check") == 1


def test_check_ok(tmp_path, capsys):
    frag_dir, log = _setup(tmp_path, FRAGS)
    assert _run(frag_dir, log, "--check") == 0
    assert "7 fragment" in capsys.readouterr().out


def test_deterministic(tmp_path):
    a = tmp_path / "a"
    a.mkdir()
    fa, la = _setup(a, FRAGS)
    b = tmp_path / "b"
    shutil.copytree(a, b)
    _write(fa, la)
    _write(b / "changelog.d", b / "CHANGELOG.md")
    assert (la).read_bytes() == (b / "CHANGELOG.md").read_bytes()


def test_dry_run_writes_nothing(tmp_path, capsys):
    frag_dir, log = _setup(tmp_path, FRAGS)
    assert _run(frag_dir, log) == 0
    assert _run(frag_dir, log, "--dry-run") == 0
    assert "Twelve" in capsys.readouterr().out
    assert _text(log) == _changelog()
    assert len(list(frag_dir.iterdir())) == len(FRAGS) + 1


def test_usage_errors(tmp_path):
    frag_dir, log = _setup(tmp_path, FRAGS)
    assert _run(frag_dir, log, "--write") == 2
    assert _run(frag_dir, log, "--write", "--version", "1.0") == 2
    assert (
        _run(frag_dir, log, "--write", "--version", "1.0", "--date", "2027-13-40") == 2
    )
    assert _run(frag_dir, log, "--write", "--version", "1.0", "--date", "Jan 1") == 2
    assert _run(frag_dir, log, "--check", "--write") == 2
    assert _text(log) == _changelog()
    assert len(list(frag_dir.iterdir())) == len(FRAGS) + 1


def test_write_without_fragments_refused(tmp_path):
    frag_dir, log = _setup(tmp_path, {})
    assert _write(frag_dir, log) == 1
    assert _text(log) == _changelog()


def test_crlf_changelog_preserved(tmp_path):
    crlf = _changelog().replace("\n", "\r\n")
    frag_dir, log = _setup(tmp_path, {"A1.added.md": "One.\n"}, crlf)
    assert _write(frag_dir, log) == 0
    out = _text(log)
    assert "\n" not in out.replace("\r\n", "")
    assert "- Old added bullet one.\r\n" in out
    assert "- One.\r\n" in out


def test_real_changelog_dir_passes_check():
    assert ca.main(["--dir", str(ROOT / "changelog.d"), "--check"]) == 0
