#!/usr/bin/env python3
"""
Shared runtime binary specifications and atomic JSON helpers for autofind.
Single source of truth used by machine_profile.py, query_index.py, and build_index.py.
Standard library only.
"""

from __future__ import annotations

import json
import os
import pathlib
import tempfile
from typing import Any

# Mapping from catalog.json tool IDs to CLI executable names on PATH.
CLI_RUNTIME_IDS: dict[str, str] = {
    "github-cli": "gh",
    "ripgrep": "rg",
    "uv": "uv",
    "sqlite3-cli": "sqlite3",
    "gitleaks": "gitleaks",
    "osv-scanner": "osv-scanner",
    "shellcheck": "shellcheck",
    "trivy": "trivy",
    "hurl": "hurl",
    "ruff": "ruff",
    "oxlint": "oxlint",
    "biome": "biome",
    "knip": "knip",
    "lighthouse-cli": "lighthouse",
}

# General platform runtimes plus every catalog-tracked CLI binary.
BASE_RUNTIMES: tuple[str, ...] = (
    "git",
    "node",
    "npm",
    "npx",
    "python",
    "python3",
    "docker",
)

RUNTIME_CANDIDATES: list[str] = list(
    dict.fromkeys([*BASE_RUNTIMES, *CLI_RUNTIME_IDS.values()])
)


def atomic_write_json(path: pathlib.Path, payload: Any, *, indent: int = 2) -> None:
    """Write JSON atomically via same-directory temp file + fsync + os.replace."""
    path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(payload, indent=indent)
    fd, tmp_name = tempfile.mkstemp(
        prefix=f".{path.name}.",
        suffix=".tmp",
        dir=str(path.parent),
    )
    tmp_path = pathlib.Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, path)
    except Exception:
        try:
            tmp_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise
