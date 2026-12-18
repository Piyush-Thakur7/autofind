# autofind

Lightweight, cross-agent stack auditor, unlimited skill-vault router, and gap detector for **Antigravity**, **Claude Code**, and **Codex**.

Type `/autofind` before or alongside any request. Instead of guessing tools or hitting prompt skill-budget limits, the agent audits your locally installed skills, vault skills, connected MCP servers, plugins, and machine specs, shows you a compact execution plan with any missing gaps or optional free upgrades, **waits for your confirmation**, and then runs the task in full quality.

```text
Prompt with /autofind
        │
        ▼
[Phase 1: Read-Only Audit]
  ├─ Runs scripts/query_index.py "<task>" (~1-4 KB top matches, never dumps huge index)
  ├─ Checks active MCPs, plugins, subagents, & ~/.autofind/machine-profile.json
  ├─ Selects every relevant, non-redundant skill & tool + detects gaps
  └─ Prints compact Audit Card (~120 tokens)
        │
        ▼
[Phase 2: Confirmation Gate]  ──► "Are you sure? Reply: yes | yes + install | edit"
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
| Agents truncate skill lists once you cross context limits | `scripts/build_index.py` indexes all installed skills & custom `~/.autofind/vault/` skills into one tiny `local-index.json` |
| Loading many skills burns tokens & causes conflicting rules | Router inspects 1-line index metadata first and loads only genuinely useful, non-redundant `SKILL.md` files |
| Agents start editing or skip checks before you approve tools | Mandatory **Phase 2 confirmation gate** asks `"Are you sure?"` before any file mutation or install |
| Heavy or paid tool recommendations break modest laptops | Checks local `machine-profile.json` and recommends only free, lightweight tools from `catalog.json` |

## Cross-Agent Support

| Agent | Integration Files | Global Trigger |
|---|---|---|
| **Antigravity** | `.agents/skills/autofind/SKILL.md`, `rules/autofind-trigger.md`, `GEMINI.md` | `/autofind` anywhere in prompt |
| **Claude Code** | `.claude/skills/autofind/SKILL.md`, `.claude/commands/autofind.md`, `CLAUDE.md` | `/autofind <task>` |
| **Codex** | `.agents/skills/autofind/SKILL.md`, `AGENTS.md` | `/autofind` anywhere in prompt |

## Installation

Clone the repository and run the installer for your OS. Nothing personal or machine-specific is ever pushed back to Git.

### Windows (PowerShell 5.1+)

```powershell
git clone https://github.com/Piyush-Thakur7/autofind.git
cd autofind
.\install.ps1
```

### macOS / Linux

```bash
git clone https://github.com/Piyush-Thakur7/autofind.git
cd autofind
chmod +x install.sh && ./install.sh
```

What the installer does:
1. Creates `~/.autofind/vault/` and copies `catalog.json` + indexing scripts into `~/.autofind/`.
2. Copies the `/autofind` skill and tiny trigger rule into whichever agent folders exist on your machine (`~/.gemini/config`, `~/.claude`, `~/.codex`) without modifying your existing skills.
3. Generates `~/.autofind/machine-profile.json` and `~/.autofind/local-index.json` locally using Python 3 standard library only (zero `pip` installs).

To use `autofind` inside a specific project without global installation, copy `.agents/`, `.claude/`, `AGENTS.md`, `CLAUDE.md`, and `GEMINI.md` into your project root.

## Example Usage & Output

Prompt:

```text
/autofind audit my React dashboard for mobile overflow and accessibility bugs
```

Agent response before doing any edits:

```text
AUTOFIND AUDIT
Task: Audit React dashboard for mobile responsiveness and WCAG accessibility issues.
Skills: a11y-debugging [antigravity-plugin], agency-frontend-developer [local], react-best-practices [antigravity-plugin]
MCPs & Plugins: playwright, chrome-devtools-plugin
Subagents / Modes / Actions: browser subagent (390x844 & 1440x900), npm run build, oxlint
Gaps Found: No automated WCAG DOM contrast scanner wired in scripts -> run axe CLI check on local build.
Optional Free Upgrade: @axe-core/cli (cli, ~30 MB, free, fits 16 GB RAM specs)

Are you sure? Shall I proceed and execute this task using the audited setup above?
Reply: yes | yes + install | edit <changes>
```

## Unlimited Skills Vault (Beyond Default Quotas)

Store as many custom skills as you need under `~/.autofind/vault/<skill-name>/SKILL.md`, then refresh the local index:

```bash
python ~/.autofind/scripts/build_index.py
```

To also index project-local skills alongside global skills:

```bash
python ~/.autofind/scripts/build_index.py --workspace /path/to/your/project
```

## Repository Structure

```text
autofind/
├── .agents/skills/autofind/SKILL.md   # Core router & 3-phase protocol (Antigravity & Codex)
├── .claude/skills/autofind/SKILL.md   # Mirror for Claude Code
├── .claude/commands/autofind.md       # Native /autofind slash command
├── rules/autofind-trigger.md          # Compact always-on rule (~60 tokens)
├── AGENTS.md / CLAUDE.md / GEMINI.md  # Workspace-level agent entry points
├── catalog.json                       # Curated directory of free, lightweight tools
├── scripts/
│   ├── build_index.py                 # Frontmatter-only local + vault skill indexer
│   ├── machine_profile.py             # Non-identifying hardware/runtime detector
│   ├── query_index.py                 # Low-token keyword matcher (~1 KB output)
│   └── verify.py                      # Offline self-test & schema validator
├── skills-vault/README.md             # Guide for unlimited custom skill storage
├── install.ps1 / install.sh           # Non-destructive global installers
├── uninstall.ps1 / uninstall.sh       # Clean cross-platform uninstallers
├── .gitattributes                     # LF/CRLF line-ending enforcement
├── SECURITY.md                        # Security boundaries & threat model
└── LICENSE                            # MIT
```

## Security & Privacy

- **Zero personal files in Git:** `.autofind/`, `local-index.json`, `machine-profile.json`, `.env*`, keys, and tokens are excluded via `.gitignore`.
- **Frontmatter-only indexing:** `build_index.py` ignores symlinks escaping skill roots, caps reads at `64 KB`, and extracts only `name` and short `description` (`<= 140` chars).
- **Opt-in installs only:** External tools are never installed automatically without an explicit `yes + install`.
- See [SECURITY.md](SECURITY.md) for the full threat model.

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

## Verify Locally

```bash
python scripts/verify.py
```
