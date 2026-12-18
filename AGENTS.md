# AGENTS.md

Whenever `/autofind` appears in a user prompt, immediately read `.agents/skills/autofind/SKILL.md` (or `~/.gemini/config/skills/autofind/SKILL.md` / `~/.codex/skills/autofind/SKILL.md` / `~/.agents/skills/autofind/SKILL.md`), execute Phase 1 (Read-Only Audit), render the compact native Markdown `◈ autofind` summary without dumping raw CLI output or wrapping in a code fence, and wait at Phase 2 (`yes | yes + install | edit | details`) before mutating files or running installs.
