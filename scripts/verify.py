#!/usr/bin/env python3
"""
Self-contained verification suite for autofind.
Runs offline using Python 3 standard library only.
"""

from __future__ import annotations

import json
import pathlib
import py_compile
import subprocess
import sys
import tempfile

ROOT = pathlib.Path(__file__).resolve().parent.parent


def main() -> int:
    # 1. Compile all Python scripts
    for py_file in sorted((ROOT / "scripts").glob("*.py")):
        py_compile.compile(str(py_file), doraise=True)
    print("PASS: Python syntax compilation")

    # 2. Validate catalog.json schema
    catalog = json.loads((ROOT / "catalog.json").read_text(encoding="utf-8"))
    tools = catalog.get("tools")
    assert isinstance(tools, list) and len(tools) > 0, "catalog.json must contain tools"
    required = {
        "id",
        "name",
        "kind",
        "cost",
        "approxSizeMB",
        "minRamGB",
        "officialSource",
        "installHint",
        "solvesGap",
    }
    for tool in tools:
        missing = required - set(tool.keys())
        assert not missing, f"{tool.get('id')} missing keys: {missing}"
        assert tool["cost"] == "free", f"{tool.get('id')} must be free"
    print(f"PASS: catalog.json schema ({len(tools)} free tools)")

    # 3. Verify Antigravity and Claude Code SKILL.md mirrors match
    agents_skill = (ROOT / ".agents" / "skills" / "autofind" / "SKILL.md").read_bytes()
    claude_skill = (ROOT / ".claude" / "skills" / "autofind" / "SKILL.md").read_bytes()
    assert agents_skill == claude_skill, "SKILL.md mirror mismatch between .agents and .claude"
    print("PASS: SKILL.md mirror parity")

    # 4. Verify shell scripts have LF endings (no CRLF)
    for sh_name in ("install.sh", "uninstall.sh"):
        raw = (ROOT / sh_name).read_bytes()
        assert b"\r\n" not in raw, f"{sh_name} contains CRLF line endings"
    print("PASS: Shell scripts LF line endings")

    # 5. End-to-end smoke test in isolated temp directory
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = pathlib.Path(tmp)
        skill_dir = tmp_path / "ws" / ".agents" / "skills" / "sample-a11y"
        skill_dir.mkdir(parents=True)
        (skill_dir / "SKILL.md").write_text(
            "\ufeff---\nname: sample-a11y\ndescription: Audit React accessibility and mobile contrast bugs.\n---\n# Sample\n",
            encoding="utf-8",
        )
        profile_out = tmp_path / "profile.json"
        index_out = tmp_path / "index.json"

        subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "machine_profile.py"), "--out", str(profile_out)],
            check=True,
            capture_output=True,
        )
        subprocess.run(
            [
                sys.executable,
                str(ROOT / "scripts" / "build_index.py"),
                "--workspace",
                str(tmp_path / "ws"),
                "--out",
                str(index_out),
            ],
            check=True,
            capture_output=True,
        )
        qres = subprocess.run(
            [
                sys.executable,
                str(ROOT / "scripts" / "query_index.py"),
                "react accessibility mobile",
                "--index",
                str(index_out),
                "--profile",
                str(profile_out),
                "--catalog",
                str(ROOT / "catalog.json"),
                "--json",
            ],
            check=True,
            capture_output=True,
            text=True,
        )
        payload = json.loads(qres.stdout)
        names = [s["name"] for s in payload["skills"]]
        assert "sample-a11y" in names, f"Expected sample-a11y in {names}"
        assert len(payload["catalogCandidates"]) > 0, "Expected matching free catalog candidates"
    print("PASS: End-to-end smoke test (profile -> build_index -> query_index)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
