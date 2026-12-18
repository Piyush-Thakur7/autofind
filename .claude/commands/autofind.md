---
description: Audit task gaps, local/vault skills, MCPs, plugins, and free spec-safe upgrades before execution.
argument-hint: <task description>
---

Run `/autofind` for this request: `$ARGUMENTS`

1. Read `.claude/skills/autofind/SKILL.md` (or `~/.claude/skills/autofind/SKILL.md` if installed globally).
2. Follow Phase 1 (Read-Only Audit + Compact Audit Card) strictly using `~/.autofind/local-index.json`, `~/.autofind/machine-profile.json`, and available MCPs/plugins/subagents.
3. Stop at Phase 2 and ask for explicit confirmation (`yes` | `yes + install` | `edit <changes>`) before mutating any file or installing anything.
4. On approval, execute Phase 3 with full verification.
