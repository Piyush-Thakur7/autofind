#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
AUTOFIND_HOME="$HOME/.autofind"
VAULT_DIR="$AUTOFIND_HOME/vault"
SCRIPTS_DEST="$AUTOFIND_HOME/scripts"

mkdir -p "$VAULT_DIR" "$SCRIPTS_DEST"

cp -f "$REPO_ROOT/catalog.json" "$AUTOFIND_HOME/catalog.json"
cp -f "$REPO_ROOT/scripts/runtime_specs.py" "$SCRIPTS_DEST/runtime_specs.py"
cp -f "$REPO_ROOT/scripts/build_index.py" "$SCRIPTS_DEST/build_index.py"
cp -f "$REPO_ROOT/scripts/machine_profile.py" "$SCRIPTS_DEST/machine_profile.py"
cp -f "$REPO_ROOT/scripts/query_index.py" "$SCRIPTS_DEST/query_index.py"
cp -f "$REPO_ROOT/scripts/autofind_cli.py" "$SCRIPTS_DEST/autofind_cli.py"

SKILL_SRC="$REPO_ROOT/.agents/skills/autofind/SKILL.md"
RULE_SRC="$REPO_ROOT/rules/autofind-trigger.md"
CMD_SRC="$REPO_ROOT/.claude/commands/autofind.md"

installed=""

# Antigravity (~/.gemini/config)
if [ -d "$HOME/.gemini/config" ] || [ "${FORCE_ANTIGRAVITY:-0}" = "1" ]; then
  mkdir -p "$HOME/.gemini/config/skills/autofind" "$HOME/.gemini/config/rules"
  cp -f "$SKILL_SRC" "$HOME/.gemini/config/skills/autofind/SKILL.md"
  cp -f "$RULE_SRC" "$HOME/.gemini/config/rules/autofind-trigger.md"
  installed="$installed Antigravity"
fi

# Claude Code (~/.claude)
if [ -d "$HOME/.claude" ] || [ "${FORCE_CLAUDE:-0}" = "1" ]; then
  mkdir -p "$HOME/.claude/skills/autofind" "$HOME/.claude/commands"
  cp -f "$SKILL_SRC" "$HOME/.claude/skills/autofind/SKILL.md"
  cp -f "$CMD_SRC" "$HOME/.claude/commands/autofind.md"
  installed="$installed ClaudeCode"
fi

# Codex (~/.codex and ~/.agents)
if [ -d "$HOME/.codex" ] || [ -d "$HOME/.agents" ] || [ "${FORCE_CODEX:-0}" = "1" ]; then
  if [ -d "$HOME/.codex" ] || [ "${FORCE_CODEX:-0}" = "1" ]; then
    mkdir -p "$HOME/.codex/skills/autofind"
    cp -f "$SKILL_SRC" "$HOME/.codex/skills/autofind/SKILL.md"
  fi
  if [ -d "$HOME/.agents" ] || [ "${FORCE_CODEX:-0}" = "1" ]; then
    mkdir -p "$HOME/.agents/skills/autofind"
    cp -f "$SKILL_SRC" "$HOME/.agents/skills/autofind/SKILL.md"
  fi
  installed="$installed Codex"
fi

if command -v python3 >/dev/null 2>&1; then
  python3 "$SCRIPTS_DEST/machine_profile.py"
  python3 "$SCRIPTS_DEST/build_index.py"
elif command -v python >/dev/null 2>&1; then
  python "$SCRIPTS_DEST/machine_profile.py"
  python "$SCRIPTS_DEST/build_index.py"
else
  echo "Warning: python3/python not found; skipped machine profile & skill index." >&2
fi

echo "◈ autofind v1.3.0 — Discover smarter. Execute better."
if [ -z "$installed" ]; then
  echo "Installed core files to $AUTOFIND_HOME (no ~/.gemini/config, ~/.claude, ~/.codex, or ~/.agents detected)."
else
  echo "Installed globally for:$installed"
  echo "Run \`python3 ~/.autofind/scripts/autofind_cli.py doctor\` to verify."
fi
echo "Built by Piyush Singh (@Piyush-Thakur7)"
