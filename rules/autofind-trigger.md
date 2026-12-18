---
description: Trigger /autofind skill router and stack auditor whenever the user invokes /autofind
---

When the user includes `/autofind` anywhere in their message, immediately read `~/.gemini/config/skills/autofind/SKILL.md` (or `.agents/skills/autofind/SKILL.md` in the workspace) before taking any action. Run Phase 1 (Read-Only Audit), print the compact Audit Card, and pause at Phase 2 for explicit user confirmation (`yes`, `yes + install`, or `edit`) before editing files, installing tools, or launching workflows.
