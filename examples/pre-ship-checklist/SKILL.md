---
name: pre-ship-checklist
description: >-
  Run a lightweight pre-release check before committing or deploying web, API,
  or CLI projects (secrets, build, lint, tests, and clean git diff).
---

# Pre-Ship Checklist

Use this example vault skill directly or copy it into `~/.autofind/vault/pre-ship-checklist/SKILL.md` and run `python ~/.autofind/scripts/autofind_cli.py index`.

## Checklist

1. **Secret & Config Check:** Verify `.env*`, keys, and tokens are ignored (`git status -s`) and absent from tracked diffs.
2. **Static Quality:** Run the repository's typecheck, build, and linter with zero errors.
3. **Tests:** Run unit/integration tests cleanly after the final edit.
4. **Clean Diff Review:** Inspect `git diff --stat` to confirm no scratch artifacts or unrelated changes are staged.
