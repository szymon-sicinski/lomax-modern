# Changelog fragments

Each PR adds one fragment here instead of editing `CHANGELOG.md`, so PRs do
not conflict on that file. The release step runs
`scripts/changelog_assemble.py`, which folds the fragments into a new version
section of `CHANGELOG.md` and deletes them.

## Convention

A fragment is one file named `changelog.d/<id>.<category>.md`.

- `<id>`: the card or PR id, such as `FL83`, `FIX-Q` or `pr187`. Letters,
  digits, `_` and `-` only (regex `[A-Za-z0-9_-]+`); no dots.
- `<category>`: one of `added`, `changed`, `fixed`, `removed`, `docs`,
  `security`.
- Body: the text of one bullet. Markdown; it may span several lines. Do not
  start it with `- `; the assembler adds the bullet marker.

Example, `changelog.d/FL84.added.md`:

```markdown
**Short title.** One sentence on what changed.
```

Do not edit `CHANGELOG.md` in a PR. Check fragments with
`python scripts/changelog_assemble.py --check`.
