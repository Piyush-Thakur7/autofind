#!/usr/bin/env python3
"""
Shared metadata, terminal presentation helpers (ANSI + NO_COLOR fallback),
CLI runtime specifications, and atomic JSON helpers for autofind.
Standard library only.
"""

from __future__ import annotations

import ctypes
import json
import os
import pathlib
import sys
import tempfile
from typing import Any

APP_NAME = "autofind"
APP_SYMBOL = "◈"
VERSION = "1.3.0"
TAGLINE = "Discover smarter. Execute better."
CREATOR = "Piyush Singh"
GITHUB_HANDLE = "@Piyush-Thakur7"
REPO_URL = "https://github.com/Piyush-Thakur7/autofind"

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


def _enable_windows_vt() -> bool:
    if os.name != "nt":
        return True
    try:
        kernel32 = ctypes.windll.kernel32
        handle = kernel32.GetStdHandle(-11)  # STD_OUTPUT_HANDLE
        mode = ctypes.c_ulong()
        if not kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            return False
        # ENABLE_VIRTUAL_TERMINAL_PROCESSING = 0x0004
        if mode.value & 0x0004:
            return True
        return bool(kernel32.SetConsoleMode(handle, mode.value | 0x0004))
    except Exception:
        return False


def configure_stdio() -> None:
    """Prevent UnicodeEncodeError on Windows cp1252 pipes when printing ◈ or —."""
    for stream in (sys.stdout, sys.stderr):
        reconf = getattr(stream, "reconfigure", None)
        if callable(reconf):
            try:
                reconf(encoding="utf-8", errors="replace")
            except Exception:
                pass


def supports_color(stream: Any = None) -> bool:
    """Return True only for interactive TTY streams without NO_COLOR / dumb TERM."""
    target = stream or sys.stdout
    if os.environ.get("NO_COLOR"):
        return False
    if os.environ.get("TERM", "").lower() == "dumb":
        return False
    try:
        if not target.isatty():
            return False
    except Exception:
        return False
    if os.name == "nt":
        return _enable_windows_vt()
    return True


class TerminalPalette:
    """Minimal ANSI palette matching #8B5CF6 (violet) & #22D3EE (cyan) with plain fallback."""

    def __init__(self, enabled: bool) -> None:
        self.enabled = enabled

    def _wrap(self, code: str, text: str) -> str:
        if not self.enabled:
            return text
        return f"\033[{code}m{text}\033[0m"

    def bold(self, text: str) -> str:
        return self._wrap("1", text)

    def dim(self, text: str) -> str:
        return self._wrap("2", text)

    def brand(self, text: str) -> str:
        return self._wrap("1;38;5;99", text)  # Electric violet accent

    def accent(self, text: str) -> str:
        return self._wrap("38;5;44", text)  # Cyan secondary accent

    def ok(self, text: str) -> str:
        return self._wrap("32", text)

    def warn(self, text: str) -> str:
        return self._wrap("33", text)

    def err(self, text: str) -> str:
        return self._wrap("31", text)


def get_palette(stream: Any = None) -> TerminalPalette:
    return TerminalPalette(supports_color(stream))


def format_version_banner(pal: TerminalPalette | None = None) -> str:
    p = pal or TerminalPalette(False)
    return "\n".join(
        [
            f"{p.brand(f'{APP_SYMBOL} {APP_NAME}')} {p.dim(f'v{VERSION}')} {p.dim('—')} {TAGLINE}",
            f"{p.dim('Built by')} {CREATOR} {p.accent(f'({GITHUB_HANDLE})')}",
            p.dim(REPO_URL),
        ]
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
