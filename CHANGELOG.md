# Changelog

All notable changes to `autofind` are documented in this file.

## [1.5.0] - 2026-12-18

- **Ultra-Compact Phase 1 Card + CLI vs Host Attribution (`.agents/skills/autofind/SKILL.md`, `.claude/skills/autofind/SKILL.md`):** Tightened default Phase 1 audit to 6–7 short lines separating `CLI` discoveries from `Host` MCPs/browser/subagents/actions, with full rationale, paths, specs, and refined execution brief preview behind `details`.
- **Refined Execution Brief (Phase 3):** Added explicit execution-brief assembly on `yes` combining refined objective, approved `resolve`-verified skills, host MCPs/browser/subagents, and verification checks before editing.
- **Zero-Secret Host MCP Discovery (`scripts/build_index.py`, `scripts/autofind_cli.py`, `scripts/discovery.py`):** Added read-only discovery of connected host MCP server names from `~/.gemini/antigravity/mcp_config.json`, `~/.gemini/antigravity/mcp/`, `~/.claude.json`, and workspace `.mcp.json` under `source: "host-mcp"` (strict allowlist of server keys only; never reads or stores env blocks, headers, args, URLs, or credentials, and `resolve` refuses `host-mcp`).
- **Generic-Noun Ranking Dampening (`scripts/query_index.py`):** Dampened generic nouns (`devices`, `device`, `app`, `files`, `system`, `tool`, `reading`, `experience`, `across`) and expanded general performance/freeze/mobile synonyms so unrelated single-noun hits (e.g. `dt-obs-network-devices`) no longer outrank performance, memory, or mobile QA skills.

## [1.4.1] - 2026-12-18

- Fixed intent diversification order in `discovery.select()` so complementary domain matches appear in top slots (`1..5`) ahead of redundant same-domain runner-ups and survive compact budget trimming (`16/16` held-out queries pass with `0` misses, up from `2` misses).
- Added memory/persistence synonym expansion (`memory`, `remember`, `persist`, `persistent`, `knowledge`), unified `pytest` with testing synonyms, and added Hinglish filler stop words so mixed Hinglish/English technical prompts keep coordination focus.
- Fixed tool catalog false-positive leakage on non-coding prompts (`15/15` clean abstention on unrelated queries, up from `14/15`).
- Upgraded `state_lock()` (`scripts/runtime_specs.py`) with `owner.json` PID tracking, immediate dead-PID recovery, `touch_state_lock()` heartbeats, and `120s` stale protection for active long-running operations.
- Stripped ANSI CSI/OSC escape sequences and bidi controls at index ingestion (`scripts/build_index.py`) as well as query display (`sanitize_text`).
- Restored cross-OS CI matrix workflow (`.github/workflows/autofind-checks.yml`) and added a separate 108-query independent evaluation suite (`scripts/eval_independent.py`).

## [1.4.0] - 2026-12-18

- Added adaptive shortlists with eco, balanced and deep modes, UTF-8 size reporting, and a separate estimate for model tokens.
- Added a read-only term cache at query time with corruption and version checks. Refresh via index or disable with --no-cache.
- Removed default raw paths, full profiles and installation commands from the agent shortlist. Added named resolution and scope reminders for high-impact actions.
- Added portable demo, shared installer, migration checks, collision detection and file-by-file uninstall. The remove-vault option archives remaining files.
- Switched to a reproducible offline benchmark (`docs/RESULTS.md`, `docs/benchmark.json`) with held-out evaluation and subprocess latency metrics, and included a Windows, Linux and macOS CI template (`docs/ci-workflow.yml`).
- Hardened index and Windows reliability: recovered multiline plugin YAML headers up to 320 lines / 24 KB (`4 KB` per-line cap), added `.autofind.lock` concurrent write serialization, added Windows UTF-8 stdio reconfiguration, filtered unrelated multi-word query matches, enriched `--details` output with install hints and machine specs, and validated Python 3.10+ binaries in OS install/uninstall wrappers.

## [1.3.0] - 2026-12-18

### Changed
- **Native Markdown Chat Presentation (`.agents/skills/autofind/SKILL.md`, `.claude/skills/autofind/SKILL.md`, triggers):** Removed the monotonous fenced `text` audit block in favor of Linear/Raycast-inspired native Markdown with grouped purpose bullets optimized for narrow `350–500px` panels (no wide tables, no raw CLI dumps).
- **Progressive `details` Command (`SKILL.md`):** Added `details` to Phase 2 (`yes | yes + install | edit | details`) to reveal full skill names, exact sources, selection rationale, hardware profile, and verification steps on demand without bloating the default summary.
- **Product Identity & Subtle Attribution (`scripts/runtime_specs.py`, `autofind_cli.py`, installers, `README.md`):** Added `◈ autofind` identity, `"Discover smarter. Execute better."` tagline, `--version` / `version` CLI support, and subtle credit (`Built by Piyush Singh (@Piyush-Thakur7)`).
- **ANSI / `NO_COLOR` Terminal Experience (`scripts/runtime_specs.py`, `autofind_cli.py`, `query_index.py`):** Added stdlib ANSI violet/cyan styling for interactive TTYs with clean `NO_COLOR` and non-TTY plain-text fallback while preserving clean JSON output on `query --json`.

## [1.2.1] - 2026-12-18

### Fixed
- **BM25 Term Frequency & Protected Tech Keywords (`scripts/query_index.py`):** Preserved repeated occurrences in document tokenization (`unique=False`) so BM25 `tf` saturation genuinely scores multi-mention skills higher, and protected tech terms (`postgres`, `nextjs`, `css`, `k8s`, `express`, `scss`, etc.) from over-stemming.
- **Generic Verb Overmatching (`scripts/query_index.py`):** Added multi-concept coordination weighting and generic action verb dampening so domain-specific matches (e.g. Postgres/SQL) cleanly outrank generic single-verb matches (`optimize-*`).
- **Duplicate Indexing Prevention (`scripts/build_index.py`, `scripts/query_index.py`):** Deduplicated global skills by `(name, workspaceRoot)` using deterministic source priority so mirrored or dual-installed skills (`~/.codex/skills` + `~/.agents/skills`) are never indexed twice.
- **Workspace Isolation, Removal & Atomic Writes (`scripts/build_index.py`, `scripts/query_index.py`, `scripts/runtime_specs.py`):** Persisted registered workspaces in `~/.autofind/workspaces.json` with `atomic_write_json()`, tagged workspace entries with `workspaceRoot` so Project A skills never leak into Project B queries, and added `remove-workspace` + stale workspace pruning.
- **Codex Discovery Path (`scripts/build_index.py`, installers, `doctor`):** Added user-level `~/.agents/skills` indexing and install/uninstall alongside `~/.codex/skills`.
- **True Frontmatter-Only Streaming (`scripts/build_index.py`):** Replaced full-file `read_text()` with line-by-line header streaming stopping at closing `---`.
- **Shared Runtime Source of Truth (`scripts/runtime_specs.py`, `scripts/machine_profile.py`):** Unified CLI binary definitions across profiler and catalog deduplication.
- **CLI Diagnostics & Verify Repo Flag (`scripts/autofind_cli.py`):** Improved `doctor` to list broken skill paths and stale workspaces, and added `verify --repo <path>` with actionable errors outside a repo checkout.
- **Documentation & Benchmark (`README.md`, `scripts/benchmark.py`):** Clarified discovery payload savings (`~97% smaller discovery payload`) and agent-level confirmation workflow, and added a 32-query + 5,000-skill benchmark suite.

## [1.2.0] - 2026-12-18

### Added
- **BM25 + Synonym Retrieval (`scripts/query_index.py`):** Corpus-IDF skill ranking, suffix stemming, and dev synonym expansion (`db`/`sql`/`postgres`, `ui`/`a11y`/`contrast`, `py`/`python`/`ruff`, etc.) in zero-dependency Python stdlib.
- **Unified CLI (`scripts/autofind_cli.py`):** Added `query`, `index`, `profile`, `doctor`, `add-vault` (with strict name/path-traversal validation), and `verify`.
- **Expanded Free Catalog (`catalog.json`):** Added tags and `9` additional free tools/MCPs (`gitleaks`, `osv-scanner`, `shellcheck`, `knip`, `sqlite3-cli`, `github-mcp`, `fetch-mcp`, `memory-mcp`, `sequential-thinking-mcp`) — `22` total.
- **Unit & Security Test Suite (`tests/test_autofind.py`):** Automated coverage for BOM/multi-line frontmatter, `64 KB` / symlink / `inactive-skills` boundaries, BM25 ranking, RAM/disk filtering, runtime deduplication, and `add-vault` path safety.
- **Community & Example Files:** Added `CHANGELOG.md`, `CONTRIBUTING.md`, `examples/pre-ship-checklist/SKILL.md`, and `.github/ISSUE_TEMPLATE/`.

### Changed
- Removed artificial `max 3` skill limit: `/autofind` selects every genuinely relevant, non-redundant skill needed for the task.
- Added `--no-home` and `indexedAt` timestamp to `scripts/build_index.py`.

## [1.0.0] - 2026-12-18

### Added
- Initial release of cross-agent `/autofind` router (`Antigravity`, `Claude Code`, `Codex`) with Phase 1 read-only audit, Phase 2 confirmation gate, `install.ps1` / `install.sh`, `uninstall.ps1` / `uninstall.sh`, `SECURITY.md`, and `.gitattributes`.
