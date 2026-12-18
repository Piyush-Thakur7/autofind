"""Per-user deployment with a fixed file allowlist and conditional removal."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import uuid

from runtime_specs import check_path, configure_stdio, state_lock, VERSION

ROOT = Path(__file__).resolve().parent.parent
HOME = Path.home()
STATE = HOME / ".autofind"
RECEIPT = STATE / "installed.json"
SKILL = ".agents/skills/autofind/SKILL.md"
MODULES = ("runtime_specs", "build_index", "machine_profile", "query_index", "discovery", "autofind_cli")
CORE = {".autofind/scripts/" + n + ".py": "scripts/" + n + ".py" for n in MODULES}
CORE[".autofind/catalog.json"] = "catalog.json"
AGENTS = {
    "antigravity": {".gemini/config/skills/autofind/SKILL.md": SKILL,
                    ".gemini/config/rules/autofind-trigger.md": "rules/autofind-trigger.md"},
    "claude": {".claude/skills/autofind/SKILL.md": ".claude/skills/autofind/SKILL.md",
               ".claude/commands/autofind.md": ".claude/commands/autofind.md"},
    "codex": {".codex/skills/autofind/SKILL.md": SKILL, SKILL: SKILL},
}
TARGETS = {**CORE, **{k: v for agents in AGENTS.values() for k, v in agents.items()}}
# SHA-256 of normalized files in v1.3.0, for migration without overwriting custom edits.
LEGACY = {
    ".agents/skills/autofind/SKILL.md": "bc365afd7c0cad9b4aa7816c016aa80f7c5b2f5faeef906b972c6d9968449dc5",
    ".claude/commands/autofind.md": "48994a8044e6975862dd8d5b0833ca38ea6a09b47d8b43cc2d7aa71d8f6942b8",
    ".claude/skills/autofind/SKILL.md": "bc365afd7c0cad9b4aa7816c016aa80f7c5b2f5faeef906b972c6d9968449dc5",
    "catalog.json": "622a85432b7e62ceae08397f44dbfdf01030b4f9908bff7dad794878895d0c77",
    "rules/autofind-trigger.md": "5fb0146bc63162c840a1bb714d157f2657215279f19c210c462db08eec5b396f",
    "scripts/autofind_cli.py": "ed0f5cd757ee0e078a94b2fd36976f923f531e8370e68690aea1d94ebde12c28",
    "scripts/build_index.py": "f1469b7f4e3ce7adc1d1b2bcc70785e6bd17e405b8439cd3a03cc24e47de3de0",
    "scripts/machine_profile.py": "8a7e9497700c7bad38c25c01d4f5ea1fef6acbdbfc4262e768345953bcd3d256",
    "scripts/query_index.py": "b9b3a4ea711103f8405abdc813197b1a57eb4305d18057e5fac74ebf21f37a3c",
    "scripts/runtime_specs.py": "14a1caff70c96bb14ce58b5bc8a2231f38db13ac5c54594aa73693db5e6a8c01",
}


def digest(data):
    return hashlib.sha256(data.replace(b"\r\n", b"\n").rstrip(b"\n")).hexdigest()


def replace(path, data):
    path = check_path(path)
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd, temp = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temp, path)
    finally:
        Path(temp).unlink(missing_ok=True)


def receipt():
    if not check_path(RECEIPT).exists():
        return {}
    info = json.loads(RECEIPT.read_bytes())
    if not isinstance(info, dict) or not isinstance(info.get("files"), dict):
        raise ValueError("Invalid installation receipt")
    return {k: v for k, v in info["files"].items() if k in TARGETS and isinstance(v, str)}


def install(args):
    old = receipt()
    files = dict(CORE)
    detected = {"codex": (HOME / ".agents").is_dir() or (HOME / ".codex").is_dir(),
                "claude": (HOME / ".claude").is_dir(),
                "antigravity": (HOME / ".gemini/config").is_dir()}
    for agent, targets in AGENTS.items():
        if agent in args.agent or (not args.agent and detected[agent]):
            files.update(targets)
    files.update({k: TARGETS[k] for k in old})
    pending = {}
    hashes = {}
    for rel, source in files.items():
        dst = check_path(HOME / rel)
        data = check_path(ROOT / source).read_bytes()
        if dst.exists():
            previous = digest(dst.read_bytes())
            if previous not in (digest(data), old.get(rel), LEGACY.get(source)):
                raise ValueError(f"Preserved local changes at {dst}. Back up and move it before retrying.")
        pending[dst] = data
        hashes[rel] = digest(data)
    for name in ("vault", "local-index.json", "machine-profile.json", "workspaces.json",
                 "local-index.json.terms.json"):
        check_path(STATE / name)
    if args.dry_run:
        for dst in pending:
            print(f"Would install {dst.relative_to(HOME)}")
        return
    with state_lock(STATE):
        STATE.mkdir(mode=0o700, exist_ok=True)
        (STATE / "vault").mkdir(mode=0o700, exist_ok=True)
        # Generate metadata before touching installed code. Restore previous files on failure.
        affected = [*pending, RECEIPT] + [STATE / n for n in
                    ("machine-profile.json", "local-index.json", "local-index.json.terms.json", "workspaces.json")]
        snapshot = {f: f.read_bytes() if f.is_file() else None for f in affected}
        try:
            for name in ("machine_profile", "build_index"):
                subprocess.run([sys.executable, "-I", str(ROOT / "scripts" / (name + ".py"))], check=True)
            for path, data in pending.items():
                replace(path, data)
            replace(RECEIPT, json.dumps({"version": VERSION, "files": hashes}, indent=2).encode())
            subprocess.run([sys.executable, "-I", str(STATE / "scripts/autofind_cli.py"), "--version"], check=True)
        except BaseException:
            for path, before in snapshot.items():
                if before is not None:
                    replace(path, before)
                elif path.exists():
                    path.unlink()
            raise
    print("Installed. Run the CLI with doctor to check integration paths.")


def uninstall(args):
    with state_lock(STATE):
        old = receipt()
        if not old:
            raise ValueError("No installation receipt. Nothing removed.")
        paths = {k: check_path(HOME / k) for k in old}
        keep = {}
        for rel, path in paths.items():
            if path.exists() and digest(path.read_bytes()) != old[rel]:
                keep[rel] = old[rel]
                print(f"Keeping modified file {rel}")
        if args.remove_vault and keep:
            raise ValueError("Archive cancelled. Back up modified files first.")
        for rel, path in paths.items():
            if rel in keep:
                continue
            path.unlink(missing_ok=True)
            if path.parent.name == "autofind":
                try:
                    path.parent.rmdir()
                except OSError:
                    pass
        if keep:
            replace(RECEIPT, json.dumps({"version": VERSION, "files": keep}).encode())
        else:
            RECEIPT.unlink(missing_ok=True)
    if args.remove_vault:
        dest = HOME / (".autofind-backup-" + uuid.uuid4().hex[:12])
        STATE.rename(dest)
        print(f"Archived remaining data to {dest}")
    else:
        print("Preserved vault, local data and unrelated files.")


def main():
    configure_stdio()
    p = argparse.ArgumentParser(description="Install or remove autofind for the current user.")
    modes = p.add_subparsers(dest="command", required=True)
    i = modes.add_parser("install")
    i.add_argument("--agent", action="append", choices=AGENTS, default=[])
    i.add_argument("--dry-run", action="store_true")
    u = modes.add_parser("uninstall")
    u.add_argument("--remove-vault", action="store_true", help="Archive remaining data outside ~/.autofind")
    args = p.parse_args()
    if args.command == "install":
        install(args)
    else:
        uninstall(args)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        raise SystemExit(f"Setup stopped: {exc}")
