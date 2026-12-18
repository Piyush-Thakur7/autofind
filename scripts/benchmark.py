#!/usr/bin/env python3
"""Offline, synthetic discovery benchmark. No Git history or user index required."""
from __future__ import annotations

import json
import math
import os
import pathlib
import platform
import random
import statistics
import subprocess
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import discovery
import query_index as q

CORPUS: list[dict[str, str]] = [
    {"name": "supabase-postgres-best-practices", "source": "antigravity-plugin", "description": "Postgres SQL optimization, indexing, vacuuming, and schema best practices."},
    {"name": "agency-database-optimizer", "source": "antigravity-skill", "description": "Database schema design, query optimization, PostgreSQL, MySQL, and indexing strategies."},
    {"name": "bigquery-sql", "source": "antigravity-skill", "description": "BigQuery SQL query tuning, partitioning, clustering, and cost reduction."},
    {"name": "sqlite-migration-helper", "source": "vault", "description": "SQLite database migrations, pragma tuning, and local SQL schema verification."},
    {"name": "a11y-debugging", "source": "antigravity-plugin", "description": "Web accessibility auditing: ARIA labels, color contrast, focus states, semantic HTML."},
    {"name": "vercel-react-best-practices", "source": "antigravity-plugin", "description": "React and NextJS frontend rendering, Server Components, hooks, and bundle optimization."},
    {"name": "agency-frontend-developer", "source": "antigravity-skill", "description": "Modern frontend UI architecture using React, Vue, CSS layouts, and responsive design."},
    {"name": "tailwind-css-tokens", "source": "vault", "description": "Responsive CSS grid, dark mode variables, and Tailwind utility composition."},
    {"name": "debug-optimize-lcp", "source": "antigravity-plugin", "description": "Optimize Largest Contentful Paint and Core Web Vitals loading performance."},
    {"name": "performance-profiler", "source": "antigravity-skill", "description": "Lighthouse performance auditing, JS bundle splitting, and latency profiling."},
    {"name": "python-ruff-lint", "source": "vault", "description": "Run fast Python ruff linting, formatting, type hygiene, and bandit security checks."},
    {"name": "uv-python-packaging", "source": "antigravity-plugin", "description": "Manage Python virtual environments, pyproject dependencies, and uv lockfiles cleanly."},
    {"name": "fastapi-backend-builder", "source": "vault", "description": "Build Python FastAPI REST endpoints, Pydantic schemas, and async DB sessions."},
    {"name": "gitleaks-secret-audit", "source": "vault", "description": "Scan git history and working trees for leaked API keys, tokens, and secrets."},
    {"name": "agency-security-architect", "source": "antigravity-skill", "description": "Threat modeling, OAuth trust boundaries, defense-in-depth, and auth hardening."},
    {"name": "osv-dependency-scan", "source": "vault", "description": "Audit npm and Python lockfiles for known CVE vulnerabilities with OSV scanner."},
    {"name": "docker-k8s-deployer", "source": "vault", "description": "Containerize services with multi-stage Dockerfiles and Kubernetes k8s manifests."},
    {"name": "github-actions-cicd", "source": "antigravity-skill", "description": "Design fast GitHub Actions CI/CD workflows, caching, and automated PR test gates."},
    {"name": "playwright-browser-qa", "source": "antigravity-plugin", "description": "Automated end-to-end Playwright browser tests, mobile viewport checks, and DOM assertions."},
    {"name": "hurl-api-tester", "source": "vault", "description": "Run declarative HTTP and REST API endpoint contract tests with Hurl assertions."},
    {"name": "express-rest-api", "source": "vault", "description": "Build Node.js Express REST APIs, middleware error handlers, and rate limiters."},
    {"name": "context7-mcp", "source": "antigravity-plugin", "description": "Fetch live version-accurate framework and library documentation via Context7 MCP."},
    {"name": "mcp-memory-graph", "source": "vault", "description": "Persist structured architecture notes and entity relations across sessions in memory graph."},
    {"name": "shellcheck-posix-lint", "source": "vault", "description": "Lint bash and POSIX shell installer scripts for quoting bugs and portability."},
    {"name": "knip-deadcode-cleaner", "source": "vault", "description": "Find unused files, dead TypeScript exports, and orphaned npm dependencies."},
    {"name": "figma-design-tokens", "source": "antigravity-plugin", "description": "Inspect Figma frames and extract consistent UI design tokens and components."},
    {"name": "pytest-unit-runner", "source": "vault", "description": "Write isolated Python pytest fixtures, parametrized unit tests, and mocks."},
    {"name": "oauth-jwt-debugger", "source": "vault", "description": "Diagnose OAuth2 PKCE flows, JWT expiry claims, and CORS cookie security headers."},
    # Intentional realistic distractors / generic-verb noise skills
    {"name": "generic-code-optimizer", "source": "vault", "description": "Optimize general code quality, optimize loops, optimize naming, and clean files."},
    {"name": "app-scaffold-helper", "source": "vault", "description": "Create and build project boilerplate directories cleanly."},
    {"name": "quick-project-auditor", "source": "vault", "description": "Audit files and run quick sanity checks before commits."},
    {"name": "multi-purpose-fixer", "source": "vault", "description": "Fix bugs, test changes, and update documentation across files."},
]

LABELLED_QUERIES: list[tuple[str, set[str]]] = [
    ("optimize postgres db sql latency", {"supabase-postgres-best-practices", "agency-database-optimizer"}),
    ("slow postgresql index query tuning", {"supabase-postgres-best-practices", "agency-database-optimizer"}),
    ("bigquery sql cost partitioning", {"bigquery-sql"}),
    ("sqlite local database migration schema", {"sqlite-migration-helper"}),
    ("audit react accessibility contrast bugs", {"a11y-debugging"}),
    ("fix aria labels and keyboard focus html", {"a11y-debugging"}),
    ("nextjs frontend server components hooks", {"vercel-react-best-practices"}),
    ("responsive css tailwind grid layout", {"tailwind-css-tokens", "agency-frontend-developer"}),
    ("improve lcp core web vitals speed", {"debug-optimize-lcp", "performance-profiler"}),
    ("lighthouse performance bundle audit", {"performance-profiler", "debug-optimize-lcp"}),
    ("check py formatting and ruff lint", {"python-ruff-lint"}),
    ("manage python venv uv dependencies", {"uv-python-packaging"}),
    ("build fastapi pydantic async rest endpoint", {"fastapi-backend-builder"}),
    ("scan git commits for leaked api secrets", {"gitleaks-secret-audit"}),
    ("threat modeling auth oauth security review", {"agency-security-architect", "oauth-jwt-debugger"}),
    ("check npm lockfile cve vulnerabilities", {"osv-dependency-scan"}),
    ("write k8s deployment and docker container", {"docker-k8s-deployer"}),
    ("setup github actions ci workflow caching", {"github-actions-cicd"}),
    ("e2e playwright browser mobile responsive qa", {"playwright-browser-qa"}),
    ("test http rest api assertions", {"hurl-api-tester", "express-rest-api"}),
    ("nodejs express middleware error handler", {"express-rest-api"}),
    ("lookup live docs for react sdk", {"context7-mcp"}),
    ("save decisions in persistent memory graph", {"mcp-memory-graph"}),
    ("lint bash sh scripts for quoting bugs", {"shellcheck-posix-lint"}),
    ("remove unused typescript exports deadcode", {"knip-deadcode-cleaner"}),
    ("extract ui design tokens from figma frames", {"figma-design-tokens"}),
    ("write pytest fixtures and unit mocks", {"pytest-unit-runner"}),
    ("debug oauth2 pkce jwt cookie headers", {"oauth-jwt-debugger"}),
    ("postgres vacuum schema best practices", {"supabase-postgres-best-practices"}),
    ("css dark mode variables frontend ui", {"tailwind-css-tokens", "agency-frontend-developer"}),
    ("k8s container orchestration dockerfile", {"docker-k8s-deployer"}),
    ("python bandit security ruff checks", {"python-ruff-lint"}),
]

# Unseen held-out set (multi-intent, Resence-like optimization, Hinglish, and unrelated abstention prompts).
HELD_OUT_QUERIES: list[tuple[str, set[str]]] = [
    ("reduce website js bundle size and optimize lcp speed", {"performance-profiler", "debug-optimize-lcp"}),
    ("build analytics dashboard ui in react and verify mobile viewport", {"agency-frontend-developer", "playwright-browser-qa"}),
    ("secure oauth login cookies and threat model user roles", {"agency-security-architect", "oauth-jwt-debugger"}),
    ("website slow khul rahi hai lcp aur bundle fast karna hai", {"performance-profiler", "debug-optimize-lcp"}),
    ("database mein slow sql query aa rahi hai index lagana hai", {"supabase-postgres-best-practices", "agency-database-optimizer"}),
    ("react app mein keyboard focus aur contrast check karna hai", {"a11y-debugging"}),
    ("find dead typescript code and check npm dependencies for cve", {"knip-deadcode-cleaner", "osv-dependency-scan"}),
    ("add pre-commit secret scan and automated pr checks on github", {"gitleaks-secret-audit", "github-actions-cicd"}),
    ("deploy container cluster with dockerfile and test http endpoints", {"docker-k8s-deployer", "hurl-api-tester"}),
    ("check shell installer portability and run python unit mocks", {"shellcheck-posix-lint", "pytest-unit-runner"}),
    ("convert figma color spacing tokens to tailwind dark theme", {"figma-design-tokens", "tailwind-css-tokens"}),
    ("create fastapi service backed by sqlite schema migrations", {"fastapi-backend-builder", "sqlite-migration-helper"}),
    ("fetch official nextjs app router docs and remember architecture", {"context7-mcp", "mcp-memory-graph"}),
    ("best places to visit in goa", set()),
    ("cricket match score yesterday", set()),
    ("homemade pasta tomato sauce recipe", set()),
]


def make_synthetic_corpus(total_size: int) -> list[dict[str, str]]:
    rng = random.Random(42)
    topics = ["react", "sql", "python", "docker", "security", "api", "testing", "css", "cli", "git"]
    verbs = ["analyze", "check", "configure", "inspect", "manage", "monitor", "validate"]
    skills = [dict(item, path=f"/synth/core/{item['name']}/SKILL.md") for item in CORPUS]
    idx = 0
    while len(skills) < total_size:
        t1 = topics[idx % len(topics)]
        t2 = topics[(idx * 3 + 1) % len(topics)]
        v = verbs[idx % len(verbs)]
        name = f"synthetic-{t1}-{t2}-{idx}"
        skills.append(
            {
                "name": name,
                "source": "antigravity-plugin",
                "description": f"{v.title()} general {t1} workflows and {t2} artifacts for team automation.",
                "path": f"/synth/noise/{name}/SKILL.md",
            }
        )
        idx += 1
    rng.shuffle(skills)
    return skills


def _p95(values: list[float]) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, math.ceil(0.95 * len(ordered)) - 1))
    return round(ordered[idx], 2)


def score(rows):
    keys = ("precisionAt5", "recallAt5", "mrrAt5", "meanBytes", "meanReturned")
    metrics = {k: round(statistics.mean(col), 4) for k, col in zip(keys, zip(*rows))}
    latencies = [r[5] for r in rows]
    metrics["medianMs"] = round(statistics.median(latencies), 2)
    metrics["p95Ms"] = _p95(latencies)
    return metrics


def evaluate_held_out(folder: pathlib.Path, size: int = 420) -> dict[str, object]:
    sub = folder / "heldout"
    sub.mkdir(parents=True, exist_ok=True)
    idx, prof = sub / "idx.json", sub / "profile.json"
    skills = make_synthetic_corpus(size)
    idx.write_text(json.dumps({"skills": skills}, indent=2), encoding="utf-8")
    prof.write_text(json.dumps({"os": platform.system().lower(), "ramGB": 8, "freeDiskGB": 40, "runtimes": ["git"]}))
    discovery.build_cache(idx, skills, q.tokenize_text)
    relevant_rows = []
    abstention_ok = 0
    abstention_total = 0
    missed_cases = []
    false_positives = []
    for task, expected in HELD_OUT_QUERIES:
        start = time.perf_counter()
        data = q.query_all(
            task,
            mode="balanced",
            index_path=idx,
            profile_path=prof,
            catalog_path=ROOT / "catalog.json",
            use_cache=True,
        )
        discovery.fit_summary(data, "balanced")
        payload = discovery.serialize(data, "balanced")
        ms = 1000 * (time.perf_counter() - start)
        names = [s["name"] for s in data["skills"]]
        if not expected:
            abstention_total += 1
            if not names and not data["catalogCandidates"]:
                abstention_ok += 1
            else:
                false_positives.append({"query": task, "returned": names, "tools": [t["id"] for t in data["catalogCandidates"]]})
            continue
        hits = [i for i, name in enumerate(names[:5], 1) if name in expected]
        missed = sorted(expected - set(names[:5]))
        if missed:
            missed_cases.append({"query": task, "missed": missed, "returned": names[:5]})
        relevant_rows.append((len(hits) / 5, len(hits) / len(expected), 1 / hits[0] if hits else 0.0, len(payload.encode()), len(names), ms))
    return {
        "totalQueries": len(HELD_OUT_QUERIES),
        "relevantQueries": len(relevant_rows),
        "abstentionQueries": abstention_total,
        "abstentionCorrect": abstention_ok,
        "metrics": score(relevant_rows),
        "missed": missed_cases,
        "abstentionFalsePositives": false_positives,
    }


def measure_subprocess_cli(folder: pathlib.Path, size: int = 420) -> dict[str, object]:
    sub = folder / "subcli"
    sub.mkdir(parents=True, exist_ok=True)
    idx, prof = sub / "idx.json", sub / "profile.json"
    skills = make_synthetic_corpus(size)
    idx.write_text(json.dumps({"skills": skills}, indent=2), encoding="utf-8")
    prof.write_text(json.dumps({"os": platform.system().lower(), "ramGB": 8, "freeDiskGB": 40, "runtimes": ["git"]}))
    discovery.build_cache(idx, skills, q.tokenize_text)
    env = dict(os.environ, NO_COLOR="1")
    sample_queries = [task for task, _ in HELD_OUT_QUERIES[:10]]
    modes = {
        "coldNoCache": ["--no-cache"],
        "warmCachedCompact": [],
        "warmCachedJson": ["--json"],
    }
    out = {}
    for label, extra in modes.items():
        latencies = []
        byte_sizes = []
        for task in sample_queries:
            cmd = [
                sys.executable, "-I", "-B", str(ROOT / "autofind.py"),
                "query", task,
                "--index", str(idx),
                "--profile", str(prof),
                "--catalog", str(ROOT / "catalog.json"),
                *extra,
            ]
            start = time.perf_counter()
            r = subprocess.run(cmd, env=env, capture_output=True, cwd=sub, timeout=30, check=True)
            latencies.append(1000 * (time.perf_counter() - start))
            byte_sizes.append(len(r.stdout))
        out[label] = {
            "runs": len(sample_queries),
            "medianMs": round(statistics.median(latencies), 2),
            "p95Ms": _p95(latencies),
            "meanBytes": round(statistics.mean(byte_sizes), 2),
        }
    return out


def measure(size, folder):
    idx, prof = folder / "idx.json", folder / "profile.json"
    skills = make_synthetic_corpus(size)
    idx.write_text(json.dumps({"skills": skills}, indent=2), encoding="utf-8")
    prof.write_text(json.dumps({"os":"linux", "ramGB":8, "freeDiskGB":40, "runtimes":["git"]}))
    discovery.build_cache(idx, skills, q.tokenize_text)
    result = {"indexBytes":idx.stat().st_size, "cacheBytes":discovery.cache_path(idx).stat().st_size}
    for setting in ["fixed15Json", "eco", "balanced", "deep", "balancedNoCache"]:
        rows = []
        fixed = setting == "fixed15Json"
        mode = setting if setting in discovery.MODES else "balanced"
        for task, expected in LABELLED_QUERIES:
            start = time.perf_counter()
            data = q.query_all(task, mode=mode, index_path=idx, profile_path=prof,
                               catalog_path=ROOT / "catalog.json",
                               top=15 if fixed else None, tools_limit=3 if fixed else None,
                               use_cache=setting != "balancedNoCache")
            if fixed:
                payload = json.dumps(data, indent=2) + "\n"
            else:
                discovery.fit_summary(data, mode)
                payload = discovery.serialize(data, mode)
            ms = 1000*(time.perf_counter()-start)
            names = [s["name"] for s in data["skills"]]
            hits = [i for i, name in enumerate(names[:5],1) if name in expected]
            rows.append((len(hits)/5, len(hits)/len(expected), 1/hits[0] if hits else 0.,
                         len(payload.encode()), len(names), ms))
        result[setting] = score(rows)
    return result


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as d:
        tmp = pathlib.Path(d)
        report = {
            "platform": {
                "system": platform.system().lower(),
                "release": platform.release(),
                "machine": platform.machine().lower(),
                "python": platform.python_version(),
            },
            "labelledQueries": len(LABELLED_QUERIES),
            "method": "Synthetic. Same ranker. Fixed 15 + 3 tools formatted JSON vs compact output. In-process incl. file reads (plus separate subprocess CLI runs at 420 skills and 16 held-out queries).",
            "scales": {str(n): measure(n, tmp) for n in (420, 1000, 5000)},
            "heldOut": evaluate_held_out(tmp, 420),
            "subprocessCli420": measure_subprocess_cli(tmp, 420),
        }
        print(json.dumps(report, indent=2))
