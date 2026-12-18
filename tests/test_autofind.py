#!/usr/bin/env python3
"""
Unit and security boundary tests for autofind.
Python 3 standard library (unittest) only.
"""

from __future__ import annotations

import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))

import autofind_cli  # noqa: E402
import build_index  # noqa: E402
import query_index  # noqa: E402


class AutofindTests(unittest.TestCase):
    def test_frontmatter_bom_and_multiline(self) -> None:
        raw = "\ufeff---\nname: db-optimizer\ndescription: >-\n  Tune PostgreSQL indexes\n  and inspect query plans.\n---\n# Body\n"
        name, desc = build_index.parse_frontmatter(raw)
        self.assertEqual(name, "db-optimizer")
        self.assertEqual(desc, "Tune PostgreSQL indexes and inspect query plans.")

        pipe_raw = "---\nname: sec-audit\ndescription: |\n  Scan dependencies.\n---\n"
        pname, pdesc = build_index.parse_frontmatter(pipe_raw)
        self.assertEqual(pname, "sec-audit")
        self.assertEqual(pdesc, "Scan dependencies.")

    def test_build_index_security_boundaries(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = pathlib.Path(tmp)
            ws = tmp_path / "ws"
            skills_root = ws / ".agents" / "skills"

            # Valid skill
            valid_dir = skills_root / "postgres-tuning"
            valid_dir.mkdir(parents=True)
            (valid_dir / "SKILL.md").write_text(
                "---\nname: postgres-tuning\ndescription: Optimize SQL and Postgres queries.\n---\n",
                encoding="utf-8",
            )

            # Excluded self skill
            self_dir = skills_root / "autofind"
            self_dir.mkdir(parents=True)
            (self_dir / "SKILL.md").write_text(
                "---\nname: autofind\ndescription: Router skill.\n---\n",
                encoding="utf-8",
            )

            # Excluded inactive-skills folder
            inactive_dir = skills_root / "inactive-skills" / "disabled-tool"
            inactive_dir.mkdir(parents=True)
            (inactive_dir / "SKILL.md").write_text(
                "---\nname: disabled-tool\ndescription: Should never be indexed.\n---\n",
                encoding="utf-8",
            )

            # Oversized (> 64 KB) skill file
            big_dir = skills_root / "oversized-skill"
            big_dir.mkdir(parents=True)
            (big_dir / "SKILL.md").write_text(
                "---\nname: oversized-skill\ndescription: Too large.\n---\n" + ("x" * (65 * 1024)),
                encoding="utf-8",
            )

            # Optional outside symlink boundary test (if OS permits symlink creation)
            outside = tmp_path / "outside-secret-skill"
            outside.mkdir()
            (outside / "SKILL.md").write_text(
                "---\nname: escaped-skill\ndescription: Outside root.\n---\n",
                encoding="utf-8",
            )
            symlink_created = False
            try:
                os.symlink(outside, skills_root / "escaped-link", target_is_directory=True)
                symlink_created = True
            except (OSError, NotImplementedError):
                pass

            out_index = tmp_path / "index.json"
            subprocess.run(
                [
                    sys.executable,
                    str(SCRIPTS / "build_index.py"),
                    "--workspace",
                    str(ws),
                    "--no-home",
                    "--out",
                    str(out_index),
                ],
                check=True,
                capture_output=True,
            )

            data = json.loads(out_index.read_text(encoding="utf-8"))
            names = [s["name"] for s in data["skills"]]
            self.assertIn("postgres-tuning", names)
            self.assertNotIn("autofind", names)
            self.assertNotIn("disabled-tool", names)
            self.assertNotIn("oversized-skill", names)
            if symlink_created:
                self.assertNotIn("escaped-skill", names)
            self.assertIn("indexedAt", data)

    def test_bm25_and_synonym_ranking(self) -> None:
        skills = [
            {
                "name": "generic-helper",
                "source": "vault",
                "description": "General helper to build code apps cleanly.",
                "path": "/tmp/generic/SKILL.md",
            },
            {
                "name": "postgres-tuning",
                "source": "antigravity-skill",
                "description": "Analyze database schemas, indexes, and slow SQL queries.",
                "path": "/tmp/pg/SKILL.md",
            },
            {
                "name": "a11y-debugging",
                "source": "antigravity-plugin",
                "description": "Check React accessibility, contrast, ARIA, and focus order.",
                "path": "/tmp/a11y/SKILL.md",
            },
            {
                "name": "python-linter",
                "source": "vault",
                "description": "Run fast Python linting and formatting checks.",
                "path": "/tmp/py/SKILL.md",
            },
        ]

        pg_matches, _ = query_index.rank_skills(skills, "optimize db query latency", 5)
        self.assertGreater(len(pg_matches), 0)
        self.assertEqual(pg_matches[0]["name"], "postgres-tuning")

        ui_matches, _ = query_index.rank_skills(skills, "audit frontend ui accessibility contrast", 5)
        self.assertGreater(len(ui_matches), 0)
        self.assertEqual(ui_matches[0]["name"], "a11y-debugging")

        py_matches, _ = query_index.rank_skills(skills, "check py formatting and lint", 5)
        self.assertGreater(len(py_matches), 0)
        self.assertEqual(py_matches[0]["name"], "python-linter")

    def test_spec_filtering_and_runtime_dedup(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = pathlib.Path(tmp)
            idx = tmp_path / "index.json"
            prof = tmp_path / "profile.json"
            cat = tmp_path / "catalog.json"

            idx.write_text(json.dumps({"schemaVersion": 1, "count": 0, "skills": []}), encoding="utf-8")
            prof.write_text(
                json.dumps(
                    {
                        "os": "linux",
                        "arch": "x86_64",
                        "ramGB": 4.0,
                        "freeDiskGB": 10.0,
                        "runtimes": ["git", "rg"],
                    }
                ),
                encoding="utf-8",
            )
            cat.write_text(
                json.dumps(
                    {
                        "tools": [
                            {
                                "id": "ripgrep",
                                "name": "ripgrep (rg)",
                                "kind": "cli",
                                "category": "code-quality",
                                "tags": ["search", "grep", "codebase"],
                                "cost": "free",
                                "approxSizeMB": 8,
                                "minRamGB": 1,
                                "officialSource": "https://github.com/BurntSushi/ripgrep",
                                "installHint": "brew install ripgrep",
                                "solvesGap": "Fast codebase search.",
                            },
                            {
                                "id": "heavy-scanner",
                                "name": "Heavy Scanner",
                                "kind": "cli",
                                "category": "code-quality",
                                "tags": ["search", "codebase"],
                                "cost": "free",
                                "approxSizeMB": 50,
                                "minRamGB": 16,
                                "officialSource": "https://example.org",
                                "installHint": "n/a",
                                "solvesGap": "Heavy RAM tool.",
                            },
                            {
                                "id": "knip",
                                "name": "Knip",
                                "kind": "cli",
                                "category": "code-quality",
                                "tags": ["deadcode", "codebase", "search"],
                                "cost": "free",
                                "approxSizeMB": 12,
                                "minRamGB": 2,
                                "officialSource": "https://knip.dev",
                                "installHint": "npx knip",
                                "solvesGap": "Finds dead exports in codebase.",
                            },
                        ]
                    }
                ),
                encoding="utf-8",
            )

            res = query_index.query_all(
                "search codebase for dead exports",
                index_path=idx,
                profile_path=prof,
                catalog_path=cat,
            )
            ids = [t["id"] for t in res["catalogCandidates"]]
            self.assertIn("knip", ids)
            self.assertNotIn("ripgrep", ids)  # already installed in runtimes
            self.assertNotIn("heavy-scanner", ids)  # exceeds 4 GB RAM

    def test_cli_add_vault_and_doctor(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = pathlib.Path(tmp)
            home_dir = tmp_path / "home"
            af_dir = home_dir / ".autofind"
            af_dir.mkdir(parents=True)

            # Traversal rejected
            bad_rc = autofind_cli.cmd_add_vault("../evil", "Bad path", af_dir, no_home=True)
            self.assertNotEqual(bad_rc, 0)
            bad_abs = autofind_cli.cmd_add_vault("/tmp/evil", "Bad path", af_dir, no_home=True)
            self.assertNotEqual(bad_abs, 0)

            # Valid vault creation + auto re-index
            good_rc = autofind_cli.cmd_add_vault(
                "api-smoke-check",
                "Validate HTTP status codes and payloads before deploy.",
                af_dir,
                no_home=True,
            )
            self.assertEqual(good_rc, 0)
            created_skill = af_dir / "vault" / "api-smoke-check" / "SKILL.md"
            self.assertTrue(created_skill.exists())

            idx_data = json.loads((af_dir / "local-index.json").read_text(encoding="utf-8"))
            self.assertEqual(idx_data["count"], 1)
            self.assertEqual(idx_data["skills"][0]["name"], "api-smoke-check")

            # Doctor passes when agent skill + profile + catalog exist
            agy_skill = home_dir / ".gemini" / "config" / "skills" / "autofind" / "SKILL.md"
            agy_skill.parent.mkdir(parents=True)
            agy_skill.write_text("# skill", encoding="utf-8")
            (af_dir / "machine-profile.json").write_text(
                json.dumps({"os": "windows", "arch": "amd64", "ramGB": 8.0, "freeDiskGB": 50.0, "runtimes": ["git"]}),
                encoding="utf-8",
            )
            (af_dir / "catalog.json").write_text(json.dumps({"tools": []}), encoding="utf-8")
            doc_rc = autofind_cli.cmd_doctor(home_dir, af_dir)
            self.assertEqual(doc_rc, 0)


if __name__ == "__main__":
    unittest.main()
