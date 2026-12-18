# Skills Vault

Agent runtimes often limit how many skills fit into the system prompt at once, truncating overflow skills before your prompt runs.

Instead of cramming dozens of skills into your agent's default prompt budget, store extra skills locally inside `~/.autofind/vault/<skill-name>/SKILL.md` (or in your project's `skills-vault/` directory) and run:

```bash
python ~/.autofind/scripts/build_index.py
```

`build_index.py` extracts only the compact `name` and short `description` from each `SKILL.md` into `~/.autofind/local-index.json`. When `/autofind` runs, the router queries that index in one quick pass and loads only the genuinely useful matching skills for the current task.

## Creating a Vault Skill

```text
~/.autofind/vault/
└── my-custom-skill/
    └── SKILL.md
```

Minimum `SKILL.md` format:

```markdown
---
name: my-custom-skill
description: When to activate this skill in 1–2 short sentences.
---

# Instructions
Step-by-step workflow here.
```

> Do not store secrets, API keys, `.env` values, or personal notes inside vault skills if you plan to share them in Git.
