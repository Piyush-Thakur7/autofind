# Contributing to `autofind`

Contributions that keep `autofind` lightweight, dependency-free, and safe across **Antigravity, Claude Code, and Codex** are welcome.

## Design Rules

1. **Zero external runtime dependencies:** All scripts under `scripts/` and `tests/` must run on Python 3.10+ using the standard library only (`install.ps1` must support PowerShell 5.1+; `install.sh` / `uninstall.sh` must use LF endings).
2. **Free, lightweight catalog additions only:** Entries added to `catalog.json` must be free, from official sources, include accurate `approxSizeMB`, `minRamGB`, and at least 2 `tags`.
3. **Keep `.agents` and `.claude` skills in sync:** Any change to `.agents/skills/autofind/SKILL.md` must match `.claude/skills/autofind/SKILL.md` byte-for-byte.
4. **Never compromise privacy or confirmation gates:** Never read secrets or remove the Phase 2 confirmation pause.

## Before Opening a PR

Run the full offline verification suite from the repository root:

```bash
python scripts/verify.py
```

This checks Python compilation, `catalog.json` schema, `SKILL.md` mirror parity, shell script LF line endings, privacy/secret leak patterns, and all unit/security tests in `tests/`.
