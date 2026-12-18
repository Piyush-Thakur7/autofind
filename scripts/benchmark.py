#!/usr/bin/env python3
"""
Reproducible retrieval quality & scalability benchmark for autofind.
Compares baseline v1.2.0 (loaded from git commit 876bb77 if present) vs current v1.2.1
across 32 realistic labelled queries (Precision@5, Recall@5, MRR) and benchmarks
420, 1000, and 5000 synthetic skills. Standard library only.
"""

from __future__ import annotations

import importlib.util
import json
import pathlib
import random
import statistics
import subprocess
import sys
import time
from typing import Any

ROOT = pathlib.Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))

import query_index as current_ranker  # noqa: E402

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


def load_baseline_ranker() -> Any:
    """Load v1.2.0 query_index.py from git commit 876bb77 into an isolated module."""
    try:
        raw = subprocess.check_output(
            ["git", "show", "876bb77:scripts/query_index.py"],
            cwd=str(ROOT),
            text=True,
            encoding="utf-8",
        )
    except Exception:
        return None
    tmp_path = ROOT / "tests" / "_tmp_baseline_876bb77.py"
    tmp_path.write_text(raw, encoding="utf-8")
    try:
        spec = importlib.util.spec_from_file_location("baseline_query_index", str(tmp_path))
        if spec and spec.loader:
            mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(mod)
            return mod
    finally:
        tmp_path.unlink(missing_ok=True)
    return None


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


def evaluate_ranker(ranker_mod: Any, skills: list[dict[str, str]]) -> dict[str, float]:
    p_at_5: list[float] = []
    r_at_5: list[float] = []
    rr_list: list[float] = []
    lat_ms: list[float] = []
    sizes_kb: list[float] = []

    for query, expected in LABELLED_QUERIES:
        t0 = time.perf_counter()
        matches, _ = ranker_mod.rank_skills(skills, query, 5)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        lat_ms.append(elapsed_ms)

        payload_text = "\n".join(
            f"- {m['name']} [{m['source']}]: {m['description']} -> {m['path']}" for m in matches
        )
        sizes_kb.append(len(payload_text.encode("utf-8")) / 1024.0)

        top5_names = [m["name"] for m in matches[:5]]
        hits = [n for n in top5_names if n in expected]
        p_at_5.append(len(hits) / 5.0)
        r_at_5.append(len(hits) / len(expected))

        rr = 0.0
        for rank_idx, name in enumerate(top5_names, start=1):
            if name in expected:
                rr = 1.0 / rank_idx
                break
        rr_list.append(rr)

    return {
        "precisionAt5": round(sum(p_at_5) / len(p_at_5), 4),
        "recallAt5": round(sum(r_at_5) / len(r_at_5), 4),
        "mrr": round(sum(rr_list) / len(rr_list), 4),
        "medianMs": round(statistics.median(lat_ms), 2),
        "avgPayloadKB": round(sum(sizes_kb) / len(sizes_kb), 2),
    }


def main() -> int:
    assert len(LABELLED_QUERIES) >= 30, "Benchmark must cover at least 30 labelled queries."
    baseline = load_baseline_ranker()

    report: dict[str, Any] = {
        "labelledQueries": len(LABELLED_QUERIES),
        "scales": {},
    }
    for n in (420, 1000, 5000):
        corpus = make_synthetic_corpus(n)
        full_index_kb = round(len(json.dumps({"skills": corpus}, indent=2).encode("utf-8")) / 1024.0, 2)
        cur_metrics = evaluate_ranker(current_ranker, corpus)
        scale_entry: dict[str, Any] = {
            "fullIndexKB": full_index_kb,
            "v1_2_1": cur_metrics,
        }
        if baseline is not None:
            scale_entry["v1_2_0_baseline"] = evaluate_ranker(baseline, corpus)
        report["scales"][str(n)] = scale_entry

    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
