#!/usr/bin/env bash
set -euo pipefail
root="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if ! command -v python3 >/dev/null 2>&1; then
  echo "Error: python3 (3.10+) is required and was not found on PATH." >&2
  exit 1
fi
args=()
if [[ "${FORCE_ANTIGRAVITY:-0}" == 1 ]]; then args+=(--agent antigravity); fi
if [[ "${FORCE_CLAUDE:-0}" == 1 ]]; then args+=(--agent claude); fi
if [[ "${FORCE_CODEX:-0}" == 1 ]]; then args+=(--agent codex); fi
exec python3 -I "$root/autofind.py" install "${args[@]}" "$@"
