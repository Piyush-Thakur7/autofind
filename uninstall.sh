#!/usr/bin/env bash
set -euo pipefail

REMOVE_VAULT=0
if [ "${1:-}" = "--remove-vault" ]; then
  REMOVE_VAULT=1
fi

TARGETS=(
  "$HOME/.gemini/config/skills/autofind"
  "$HOME/.gemini/config/rules/autofind-trigger.md"
  "$HOME/.claude/skills/autofind"
  "$HOME/.claude/commands/autofind.md"
  "$HOME/.codex/skills/autofind"
  "$HOME/.agents/skills/autofind"
)

for target in "${TARGETS[@]}"; do
  if [ -e "$target" ]; then
    rm -rf "$target"
    echo "Removed $target"
  fi
done

AUTOFIND_HOME="$HOME/.autofind"
if [ "$REMOVE_VAULT" = "1" ] && [ -d "$AUTOFIND_HOME" ]; then
  rm -rf "$AUTOFIND_HOME"
  echo "Removed $AUTOFIND_HOME"
elif [ -d "$AUTOFIND_HOME" ]; then
  echo "Kept $AUTOFIND_HOME (pass --remove-vault to remove vault and local index)."
fi
