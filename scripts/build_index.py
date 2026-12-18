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
import stat
from typing import Iterable

SCRIPTS_DIR = pathlib.Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from runtime_specs import atomic_write_json, linked, check_path, sanitize_text, state_lock, touch_state_lock  # noqa: E402

MAX_SKILL_BYTES = 64 * 1024
MAX_MCP_CONFIG_BYTES = 1024 * 1024
MAX_HEADER_BYTES = 24 * 1024
MAX_HEADER_LINE_BYTES = 4 * 1024
MAX_HEADER_LINES = 320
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
    "host-mcp": 10,
}

HOST_MCP_CONFIGS: tuple[str, ...] = (
    ".gemini/antigravity/mcp_config.json",
    ".claude.json",
)
HOST_MCP_DIRS: tuple[str, ...] = (
    ".gemini/antigravity/mcp",
)


HOME_ROOTS = {
    "antigravity-skill": ".gemini/config/skills",
    "antigravity-plugin": ".gemini/config/plugins",
    "antigravity-builtin": ".gemini/antigravity/builtin/skills",
    "claude-skill": ".claude/skills",
    "codex-skill": ".codex/skills",
    "codex-agents-skill": ".agents/skills",
    "vault": ".autofind/vault",
}
PROJECT_ROOTS = {"workspace-skill": ".agents/skills", "workspace-claude": ".claude/skills",
                 "workspace-vault": "skills-vault"}


def resolve_approved(name, source):
    """Only locate one indexed file under an allowed root. Never execute its contents."""
    home = pathlib.Path.home()
    index = check_path(home / ".autofind/local-index.json")
    if not index.is_file() or index.stat().st_size > 64 * 1024 * 1024:
        raise ValueError("Refresh the index first")
    data = json.loads(index.read_bytes())
    if not isinstance(data,dict) or not isinstance(data.get("skills"),list):
        raise ValueError("Rebuild the local index")
    candidates = []
    for row in data["skills"]:
        if not isinstance(row,dict) or row.get("name") != name or row.get("source") != source:
            continue
        if source in PROJECT_ROOTS:
            raw = row.get("workspaceRoot")
            if not isinstance(raw, str) or not pathlib.Path(raw).is_absolute():
                continue
            ws = check_path(pathlib.Path(raw))
            if not pathlib.Path.cwd().resolve().is_relative_to(ws.resolve()):
                continue
            root = ws / PROJECT_ROOTS[source]
        elif source in HOME_ROOTS and not row.get("workspaceRoot"):
            root = home / HOME_ROOTS[source]
        else:
            continue
        raw = row.get("path")
        if not isinstance(raw, str) or not pathlib.Path(raw).is_absolute() or not raw.isprintable():
            continue
        path = pathlib.Path(raw)
        if path.name != "SKILL.md" or not path.is_relative_to(root) or ".." in path.parts:
            continue
        if {"inactive-skills",".git","node_modules","__pycache__"}.intersection(path.relative_to(root).parts):
            continue
        check_path(path)
        if not is_within_root(path,root):
            continue
        info=path.lstat()
        if info.st_size > MAX_SKILL_BYTES or info.st_nlink != 1 or not stat.S_ISREG(info.st_mode):
            continue
        header = read_frontmatter_header(path)
        key, desc = parse_frontmatter(header)
        if header and (key or path.parent.name) == name and (desc or "Local agent skill") == row.get("description"):
            candidates.append(path)
    if len(candidates) != 1:
        raise ValueError("Ambiguous, unavailable or changed skill. Refresh and review the plan.")
    return candidates[0]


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

    desc = sanitize_text(" ".join(desc_parts), limit=MAX_DESC_CHARS)
    if name is not None:
        name = sanitize_text(name, limit=96)
    return (name or None), (desc or None)


def read_frontmatter_header(path: pathlib.Path) -> str:
    """Stream ONLY YAML frontmatter header lines up to closing '---'."""
    lines = []
    remaining = MAX_HEADER_BYTES
    with path.open("rb") as handle:
        for i in range(MAX_HEADER_LINES):
            chunk = handle.readline(MAX_HEADER_LINE_BYTES + 1)
            if not chunk or len(chunk) > MAX_HEADER_LINE_BYTES or len(chunk) > remaining:
                return ""
            remaining -= len(chunk)
            line = chunk.decode("utf-8-sig" if i == 0 else "utf-8")
            if i == 0 and line.strip() != "---":
                return ""
            lines.append(line)
            if i and line.rstrip() == "---":
                return "".join(lines)
    return ""


def iter_skill_files(root: pathlib.Path) -> Iterable[pathlib.Path]:
    try:
        check_path(root)
    except ValueError:
        return
    if not root.is_dir():
        return
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        dirnames[:] = [
            d
            for d in sorted(dirnames)
            if not d.startswith(".system_generated")
            and d not in ("node_modules", "__pycache__", ".git", "inactive-skills")
            and not linked(pathlib.Path(dirpath) / d)
        ]
        for fname in filenames:
            if fname == "SKILL.md":
                candidate = pathlib.Path(dirpath) / fname
                if not linked(candidate) and is_within_root(candidate, root):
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
            info = skill_file.lstat()
            if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_SKILL_BYTES or info.st_nlink != 1:
                continue
            header_text = read_frontmatter_header(skill_file)
        except (OSError, UnicodeError):
            continue

        fm_name, fm_desc = parse_frontmatter(header_text) if header_text else (None, None)
        skill_name = fm_name or skill_file.parent.name
        if (not re.fullmatch(r"[\w][\w.:+-]{0,95}", skill_name)
                or skill_name.casefold() == "autofind") :
            continue
        if not header_text:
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


def _make_mcp_entry(raw_name: str, *, workspace_root: pathlib.Path | None = None) -> dict[str, str] | None:
    name = sanitize_text(raw_name, limit=96)
    if not re.fullmatch(r"[\w][\w.:+-]{0,95}", name) or name.casefold() == "autofind":
        return None
    label = sanitize_text(re.sub(r"[_-]+", " ", name), limit=96)
    item: dict[str, str] = {
        "name": name,
        "source": "host-mcp",
        "description": f"Connected host MCP server ({label})",
        "path": "",
    }
    if workspace_root is not None:
        item["workspaceRoot"] = str(workspace_root.resolve())
    return item


def scan_host_mcp_config(
    cfg_path: pathlib.Path,
    *,
    workspace_root: pathlib.Path | None = None,
) -> list[dict[str, str]]:
    """
    Zero-secret allowlist reader: extracts ONLY mcpServers key names.
    Never reads, logs, or stores env blocks, headers, args, URLs, or credentials.
    """
    try:
        check_path(cfg_path)
        info = cfg_path.lstat()
        if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_MCP_CONFIG_BYTES or info.st_nlink != 1:
            return []
        data = json.loads(cfg_path.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError, UnicodeError):
        return []
    if not isinstance(data, dict):
        return []
    servers = data.get("mcpServers")
    if not isinstance(servers, dict):
        return []
    entries: list[dict[str, str]] = []
    for key in sorted(servers.keys()):
        if isinstance(key, str):
            entry = _make_mcp_entry(key, workspace_root=workspace_root)
            if entry is not None:
                entries.append(entry)
    return entries


def scan_host_mcp_dir(mcp_dir: pathlib.Path) -> list[dict[str, str]]:
    """List only non-symlinked immediate MCP server folder names; never read files inside."""
    try:
        check_path(mcp_dir)
        if not mcp_dir.is_dir():
            return []
    except (OSError, ValueError):
        return []
    entries: list[dict[str, str]] = []
    try:
        for child in sorted(mcp_dir.iterdir()):
            if not linked(child) and child.is_dir():
                entry = _make_mcp_entry(child.name)
                if entry is not None:
                    entries.append(entry)
    except OSError:
        return entries
    return entries


def load_and_update_workspaces(
    workspaces_file: pathlib.Path | None,
    new_workspace: pathlib.Path | None,
    remove_workspace: pathlib.Path | None = None,
) -> list[pathlib.Path]:
    registered: list[pathlib.Path] = []
    seen: set[str] = set()
    remove_key = os.path.normcase(str(remove_workspace.resolve())) if remove_workspace else None

    if workspaces_file and workspaces_file.exists():
        try:
            check_path(workspaces_file)
            raw = json.loads(workspaces_file.read_text(encoding="utf-8"))
            if not isinstance(raw,dict) or not isinstance(raw.get("workspaces"),list):
                raise ValueError("Expected a workspace list")
            items = raw.get("workspaces", []) if isinstance(raw, dict) else []
            for entry in items:
                if not isinstance(entry, str) or not pathlib.Path(entry).is_absolute():
                    raise ValueError("Invalid workspace")
                p = pathlib.Path(entry)
                if linked(p) or p.resolve() != p:
                    continue
                key = os.path.normcase(str(p))
                if remove_key and key == remove_key:
                    continue
                if p.exists() and p.is_dir() and key not in seen:
                    seen.add(key)
                    registered.append(p)
        except (ValueError, OSError, RuntimeError) as exc:
            raise SystemExit("Cannot read workspace registry. Original preserved. " + str(exc))

    if new_workspace:
        ws = new_workspace.resolve()
        if not ws.is_dir():
            raise SystemExit("Workspace must be an existing directory")
        key = os.path.normcase(str(ws))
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
    parser.add_argument("--cache", action=argparse.BooleanOptionalAction, default=True,
                        help="Build the offline token cache when refreshing the index")
    args = parser.parse_args()
    check_path(args.out)
    if args.workspaces_file and args.workspaces_file.resolve() == args.out.resolve():
        parser.error("Output and workspace registry must differ")

    home = pathlib.Path.home()
    roots: list[tuple[pathlib.Path, str, pathlib.Path | None]] = []
    if not args.no_home:
        roots.extend((home / sub, label, None) for label, sub in HOME_ROOTS.items())

    if args.vault_dir:
        roots.append((args.vault_dir.resolve(), "vault", None))

    ws_file = args.workspaces_file
    if ws_file is None and not args.no_home:
        ws_file = args.out.parent / "workspaces.json"

    lock_root = args.out.parent
    with state_lock(lock_root):
        active_workspaces = load_and_update_workspaces(
            ws_file,
            args.workspace,
            args.remove_workspace,
        )
        for ws in active_workspaces:
            roots.extend((ws / sub, label, ws) for label, sub in PROJECT_ROOTS.items())

        # Deduplicate by (name.lower(), workspaceRoot.lower()) keeping highest-priority source
        deduped: dict[tuple[str, str], dict[str, str]] = {}
        def _merge_items(items: Iterable[dict[str, str]]) -> None:
            for item in items:
                key = (item["name"].lower(), os.path.normcase(item.get("workspaceRoot", "")))
                existing = deduped.get(key)
                if existing is None:
                    deduped[key] = item
                else:
                    new_prio = SOURCE_PRIORITY.get(item["source"], 99)
                    old_prio = SOURCE_PRIORITY.get(existing["source"], 99)
                    if new_prio < old_prio:
                        deduped[key] = item

        for root_idx, (root, source, ws_root) in enumerate(roots):
            if root_idx and root_idx % 5 == 0:
                touch_state_lock(lock_root)
            _merge_items(scan_root(root, source, workspace_root=ws_root))

        if not args.no_home:
            for rel_cfg in HOST_MCP_CONFIGS:
                _merge_items(scan_host_mcp_config(home / rel_cfg))
            for rel_dir in HOST_MCP_DIRS:
                _merge_items(scan_host_mcp_dir(home / rel_dir))
        for ws in active_workspaces:
            _merge_items(scan_host_mcp_config(ws / ".mcp.json", workspace_root=ws))

        all_entries = sorted(deduped.values(), key=lambda x: (x["source"], x["name"].lower()))
        payload = {
            "schemaVersion": 1,
            "indexedAt": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "count": len(all_entries),
            "workspaces": [str(ws) for ws in active_workspaces],
            "skills": all_entries,
        }
        atomic_write_json(args.out, payload, indent=2)
        import discovery
        if args.cache:
            from query_index import tokenize_text
            discovery.build_cache(args.out, all_entries, tokenize_text)
        else:
            discovery.cache_path(args.out).unlink(missing_ok=True)
    print(f"Indexed {len(all_entries)} skills -> {args.out}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, OSError) as exc:
        raise SystemExit(f"Index refresh failed: {exc}")
