#!/usr/bin/env python3
"""
Self-contained verification suite for autofind.
Runs offline using Python 3 standard library only.
"""

from __future__ import annotations

import json
import pathlib
import py_compile
import re
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent


def main() -> int:
    if not __debug__:
        raise SystemExit("Run verification without -O or PYTHONOPTIMIZE.")
    # 1. Compile all Python scripts and tests
    py_targets = [ROOT / "autofind.py"] + sorted((ROOT / "scripts").glob("*.py")) + sorted((ROOT / "tests").glob("*.py"))
    for py_file in py_targets:
        py_compile.compile(str(py_file), doraise=True)
    print(f"PASS: Python syntax compilation ({len(py_targets)} files)")

    # 2. Validate catalog.json schema
    catalog = json.loads((ROOT / "catalog.json").read_text(encoding="utf-8"))
    tools = catalog.get("tools")
    assert isinstance(tools, list) and len(tools) > 0, "catalog.json must contain tools"
    required = {
        "id",
        "name",
        "kind",
        "category",
        "tags",
        "cost",
        "approxSizeMB",
        "minRamGB",
        "officialSource",
        "installHint",
        "solvesGap",
    }
    seen_ids: set[str] = set()
    for tool in tools:
        missing = required - set(tool.keys())
        assert not missing, f"{tool.get('id')} missing keys: {missing}"
        assert tool["cost"] == "free", f"{tool.get('id')} must be free"
        assert isinstance(tool["tags"], list) and len(tool["tags"]) >= 2, f"{tool.get('id')} needs tags"
        tid = tool["id"]
        assert tid not in seen_ids, f"Duplicate tool id: {tid}"
        seen_ids.add(tid)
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

    # 5. Built-in privacy / secret leak scan across repository files
    leak_patterns = [
        r"gho_[A-Za-z0-9]{10,}",
        r"ghp_[A-Za-z0-9]{10,}",
        r"sk-[A-Za-z0-9]{15,}",
        r"AIza[A-Za-z0-9_-]{20,}",
        r"-----BEGIN (?:RSA|OPENSSH|EC) PRIVATE KEY-----",
        r"(?i)C:\\Users\\[A-Za-z0-9._-]+",
        r"(?i)C:/Users/[A-Za-z0-9._-]+",
        r"/Users/[A-Za-z0-9._-]+/",
        r"password\s*=\s*['\"][^'\"]+['\"]",
    ]
    self_path = pathlib.Path(__file__).resolve()
    for path in sorted(ROOT.rglob("*")):
        rel = path.relative_to(ROOT)
        if any(p in {".git", ".venv", ".autofind", "__pycache__", "node_modules"} for p in rel.parts):
            continue
        if path.name.startswith(".env") or path.suffix not in {".py",".md",".json",".ps1",".sh",".yml",".cmd"}:
            continue
        if not path.is_symlink() and path.is_file() and path.stat().st_size < 2_000_000:
            if path.resolve() == self_path:
                continue
            text = path.read_text(encoding="utf-8", errors="ignore")
            for pat in leak_patterns:
                assert not re.search(pat, text), f"Privacy/secret leak `{pat}` in {path}"
    print("PASS: Privacy and secret leak scan clean")

    # 6. Run unittest suite
    suite = unittest.defaultTestLoader.discover(str(ROOT / "tests"), pattern="test_*.py")
    runner = unittest.TextTestRunner(verbosity=2)
    result = runner.run(suite)
    if not result.wasSuccessful():
        return 1
    print(f"PASS: Unit & security tests ({result.testsRun} tests)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
