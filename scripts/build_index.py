#!/usr/bin/env python3
"""
Build a compact, zero-bloat index of installed AI agent skills and vault skills.
Reads ONLY YAML frontmatter (name, description) from SKILL.md files (<= 64 KB).
Never reads skill bodies, .env files, tokens, or symlinks escaping allowed roots.
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import pathlib
import re
from typing import Iterable

MAX_SKILL_BYTES = 64 * 1024
MAX_DESC_CHARS = 140
ALLOWED_NAMESPACED_SUBDIRS = {"skills"}


def is_within_root(target: pathlib.Path, root: pathlib.Path) -> bool:
    try:
        target.resolve(strict=True).relative_to(root.resolve(strict=True))
        return True
    except (OSError, ValueError):
        return False


def parse_frontmatter(text: str) -> tuple[str | None, str | None]:
    text = text.lstrip("\ufeff")
    if not text.startswith("---"):
        return None, None
    lines = text.splitlines()
    end_idx = None
    for idx in range(1, min(len(lines), 80)):
        if lines[idx].strip() == "---":
            end_idx = idx
            break
    if end_idx is None:
        return None, None

    fm_lines = lines[1:end_idx]
    name: str | None = None
    desc_parts: list[str] = []
    collecting_desc = False
    block_indent = 0

    for line in fm_lines:
        if collecting_desc:
            stripped = line.strip()
            if not line.startswith(" ") and not line.startswith("\t"):
                collecting_desc = False
            elif stripped:
                if block_indent == 0:
                    block_indent = len(line) - len(line.lstrip())
                desc_parts.append(stripped)
                continue
            else:
                continue

        m_name = re.match(r"^name:\s*(.+?)\s*$", line)
        if m_name:
            val = m_name.group(1).strip().strip("'\"")
            if val:
                name = val
            continue

        m_desc = re.match(r"^description:\s*(.*)$", line)
        if m_desc:
            val = m_desc.group(1).strip()
            if val in (">-", "|", ">", "|-"):
                collecting_desc = True
                block_indent = 0
            else:
                val = val.strip("'\"")
                if val:
                    desc_parts.append(val)

    desc = re.sub(r"\s+", " ", " ".join(desc_parts)).strip()
    if len(desc) > MAX_DESC_CHARS:
        desc = desc[: MAX_DESC_CHARS - 3].rstrip() + "..."
    return name, (desc or None)


def iter_skill_files(root: pathlib.Path) -> Iterable[pathlib.Path]:
    if not root.exists() or not root.is_dir():
        return
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames[:] = [
            d
            for d in dirnames
            if not d.startswith(".system_generated")
            and d not in ("node_modules", "__pycache__", ".git", "inactive-skills")
            and not (pathlib.Path(dirpath) / d).is_symlink()
        ]
        for fname in filenames:
            if fname == "SKILL.md":
                candidate = pathlib.Path(dirpath) / fname
                if not candidate.is_symlink() and is_within_root(candidate, root):
                    yield candidate


def scan_root(root: pathlib.Path, source_label: str) -> list[dict[str, str]]:
    entries: list[dict[str, str]] = []
    for skill_file in iter_skill_files(root):
        try:
            if skill_file.stat().st_size > MAX_SKILL_BYTES:
                continue
            raw = skill_file.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue

        fm_name, fm_desc = parse_frontmatter(raw)
        skill_name = fm_name or skill_file.parent.name
        if not skill_name or skill_name == "autofind":
            continue
        entries.append(
            {
                "name": skill_name,
                "source": source_label,
                "description": fm_desc or "Local agent skill",
                "path": str(skill_file.resolve()),
            }
        )
    return entries


def main() -> int:
    parser = argparse.ArgumentParser(description="Build local autofind skill index.")
    parser.add_argument(
        "--workspace",
        type=pathlib.Path,
        default=None,
        help="Optional workspace path to also scan (.agents/skills, .claude/skills, skills-vault).",
    )
    parser.add_argument(
        "--vault-dir",
        type=pathlib.Path,
        default=None,
        help="Optional custom vault directory to scan.",
    )
    parser.add_argument(
        "--out",
        type=pathlib.Path,
        default=pathlib.Path.home() / ".autofind" / "local-index.json",
        help="Output JSON path (default: ~/.autofind/local-index.json).",
    )
    parser.add_argument(
        "--no-home",
        action="store_true",
        help="Scan only --workspace / --vault-dir roots and skip user home directories.",
    )
    args = parser.parse_args()

    home = pathlib.Path.home()
    roots: list[tuple[pathlib.Path, str]] = []
    if not args.no_home:
        roots.extend(
            [
                (home / ".gemini" / "config" / "skills", "antigravity-skill"),
                (home / ".gemini" / "config" / "plugins", "antigravity-plugin"),
                (home / ".gemini" / "antigravity" / "builtin" / "skills", "antigravity-builtin"),
                (home / ".claude" / "skills", "claude-skill"),
                (home / ".codex" / "skills", "codex-skill"),
                (home / ".autofind" / "vault", "vault"),
            ]
        )

    if args.vault_dir:
        roots.append((args.vault_dir.resolve(), "vault"))

    if args.workspace:
        ws = args.workspace.resolve()
        roots.extend(
            [
                (ws / ".agents" / "skills", "workspace-skill"),
                (ws / ".claude" / "skills", "workspace-claude"),
                (ws / "skills-vault", "workspace-vault"),
            ]
        )

    all_entries: list[dict[str, str]] = []
    seen: set[tuple[str, str]] = set()
    for root, source in roots:
        for item in scan_root(root, source):
            key = (item["name"], item["path"])
            if key not in seen:
                seen.add(key)
                all_entries.append(item)

    all_entries.sort(key=lambda x: (x["source"], x["name"].lower()))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "schemaVersion": 1,
        "indexedAt": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "count": len(all_entries),
        "skills": all_entries,
    }
    args.out.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    print(f"Indexed {len(all_entries)} skills -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
