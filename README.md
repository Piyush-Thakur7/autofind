# ◈ autofind

*Discover smarter. Execute better.*

[![Version: 1.3.0](https://img.shields.io/badge/Version-1.3.0-8B5CF6.svg)](CHANGELOG.md)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)
[![Python 3.10+ Stdlib](https://img.shields.io/badge/Python-3.10%2B%20Stdlib-3776AB.svg)](scripts/autofind_cli.py)
[![Dependencies: Zero](https://img.shields.io/badge/Dependencies-Zero-16A34A.svg)](CONTRIBUTING.md)
[![Agents: Antigravity | Claude Code | Codex](https://img.shields.io/badge/Agents-Antigravity%20%7C%20Claude%20Code%20%7C%20Codex-22D3EE.svg)](#cross-agent-support)

Lightweight, cross-agent stack auditor, unlimited skill-vault router, and gap detector for **Antigravity**, **Claude Code**, and **Codex** — built by **Piyush Singh** ([@Piyush-Thakur7](https://github.com/Piyush-Thakur7)).

Type `/autofind` before or alongside any request. Instead of guessing tools or hitting prompt skill-budget limits, the agent audits your locally installed skills, vault skills, current workspace skills, connected MCP servers, plugins, and machine specs, renders a clean native Markdown summary with detected gaps and optional free upgrades, **waits for your confirmation**, and then executes with verification.

```text
Prompt with /autofind
        │
        ▼
[Phase 1: Read-Only Audit]
  ├─ Runs autofind_cli.py query "<task>" --json (quietly, never dumped raw)
  ├─ Checks active MCPs, plugins, subagents & ~/.autofind/machine-profile.json
  ├─ Selects every relevant, non-redundant capability + detects gaps
  └─ Renders clean native Markdown summary (~100-180 tokens, mobile-safe)
        │
        ▼
[Phase 2: Confirmation Gate]  ──► "yes | yes + install | edit | details"
        │
        ▼
[Phase 3: Controlled Execution]
  ├─ (Optional) Installs approved free upgrade only on `yes + install`
  ├─ Reads every approved SKILL.md file (skipping unrelated skills)
  └─ Executes task + runs verification checks
```

## Why `autofind` Exists

| Problem | How `autofind` Solves It |
|---|---|
| Agents truncate skill lists once you cross context limits | `build_index.py` indexes installed skills (`Antigravity`, `Claude Code`, `Codex`, `~/.agents/skills`, & `~/.autofind/vault/`) into one compact `local-index.json` |
| Reading large skill lists wastes tokens & adds rule conflicts | `query_index.py` ranks matches locally using BM25 + dev synonyms (~97% smaller discovery payload vs loading the full local index) |
| Cluttered text blocks look unreadable in 350–500px sidebars | Native Markdown output uses short headings, grouped inline-code lists, and zero horizontal scrolling |
| Agents start editing or skip checks before you approve tools | **Agent-level confirmation workflow** instructs the assistant to pause and ask `"yes | yes + install | edit | details"` before mutations |
| Heavy or paid tool recommendations break modest laptops | Checks local `machine-profile.json` and suggests only free, lightweight tools from `catalog.json` (`22` curated entries) |

## Cross-Agent Support

| Agent | Integration Files | Global Trigger |
|---|---|---|
| **Antigravity** | `.agents/skills/autofind/SKILL.md`, `rules/autofind-trigger.md`, `GEMINI.md` | `/autofind` anywhere in prompt |
| **Claude Code** | `.claude/skills/autofind/SKILL.md`, `.claude/commands/autofind.md`, `CLAUDE.md` | `/autofind <task>` |
| **Codex** | `~/.codex/skills/autofind/SKILL.md`, `~/.agents/skills/autofind/SKILL.md`, `.agents/skills/autofind/SKILL.md`, `AGENTS.md` | `/autofind` anywhere in prompt |

## Installation

Clone the repository and run the installer for your OS. Nothing personal or machine-specific is ever pushed back to Git.

### Windows (PowerShell 5.1+)

```powershell
git clone https://github.com/Piyush-Thakur7/autofind.git
cd autofind
.\install.ps1
python "$env:USERPROFILE\.autofind\scripts\autofind_cli.py" doctor
```

### macOS / Linux

```bash
git clone https://github.com/Piyush-Thakur7/autofind.git
cd autofind
chmod +x install.sh && ./install.sh
python3 ~/.autofind/scripts/autofind_cli.py doctor
```

What the installer does:
1. Creates `~/.autofind/vault/` and copies `catalog.json` + CLI scripts into `~/.autofind/`.
2. Copies the `/autofind` skill and tiny trigger rule into whichever agent folders exist on your machine (`~/.gemini/config`, `~/.claude`, `~/.codex`, `~/.agents`) without modifying your existing skills.
3. Generates `~/.autofind/machine-profile.json` and `~/.autofind/local-index.json` locally using Python 3 standard library only (zero `pip` installs).

## Chat Presentation: Before vs. After (`v1.3.0`)

Prompt: `/autofind audit React dashboard UI for mobile responsiveness and accessibility`

### Before (`v1.2.1` — Monotonous Fenced Block)

```text
AUTOFIND AUDIT
Task: Audit React dashboard for mobile responsiveness and WCAG accessibility issues.
Skills: a11y-debugging [antigravity-plugin], agency-frontend-developer [local], react-best-practices [antigravity-plugin]
MCPs & Plugins: playwright, chrome-devtools-plugin
Subagents / Modes / Actions: browser subagent (390x844 & 1440x900), npm run build, oxlint
Gaps Found: No automated WCAG DOM contrast scanner wired in scripts -> run axe CLI check on local build.
Optional Free Upgrade: @axe-core/cli (cli, ~30 MB, free, fits 7.3 GB RAM specs)
Are you sure? Reply: yes | yes + install | edit
```

### After (`v1.3.0` — Native Markdown, Optimized for 350–500px Panels)

> ### ◈ autofind · v1.3.0
> **Audit React dashboard responsiveness & accessibility**  
> Audit complete · 6 capabilities selected · 1 gap detected
>
> **Selected capabilities**
> - **Accessibility & UI** · `a11y-debugging`, `agency-frontend-developer`
> - **Performance** · `vercel-react-best-practices`
> - **Connected tools** · `playwright`, `chrome-devtools-plugin`, `browser` subagent
>
> **Execution plan**
> - Inspect DOM & layout at `390px` mobile and `1440px` desktop
> - Audit contrast ratios, focus order, and ARIA landmarks
> - Run `npm run build` and `oxlint` after fixes
>
> **Detected gaps**
> - **No automated WCAG contrast scanner** → Run `@axe-core/cli` against local build
>
> **Recommended upgrade**
> - `@axe-core/cli` (`cli`, Free, `~30 MB`) — Automated WCAG checks; fits `7.3 GB` RAM specs
>
> Ready to proceed? Reply **`yes`** · **`yes + install`** · **`edit`** · **`details`**

Replying **`details`** stays paused in Phase 2 and prints exact indexed skill sources, selection rationale, machine profile specs, and full verification steps before execution.

## Unified CLI & Terminal Experience

The terminal CLI respects `NO_COLOR` and non-interactive pipes automatically:
- Interactive terminals get crisp ANSI highlights (`#8B5CF6` violet `◈` badge, `#22D3EE` cyan accents, `[OK]`/`[WARN]`/`[ERR]`).
- Non-TTY output and `NO_COLOR=1` fall back cleanly to plain text.
- `query --json` always emits valid, color-free JSON.

| Command | Purpose |
|---|---|
| `python ~/.autofind/scripts/autofind_cli.py --version` | Print `◈ autofind v1.3.0`, tagline, and creator credit |
| `python ~/.autofind/scripts/autofind_cli.py doctor` | Verify global agent triggers, broken index paths, stale workspaces & specs |
| `python ~/.autofind/scripts/autofind_cli.py query "<task>"` | Run BM25 skill ranking and spec-safe free tool matching (`--json` supported) |
| `python ~/.autofind/scripts/autofind_cli.py add-vault <name> --description "..."` | Scaffold a path-safe vault skill and refresh `local-index.json` |
| `python ~/.autofind/scripts/autofind_cli.py index` | Re-index local, vault, and persisted workspace skills (`workspaces.json`) |
| `python ~/.autofind/scripts/autofind_cli.py remove-workspace <dir>` | Unregister a workspace directory and prune its skills from `local-index.json` |
| `python ~/.autofind/scripts/autofind_cli.py profile` | Refresh non-identifying hardware & runtime snapshot |
| `python ~/.autofind/scripts/autofind_cli.py verify --repo <path>` | Run offline verification suite against an `autofind` checkout |

## Unlimited Skills Vault

Store custom skills under `~/.autofind/vault/<skill-name>/SKILL.md` (see [examples/pre-ship-checklist/SKILL.md](examples/pre-ship-checklist/SKILL.md)) or scaffold one safely via CLI:

```bash
python ~/.autofind/scripts/autofind_cli.py add-vault my-workflow --description "Run project build and diff checks before committing."
```

## Repository Structure

```text
autofind/
├── .agents/skills/autofind/SKILL.md   # Core 3-phase router (Antigravity & Codex)
├── .claude/skills/autofind/SKILL.md   # Byte-identical mirror for Claude Code
├── .claude/commands/autofind.md       # Native /autofind slash command
├── rules/autofind-trigger.md          # Compact always-on rule (~60 tokens)
├── AGENTS.md / CLAUDE.md / GEMINI.md  # Workspace-level agent entry points
├── catalog.json                       # Curated directory of 22 free, lightweight tools
├── examples/pre-ship-checklist/       # Ready-to-copy sample vault skill
├── scripts/
│   ├── autofind_cli.py                # Unified CLI (--version, query, index, doctor, add-vault, verify)
│   ├── build_index.py                 # Frontmatter-only streaming local + vault skill indexer
│   ├── machine_profile.py             # Non-identifying hardware/runtime detector
│   ├── query_index.py                 # BM25 + synonym skill & tool matcher
│   ├── runtime_specs.py               # Identity, ANSI/NO_COLOR palette, runtime specs & atomic JSON
│   ├── benchmark.py                   # 32-query Precision@5/Recall@5/MRR & 5k-skill benchmark
│   └── verify.py                      # Offline test, schema, parity & security suite
├── tests/test_autofind.py             # Standard-library unittest suite
├── install.ps1 / install.sh           # Non-destructive global installers
├── uninstall.ps1 / uninstall.sh       # Clean cross-platform uninstallers
├── CHANGELOG.md / CONTRIBUTING.md     # Release notes & contributor rules
├── .gitattributes                     # LF/CRLF line-ending enforcement
├── SECURITY.md                        # Security boundaries & threat model
└── LICENSE                            # MIT
```

## Security & Privacy

- **Zero personal files in Git:** `.autofind/`, `local-index.json`, `machine-profile.json`, `.env*`, keys, and tokens are excluded via `.gitignore`.
- **True frontmatter-only streaming:** `build_index.py` reads header lines up to the closing `---` (never loading full `SKILL.md` bodies), skips symlinks escaping roots, skips `inactive-skills/`, caps file size at `64 KB`, strips UTF-8 BOM safely, and extracts only `name` and short `description` (`<= 140` chars).
- **Atomic JSON & workspace isolation:** `local-index.json`, `workspaces.json`, and `machine-profile.json` use atomic `os.replace()` writes, and workspace skills are strictly scoped to the active project directory so unrelated projects never leak.
- **Path-traversal protection:** `add-vault` strictly validates lowercase hyphenated names (`^[a-z0-9][a-z0-9-]{1,48}$`) and enforces containment inside `~/.autofind/vault/`.
- **Opt-in installs only:** External tools are never installed automatically without an explicit `yes + install`.
- See [SECURITY.md](SECURITY.md) for the full threat model.

## Verify Locally

```bash
python scripts/verify.py
```

## Uninstall

### Windows

```powershell
.\uninstall.ps1
```

### macOS / Linux

```bash
chmod +x uninstall.sh && ./uninstall.sh
```

Pass `-RemoveVault` (Windows) or `--remove-vault` (macOS/Linux) if you also want to delete `~/.autofind/`.

---

Built by **Piyush Singh** ([@Piyush-Thakur7](https://github.com/Piyush-Thakur7)) · MIT License
