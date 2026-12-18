#!/usr/bin/env python3
"""
Unified CLI for autofind:
  autofind_cli.py --version
  autofind_cli.py query <task> [--eco|--deep] [--stats] [--workspace <dir>] [--all-workspaces] [--json]
  autofind_cli.py index [--workspace <dir>] [--remove-workspace <dir>] [--no-home]
  autofind_cli.py remove-workspace <dir>
  autofind_cli.py profile
  autofind_cli.py doctor
  autofind_cli.py add-vault <name> [--description "..."]
  autofind_cli.py verify [--repo <path>]

Python 3 standard library only.
"""

from __future__ import annotations

import argparse
import json
import pathlib
import re
import subprocess
import sys

SCRIPTS_DIR = pathlib.Path(__file__).resolve().parent
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

import query_index
import discovery
from runtime_specs import (  # noqa: E402
    check_path,
    APP_NAME,
    APP_SYMBOL,
    CREATOR,
    GITHUB_HANDLE,
    TAGLINE,
    VERSION,
    configure_stdio,
    format_version_banner,
    get_palette,
)

VALID_SKILL_NAME = re.compile(r"^[a-z0-9][a-z0-9-]{1,48}$")


def run_script(script_name: str, extra_args: list[str]) -> int:
    target = SCRIPTS_DIR / script_name
    if not target.exists():
        print(f"Error: {target} not found.", file=sys.stderr)
        return 1
    proc = subprocess.run([sys.executable, "-I", "-B", str(target), *extra_args])
    return proc.returncode


def cmd_doctor(home_dir: pathlib.Path, autofind_dir: pathlib.Path) -> int:
    pal = get_palette(sys.stdout)
    integrations = [
        (
            "Antigravity Skill",
            home_dir / ".gemini" / "config" / "skills" / "autofind" / "SKILL.md",
        ),
        (
            "Antigravity Trigger Rule",
            home_dir / ".gemini" / "config" / "rules" / "autofind-trigger.md",
        ),
        (
            "Claude Code Skill",
            home_dir / ".claude" / "skills" / "autofind" / "SKILL.md",
        ),
        (
            "Claude Code Command",
            home_dir / ".claude" / "commands" / "autofind.md",
        ),
        (
            "Codex Skill (~/.codex)",
            home_dir / ".codex" / "skills" / "autofind" / "SKILL.md",
        ),
        (
            "Codex Skill (~/.agents)",
            home_dir / ".agents" / "skills" / "autofind" / "SKILL.md",
        ),
    ]

    print(f"{pal.brand(f'{APP_SYMBOL} {APP_NAME}')} {pal.dim(f'v{VERSION}')} {pal.dim('—')} {TAGLINE}")
    print(pal.dim("Integrations"))

    installed_any = False
    for label, path in integrations:
        exists = path.exists()
        installed_any = installed_any or exists
        badge = pal.ok("[OK]") if exists else pal.dim("[--]")
        print(f"  {badge} {label:<26} {pal.dim(str(path))}")

    print(pal.dim("Environment & Index"))
    healthy = True
    index_path = autofind_dir / "local-index.json"
    if index_path.exists():
        try:
            data = json.loads(index_path.read_text(encoding="utf-8"))
            skills = data.get("skills", [])
            broken: list[tuple[str, str]] = []
            host_mcps = 0
            for s in skills:
                if not isinstance(s, dict):
                    continue
                if s.get("source") == "host-mcp":
                    host_mcps += 1
                    continue
                p_str = str(s.get("path", ""))
                if not p_str or not pathlib.Path(p_str).exists():
                    broken.append((str(s.get("name", "<unknown>")), p_str))
            workspaces = data.get("workspaces", [])
            indexed_at = data.get("indexedAt", "unknown")
            badge = pal.warn("[WARN]") if broken else pal.ok("[OK]")
            print(
                f"  {badge} {'Skill Index':<26} {len(skills)} entries "
                f"(indexedAt={indexed_at}, hostMcps={host_mcps}, workspaces={len(workspaces)}, brokenPaths={len(broken)})"
            )
            if broken:
                for bname, bpath in broken[:5]:
                    print(f"       {pal.warn('missing:')} {discovery.plain(bname)} -> {discovery.plain(bpath, 2048)}")
                if len(broken) > 5:
                    print(f"       ... and {len(broken) - 5} more missing paths.")
                print("       Fix: run `python ~/.autofind/scripts/autofind_cli.py index` to prune deleted paths.")
        except Exception as exc:
            print(f"  {pal.err('[ERR]')} {'Skill Index':<26} Corrupt local-index.json: {exc}")
            healthy = False
    else:
        print(f"  {pal.err('[ERR]')} {'Skill Index':<26} Missing: {index_path}")
        healthy = False

    ws_file = autofind_dir / "workspaces.json"
    if ws_file.exists():
        try:
            ws_data = json.loads(ws_file.read_text(encoding="utf-8"))
            ws_list = ws_data.get("workspaces", []) if isinstance(ws_data, dict) else []
            stale = [str(w) for w in ws_list if not pathlib.Path(str(w)).exists()]
            if stale:
                print(f"  {pal.warn('[WARN]')} {'Stale Workspaces':<26} {len(stale)} ({', '.join(stale[:3])})")
                print("       Fix: run `python ~/.autofind/scripts/autofind_cli.py index` to prune stale workspaces.")
        except Exception as exc:
            print(f"  {pal.warn('[WARN]')} {'Workspaces':<26} Unreadable workspaces.json: {exc}")

    profile_path = autofind_dir / "machine-profile.json"
    if profile_path.exists():
        try:
            prof = json.loads(profile_path.read_text(encoding="utf-8"))
            print(
                f"  {pal.ok('[OK]')} {'Machine Profile':<26} {prof.get('os')}/{prof.get('arch')} · "
                f"RAM {prof.get('ramGB')} GB · Free {prof.get('freeDiskGB')} GB · "
                f"Runtimes {len(prof.get('runtimes', []))}"
            )
        except Exception as exc:
            print(f"  {pal.err('[ERR]')} {'Machine Profile':<26} Corrupt machine-profile.json: {exc}")
            healthy = False
    else:
        print(f"  {pal.warn('[WARN]')} {'Machine Profile':<26} Missing: {profile_path}")

    catalog_path = autofind_dir / "catalog.json"
    if catalog_path.exists():
        try:
            cat = json.loads(catalog_path.read_text(encoding="utf-8"))
            print(f"  {pal.ok('[OK]')} {'Tool Catalog':<26} {len(cat.get('tools', []))} free entries")
        except Exception as exc:
            print(f"  {pal.err('[ERR]')} {'Tool Catalog':<26} Corrupt catalog.json: {exc}")
            healthy = False
    else:
        print(f"  {pal.err('[ERR]')} {'Tool Catalog':<26} Missing: {catalog_path}")
        healthy = False

    print(pal.dim(f"Built by {CREATOR} ({GITHUB_HANDLE})"))

    if not installed_any:
        print("  [WARN] CLI only. Use install --agent to enable an integration.")
    return 0 if healthy else 1


def cmd_add_vault(
    name: str,
    description: str,
    autofind_dir: pathlib.Path,
    *,
    no_home: bool = False,
) -> int:
    if (not VALID_SKILL_NAME.fullmatch(name) or len(description) > 1024
            or re.fullmatch(r"con|prn|nul|aux|com[1-9]|lpt[1-9]", name)):
        print(
            "Error: skill name must match ^[a-z0-9][a-z0-9-]{1,48}$ (lowercase letters, digits, hyphens only).",
            file=sys.stderr,
        )
        return 1

    try:
        check_path(autofind_dir / "vault" / name / "SKILL.md")
    except ValueError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    vault_dir = (autofind_dir / "vault").resolve()
    skill_dir = (vault_dir / name).resolve()
    try:
        skill_dir.relative_to(vault_dir)
    except ValueError:
        print("Error: invalid vault path traversal rejected.", file=sys.stderr)
        return 1

    skill_file = skill_dir / "SKILL.md"
    if skill_file.exists():
        print(f"Error: vault skill already exists at {skill_file}", file=sys.stderr)
        return 1

    skill_dir.mkdir(parents=True, exist_ok=True)
    clean_desc = re.sub(r"\s+", " ", description).strip() or f"Custom workflow for {name}."
    title = name.replace("-", " ").title()
    with skill_file.open("x", encoding="utf-8") as handle:
        handle.write(
            f"---\nname: {name}\ndescription: >-\n  {clean_desc}\n---\n\n# {title}\n\n"
            "## Steps\n\n1. Inspect relevant workspace files first.\n"
            "2. Apply concise, verified edits.\n"
            "3. Run tests or build checks before reporting completion.\n"
        )
    print(f"Created vault skill -> {skill_file}")

    index_args = ["--vault-dir", str(vault_dir), "--out", str(autofind_dir / "local-index.json")]
    ws_file = autofind_dir / "workspaces.json"
    if ws_file.exists():
        index_args.extend(["--workspaces-file", str(ws_file)])
    if no_home:
        index_args.append("--no-home")
    return run_script("build_index.py", index_args)


def cmd_verify(repo_dir: pathlib.Path | None) -> int:
    candidates: list[pathlib.Path] = []
    if repo_dir:
        resolved = repo_dir.resolve()
        if not resolved.exists():
            print(f"Error: repository directory not found: {resolved}", file=sys.stderr)
            return 1
        candidates.append(resolved / "scripts" / "verify.py")
    else:
        candidates.append(SCRIPTS_DIR / "verify.py")


    for target in candidates:
        if target.exists() and target.is_file():
            proc = subprocess.run([sys.executable, str(target)])
            return proc.returncode

    print(
        "Error: scripts/verify.py not found here. `verify` requires an autofind repository checkout "
        "(pass `--repo <path-to-autofind-repo>` use only a trusted checkout).",
        file=sys.stderr,
    )
    return 1


def main() -> int:
    configure_stdio()
    parser = argparse.ArgumentParser(
        prog="autofind",
        description=f"{APP_SYMBOL} {APP_NAME} v{VERSION} — {TAGLINE}",
    )
    parser.add_argument("--version", action="store_true", help="Print version and creator attribution.")
    sub = parser.add_subparsers(dest="command")

    p_query = sub.add_parser("query", help="Search indexed skills and free catalog tools.")
    query_index.add_query_options(p_query)

    resolve = sub.add_parser("resolve", help="Locate one approved name and source under known roots")
    resolve.add_argument("name")
    resolve.add_argument("--source", required=True)
    sub.add_parser("demo", help="Try a read-only example with built-in sample records")
    for k, text in (("install", "Set up a per-user installation from this distribution"),
                    ("uninstall", "Remove managed files from this distribution")):
        if (SCRIPTS_DIR / "setup_local.py").is_file():
            sub.add_parser(k,help=text)

    p_index = sub.add_parser("index", help="Rebuild local-index.json.")
    p_index.add_argument("--no-cache", action="store_true")
    p_index.add_argument("--workspace", default=None)
    p_index.add_argument("--remove-workspace", default=None)
    p_index.add_argument("--vault-dir", default=None)
    p_index.add_argument("--workspaces-file", default=None)
    p_index.add_argument("--no-home", action="store_true")
    p_index.add_argument("--out", default=None)

    p_rm_ws = sub.add_parser("remove-workspace", help="Unregister a workspace directory and rebuild index.")
    p_rm_ws.add_argument("workspace")
    p_rm_ws.add_argument("--workspaces-file", default=None)
    p_rm_ws.add_argument("--out", default=None)
    p_rm_ws.add_argument("--no-home", action="store_true")

    p_prof = sub.add_parser("profile", help="Refresh machine-profile.json.")
    p_prof.add_argument("--out", default=None)

    p_doc = sub.add_parser("doctor", help="Check autofind installation and index health.")
    p_doc.add_argument("--home-dir", type=pathlib.Path, default=pathlib.Path.home())
    p_doc.add_argument("--autofind-dir", type=pathlib.Path, default=pathlib.Path.home() / ".autofind")

    p_add = sub.add_parser("add-vault", help="Create a new skill in ~/.autofind/vault and re-index.")
    p_add.add_argument("name", help="Skill folder name (lowercase letters, digits, hyphens).")
    p_add.add_argument("--description", default="", help="1-2 sentence skill trigger description.")
    p_add.add_argument("--autofind-dir", type=pathlib.Path, default=pathlib.Path.home() / ".autofind")
    p_add.add_argument("--no-home", action="store_true")

    p_verify = sub.add_parser("verify", help="Run offline verification suite (requires repo checkout).")
    p_verify.add_argument("--repo", type=pathlib.Path, default=None, help="Path to autofind repository checkout.")

    sub.add_parser("version", help="Print version and creator attribution.")

    args = parser.parse_args()
    if args.version or args.command == "version":
        print(format_version_banner(get_palette(sys.stdout)))
        return 0

    if not args.command:
        parser.print_help()
        return 0

    if args.command == "resolve":
        from build_index import resolve_approved
        print(resolve_approved(args.name, args.source))
        return 0
    if args.command == "demo":
        skills = [{"name": key, "description": desc, "source": "demo"}
                  for key, desc in [("react-rendering", "Reduce React bundles"),
                                    ("a11y-review", "Check contrast and accessibility"),
                                    ("data-migration", "Migrate SQL data")]]
        task = "React accessibility contrast"
        ranked, _ = query_index.rank_skills(skills, task, 3)
        print("Offline sample · " + task)
        print(discovery.summary({"skills":ranked,"catalogCandidates":[], "indexPresent":True},
                                "balanced"),end="")
        return 0
    if args.command in ("install", "uninstall"):
        import setup_local
        setup_local.main()
        return 0
    if args.command == "query":
        return query_index.run_query(args, parser)

    if args.command == "index":
        extra = ["--no-cache"] if args.no_cache else []
        if args.workspace:
            extra.extend(["--workspace", args.workspace])
        if args.remove_workspace:
            extra.extend(["--remove-workspace", args.remove_workspace])
        if args.vault_dir:
            extra.extend(["--vault-dir", args.vault_dir])
        if args.workspaces_file:
            extra.extend(["--workspaces-file", args.workspaces_file])
        if args.no_home:
            extra.append("--no-home")
        if args.out:
            extra.extend(["--out", args.out])
        return run_script("build_index.py", extra)

    if args.command == "remove-workspace":
        extra = ["--remove-workspace", args.workspace]
        if args.workspaces_file:
            extra.extend(["--workspaces-file", args.workspaces_file])
        if args.out:
            extra.extend(["--out", args.out])
        if args.no_home:
            extra.append("--no-home")
        return run_script("build_index.py", extra)

    if args.command == "profile":
        extra = ["--out", args.out] if args.out else []
        return run_script("machine_profile.py", extra)

    if args.command == "doctor":
        return cmd_doctor(args.home_dir, args.autofind_dir)

    if args.command == "add-vault":
        return cmd_add_vault(args.name, args.description, args.autofind_dir, no_home=args.no_home)

    if args.command == "verify":
        return cmd_verify(args.repo)

    return 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (OSError, ValueError) as exc:
        raise SystemExit(f"autofind: {exc}")
