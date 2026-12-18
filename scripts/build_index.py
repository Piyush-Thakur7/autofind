#!/usr/bin/env python3
"""
Build a compact, zero-bloat index of installed AI agent skills and vault skills.
Streams ONLY YAML frontmatter header lines (up to closing ---) from SKILL.md files (<= 64 KB).
Never reads skill bodies, .env files, tokens, or symlinks escaping allowed roots.
"""

from __future__ import annotations

import argparse
import datetime
import json
import os
import pathlib
import re
import sys
from typing import Iterable

SCRIPTS_DIR = pathlib.Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from runtime_specs import atomic_write_json  # noqa: E402

MAX_SKILL_BYTES = 64 * 1024
MAX_HEADER_BYTES = 8 * 1024
MAX_HEADER_LINES = 80
MAX_DESC_CHARS = 140

SOURCE_PRIORITY: dict[str, int] = {
    "workspace-skill": 0,
    "workspace-claude": 1,
    "workspace-vault": 2,
    "vault": 3,
    "antigravity-skill": 4,
    "claude-skill": 5,
    "codex-agents-skill": 6,
    "codex-skill": 7,
    "antigravity-plugin": 8,
    "antigravity-builtin": 9,
}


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
    for idx in range(1, min(len(lines), MAX_HEADER_LINES)):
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


def read_frontmatter_header(path: pathlib.Path) -> str:
    """Stream ONLY YAML frontmatter header lines up to closing '---'."""
    collected: list[str] = []
    bytes_read = 0
    with path.open("r", encoding="utf-8", errors="ignore") as handle:
        for line_no, raw_line in enumerate(handle, start=1):
            line = raw_line.lstrip("\ufeff") if line_no == 1 else raw_line
            if line_no == 1 and line.strip() != "---":
                return ""
            bytes_read += len(raw_line.encode("utf-8", errors="ignore"))
            collected.append(line)
            if line_no > 1 and line.strip() == "---":
                break
            if line_no >= MAX_HEADER_LINES or bytes_read >= MAX_HEADER_BYTES:
                break
    return "".join(collected)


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


def scan_root(
    root: pathlib.Path,
    source_label: str,
    *,
    workspace_root: pathlib.Path | None = None,
) -> list[dict[str, str]]:
    entries: list[dict[str, str]] = []
    for skill_file in iter_skill_files(root):
        try:
            if skill_file.stat().st_size > MAX_SKILL_BYTES:
                continue
            header_text = read_frontmatter_header(skill_file)
        except OSError:
            continue

        fm_name, fm_desc = parse_frontmatter(header_text) if header_text else (None, None)
        skill_name = fm_name or skill_file.parent.name
        if not skill_name or skill_name == "autofind":
            continue
        item: dict[str, str] = {
            "name": skill_name,
            "source": source_label,
            "description": fm_desc or "Local agent skill",
            "path": str(skill_file.resolve()),
        }
        if workspace_root is not None:
            item["workspaceRoot"] = str(workspace_root.resolve())
        entries.append(item)
    return entries


def load_and_update_workspaces(
    workspaces_file: pathlib.Path | None,
    new_workspace: pathlib.Path | None,
    remove_workspace: pathlib.Path | None = None,
) -> list[pathlib.Path]:
    registered: list[pathlib.Path] = []
    seen: set[str] = set()
    remove_key = str(remove_workspace.resolve()).lower() if remove_workspace else None

    if workspaces_file and workspaces_file.exists():
        try:
            raw = json.loads(workspaces_file.read_text(encoding="utf-8", errors="ignore"))
            items = raw.get("workspaces", []) if isinstance(raw, dict) else []
            for entry in items:
                p = pathlib.Path(str(entry)).resolve()
                key = str(p).lower()
                if remove_key and key == remove_key:
                    continue
                if p.exists() and p.is_dir() and key not in seen:
                    seen.add(key)
                    registered.append(p)
        except Exception:
            pass

    if new_workspace:
        ws = new_workspace.resolve()
        key = str(ws).lower()
        if (not remove_key or key != remove_key) and ws.exists() and ws.is_dir() and key not in seen:
            seen.add(key)
            registered.append(ws)

    if workspaces_file:
        atomic_write_json(
            workspaces_file,
            {"schemaVersion": 1, "workspaces": [str(p) for p in registered]},
            indent=2,
        )
    return registered


def main() -> int:
    parser = argparse.ArgumentParser(description="Build local autofind skill index.")
    parser.add_argument(
        "--workspace",
        type=pathlib.Path,
        default=None,
        help="Optional workspace path to register and scan (.agents/skills, .claude/skills, skills-vault).",
    )
    parser.add_argument(
        "--remove-workspace",
        type=pathlib.Path,
        default=None,
        help="Remove a registered workspace directory and rebuild index.",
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
        "--workspaces-file",
        type=pathlib.Path,
        default=None,
        help="Optional JSON file persisting registered workspace directories.",
    )
    parser.add_argument(
        "--no-home",
        action="store_true",
        help="Scan only --workspace / --vault-dir roots and skip user home directories.",
    )
    args = parser.parse_args()

    home = pathlib.Path.home()
    roots: list[tuple[pathlib.Path, str, pathlib.Path | None]] = []
    if not args.no_home:
        roots.extend(
            [
                (home / ".gemini" / "config" / "skills", "antigravity-skill", None),
                (home / ".gemini" / "config" / "plugins", "antigravity-plugin", None),
                (home / ".gemini" / "antigravity" / "builtin" / "skills", "antigravity-builtin", None),
                (home / ".claude" / "skills", "claude-skill", None),
                (home / ".codex" / "skills", "codex-skill", None),
                (home / ".agents" / "skills", "codex-agents-skill", None),
                (home / ".autofind" / "vault", "vault", None),
            ]
        )

    if args.vault_dir:
        roots.append((args.vault_dir.resolve(), "vault", None))

    ws_file = args.workspaces_file
    if ws_file is None and not args.no_home:
        ws_file = args.out.parent / "workspaces.json"

    active_workspaces = load_and_update_workspaces(
        ws_file,
        args.workspace,
        args.remove_workspace,
    )
    for ws in active_workspaces:
        roots.extend(
            [
                (ws / ".agents" / "skills", "workspace-skill", ws),
                (ws / ".claude" / "skills", "workspace-claude", ws),
                (ws / "skills-vault", "workspace-vault", ws),
            ]
        )

    # Deduplicate by (name.lower(), workspaceRoot.lower()) keeping highest-priority source
    deduped: dict[tuple[str, str], dict[str, str]] = {}
    for root, source, ws_root in roots:
        for item in scan_root(root, source, workspace_root=ws_root):
            key = (item["name"].lower(), item.get("workspaceRoot", "").lower())
            existing = deduped.get(key)
            if existing is None:
                deduped[key] = item
            else:
                new_prio = SOURCE_PRIORITY.get(item["source"], 99)
                old_prio = SOURCE_PRIORITY.get(existing["source"], 99)
                if new_prio < old_prio:
                    deduped[key] = item

    all_entries = sorted(deduped.values(), key=lambda x: (x["source"], x["name"].lower()))
    payload = {
        "schemaVersion": 1,
        "indexedAt": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "count": len(all_entries),
        "workspaces": [str(ws) for ws in active_workspaces],
        "skills": all_entries,
    }
    atomic_write_json(args.out, payload, indent=2)
    print(f"Indexed {len(all_entries)} skills -> {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
