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

import discovery
from runtime_specs import (  # noqa: E402
    CLI_RUNTIME_IDS,
    configure_stdio,
)

STOP_WORDS = {
    "a",
    "aa",
    "an",
    "and",
    "anything",
    "are",
    "as",
    "at",
    "aur",
    "bad",
    "be",
    "best",
    "bhai",
    "bhi",
    "by",
    "chahiye",
    "do",
    "everything",
    "for",
    "from",
    "good",
    "hai",
    "hain",
    "help",
    "ho",
    "hoga",
    "how",
    "i",
    "in",
    "is",
    "iska",
    "iske",
    "iski",
    "isse",
    "it",
    "ka",
    "kaise",
    "kar",
    "kardo",
    "kare",
    "karna",
    "karo",
    "ke",
    "khul",
    "ki",
    "ko",
    "ky",
    "kya",
    "lagana",
    "liye",
    "me",
    "mein",
    "more",
    "most",
    "my",
    "nahi",
    "need",
    "nhi",
    "nice",
    "of",
    "on",
    "or",
    "our",
    "par",
    "pe",
    "please",
    "raha",
    "rahe",
    "rahi",
    "really",
    "rha",
    "rhe",
    "rhi",
    "run",
    "se",
    "something",
    "that",
    "the",
    "this",
    "to",
    "toh",
    "use",
    "using",
    "very",
    "wala",
    "wale",
    "wali",
    "want",
    "with",
    "woh",
    "yeh",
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
    "investigate",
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

# Generic nouns that appear across unrelated domains and should not let single-noun
# matches outrank real domain skills.
GENERIC_NOUN_TERMS = {
    "across",
    "app",
    "apps",
    "device",
    "devices",
    "experience",
    "file",
    "files",
    "project",
    "projects",
    "reading",
    "system",
    "systems",
    "task",
    "tasks",
    "tool",
    "tools",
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
    {"perf", "performance", "lighthouse", "vitals", "speed", "bundle", "slow", "slowly"},
    {"leak", "freeze", "freezing", "hang", "oom", "heap", "lag"},
    {"sec", "security", "auth", "oauth", "vulnerability", "secret", "secrets"},
    {"ci", "cicd", "github", "workflow", "actions"},
    {"py", "python", "ruff", "uv", "pytest", "fastapi"},
    {"k8s", "kubernetes", "docker", "container"},
    {"api", "rest", "endpoint", "http", "backend"},
    {"test", "testing", "pytest", "playwright", "qa", "e2e", "browser", "mobile", "responsive"},
    {"docs", "documentation", "guide", "reference"},
    {"memory", "remember", "persist", "persistent", "knowledge"},
]

SYNONYM_MAP: dict[str, set[str]] = {}
for _group in SYNONYM_GROUPS:
    for _word in _group:
        SYNONYM_MAP.setdefault(_word, set()).update(_group - {_word})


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
            is_generic = (
                part in GENERIC_ACTION_TERMS
                or stem in GENERIC_ACTION_TERMS
                or part in GENERIC_NOUN_TERMS
                or stem in GENERIC_NOUN_TERMS
            )
            concepts.append((exact, syns, is_generic))
    return concepts


def load_json_safe(path: pathlib.Path) -> dict[str, Any] | None:
    try:
        if not path.is_file() or path.is_symlink() or path.stat().st_size > 2 * 1024 * 1024:
            return None
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def is_same_or_subpath(child: pathlib.Path, parent: pathlib.Path) -> bool:
    try:
        child.resolve().relative_to(parent.resolve())
        return True
    except (OSError, ValueError, RuntimeError):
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
            if not str(sk.get("source", "")).startswith("workspace-"):
                filtered.append(sk)
            continue
        if (active_ws is not None and pathlib.Path(ws_root_str).is_absolute()
                and is_same_or_subpath(active_ws, pathlib.Path(ws_root_str))):
            filtered.append(sk)
    return filtered


def rank_skills(skills: list[dict[str, Any]], query_text: str, top_n: int, *, prepared=None, coverage=None) -> tuple[list[dict[str, Any]], list[str]]:
    raw_query = tokenize_text(query_text, expand_synonyms=False, unique=True)
    expanded_query = tokenize_text(query_text, expand_synonyms=True, unique=True)
    concepts = extract_query_concepts(query_text)
    if not expanded_query or not skills:
        return [], raw_query

    raw_set = set(raw_query)
    docs: list[tuple[dict[str, Any], collections.Counter[str], collections.Counter[str], int]] = []
    df: collections.Counter[str] = collections.Counter()
    total_desc_len = 0

    if prepared is None:
        for sk in skills:
            if not isinstance(sk, dict):
                continue
            name_tf, desc_tf = [collections.Counter(tokenize_text(str(sk.get(k, "")), unique=False))
                                for k in ("name", "description")]
            dl = max(sum(desc_tf.values()), 1)
            total_desc_len += dl
            df.update(name_tf.keys() | desc_tf.keys())
            docs.append((sk, name_tf, desc_tf, dl))
        n_docs = len(docs)
    else:
        lengths, sparse, positions = prepared
        n_docs = len(skills)
        for sk in skills:
            pos = positions[id(sk)]
            total_desc_len += lengths[pos]
            if pos in sparse:
                name_tf, desc_tf = sparse[pos]
                df.update(name_tf.keys() | desc_tf.keys())
                docs.append((sk, name_tf, desc_tf, lengths[pos]))
    if n_docs == 0:
        return [], raw_query

    avg_dl = total_desc_len / n_docs
    k1 = 1.4
    b = 0.6

    scored: list[tuple[float, dict[str, Any]]] = []
    active_concepts = [c for c in concepts if not c[2]] or concepts
    for sk, name_tf, desc_tf, dl in docs:
        doc_terms = set(name_tf.keys()) | set(desc_tf.keys())
        score = 0.0
        for qtok in expanded_query:
            doc_freq = df.get(qtok, 0)
            if doc_freq == 0:
                continue
            idf = math.log(1.0 + (n_docs - doc_freq + 0.5) / (doc_freq + 0.5))
            is_generic_noun = qtok in GENERIC_NOUN_TERMS
            is_generic_verb = qtok in GENERIC_ACTION_TERMS
            if qtok in raw_set:
                q_weight = 0.12 if is_generic_noun else (0.45 if is_generic_verb else 1.0)
            else:
                q_weight = 0.45

            ntf = name_tf.get(qtok, 0)
            if ntf > 0:
                name_mult = 0.5 if is_generic_noun else 3.5
                score += q_weight * name_mult * idf * (1.0 + 0.25 * (ntf - 1))

            dtf = desc_tf.get(qtok, 0)
            if dtf > 0:
                denom = dtf + k1 * (1.0 - b + b * (dl / max(avg_dl, 1.0)))
                bm25_tf = (dtf * (k1 + 1.0)) / denom
                score += q_weight * idf * bm25_tf

        if score <= 0:
            continue

        if concepts:
            matched_concepts = 0.0
            exact_hits = set()
            related = False
            for i, (exact_forms, syn_forms, generic) in enumerate(active_concepts):
                if doc_terms & exact_forms:
                    matched_concepts += 1.0
                    if not generic:
                        exact_hits.add(i)
                elif doc_terms & syn_forms:
                    matched_concepts += 0.65
                    related |= not generic
            if coverage is not None:
                coverage[id(sk)] = (exact_hits, related)
            if matched_concepts == 0.0:
                score *= 0.2
            elif len(active_concepts) >= 3 and matched_concepts < 1.25 and score < 11.0:
                # Abstain on unrelated multi-word prompts with only incidental weak overlap
                continue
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
        if coverage is not None:
            coverage[sname] = coverage.pop(id(sk), (set(), False))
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
        return False, "specs-unknown"
    ram = profile.get("ramGB")
    disk = profile.get("freeDiskGB")
    min_ram = tool.get("minRamGB") or 0
    size_mb = tool.get("approxSizeMB") or 0

    if not all(type(x) in (int, float) and 0 <= x < 1e12 for x in (ram,disk,min_ram,size_mb)):
        return False, "specs-unknown"
    if ram < min_ram:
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
    top: int | None = None,
    tools_limit: int | None = None,
    mode: str = "balanced",
    use_cache: bool = True,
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

    if tools_limit is None:
        tools_limit = discovery.MODES[mode][2]
    try:
        if idx_path.is_symlink() or not idx_path.is_file() or idx_path.stat().st_size > discovery.MAX_INDEX:
            raise ValueError("Invalid index")
        raw = idx_path.read_bytes()
        index_data = json.loads(raw)
        rows = index_data["skills"]
        if not isinstance(rows, list) or not all(isinstance(x, dict) and
                all(isinstance(x.get(k, ""), str) for k in
                    ("name","source","description","path","workspaceRoot")) and
                0 < len(x.get("name", "")) <= 128 and len(x.get("description","")) <= 1024
                for x in rows):
            raise ValueError("Invalid skill records")
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        index_data = None
    profile_data = load_json_safe(prof_path)
    catalog_data = load_json_safe(cat_path)

    raw_skills = index_data.get("skills", []) if index_data and isinstance(index_data.get("skills"), list) else []
    active_ws = workspace_dir if workspace_dir is not None else pathlib.Path.cwd()
    eligible_skills = filter_skills_by_workspace(
        raw_skills,
        active_ws,
        include_all_workspaces=include_all_workspaces,
    )

    expanded_tokens = tokenize_text(query_text, expand_synonyms=True, unique=True)
    cache = None
    if use_cache and index_data:
        cache = discovery.read_cache(idx_path, raw, len(raw_skills), expanded_tokens)
    prepared = (*cache, {id(sk): i for i, sk in enumerate(raw_skills)}) if cache else None
    coverage = {}
    ranked, query_tokens = rank_skills(eligible_skills, query_text, len(eligible_skills),
                                       prepared=prepared, coverage=coverage)
    matched_skills = discovery.select(ranked, mode, top, coverage)
    if profile_data and not isinstance(profile_data.get("runtimes", []), list):
        profile_data = None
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
            if not isinstance(tool.get("tags"),list) or not isinstance(tool.get("id"), str):
                continue
            sc = score_tool(tool, query_tokens, runtimes)
            if sc > 1.5:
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
        "mode": mode,
        "review": discovery.review_flags(query_text),
        "cache": "hit" if cache else ("miss" if use_cache else "off"),
        "omitted": len(ranked) > len(matched_skills),
        "query": query_text,
        "tokens": query_tokens,
        "indexPresent": index_data is not None,
        "totalIndexed": len(raw_skills),
        "eligibleSkills": len(eligible_skills),
        "profile": profile_data,
        "skills": matched_skills,
        "catalogCandidates": matched_tools,
    }


def add_query_options(parser):
    home = pathlib.Path.home() / ".autofind"
    parser.add_argument("query", nargs="+", help="Short non-sensitive task keywords")
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--mode", choices=discovery.MODES, default="balanced")
    for mode in discovery.MODES:
        group.add_argument("--"+mode, dest="mode", action="store_const", const=mode)
    parser.add_argument("--top", type=int, help="Explicit top N, bypass adaptive truncation (1–100)")
    parser.add_argument("--tools", type=int, help="Catalog suggestions (0–5)")
    parser.add_argument("--workspace", type=pathlib.Path, help="Current workspace")
    parser.add_argument("--all-workspaces", action="store_true", help="Explicit cross-project search")
    parser.add_argument("--index", type=pathlib.Path, default=home / "local-index.json")
    parser.add_argument("--profile", type=pathlib.Path, default=home / "machine-profile.json")
    parser.add_argument("--catalog", type=pathlib.Path, default=home / "catalog.json")
    parser.add_argument("--stats", action="store_true", help="Measure output before stats")
    parser.add_argument("--no-cache", action="store_true")
    display = parser.add_mutually_exclusive_group()
    display.add_argument("--json", action="store_true", help="Full structured metadata including paths")
    display.add_argument("--details", action="store_true", help="Show paths and metadata")


def run_query(args, parser):
    task = " ".join(args.query).strip()
    if not task or len(task) > 2048 or len(tokenize_text(task)) > 128:
        parser.error("Use 1–2048 characters and up to 128 search terms")
    if args.top is not None and not 1 <= args.top <= 100:
        parser.error("--top must be 1–100")
    if args.tools is not None and not 0 <= args.tools <= 5:
        parser.error("--tools must be 0–5")
    result = query_all(task, top=args.top, tools_limit=args.tools, index_path=args.index,
                       profile_path=args.profile, catalog_path=args.catalog, workspace_dir=args.workspace,
                       include_all_workspaces=args.all_workspaces, mode=args.mode, use_cache=not args.no_cache)
    if not (args.details or args.json or args.top or args.tools is not None):
        discovery.fit_summary(result, args.mode)
    output = discovery.serialize(result, args.mode, details=args.details, as_json=args.json, stats=args.stats)
    sys.stdout.buffer.write(output.encode("utf-8"))
    return 0 if result["indexPresent"] else 2


def main():
    configure_stdio()
    parser = argparse.ArgumentParser(description="Search local skills")
    add_query_options(parser)
    return run_query(parser.parse_args(), parser)


if __name__ == "__main__":
    raise SystemExit(main())
