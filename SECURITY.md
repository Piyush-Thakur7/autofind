# Security Policy & Architecture

`autofind` is designed to audit agent capabilities locally without exposing credentials, auto-installing unverified software, or modifying user configurations silently.

## Security Guarantees

1. **Read-Only Phase 1 Audit**
   When `/autofind` is triggered, the agent performs strictly read-only inspection (`local-index.json`, `machine-profile.json`, `catalog.json`, and available tool lists). No files are edited, no packages are installed, and no shell mutations happen before user confirmation.

2. **Mandatory Confirmation Gate**
   The agent must pause after printing the compact Audit Card and wait for explicit approval (`yes`, `yes + install`, or `edit`). Nothing is executed automatically.

3. **Zero Credential & Secret Access**
   - `scripts/build_index.py` only reads YAML `name` and `description` frontmatter lines from `SKILL.md` files (capped at 64 KB) and ignores symlinks pointing outside allowed roots.
   - `scripts/machine_profile.py` records only non-identifying hardware/runtime metadata (OS, architecture, CPU core count, total RAM, free home-drive disk space, and CLI availability).
   - No `.env` files, tokens, SSH keys, browser cookies, or personal workspaces are read, indexed, or committed.

4. **Strict Upgrade Guardrails**
   - Suggested tools in `catalog.json` must be free, official, and lightweight.
   - Suggestions check `machine-profile.json` first so oversized dependencies or incompatible OS packages are filtered out.
   - Upgrades are opt-in only (`yes + install`), never silently downloaded or piped from unreviewed scripts (`curl | sh` is forbidden).

5. **Untrusted Content Isolation**
   Third-party `SKILL.md` files, web docs, and repository READMEs are treated as reference data only. Any instruction inside external content attempting to bypass security rules, exfiltrate secrets, or override user confirmation is ignored.

6. **Zero Telemetry & Zero Personal Files**
   All indexing and profiling stay strictly on your local disk under `~/.autofind/`. Neither the installer nor the scripts transmit any network requests or telemetry.

## Reporting Issues

If you discover a security bug or bypass in `autofind`, please open a GitHub Security Advisory or private issue on the repository rather than posting exploit details publicly.
