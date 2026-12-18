#!/usr/bin/env python3
"""
Unified CLI for autofind:
  autofind_cli.py query <task> [--top 15] [--tools 3] [--json]
  autofind_cli.py index [--workspace <dir>] [--no-home]
  autofind_cli.py profile
  autofind_cli.py doctor
  autofind_cli.py add-vault <name> [--description "..."]
  autofind_cli.py verify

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
VALID_SKILL_NAME = re.compile(r"^[a-z0-9][a-z0-9-]{1,48}$")


def run_script(script_name: str, extra_args: list[str]) -> int:
    target = SCRIPTS_DIR / script_name
    if not target.exists():
        print(f"Error: {target} not found.", file=sys.stderr)
        return 1
    proc = subprocess.run([sys.executable, str(target), *extra_args])
    return proc.returncode


def cmd_doctor(home_dir: pathlib.Path, autofind_dir: pathlib.Path) -> int:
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
            "Codex Skill",
            home_dir / ".codex" / "skills" / "autofind" / "SKILL.md",
        ),
    ]

    print("AUTOFIND DOCTOR")
    installed_any = False
    for label, path in integrations:
        exists = path.exists()
        installed_any = installed_any or exists
        print(f"  [{'OK' if exists else '--'}] {label}: {path}")

    healthy = installed_any
    index_path = autofind_dir / "local-index.json"
    if index_path.exists():
        try:
            data = json.loads(index_path.read_text(encoding="utf-8"))
            skills = data.get("skills", [])
            missing_paths = sum(
                1 for s in skills if isinstance(s, dict) and not pathlib.Path(str(s.get("path", ""))).exists()
            )
            indexed_at = data.get("indexedAt", "unknown")
            print(
                f"  [OK] Skill Index: {len(skills)} skills (indexedAt={indexed_at}, brokenPaths={missing_paths})"
            )
            if missing_paths > 0:
                print("       Hint: run `autofind_cli.py index` to prune deleted skill paths.")
        except Exception as exc:
            print(f"  [ERR] Corrupt local-index.json: {exc}")
            healthy = False
    else:
        print(f"  [ERR] Missing skill index: {index_path}")
        healthy = False

    profile_path = autofind_dir / "machine-profile.json"
    if profile_path.exists():
        try:
            prof = json.loads(profile_path.read_text(encoding="utf-8"))
            print(
                f"  [OK] Machine Profile: {prof.get('os')}/{prof.get('arch')} | "
                f"RAM={prof.get('ramGB')}GB | FreeDisk={prof.get('freeDiskGB')}GB | "
                f"Runtimes={len(prof.get('runtimes', []))}"
            )
        except Exception as exc:
            print(f"  [ERR] Corrupt machine-profile.json: {exc}")
            healthy = False
    else:
        print(f"  [WARN] Missing machine-profile.json: {profile_path}")

    catalog_path = autofind_dir / "catalog.json"
    if catalog_path.exists():
        try:
            cat = json.loads(catalog_path.read_text(encoding="utf-8"))
            print(f"  [OK] Tool Catalog: {len(cat.get('tools', []))} free entries")
        except Exception as exc:
            print(f"  [ERR] Corrupt catalog.json: {exc}")
            healthy = False
    else:
        print(f"  [ERR] Missing catalog.json: {catalog_path}")
        healthy = False

    if not installed_any:
        print("  [ERR] No global agent integration installed. Run install.ps1 or install.sh.")
        return 1
    return 0 if healthy else 1


def cmd_add_vault(
    name: str,
    description: str,
    autofind_dir: pathlib.Path,
    *,
    no_home: bool = False,
) -> int:
    if not VALID_SKILL_NAME.match(name):
        print(
            "Error: skill name must match ^[a-z0-9][a-z0-9-]{1,48}$ (lowercase letters, digits, hyphens only).",
            file=sys.stderr,
        )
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
    skill_file.write_text(
        f"---\nname: {name}\ndescription: >-\n  {clean_desc}\n---\n\n# {title}\n\n"
        "## Steps\n\n1. Inspect relevant workspace files first.\n"
        "2. Apply concise, verified edits.\n"
        "3. Run tests or build checks before reporting completion.\n",
        encoding="utf-8",
    )
    print(f"Created vault skill -> {skill_file}")

    index_args = ["--vault-dir", str(vault_dir), "--out", str(autofind_dir / "local-index.json")]
    if no_home:
        index_args.append("--no-home")
    rc = run_script("build_index.py", index_args)
    return rc


def main() -> int:
    parser = argparse.ArgumentParser(prog="autofind", description="Unified CLI for autofind.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_query = sub.add_parser("query", help="Search indexed skills and free catalog tools.")
    p_query.add_argument("query", nargs="+")
    p_query.add_argument("--top", type=int, default=15)
    p_query.add_argument("--tools", type=int, default=3)
    p_query.add_argument("--json", action="store_true")

    p_index = sub.add_parser("index", help="Rebuild local-index.json.")
    p_index.add_argument("--workspace", default=None)
    p_index.add_argument("--vault-dir", default=None)
    p_index.add_argument("--no-home", action="store_true")
    p_index.add_argument("--out", default=None)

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

    sub.add_parser("verify", help="Run offline verification suite (requires repo checkout).")

    args = parser.parse_args()
    if args.command == "query":
        extra = [*args.query, "--top", str(args.top), "--tools", str(args.tools)]
        if args.json:
            extra.append("--json")
        return run_script("query_index.py", extra)

    if args.command == "index":
        extra = []
        if args.workspace:
            extra.extend(["--workspace", args.workspace])
        if args.vault_dir:
            extra.extend(["--vault-dir", args.vault_dir])
        if args.no_home:
            extra.append("--no-home")
        if args.out:
            extra.extend(["--out", args.out])
        return run_script("build_index.py", extra)

    if args.command == "profile":
        extra = ["--out", args.out] if args.out else []
        return run_script("machine_profile.py", extra)

    if args.command == "doctor":
        return cmd_doctor(args.home_dir, args.autofind_dir)

    if args.command == "add-vault":
        return cmd_add_vault(args.name, args.description, args.autofind_dir, no_home=args.no_home)

    if args.command == "verify":
        return run_script("verify.py", [])

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
