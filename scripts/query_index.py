#!/usr/bin/env python3
"""
Low-token query helper for /autofind Phase 1.
Matches a task query against ~/.autofind/local-index.json and ~/.autofind/catalog.json
(filtered by ~/.autofind/machine-profile.json) and prints only the top matches (~1 KB).
Standard library only.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import re
from typing import Any

STOP_WORDS = {
    "a",
    "an",
    "and",
    "are",
    "as",
    "at",
    "be",
    "by",
    "do",
    "for",
    "from",
    "how",
    "i",
    "in",
    "is",
    "it",
    "me",
    "my",
    "of",
    "on",
    "or",
    "our",
    "please",
    "run",
    "that",
    "the",
    "this",
    "to",
    "use",
    "using",
    "want",
    "with",
    "you",
    "your",
}

UI_KEYWORDS = {
    "accessibility",
    "a11y",
    "aria",
    "contrast",
    "css",
    "dashboard",
    "design",
    "figma",
    "frontend",
    "html",
    "layout",
    "mobile",
    "react",
    "responsive",
    "tailwind",
    "ui",
    "ux",
    "vue",
    "nextjs",
}

API_KEYWORDS = {
    "api",
    "auth",
    "backend",
    "endpoint",
    "express",
    "fastapi",
    "http",
    "json",
    "node",
    "postgres",
    "rest",
    "sql",
}


def tokenize(text: str) -> list[str]:
    raw = re.findall(r"[a-z0-9][a-z0-9_+-]*", text.lower())
    tokens: list[str] = []
    seen: set[str] = set()
    for tok in raw:
        if len(tok) < 2 or tok in STOP_WORDS or tok in seen:
            continue
        seen.add(tok)
        tokens.append(tok)
    if "a11y" in seen and "accessibility" not in seen:
        tokens.append("accessibility")
    if "accessibility" in seen and "a11y" not in seen:
        tokens.append("a11y")
    if "ui" in seen or "ux" in seen:
        for extra in ("frontend", "design"):
            if extra not in seen:
                tokens.append(extra)
                seen.add(extra)
    return tokens


def load_json_safe(path: pathlib.Path) -> dict[str, Any] | None:
    if not path.exists() or not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8", errors="ignore"))
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def score_skill(skill: dict[str, Any], tokens: list[str]) -> float:
    name = str(skill.get("name", "")).lower()
    desc = str(skill.get("description", "")).lower()
    source = str(skill.get("source", "")).lower()
    name_parts = set(re.findall(r"[a-z0-9]+", name))

    score = 0.0
    for tok in tokens:
        if tok in name_parts:
            score += 4.5
        elif tok in name:
            score += 3.0
        if re.search(rf"\b{re.escape(tok)}\b", desc):
            score += 2.0
        elif tok in desc:
            score += 1.0

    # Mild tie-breakers for high-signal user vault / custom skills when scores tie
    if score > 0 and source in ("vault", "workspace-vault", "workspace-skill", "antigravity-skill"):
        score += 0.25
    return score


def fits_machine(tool: dict[str, Any], profile: dict[str, Any] | None) -> tuple[bool, str]:
    if not profile:
        return True, "specs-unknown"
    ram = profile.get("ramGB")
    disk = profile.get("freeDiskGB")
    min_ram = tool.get("minRamGB") or 0
    size_mb = tool.get("approxSizeMB") or 0

    if isinstance(ram, (int, float)) and ram < min_ram:
        return False, f"needs {min_ram}GB RAM (have {ram}GB)"
    if isinstance(disk, (int, float)) and disk * 1024 < size_mb * 2:
        return False, f"low disk ({disk}GB free)"
    return True, f"fits {ram}GB RAM / {disk}GB free"


def score_tool(tool: dict[str, Any], tokens: list[str], runtimes: set[str]) -> float:
    tid = str(tool.get("id", "")).lower()
    name = str(tool.get("name", "")).lower()
    cat = str(tool.get("category", "")).lower()
    gap = str(tool.get("solvesGap", "")).lower()
    blob = f"{tid} {name} {cat} {gap}"

    # Skip recommending CLI already present in runtimes
    if tid in ("github-cli",) and "gh" in runtimes:
        return 0.0
    if tid in ("ripgrep",) and "rg" in runtimes:
        return 0.0
    if tid in ("uv",) and "uv" in runtimes:
        return 0.0

    score = 0.0
    for tok in tokens:
        if tok in tid or tok in name:
            score += 3.5
        elif tok in gap or tok in cat:
            score += 1.5
    if any(t in UI_KEYWORDS for t in tokens) and cat in ("ui-ux", "testing-browser", "code-quality"):
        score += 1.0
    if any(t in API_KEYWORDS for t in tokens) and cat in ("backend-api", "docs-research"):
        score += 1.0
    if score > 0 and any(k in blob for k in tokens):
        score += 0.5
    return score


def main() -> int:
    home = pathlib.Path.home()
    autofind_dir = home / ".autofind"

    parser = argparse.ArgumentParser(description="Query top matching local/vault skills.")
    parser.add_argument("query", nargs="+", help="Task description or search keywords.")
    parser.add_argument("--top", type=int, default=10, help="Max skills to print (default: 10).")
    parser.add_argument("--tools", type=int, default=3, help="Max catalog tools to print (default: 3).")
    parser.add_argument("--index", type=pathlib.Path, default=autofind_dir / "local-index.json")
    parser.add_argument("--profile", type=pathlib.Path, default=autofind_dir / "machine-profile.json")
    parser.add_argument("--catalog", type=pathlib.Path, default=autofind_dir / "catalog.json")
    parser.add_argument("--json", action="store_true", help="Emit JSON instead of compact text.")
    args = parser.parse_args()

    query_text = " ".join(args.query).strip()
    tokens = tokenize(query_text)

    index_data = load_json_safe(args.index)
    profile_data = load_json_safe(args.profile)
    catalog_data = load_json_safe(args.catalog)

    matched_skills: list[dict[str, Any]] = []
    total_indexed = 0
    if index_data and isinstance(index_data.get("skills"), list):
        raw_skills = index_data["skills"]
        total_indexed = len(raw_skills)
        scored = []
        for sk in raw_skills:
            if not isinstance(sk, dict):
                continue
            sc = score_skill(sk, tokens)
            if sc > 0:
                scored.append((sc, sk))
        scored.sort(key=lambda item: (-item[0], str(item[1].get("name", "")).lower()))
        matched_skills = [
            {
                "score": round(sc, 2),
                "name": sk.get("name", ""),
                "source": sk.get("source", ""),
                "description": sk.get("description", ""),
                "path": sk.get("path", ""),
            }
            for sc, sk in scored[: max(1, args.top)]
        ]

    runtimes = set(str(r).lower() for r in (profile_data or {}).get("runtimes", []))
    matched_tools: list[dict[str, Any]] = []
    if catalog_data and isinstance(catalog_data.get("tools"), list):
        scored_tools = []
        for tool in catalog_data["tools"]:
            if not isinstance(tool, dict) or tool.get("cost") != "free":
                continue
            ok, fit_note = fits_machine(tool, profile_data)
            if not ok:
                continue
            sc = score_tool(tool, tokens, runtimes)
            if sc > 0:
                scored_tools.append((sc, fit_note, tool))
        scored_tools.sort(key=lambda item: (-item[0], str(item[2].get("name", "")).lower()))
        matched_tools = [
            {
                "id": t.get("id", ""),
                "name": t.get("name", ""),
                "kind": t.get("kind", ""),
                "approxSizeMB": t.get("approxSizeMB"),
                "minRamGB": t.get("minRamGB"),
                "fitNote": fit_note,
                "installHint": t.get("installHint", ""),
                "solvesGap": t.get("solvesGap", ""),
            }
            for _, fit_note, t in scored_tools[: max(0, args.tools)]
        ]

    if args.json:
        print(
            json.dumps(
                {
                    "query": query_text,
                    "tokens": tokens,
                    "totalIndexed": total_indexed,
                    "profile": profile_data,
                    "skills": matched_skills,
                    "catalogCandidates": matched_tools,
                },
                indent=2,
            )
        )
        return 0

    print(f"QUERY_TOKENS: {', '.join(tokens) if tokens else '(none)'}")
    if index_data is None:
        print("INDEX_MISSING: Run `python ~/.autofind/scripts/build_index.py` first.")
    else:
        print(f"INDEXED_SKILLS: {total_indexed} | TOP_MATCHES ({len(matched_skills)}):")
        for item in matched_skills:
            print(f"- {item['name']} [{item['source']}] (score={item['score']}): {item['description']} -> {item['path']}")

    if profile_data:
        print(
            f"MACHINE: {profile_data.get('os')}/{profile_data.get('arch')} | "
            f"RAM={profile_data.get('ramGB')}GB | FreeDisk={profile_data.get('freeDiskGB')}GB | "
            f"Runtimes={','.join(profile_data.get('runtimes', []))}"
        )
    if matched_tools:
        print(f"FREE_UPGRADE_CANDIDATES ({len(matched_tools)}):")
        for t in matched_tools:
            print(
                f"- {t['name']} ({t['kind']}, ~{t['approxSizeMB']}MB, {t['fitNote']}): "
                f"{t['solvesGap']} | cmd: {t['installHint']}"
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
