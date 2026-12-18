#!/usr/bin/env python3
"""
Independent 108-query retrieval evaluation suite (separate from benchmark.py tuning data).
Covers single-intent, multi-intent, ambiguous short prompts, Hinglish dev queries,
and non-coding abstention prompts across 450 skills (realistic catalog + distractors).
Zero third-party dependencies.
"""
from __future__ import annotations

import json
import math
import pathlib
import platform
import random
import statistics
import sys
import tempfile
import time

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import discovery  # noqa: E402
import query_index as q  # noqa: E402

# Expanded realistic skill corpus (distinct names/phrasing from benchmark.py tuning corpus,
# plus synthetic distractors up to corpus size).
EVAL_CORPUS: list[dict[str, str]] = [
    {"name": "pg-query-profiler", "source": "vault", "description": "PostgreSQL EXPLAIN ANALYZE query plans, index design, vacuuming, and SQL latency tuning."},
    {"name": "mysql-schema-advisor", "source": "antigravity-skill", "description": "Relational database schema normalization, MySQL foreign keys, and composite SQL indexes."},
    {"name": "sqlite-local-migrations", "source": "vault", "description": "Embedded SQLite schema migrations, WAL pragma settings, and local database backups."},
    {"name": "redis-cache-patterns", "source": "vault", "description": "Redis key eviction policies, TTL caching strategies, and distributed session locks."},
    {"name": "nextjs-app-router", "source": "antigravity-plugin", "description": "NextJS Server Components, streaming Suspense boundaries, route handlers, and React bundling."},
    {"name": "react-state-hooks", "source": "antigravity-skill", "description": "React component composition, custom hooks, render memoization, and client state architecture."},
    {"name": "wcag-contrast-auditor", "source": "antigravity-plugin", "description": "Accessibility a11y audit for ARIA roles, keyboard focus traps, screen readers, and color contrast."},
    {"name": "css-responsive-grid", "source": "vault", "description": "Responsive CSS Grid, Flexbox breakpoints, Tailwind spacing tokens, and dark theme variables."},
    {"name": "web-vitals-profiler", "source": "antigravity-plugin", "description": "Improve Core Web Vitals, LCP hero loading speed, CLS layout shift, and JS bundle splitting."},
    {"name": "lighthouse-perf-audit", "source": "vault", "description": "Run Lighthouse audits for slow website TTFB, caching headers, and unused JavaScript payloads."},
    {"name": "fastapi-async-api", "source": "vault", "description": "Build async Python FastAPI REST APIs, Pydantic models, dependency injection, and OpenAPI schemas."},
    {"name": "express-middleware-guard", "source": "vault", "description": "Node.js Express REST endpoints, CORS middleware, rate limiting, and structured error handlers."},
    {"name": "py-ruff-typecheck", "source": "vault", "description": "Python code linting with ruff formatting, type annotations, and dead import cleanup."},
    {"name": "uv-env-packaging", "source": "antigravity-plugin", "description": "Manage Python pyproject.toml packages, virtual environments, and reproducible uv lockfiles."},
    {"name": "pytest-mock-fixtures", "source": "vault", "description": "Isolated pytest unit test suites, parametrized fixtures, monkeypatch stubs, and coverage."},
    {"name": "playwright-mobile-e2e", "source": "antigravity-plugin", "description": "End-to-end Playwright browser automation, mobile viewport checks, screenshots, and DOM flows."},
    {"name": "http-contract-hurl", "source": "vault", "description": "Automated HTTP API contract verification, status assertions, and JSON payload integration tests."},
    {"name": "oauth-pkce-hardening", "source": "vault", "description": "Diagnose OAuth2 PKCE redirects, JWT signature validation, refresh tokens, and HttpOnly cookies."},
    {"name": "secret-leak-scanner", "source": "vault", "description": "Detect hardcoded API keys, credentials, and private tokens across git commit history."},
    {"name": "cve-lockfile-audit", "source": "vault", "description": "Scan package-lock and pyproject dependencies for known CVE security advisories."},
    {"name": "threat-model-reviewer", "source": "antigravity-skill", "description": "Security architecture review, RBAC authorization rules, trust boundaries, and input validation."},
    {"name": "docker-compose-builder", "source": "vault", "description": "Multi-stage Dockerfiles, lean container images, healthchecks, and local Compose stacks."},
    {"name": "k8s-rollout-manifests", "source": "vault", "description": "Kubernetes k8s deployments, resource quotas, ingress routing, and readiness probes."},
    {"name": "github-actions-pipeline", "source": "antigravity-skill", "description": "CI/CD GitHub Actions workflows, test matrix caching, and release artifact checks."},
    {"name": "posix-shell-linter", "source": "vault", "description": "Audit bash and sh install scripts for word-splitting bugs, POSIX portability, and exit codes."},
    {"name": "ts-deadcode-pruner", "source": "vault", "description": "Locate unused TypeScript modules, orphaned npm exports, and stale build artifacts."},
    {"name": "figma-token-sync", "source": "antigravity-plugin", "description": "Extract Figma typography, spacing, and color palettes into reusable design system tokens."},
    {"name": "mcp-docs-retriever", "source": "antigravity-plugin", "description": "Look up live versioned library and SDK documentation before writing integration code."},
    {"name": "session-memory-graph", "source": "vault", "description": "Persist architecture decisions, project context, and entity notes in a local memory graph."},
    {"name": "git-bisect-archaeologist", "source": "vault", "description": "Trace regression commits with git bisect, blame history, and branch diff inspection."},
    {"name": "chart-analytics-dashboard", "source": "vault", "description": "Design minimal analytics dashboards, KPI summary cards, and aggregated usage charts."},
    {"name": "firebase-rules-verifier", "source": "antigravity-plugin", "description": "Author and test Firestore security rules, custom auth claims, and least-privilege queries."},
    # Realistic generic-verb distractors
    {"name": "generic-task-runner", "source": "vault", "description": "Run general project tasks, create files, fix simple typos, and organize folders."},
    {"name": "quick-workspace-cleaner", "source": "vault", "description": "Clean temporary directories, optimize workspace files, and update basic notes."},
    {"name": "boilerplate-starter", "source": "vault", "description": "Create starter folders, update config templates, and manage project checklists."},
]

# 108 independent labelled queries across 5 categories:
#   1. single-domain (38)
#   2. multi-intent (30)
#   3. ambiguous-short (12)
#   4. hinglish-mixed (13)
#   5. unrelated-abstention (15)
INDEPENDENT_QUERIES: list[tuple[str, str, set[str]]] = [
    # --- 1. Single-domain technical tasks (38) ---
    ("single", "postgresql slow join explain analyze index", {"pg-query-profiler"}),
    ("single", "mysql foreign key schema normalization", {"mysql-schema-advisor"}),
    ("single", "sqlite wal pragma local database backup", {"sqlite-local-migrations"}),
    ("single", "redis ttl eviction policy session cache", {"redis-cache-patterns"}),
    ("single", "nextjs app router streaming suspense", {"nextjs-app-router"}),
    ("single", "react custom hooks render memoization", {"react-state-hooks"}),
    ("single", "wcag screen reader keyboard focus contrast", {"wcag-contrast-auditor"}),
    ("single", "responsive css grid dark theme spacing", {"css-responsive-grid"}),
    ("single", "improve core web vitals lcp cls speed", {"web-vitals-profiler"}),
    ("single", "lighthouse audit slow ttfb caching headers", {"lighthouse-perf-audit"}),
    ("single", "python fastapi pydantic async openapi", {"fastapi-async-api"}),
    ("single", "nodejs express rate limiting error handler", {"express-middleware-guard"}),
    ("single", "ruff python formatting type annotation lint", {"py-ruff-typecheck"}),
    ("single", "uv lockfile pyproject virtual environment", {"uv-env-packaging"}),
    ("single", "pytest parametrized fixtures monkeypatch stubs", {"pytest-mock-fixtures"}),
    ("single", "playwright browser screenshots mobile viewport", {"playwright-mobile-e2e"}),
    ("single", "http api integration contract assertions", {"http-contract-hurl"}),
    ("single", "oauth2 pkce jwt refresh httponly cookie", {"oauth-pkce-hardening"}),
    ("single", "scan git commit history for leaked api keys", {"secret-leak-scanner"}),
    ("single", "audit npm dependencies for cve vulnerabilities", {"cve-lockfile-audit"}),
    ("single", "rbac authorization trust boundaries threat model", {"threat-model-reviewer"}),
    ("single", "multi stage dockerfile container healthcheck", {"docker-compose-builder"}),
    ("single", "kubernetes k8s ingress readiness probe manifests", {"k8s-rollout-manifests"}),
    ("single", "github actions test matrix workflow caching", {"github-actions-pipeline"}),
    ("single", "posix shell installer script quoting portability", {"posix-shell-linter"}),
    ("single", "find unused typescript exports stale modules", {"ts-deadcode-pruner"}),
    ("single", "extract figma typography palette design tokens", {"figma-token-sync"}),
    ("single", "lookup live official sdk documentation", {"mcp-docs-retriever"}),
    ("single", "persist project architecture notes in memory graph", {"session-memory-graph"}),
    ("single", "git bisect regression commit blame history", {"git-bisect-archaeologist"}),
    ("single", "minimal analytics dashboard kpi charts", {"chart-analytics-dashboard"}),
    ("single", "firestore security rules least privilege claims", {"firebase-rules-verifier"}),
    ("single", "reduce javascript bundle size lazy loading", {"web-vitals-profiler", "lighthouse-perf-audit"}),
    ("single", "aria roles semantic html accessibility check", {"wcag-contrast-auditor"}),
    ("single", "postgres vacuum latency index tuning", {"pg-query-profiler"}),
    ("single", "docker compose local container stack", {"docker-compose-builder"}),
    ("single", "jwt signature expiry validation debugging", {"oauth-pkce-hardening"}),
    ("single", "bash installer exit codes shell lint", {"posix-shell-linter"}),

    # --- 2. Multi-intent cross-domain tasks (30) ---
    ("multi", "improve website lcp speed and build analytics dashboard with firestore rules", {"web-vitals-profiler", "chart-analytics-dashboard", "firebase-rules-verifier"}),
    ("multi", "build react ui dashboard and verify mobile browser screenshots with playwright", {"react-state-hooks", "chart-analytics-dashboard", "playwright-mobile-e2e"}),
    ("multi", "optimize postgres sql query latency and add redis ttl cache", {"pg-query-profiler", "redis-cache-patterns"}),
    ("multi", "audit oauth pkce cookies and scan git history for leaked secrets", {"oauth-pkce-hardening", "secret-leak-scanner"}),
    ("multi", "check typescript dead exports and scan npm lockfile for cve", {"ts-deadcode-pruner", "cve-lockfile-audit"}),
    ("multi", "setup github actions matrix workflow and lint posix shell scripts", {"github-actions-pipeline", "posix-shell-linter"}),
    ("multi", "build fastapi async rest endpoint with sqlite local migrations", {"fastapi-async-api", "sqlite-local-migrations"}),
    ("multi", "write pytest unit fixtures for python fastapi service", {"pytest-mock-fixtures", "fastapi-async-api"}),
    ("multi", "extract figma design tokens and implement responsive css dark theme", {"figma-token-sync", "css-responsive-grid"}),
    ("multi", "fetch nextjs sdk docs and remember architecture decisions", {"nextjs-app-router", "mcp-docs-retriever", "session-memory-graph"}),
    ("multi", "containerize nodejs express api with multi stage dockerfile", {"express-middleware-guard", "docker-compose-builder"}),
    ("multi", "deploy kubernetes k8s rollout and verify http contract tests", {"k8s-rollout-manifests", "http-contract-hurl"}),
    ("multi", "check react form accessibility contrast and test keyboard flow in playwright", {"wcag-contrast-auditor", "playwright-mobile-e2e"}),
    ("multi", "run ruff lint and pytest coverage in github actions pipeline", {"py-ruff-typecheck", "pytest-mock-fixtures", "github-actions-pipeline"}),
    ("multi", "audit firestore security rules and rbac threat model", {"firebase-rules-verifier", "threat-model-reviewer"}),
    ("multi", "debug lighthouse slow ttfb and optimize nextjs bundle size", {"lighthouse-perf-audit", "nextjs-app-router"}),
    ("multi", "trace commit regression with git bisect and check secret leaks", {"git-bisect-archaeologist", "secret-leak-scanner"}),
    ("multi", "manage python uv lockfile and check cve vulnerabilities", {"uv-env-packaging", "cve-lockfile-audit"}),
    ("multi", "normalize mysql schema indexes and build kpi usage dashboard", {"mysql-schema-advisor", "chart-analytics-dashboard"}),
    ("multi", "secure express cors rate limiting and verify http endpoints", {"express-middleware-guard", "http-contract-hurl"}),
    ("multi", "build responsive css grid layout and verify wcag contrast", {"css-responsive-grid", "wcag-contrast-auditor"}),
    ("multi", "remember session notes while reading library documentation", {"session-memory-graph", "mcp-docs-retriever"}),
    ("multi", "profile web vitals lcp and run mobile browser viewport qa", {"web-vitals-profiler", "playwright-mobile-e2e"}),
    ("multi", "build docker compose stack with postgres query profiler and redis", {"docker-compose-builder", "pg-query-profiler", "redis-cache-patterns"}),
    ("multi", "validate jwt httponly cookies and test oauth api contracts", {"oauth-pkce-hardening", "http-contract-hurl"}),
    ("multi", "cleanup unused ts modules and optimize lighthouse javascript payload", {"ts-deadcode-pruner", "lighthouse-perf-audit"}),
    ("multi", "review threat boundaries for analytics dashboard and firestore rules", {"threat-model-reviewer", "chart-analytics-dashboard", "firebase-rules-verifier"}),
    ("multi", "setup uv python venv and run ruff formatting lint", {"uv-env-packaging", "py-ruff-typecheck"}),
    ("multi", "audit bash installer scripts and release workflow on github actions", {"posix-shell-linter", "github-actions-pipeline"}),
    ("multi", "debug react hooks state and lookup official react docs", {"react-state-hooks", "mcp-docs-retriever"}),

    # --- 3. Ambiguous / terse short prompts (12) ---
    ("ambiguous", "slow database", {"pg-query-profiler", "mysql-schema-advisor", "sqlite-local-migrations"}),
    ("ambiguous", "fix auth", {"oauth-pkce-hardening", "threat-model-reviewer", "firebase-rules-verifier"}),
    ("ambiguous", "website slow", {"web-vitals-profiler", "lighthouse-perf-audit"}),
    ("ambiguous", "mobile check", {"playwright-mobile-e2e", "css-responsive-grid"}),
    ("ambiguous", "security check", {"secret-leak-scanner", "cve-lockfile-audit", "threat-model-reviewer"}),
    ("ambiguous", "python tests", {"pytest-mock-fixtures"}),
    ("ambiguous", "ci failing", {"github-actions-pipeline"}),
    ("ambiguous", "css theme", {"css-responsive-grid", "figma-token-sync"}),
    ("ambiguous", "leaked token", {"secret-leak-scanner", "oauth-pkce-hardening"}),
    ("ambiguous", "docker k8s", {"docker-compose-builder", "k8s-rollout-manifests"}),
    ("ambiguous", "memory notes", {"session-memory-graph"}),
    ("ambiguous", "bundle size", {"web-vitals-profiler", "lighthouse-perf-audit"}),

    # --- 4. Mixed Hinglish + dev prompts (13) ---
    ("hinglish", "website slow khul rahi hai lcp aur js bundle fast karna hai", {"web-vitals-profiler", "lighthouse-perf-audit"}),
    ("hinglish", "postgres database mein sql query slow aa rahi hai index lagana hai", {"pg-query-profiler"}),
    ("hinglish", "react form mein keyboard focus aur color contrast check karna hai", {"wcag-contrast-auditor"}),
    ("hinglish", "analytics dashboard banana hai aur firestore rules bhi check karne hain", {"chart-analytics-dashboard", "firebase-rules-verifier"}),
    ("hinglish", "github repo mein api key leak toh nahi hui scan kardo", {"secret-leak-scanner"}),
    ("hinglish", "docker container aur kubernetes k8s deploy setup karna hai", {"docker-compose-builder", "k8s-rollout-manifests"}),
    ("hinglish", "python fastapi backend aur pytest unit test likhna hai", {"fastapi-async-api", "pytest-mock-fixtures"}),
    ("hinglish", "oauth login cookie aur jwt verify kaise kare", {"oauth-pkce-hardening"}),
    ("hinglish", "figma se color tokens nikal ke dark css theme lagana hai", {"figma-token-sync", "css-responsive-grid"}),
    ("hinglish", "npm packages mein koi cve vulnerability toh nahi hai check karo", {"cve-lockfile-audit"}),
    ("hinglish", "playwright se mobile viewport browser testing karni hai", {"playwright-mobile-e2e"}),
    ("hinglish", "bhai shell script sh mein bug aa rha hai lint kardo", {"posix-shell-linter"}),
    ("hinglish", "architecture decisions memory graph mein save rakhne hain", {"session-memory-graph"}),

    # --- 5. Unrelated non-coding prompts — expected empty abstention (15) ---
    ("unrelated", "best places to visit in goa", set()),
    ("unrelated", "cricket match score yesterday", set()),
    ("unrelated", "homemade pasta tomato sauce recipe", set()),
    ("unrelated", "weather forecast meerut tomorrow morning", set()),
    ("unrelated", "train ticket availability delhi to mumbai", set()),
    ("unrelated", "simple vegetarian dinner ideas for family", set()),
    ("unrelated", "history of mughal empire in india", set()),
    ("unrelated", "how to water indoor money plant", set()),
    ("unrelated", "guitar chords for beginners acoustic song", set()),
    ("unrelated", "calories in boiled eggs and banana", set()),
    ("unrelated", "flight booking cancellation refund policy", set()),
    ("unrelated", "morning yoga stretches for lower back", set()),
    ("unrelated", "hindi comedy movie recommendations on weekend", set()),
    ("unrelated", "nearest metro station from connaught place", set()),
    ("unrelated", "wedding gift ideas for best friend", set()),
]


def _p95(values: list[float]) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, math.ceil(0.95 * len(ordered)) - 1))
    return round(ordered[idx], 2)


def make_eval_corpus(total_size: int = 450) -> list[dict[str, str]]:
    rng = random.Random(141)
    topics = ["react", "sql", "python", "docker", "security", "api", "testing", "css", "cli", "git"]
    verbs = ["analyze", "check", "configure", "inspect", "manage", "monitor", "validate"]
    skills = [dict(item, path=f"/eval/core/{item['name']}/SKILL.md") for item in EVAL_CORPUS]
    idx = 0
    while len(skills) < total_size:
        t1 = topics[idx % len(topics)]
        t2 = topics[(idx * 5 + 2) % len(topics)]
        v = verbs[idx % len(verbs)]
        name = f"eval-noise-{t1}-{t2}-{idx}"
        skills.append(
            {
                "name": name,
                "source": "antigravity-plugin",
                "description": f"{v.title()} generic {t1} tasks and {t2} checklists for team automation.",
                "path": f"/eval/noise/{name}/SKILL.md",
            }
        )
        idx += 1
    rng.shuffle(skills)
    return skills


def run_eval(corpus_size: int = 450, mode: str = "balanced") -> dict[str, object]:
    with tempfile.TemporaryDirectory() as tmp:
        folder = pathlib.Path(tmp)
        idx, prof = folder / "idx.json", folder / "profile.json"
        skills = make_eval_corpus(corpus_size)
        idx.write_text(json.dumps({"skills": skills}, indent=2), encoding="utf-8")
        prof.write_text(json.dumps({"os": platform.system().lower(), "ramGB": 8, "freeDiskGB": 40, "runtimes": ["git"]}))
        discovery.build_cache(idx, skills, q.tokenize_text)

        per_cat: dict[str, list[dict[str, object]]] = {}
        misses = []
        abstention_fp = []

        for category, prompt, expected in INDEPENDENT_QUERIES:
            start = time.perf_counter()
            data = q.query_all(
                prompt,
                mode=mode,
                index_path=idx,
                profile_path=prof,
                catalog_path=ROOT / "catalog.json",
                use_cache=True,
            )
            discovery.fit_summary(data, mode)
            payload = discovery.serialize(data, mode)
            ms = 1000 * (time.perf_counter() - start)
            names = [s["name"] for s in data["skills"]]
            row: dict[str, object] = {
                "query": prompt,
                "bytes": len(payload.encode("utf-8")),
                "returned": len(names),
                "ms": ms,
            }
            if not expected:
                abstained = len(names) == 0 and len(data["catalogCandidates"]) == 0
                row["abstained"] = abstained
                if not abstained:
                    abstention_fp.append({"query": prompt, "skills": names, "tools": [t["id"] for t in data["catalogCandidates"]]})
            else:
                hits = [i for i, n in enumerate(names[:5], 1) if n in expected]
                row["p5"] = len(hits) / 5.0
                row["r5"] = len(hits) / len(expected)
                row["mrr5"] = (1.0 / hits[0]) if hits else 0.0
                missed = sorted(expected - set(names[:5]))
                if missed:
                    misses.append({"category": category, "query": prompt, "missed": missed, "returned": names[:5]})
            per_cat.setdefault(category, []).append(row)

        all_rel = [r for cat, rows in per_cat.items() if cat != "unrelated" for r in rows]
        unrel = per_cat.get("unrelated", [])
        summary = {}
        for cat, rows in per_cat.items():
            lat = [float(r["ms"]) for r in rows]
            if cat == "unrelated":
                summary[cat] = {
                    "queries": len(rows),
                    "abstentionCorrect": sum(1 for r in rows if r["abstained"]),
                    "medianMs": round(statistics.median(lat), 2),
                    "p95Ms": _p95(lat),
                }
            else:
                summary[cat] = {
                    "queries": len(rows),
                    "precisionAt5": round(statistics.mean(float(r["p5"]) for r in rows), 4),
                    "recallAt5": round(statistics.mean(float(r["r5"]) for r in rows), 4),
                    "mrrAt5": round(statistics.mean(float(r["mrr5"]) for r in rows), 4),
                    "meanBytes": round(statistics.mean(int(r["bytes"]) for r in rows), 1),
                    "medianMs": round(statistics.median(lat), 2),
                    "p95Ms": _p95(lat),
                }
        rel_lat = [float(r["ms"]) for r in all_rel]
        return {
            "platform": {"system": platform.system().lower(), "python": platform.python_version()},
            "corpusSize": corpus_size,
            "mode": mode,
            "totalQueries": len(INDEPENDENT_QUERIES),
            "relevantQueries": len(all_rel),
            "unrelatedQueries": len(unrel),
            "overallRelevant": {
                "precisionAt5": round(statistics.mean(float(r["p5"]) for r in all_rel), 4),
                "recallAt5": round(statistics.mean(float(r["r5"]) for r in all_rel), 4),
                "mrrAt5": round(statistics.mean(float(r["mrr5"]) for r in all_rel), 4),
                "meanBytes": round(statistics.mean(int(r["bytes"]) for r in all_rel), 1),
                "meanReturned": round(statistics.mean(int(r["returned"]) for r in all_rel), 2),
                "medianMs": round(statistics.median(rel_lat), 2),
                "p95Ms": _p95(rel_lat),
            },
            "abstention": {
                "correct": sum(1 for r in unrel if r["abstained"]),
                "total": len(unrel),
                "falsePositives": abstention_fp,
            },
            "byCategory": summary,
            "missesCount": len(misses),
            "missesSample": misses[:10],
        }


if __name__ == "__main__":
    assert len(INDEPENDENT_QUERIES) >= 100
    print(json.dumps(run_eval(), indent=2))
