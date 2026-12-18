---
description: Trigger /autofind skill router and stack auditor whenever the user invokes /autofind
---

When the user includes `/autofind` anywhere in their message, immediately read `~/.gemini/config/skills/autofind/SKILL.md` (or `.agents/skills/autofind/SKILL.md` in the workspace) before taking any action. Follow Phase 1, render the compact native Markdown summary (`◈ autofind`) without dumping raw CLI output or wrapping the audit in a fenced code block, and pause at Phase 2 (`yes | yes + install | edit | details`) before mutating files or installing tools.
