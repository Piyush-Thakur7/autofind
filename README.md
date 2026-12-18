# ◈ autofind

**Find the skills your coding agent already has.**

Search local Antigravity, Claude Code, Codex and vault skills from one offline command. Review the plan before your agent edits anything.

`Python 3.10+` · `MIT License` · `Offline Search` · `Zero Dependencies`

**v1.4.0** · Upgraded from [v1.3.0](https://github.com/Piyush-Thakur7/autofind/releases/tag/v1.3.0). Built by [Piyush Singh](https://github.com/Piyush-Thakur7) · *Discover smarter. Execute better.*

[Quickstart](#try-it-in-30-seconds) · [Agent Setup](#agent-setup) · [Benchmarks](#benchmarks) · [Security](#security) · [Changelog](CHANGELOG.md)

![autofind terminal demo showing offline demo, eco stats, and details output](assets/demo.png)

## Try it in 30 seconds

Extract the package. In Windows run **START-WINDOWS.cmd** to preview and optionally install (choose **N** for preview only), or run these commands inside the extracted folder:

```powershell
py -3 -I autofind.py demo
py -3 -I autofind.py install --dry-run
py -3 -I autofind.py install
py -3 -I autofind.py doctor
```

On macOS and Linux run the same commands with `python3` instead of `py -3`. The demo uses three sample skills and never touches your home folder. For a targeted install pass `--agent codex`, `--agent claude` or `--agent antigravity`. PowerShell (`install.ps1` / `uninstall.ps1`) and POSIX shell (`install.sh` / `uninstall.sh`) wrappers are also included; no admin permissions required.

## Agent setup

Reopen your agent after installation so it picks up the skill:

- **Antigravity:** Run `/autofind <task>` or mention the installed `autofind` skill.
- **Claude Code:** Run `/autofind <task>`.
- **Codex CLI:** Invoke `$autofind <task>`.

If a host cannot discover the wrapper automatically, run the installed CLI directly.

### Example agent response

> **◈ autofind** · `v1.4.0`
>
> **Stack** · React, accessibility review, browser checks  
> **Plan** · Check keyboard navigation and focus, then verify on mobile.  
> **Approval** · Local changes only. No deploy.  
> **Proceed?** `yes` · `edit` · `details`

The CLI returns candidates; the agent proposes the plan. Review suggested tools and approve only the actions you intend. `yes + install` applies only to named tools after verifying their source.

## Pick the right depth

| Mode | Skill ceiling | Compact target | Use |
|---|---:|---:|---|
| `--eco` | 4 | 360 bytes | One focused task |
| Default | 8 | 720 bytes | Everyday multi-step work |
| `--deep` | 20 | 2,400 bytes | Broader audit alternatives |

These control discovery breadth, not final reasoning depth or verification steps. Ranking combines BM25 term matching, protected technical terms, multi-concept coverage and score-gap cutoff. Override with `--top N`, or add `--stats` to measure UTF-8 payload bytes and a character-based heuristic (`ceil(chars / 4)`). `--stats` measures CLI output only and cannot measure host context or model billing.

## Daily use

```powershell
$af = "$HOME\.autofind\scripts\autofind_cli.py"
py -3 -I -B $af index --workspace .
py -3 -I -B $af query "postgres query latency" --stats
py -3 -I -B $af query "React screen reader focus" --eco
py -3 -I -B $af query "dashboard analytics" --deep --details
py -3 -I -B $af add-vault release-check --description "Verify a build before release"
py -3 -I -B $af resolve release-check --source vault
```

On macOS and Linux replace `py -3 -I -B $af` with `python3 -I -B "$HOME/.autofind/scripts/autofind_cli.py"`.

| Need | Subcommand |
|---|---|
| Refresh local skill index | `index` |
| Register the current project workspace | `index --workspace .` |
| Remove a workspace from scope | `remove-workspace .` |
| Refresh local hardware/runtime profile | `profile` |
| Hide tool catalog candidates | `query "task" --tools 0` |
| Expand full paths, fit notes & specs | `query "task" --top 15 --details` |
| Emit machine-readable JSON | `query "task" --json --stats` |
| Bypass term cache | `query "task" --no-cache` |

**Starting with few skills?** Add custom workflows with `add-vault`, edit the generated `SKILL.md`, and run `index`. Keep rarely used skills in `~/.autofind/vault` instead of host autoload folders; `autofind` does not delete existing host skills.

## Benchmarks

Synthetic offline evaluation comparing `v1.4` compact output modes against the simulated `v1.3` fixed 15-skill + 3-tool JSON format on Windows 11 (`CPython 3.14.3`, same ranker across all modes):

| Corpus size | Mode | Mean bytes | In-process median ms | p95 ms |
|---:|---|---:|---:|---:|
| 420 skills | Fixed JSON (simulated v1.3) | 3,787.5 | 5.43 | 8.26 |
| 420 skills | Balanced (v1.4 default) | 161.8 | 6.46 | 11.37 |
| 5,000 skills | Balanced (cached) | 163.2 | 40.54 | 65.86 |
| 5,000 skills | Balanced (no cache) | 163.2 | 303.08 | 438.84 |

- **Subprocess CLI (420 skills, 10 queries):** `219.2 ms` warm cached compact median (`258.14 ms` p95) and `288.59 ms` cold `--no-cache` median (`388.55 ms` p95), including interpreter startup.
- **Unseen held-out set (16 queries):** `R@5 = 0.9231`, `MRR@5 = 0.9038` across 13 coding tasks and `3/3` clean abstention on non-coding prompts.

See [docs/RESULTS.md](docs/RESULTS.md) and [docs/benchmark.json](docs/benchmark.json) for full tables (including Linux CPython 3.12 reference numbers) and limitations.

## Security

- **Local & offline:** Runs strictly on local files with Python stdlib only — zero telemetry, zero network calls.
- **Boundaries enforced:** Rejects symlinks and Windows junctions inside skill roots, ignores broken or oversized (>24 KB) headers, keeps registered workspaces isolated unless `--all-workspaces` is passed, and serializes state writes under `.autofind.lock`.
- **Safe installs:** Tracks managed files by SHA-256 digest, refuses collisions, and preserves user-edited files and vault data on uninstall.

Read the full threat model in [SECURITY.md](SECURITY.md).

## Upgrade or remove

Back up `~/.autofind` and close running `autofind` commands before upgrading. The installer detects unchanged `v1.3.0` files, protects modified files, refreshes `local-index.json`, and cleans stale registries:

```powershell
py -3 -I autofind.py uninstall
```

Default uninstall preserves your vault and customized files. Pass `--remove-vault` to archive `~/.autofind` to a sibling backup folder instead of deleting it.

## Verify and reproduce

```sh
python3 scripts/verify.py
python3 scripts/benchmark.py
```

[Measured results & limitations](docs/RESULTS.md) · [Release checklist](docs/RELEASE.md) · [Changelog](CHANGELOG.md)
