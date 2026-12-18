#!/usr/bin/env python3
"""
Shared metadata, terminal presentation helpers (ANSI + NO_COLOR fallback),
CLI runtime specifications, and atomic JSON helpers for autofind.
Standard library only.
"""

from __future__ import annotations

import contextlib
import ctypes
import json
import os
import pathlib
import sys
import tempfile
import time
from typing import Any, Iterator

APP_NAME = "autofind"
APP_SYMBOL = "◈"
VERSION = "1.4.0"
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


def ensure_utf8_stdio() -> None:
    """Configure stdout/stderr for UTF-8 so Unicode paths never fail under cp1252."""
    for stream in (sys.stdout, sys.stderr):
        reconfig = getattr(stream, "reconfigure", None)
        if callable(reconfig):
            try:
                reconfig(encoding="utf-8", errors="replace")
            except OSError:
                pass


ensure_utf8_stdio()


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
    if "NO_COLOR" in os.environ:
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
    check_path(path)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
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


def linked(path: pathlib.Path) -> bool:
    """Reject symlinks and Windows reparse points (including junctions)."""
    try:
        return path.is_symlink() or bool(getattr(path.lstat(), "st_file_attributes", 0) & 0x400)
    except FileNotFoundError:
        return False
    except OSError:
        return True


def check_path(path: pathlib.Path) -> pathlib.Path:
    """Walk from a trusted filesystem root before creating or reading a child."""
    absolute = pathlib.Path(os.path.abspath(path))
    # System /var and /tmp may themselves be aliases on macOS.
    for part in (*reversed(absolute.parents), absolute):
        if sys.platform == "darwin" and str(part) in ("/tmp","/var","/etc"):
            continue
        if linked(part):
            raise ValueError(f"Refusing linked path: {part}")
    return absolute


@contextlib.contextmanager
def state_lock(state_dir: pathlib.Path, timeout: float = 10.0) -> Iterator[None]:
    """
    Bounded cross-platform filesystem lock (atomic os.mkdir) for mutating operations.
    Supports child-process re-entrancy via AF_LOCKED_DIRS and clears stale >30s locks.
    Read-only queries never acquire this lock.
    """
    target_dir = check_path(state_dir)
    target_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
    lock_dir = target_dir / ".autofind.lock"
    lock_key = os.path.normcase(str(lock_dir.resolve()))
    held_raw = os.environ.get("AF_LOCKED_DIRS", "")
    held = [x for x in held_raw.split(os.pathsep) if x]
    if lock_key in held and lock_dir.exists():
        yield
        return

    deadline = time.monotonic() + timeout
    delay = 0.01
    acquired = False

    while True:
        try:
            os.mkdir(lock_dir)
            acquired = True
            break
        except FileExistsError:
            try:
                age = time.time() - lock_dir.stat().st_mtime
                if age > 30.0:
                    try:
                        os.rmdir(lock_dir)
                        continue
                    except OSError:
                        pass
            except OSError:
                pass
            if time.monotonic() >= deadline:
                raise TimeoutError(f"Timed out waiting for autofind lock: {lock_dir}")
            time.sleep(delay)
            delay = min(0.2, delay * 1.5)

    os.environ["AF_LOCKED_DIRS"] = os.pathsep.join([*held, lock_key])
    try:
        yield
    finally:
        if held_raw:
            os.environ["AF_LOCKED_DIRS"] = held_raw
        else:
            os.environ.pop("AF_LOCKED_DIRS", None)
        if acquired:
            try:
                os.rmdir(lock_dir)
            except OSError:
                pass
