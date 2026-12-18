---
description: Audit task gaps, local/vault skills, MCPs, plugins, and free spec-safe upgrades before execution.
argument-hint: <task description>
---

Run `/autofind` for this request: `$ARGUMENTS`

1. Read `.claude/skills/autofind/SKILL.md` (or `~/.claude/skills/autofind/SKILL.md` if installed globally).
2. Follow Phase 1 quietly using `~/.autofind/scripts/autofind_cli.py query` and connected MCPs/plugins/subagents without dumping raw CLI output into chat.
3. Render the compact native Markdown `◈ autofind` audit summary (no outer fenced code block, no wide tables) and stop at Phase 2 (`yes | yes + install | edit | details`) before mutating any file or installing anything.
4. On approval, execute Phase 3 with full verification.
