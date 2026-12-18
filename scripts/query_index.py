#!/usr/bin/env python3
"""
Low-token BM25 + synonym query helper for /autofind Phase 1.
Matches a task query against ~/.autofind/local-index.json and ~/.autofind/catalog.json
(filtered by ~/.autofind/machine-profile.json) and prints only the top matches.
Standard library only.
"""

from __future__ import annotations

import argparse
import collections
import json
import math
import pathlib
import re
import sys
from typing import Any

SCRIPTS_DIR = pathlib.Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from runtime_specs import (  # noqa: E402
    APP_NAME,
    APP_SYMBOL,
    CLI_RUNTIME_IDS,
    VERSION,
    configure_stdio,
    get_palette,
)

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
    "need",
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

GENERIC_ACTION_TERMS = {
    "add",
    "audit",
    "build",
    "check",
    "clean",
    "create",
    "debug",
    "fix",
    "improve",
    "make",
    "manage",
    "optimize",
    "optimiz",
    "review",
    "setup",
    "test",
    "update",
    "write",
}

# Technical keywords whose trailing letters look like English inflections (-s/-es)
# and must be preserved verbatim during stemming.
PROTECTED_TECH_TERMS = {
    "a11y",
    "analytics",
    "aws",
    "axios",
    "css",
    "devops",
    "docs",
    "express",
    "expressjs",
    "https",
    "i18n",
    "iaas",
    "ios",
    "jenkins",
    "k8s",
    "keras",
    "kubernetes",
    "l10n",
    "linux",
    "macos",
    "metrics",
    "nestjs",
    "nextjs",
    "oauth",
    "paas",
    "pandas",
    "postgres",
    "postgresql",
    "prometheus",
    "reactjs",
    "redis",
    "saas",
    "scss",
    "serverless",
    "stats",
    "tools",
    "travis",
    "vuejs",
}

SYNONYM_GROUPS = [
    {"db", "database", "sql", "postgres", "postgresql", "mysql", "sqlite"},
    {"fe", "frontend", "react", "nextjs", "vue", "html", "css", "tailwind"},
    {"ui", "ux", "design", "figma", "layout", "a11y", "accessibility", "contrast"},
    {"perf", "performance", "lighthouse", "vitals", "speed", "bundle"},
    {"sec", "security", "auth", "oauth", "vulnerability", "secret", "secrets"},
    {"ci", "cicd", "github", "workflow", "actions"},
    {"py", "python", "ruff", "uv", "pytest", "fastapi"},
    {"k8s", "kubernetes", "docker", "container"},
    {"api", "rest", "endpoint", "http", "backend"},
    {"test", "testing", "playwright", "qa", "e2e", "browser"},
    {"docs", "documentation", "guide", "reference"},
]

SYNONYM_MAP: dict[str, set[str]] = {}
for _group in SYNONYM_GROUPS:
    for _word in _group:
        SYNONYM_MAP[_word] = set(_group) - {_word}


def light_stem(word: str) -> str:
    if len(word) <= 3 or word in PROTECTED_TECH_TERMS:
        return word
    if word.endswith(("ss", "js")):
        return word
    for suffix in ("ation", "izing", "ising", "ment", "ness", "ing", "ies", "ed", "es", "ly", "s"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 3:
            if suffix == "ies":
                return word[:-3] + "y"
            return word[: -len(suffix)]
    return word


def tokenize_text(
    text: str,
    *,
    expand_synonyms: bool = False,
    unique: bool = True,
) -> list[str]:
    """
    Tokenize text into base tokens + stems.
    Set unique=False for documents so Counter() preserves real term frequencies (BM25 tf).
    """
    raw = re.findall(r"[a-z0-9][a-z0-9_+-]*", text.lower())
    base_tokens: list[str] = []
    seen: set[str] = set()

    for tok in raw:
        parts = [tok] + [p for p in re.split(r"[-_+]", tok) if p and p != tok]
        for part in parts:
            if len(part) < 2 or part in STOP_WORDS:
                continue
            stem = light_stem(part)
            forms = (part,) if stem == part else (part, stem)
            for form in forms:
                if len(form) < 2:
                    continue
                if unique:
                    if form not in seen:
                        seen.add(form)
                        base_tokens.append(form)
                else:
                    base_tokens.append(form)

    if not expand_synonyms:
        return base_tokens

    expanded = list(base_tokens)
    seen_all = set(base_tokens)
    for tok in base_tokens:
        for syn in sorted(SYNONYM_MAP.get(tok, ())):
            for form in (syn, light_stem(syn)):
                if len(form) >= 2 and form not in seen_all:
                    seen_all.add(form)
                    expanded.append(form)
    return expanded


def extract_query_concepts(query_text: str) -> list[tuple[set[str], set[str], bool]]:
    """Build per-word concept groups for coordination scoring & generic verb dampening."""
    raw = re.findall(r"[a-z0-9][a-z0-9_+-]*", query_text.lower())
    concepts: list[tuple[set[str], set[str], bool]] = []
    for tok in raw:
        parts = [tok] + [p for p in re.split(r"[-_+]", tok) if p and p != tok]
        for part in parts:
            if len(part) < 2 or part in STOP_WORDS:
                continue
            stem = light_stem(part)
            exact = {part} if len(part) >= 2 else set()
            if len(stem) >= 2:
                exact.add(stem)
            syns: set[str] = set()
            for form in list(exact):
                for syn in SYNONYM_MAP.get(form, ()):
                    syns.add(syn)
                    syns.add(light_stem(syn))
            syns -= exact
            is_generic = part in GENERIC_ACTION_TERMS or stem in GENERIC_ACTION_TERMS
            concepts.append((exact, syns, is_generic))
    return concepts


def load_json_safe(path: pathlib.Path) -> dict[str, Any] | None:
    if not path.exists() or not path.is_file():
        return None
    try:
        data = json.loads(path.read_text(encoding="utf-8", errors="ignore"))
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def is_same_or_subpath(child: pathlib.Path, parent: pathlib.Path) -> bool:
    try:
        child.resolve().relative_to(parent.resolve())
        return True
    except (OSError, ValueError):
        return False


def filter_skills_by_workspace(
    skills: list[dict[str, Any]],
    workspace_dir: pathlib.Path | None,
    *,
    include_all_workspaces: bool = False,
) -> list[dict[str, Any]]:
    """
    Prevent skills scoped to unrelated projects from leaking into another project's results.
    Skills without a workspaceRoot (global/vault/plugin skills) are always eligible.
    """
    if include_all_workspaces:
        return [s for s in skills if isinstance(s, dict)]

    active_ws = workspace_dir.resolve() if workspace_dir else None
    filtered: list[dict[str, Any]] = []
    for sk in skills:
        if not isinstance(sk, dict):
            continue
        ws_root_str = str(sk.get("workspaceRoot", "")).strip()
        if not ws_root_str:
            filtered.append(sk)
            continue
        if active_ws is not None and is_same_or_subpath(active_ws, pathlib.Path(ws_root_str)):
            filtered.append(sk)
    return filtered


def rank_skills(skills: list[dict[str, Any]], query_text: str, top_n: int) -> tuple[list[dict[str, Any]], list[str]]:
    raw_query = tokenize_text(query_text, expand_synonyms=False, unique=True)
    expanded_query = tokenize_text(query_text, expand_synonyms=True, unique=True)
    concepts = extract_query_concepts(query_text)
    if not expanded_query or not skills:
        return [], raw_query

    raw_set = set(raw_query)
    docs: list[tuple[dict[str, Any], collections.Counter[str], collections.Counter[str], int]] = []
    df: collections.Counter[str] = collections.Counter()
    total_desc_len = 0

    for sk in skills:
        if not isinstance(sk, dict):
            continue
        name = str(sk.get("name", ""))
        desc = str(sk.get("description", ""))
        name_toks = tokenize_text(name, expand_synonyms=False, unique=False)
        desc_toks = tokenize_text(desc, expand_synonyms=False, unique=False)
        name_tf = collections.Counter(name_toks)
        desc_tf = collections.Counter(desc_toks)
        total_desc_len += max(len(desc_toks), 1)
        for term in set(name_toks) | set(desc_toks):
            df[term] += 1
        docs.append((sk, name_tf, desc_tf, max(len(desc_toks), 1)))

    n_docs = len(docs)
    if n_docs == 0:
        return [], raw_query

    avg_dl = total_desc_len / n_docs
    k1 = 1.4
    b = 0.6

    scored: list[tuple[float, dict[str, Any]]] = []
    for sk, name_tf, desc_tf, dl in docs:
        doc_terms = set(name_tf.keys()) | set(desc_tf.keys())
        score = 0.0
        for qtok in expanded_query:
            doc_freq = df.get(qtok, 0)
            if doc_freq == 0:
                continue
            idf = math.log(1.0 + (n_docs - doc_freq + 0.5) / (doc_freq + 0.5))
            is_generic = qtok in GENERIC_ACTION_TERMS
            q_weight = (0.45 if is_generic else 1.0) if qtok in raw_set else 0.45

            ntf = name_tf.get(qtok, 0)
            if ntf > 0:
                score += q_weight * 3.5 * idf * (1.0 + 0.25 * (ntf - 1))

            dtf = desc_tf.get(qtok, 0)
            if dtf > 0:
                denom = dtf + k1 * (1.0 - b + b * (dl / max(avg_dl, 1.0)))
                bm25_tf = (dtf * (k1 + 1.0)) / denom
                score += q_weight * idf * bm25_tf

        if score <= 0:
            continue

        if concepts:
            domain_concepts = [c for c in concepts if not c[2]]
            active_concepts = domain_concepts if domain_concepts else concepts
            matched_concepts = 0.0
            for exact_forms, syn_forms, _ in active_concepts:
                if doc_terms & exact_forms:
                    matched_concepts += 1.0
                elif doc_terms & syn_forms:
                    matched_concepts += 0.65
            if matched_concepts == 0.0:
                score *= 0.2
            else:
                coord = (matched_concepts / len(active_concepts)) ** 1.15
                score *= 0.35 + 0.65 * coord

        source = str(sk.get("source", "")).lower()
        if source in ("vault", "workspace-vault", "workspace-skill", "antigravity-skill"):
            score += 0.15

        scored.append((score, sk))

    scored.sort(key=lambda item: (-item[0], str(item[1].get("name", "")).lower()))

    matched: list[dict[str, Any]] = []
    seen_names: set[str] = set()
    for sc, sk in scored:
        sname = str(sk.get("name", ""))
        key = sname.lower()
        if key in seen_names:
            continue
        seen_names.add(key)
        matched.append(
            {
                "score": round(sc, 2),
                "name": sname,
                "source": sk.get("source", ""),
                "description": sk.get("description", ""),
                "path": sk.get("path", ""),
            }
        )
        if len(matched) >= max(1, top_n):
            break

    return matched, raw_query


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
    cli_bin = CLI_RUNTIME_IDS.get(tid)
    if cli_bin and cli_bin in runtimes:
        return 0.0

    name_toks = set(tokenize_text(f"{tid} {tool.get('name', '')}"))
    tag_toks = set(tokenize_text(" ".join(str(x) for x in (tool.get("tags") or []))))
    gap_toks = set(tokenize_text(f"{tool.get('category', '')} {tool.get('solvesGap', '')}"))

    score = 0.0
    for tok in tokens:
        if tok in name_toks:
            score += 4.0
        elif tok in tag_toks:
            score += 2.8
        elif tok in gap_toks:
            score += 1.4
    return score


def query_all(
    query_text: str,
    *,
    top: int = 15,
    tools_limit: int = 3,
    index_path: pathlib.Path | None = None,
    profile_path: pathlib.Path | None = None,
    catalog_path: pathlib.Path | None = None,
    workspace_dir: pathlib.Path | None = None,
    include_all_workspaces: bool = False,
) -> dict[str, Any]:
    autofind_dir = pathlib.Path.home() / ".autofind"
    idx_path = index_path or (autofind_dir / "local-index.json")
    prof_path = profile_path or (autofind_dir / "machine-profile.json")
    cat_path = catalog_path or (autofind_dir / "catalog.json")

    index_data = load_json_safe(idx_path)
    profile_data = load_json_safe(prof_path)
    catalog_data = load_json_safe(cat_path)

    raw_skills = index_data.get("skills", []) if index_data and isinstance(index_data.get("skills"), list) else []
    active_ws = workspace_dir if workspace_dir is not None else pathlib.Path.cwd()
    eligible_skills = filter_skills_by_workspace(
        raw_skills,
        active_ws,
        include_all_workspaces=include_all_workspaces,
    )
    matched_skills, query_tokens = rank_skills(eligible_skills, query_text, top)

    expanded_tokens = tokenize_text(query_text, expand_synonyms=True, unique=True)
    runtimes = {str(r).lower() for r in (profile_data or {}).get("runtimes", [])}

    matched_tools: list[dict[str, Any]] = []
    if catalog_data and isinstance(catalog_data.get("tools"), list):
        scored_tools = []
        for tool in catalog_data["tools"]:
            if not isinstance(tool, dict) or tool.get("cost") != "free":
                continue
            ok, fit_note = fits_machine(tool, profile_data)
            if not ok:
                continue
            sc = score_tool(tool, expanded_tokens, runtimes)
            if sc > 0:
                scored_tools.append((sc, fit_note, tool))
        scored_tools.sort(key=lambda item: (-item[0], str(item[2].get("name", "")).lower()))
        matched_tools = [
            {
                "id": t.get("id", ""),
                "name": t.get("name", ""),
                "kind": t.get("kind", ""),
                "score": round(sc, 2),
                "approxSizeMB": t.get("approxSizeMB"),
                "minRamGB": t.get("minRamGB"),
                "fitNote": fit_note,
                "installHint": t.get("installHint", ""),
                "solvesGap": t.get("solvesGap", ""),
            }
            for sc, fit_note, t in scored_tools[: max(0, tools_limit)]
        ]

    return {
        "query": query_text,
        "tokens": query_tokens,
        "indexPresent": index_data is not None,
        "totalIndexed": len(raw_skills),
        "eligibleSkills": len(eligible_skills),
        "profile": profile_data,
        "skills": matched_skills,
        "catalogCandidates": matched_tools,
    }


def main() -> int:
    configure_stdio()
    autofind_dir = pathlib.Path.home() / ".autofind"
    parser = argparse.ArgumentParser(description="BM25 + synonym matcher for local/vault skills.")
    parser.add_argument("query", nargs="+", help="Task description or search keywords.")
    parser.add_argument("--top", type=int, default=15, help="Max skills to print (default: 15).")
    parser.add_argument("--tools", type=int, default=3, help="Max catalog tools to print (default: 3).")
    parser.add_argument("--workspace", type=pathlib.Path, default=None, help="Active project directory for workspace skill scoping.")
    parser.add_argument("--all-workspaces", action="store_true", help="Include skills from all registered workspaces.")
    parser.add_argument("--index", type=pathlib.Path, default=autofind_dir / "local-index.json")
    parser.add_argument("--profile", type=pathlib.Path, default=autofind_dir / "machine-profile.json")
    parser.add_argument("--catalog", type=pathlib.Path, default=autofind_dir / "catalog.json")
    parser.add_argument("--json", action="store_true", help="Emit JSON instead of compact text.")
    args = parser.parse_args()

    result = query_all(
        " ".join(args.query).strip(),
        top=args.top,
        tools_limit=args.tools,
        index_path=args.index,
        profile_path=args.profile,
        catalog_path=args.catalog,
        workspace_dir=args.workspace,
        include_all_workspaces=args.all_workspaces,
    )

    if args.json:
        print(json.dumps(result, indent=2))
        return 0

    pal = get_palette(sys.stdout)
    print(f"{pal.brand(f'{APP_SYMBOL} {APP_NAME}')} {pal.dim(f'v{VERSION}')} {pal.dim('·')} query")
    print(f"{pal.dim('Tokens:')} {', '.join(result['tokens']) if result['tokens'] else '(none)'}")
    if not result["indexPresent"]:
        print(pal.warn("Index missing: Run `python ~/.autofind/scripts/build_index.py` first."))
    else:
        skills = result["skills"]
        print(f"{pal.bold('Indexed:')} {result['totalIndexed']} | {pal.bold('Matches:')} {len(skills)}")
        for item in skills:
            score_tag = pal.accent(f"[{item['score']}]")
            src_tag = pal.dim(f"({item['source']})")
            print(f"  - {pal.bold(item['name'])} {src_tag} {score_tag}: {item['description']} -> {item['path']}")

    prof = result["profile"]
    if prof:
        print(
            f"{pal.dim('Machine:')} {prof.get('os')}/{prof.get('arch')} · "
            f"RAM {prof.get('ramGB')} GB · Free {prof.get('freeDiskGB')} GB · "
            f"Runtimes {','.join(prof.get('runtimes', []))}"
        )
    if result["catalogCandidates"]:
        print(f"{pal.bold('Free upgrades')} ({len(result['catalogCandidates'])}):")
        for t in result["catalogCandidates"]:
            print(
                f"  - {pal.bold(t['name'])} ({t['kind']}, ~{t['approxSizeMB']}MB, {t['fitNote']}): "
                f"{t['solvesGap']} | {pal.accent(t['installHint'])}"
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
