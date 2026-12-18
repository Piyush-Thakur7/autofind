#!/usr/bin/env python3
"""
Unit, regression, security-boundary, and isolated install/uninstall tests for autofind.
Python 3 standard library (unittest) only.
"""

from __future__ import annotations

import contextlib
import io
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
SCRIPTS = ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS))

import autofind_cli  # noqa: E402
import build_index  # noqa: E402
import machine_profile  # noqa: E402
import query_index  # noqa: E402
import runtime_specs  # noqa: E402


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

    def test_streaming_frontmatter_only_read(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            skill_file = pathlib.Path(tmp) / "SKILL.md"
            skill_file.write_text(
                "---\nname: header-only\ndescription: Reads header cleanly.\n---\nBODY_MARKER_SHOULD_NOT_BE_INCLUDED\n",
                encoding="utf-8",
            )
            header = build_index.read_frontmatter_header(skill_file)
            self.assertIn("name: header-only", header)
            self.assertNotIn("BODY_MARKER_SHOULD_NOT_BE_INCLUDED", header)

    def test_build_index_security_boundaries(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = pathlib.Path(tmp)
            ws = tmp_path / "ws"
            skills_root = ws / ".agents" / "skills"

            valid_dir = skills_root / "postgres-tuning"
            valid_dir.mkdir(parents=True)
            (valid_dir / "SKILL.md").write_text(
                "---\nname: postgres-tuning\ndescription: Optimize SQL and Postgres queries.\n---\n",
                encoding="utf-8",
            )

            self_dir = skills_root / "autofind"
            self_dir.mkdir(parents=True)
            (self_dir / "SKILL.md").write_text(
                "---\nname: autofind\ndescription: Router skill.\n---\n",
                encoding="utf-8",
            )

            inactive_dir = skills_root / "inactive-skills" / "disabled-tool"
            inactive_dir.mkdir(parents=True)
            (inactive_dir / "SKILL.md").write_text(
                "---\nname: disabled-tool\ndescription: Should never be indexed.\n---\n",
                encoding="utf-8",
            )

            big_dir = skills_root / "oversized-skill"
            big_dir.mkdir(parents=True)
            (big_dir / "SKILL.md").write_text(
                "---\nname: oversized-skill\ndescription: Too large.\n---\n" + ("x" * (65 * 1024)),
                encoding="utf-8",
            )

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

    def test_protected_tech_keywords_preserved(self) -> None:
        for kw in ("postgres", "nextjs", "css", "k8s", "kubernetes", "express", "scss"):
            self.assertEqual(query_index.light_stem(kw), kw)
            toks = query_index.tokenize_text(kw, unique=True)
            self.assertIn(kw, toks)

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
        self.assertEqual(pg_matches[0]["name"], "postgres-tuning")

        ui_matches, _ = query_index.rank_skills(skills, "audit frontend ui accessibility contrast", 5)
        self.assertEqual(ui_matches[0]["name"], "a11y-debugging")

        py_matches, _ = query_index.rank_skills(skills, "check py formatting and lint", 5)
        self.assertEqual(py_matches[0]["name"], "python-linter")

    def test_bm25_term_frequency_saturation(self) -> None:
        skills = [
            {
                "name": "single-mention",
                "source": "vault",
                "description": "python lint",
                "path": "/tmp/one/SKILL.md",
            },
            {
                "name": "multi-mention",
                "source": "vault",
                "description": "python python python lint",
                "path": "/tmp/three/SKILL.md",
            },
        ]
        matches, _ = query_index.rank_skills(skills, "python lint", 5)
        self.assertEqual(len(matches), 2)
        self.assertEqual(matches[0]["name"], "multi-mention")
        self.assertGreater(matches[0]["score"], matches[1]["score"])

    def test_domain_over_generic_verb_ranking(self) -> None:
        skills = [
            {
                "name": "debug-optimize-lcp",
                "source": "antigravity-plugin",
                "description": "Optimize Largest Contentful Paint performance in browser rendering.",
                "path": "/tmp/lcp/SKILL.md",
            },
            {
                "name": "agency-database-optimizer",
                "source": "antigravity-skill",
                "description": "Optimize PostgreSQL and SQL database queries and indexes.",
                "path": "/tmp/db/SKILL.md",
            },
            {
                "name": "supabase-postgres-best-practices",
                "source": "antigravity-plugin",
                "description": "Postgres SQL optimization and indexing best practices.",
                "path": "/tmp/supa/SKILL.md",
            },
        ]
        matches, _ = query_index.rank_skills(skills, "optimize postgres db sql latency", 5)
        names = [m["name"] for m in matches]
        self.assertIn("debug-optimize-lcp", names)
        self.assertLess(names.index("supabase-postgres-best-practices"), names.index("debug-optimize-lcp"))
        self.assertLess(names.index("agency-database-optimizer"), names.index("debug-optimize-lcp"))

    def test_workspace_isolation_removal_and_stale_cleanup(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = pathlib.Path(tmp)
            proj_a = tmp_path / "proj-a"
            proj_b = tmp_path / "proj-b"
            (proj_a / ".agents" / "skills" / "alpha-deploy").mkdir(parents=True)
            (proj_b / ".agents" / "skills" / "beta-deploy").mkdir(parents=True)
            (proj_a / ".agents" / "skills" / "alpha-deploy" / "SKILL.md").write_text(
                "---\nname: alpha-deploy\ndescription: Deploy alpha service endpoints.\n---\n",
                encoding="utf-8",
            )
            (proj_b / ".agents" / "skills" / "beta-deploy" / "SKILL.md").write_text(
                "---\nname: beta-deploy\ndescription: Deploy beta service endpoints.\n---\n",
                encoding="utf-8",
            )

            af_dir = tmp_path / "home" / ".autofind"
            af_dir.mkdir(parents=True)
            ws_file = af_dir / "workspaces.json"
            idx_out = af_dir / "local-index.json"

            for ws in (proj_a, proj_b):
                subprocess.run(
                    [
                        sys.executable,
                        str(SCRIPTS / "build_index.py"),
                        "--workspace",
                        str(ws),
                        "--workspaces-file",
                        str(ws_file),
                        "--no-home",
                        "--out",
                        str(idx_out),
                    ],
                    check=True,
                    capture_output=True,
                )

            # Querying inside proj_a must NOT leak proj_b skills
            res_a = query_index.query_all(
                "deploy service endpoints",
                index_path=idx_out,
                workspace_dir=proj_a,
            )
            names_a = [s["name"] for s in res_a["skills"]]
            self.assertIn("alpha-deploy", names_a)
            self.assertNotIn("beta-deploy", names_a)

            # Querying inside proj_b subdirectory still resolves proj_b without leaking proj_a
            sub_b = proj_b / "src"
            sub_b.mkdir()
            res_b = query_index.query_all(
                "deploy service endpoints",
                index_path=idx_out,
                workspace_dir=sub_b,
            )
            names_b = [s["name"] for s in res_b["skills"]]
            self.assertIn("beta-deploy", names_b)
            self.assertNotIn("alpha-deploy", names_b)

            # Remove proj_a explicitly and make proj_b stale on disk; rebuild prunes both
            shutil.rmtree(proj_b)
            subprocess.run(
                [
                    sys.executable,
                    str(SCRIPTS / "build_index.py"),
                    "--remove-workspace",
                    str(proj_a),
                    "--workspaces-file",
                    str(ws_file),
                    "--no-home",
                    "--out",
                    str(idx_out),
                ],
                check=True,
                capture_output=True,
            )
            idx_data = json.loads(idx_out.read_text(encoding="utf-8"))
            self.assertEqual(idx_data["workspaces"], [])
            self.assertEqual(idx_data["count"], 0)

    def test_codex_dual_roots_and_duplicate_prevention(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            fake_home = pathlib.Path(tmp)
            codex_sk = fake_home / ".codex" / "skills" / "shared-skill"
            agents_sk = fake_home / ".agents" / "skills" / "shared-skill"
            agents_only = fake_home / ".agents" / "skills" / "agents-only-skill"
            for d in (codex_sk, agents_sk, agents_only):
                d.mkdir(parents=True)
            (codex_sk / "SKILL.md").write_text(
                "---\nname: shared-skill\ndescription: Old codex copy.\n---\n", encoding="utf-8"
            )
            (agents_sk / "SKILL.md").write_text(
                "---\nname: shared-skill\ndescription: Preferred agents copy.\n---\n", encoding="utf-8"
            )
            (agents_only / "SKILL.md").write_text(
                "---\nname: agents-only-skill\ndescription: User-level agents skill.\n---\n", encoding="utf-8"
            )

            out_index = fake_home / ".autofind" / "local-index.json"
            env = dict(os.environ)
            env["HOME"] = str(fake_home)
            env["USERPROFILE"] = str(fake_home)
            subprocess.run(
                [sys.executable, str(SCRIPTS / "build_index.py"), "--out", str(out_index)],
                env=env,
                check=True,
                capture_output=True,
            )
            data = json.loads(out_index.read_text(encoding="utf-8"))
            shared = [s for s in data["skills"] if s["name"] == "shared-skill"]
            self.assertEqual(len(shared), 1)
            self.assertEqual(shared[0]["source"], "codex-agents-skill")
            self.assertIn("agents-only-skill", [s["name"] for s in data["skills"]])

    def test_atomic_write_json_clean(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            target = pathlib.Path(tmp) / "state.json"
            runtime_specs.atomic_write_json(target, {"v": 1})
            runtime_specs.atomic_write_json(target, {"v": 2})
            self.assertEqual(json.loads(target.read_text(encoding="utf-8")), {"v": 2})
            leftovers = [p for p in pathlib.Path(tmp).iterdir() if p.name != "state.json"]
            self.assertEqual(leftovers, [])

    def test_shared_runtime_detection_and_spec_filtering(self) -> None:
        candidates = set(runtime_specs.RUNTIME_CANDIDATES)
        self.assertEqual(machine_profile.RUNTIME_CANDIDATES, runtime_specs.RUNTIME_CANDIDATES)
        self.assertEqual(query_index.CLI_RUNTIME_IDS, runtime_specs.CLI_RUNTIME_IDS)
        for cli_bin in runtime_specs.CLI_RUNTIME_IDS.values():
            self.assertIn(cli_bin, candidates)

        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = pathlib.Path(tmp)
            idx = tmp_path / "index.json"
            prof = tmp_path / "profile.json"
            cat = tmp_path / "catalog.json"

            idx.write_text(json.dumps({"schemaVersion": 1, "count": 0, "skills": []}), encoding="utf-8")
            prof.write_text(
                json.dumps({"os": "linux", "arch": "x86_64", "ramGB": 4.0, "freeDiskGB": 10.0, "runtimes": ["git", "rg"]}),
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
            self.assertNotIn("ripgrep", ids)
            self.assertNotIn("heavy-scanner", ids)

    def test_cli_add_vault_doctor_broken_paths_and_verify(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = pathlib.Path(tmp)
            home_dir = tmp_path / "home"
            af_dir = home_dir / ".autofind"
            af_dir.mkdir(parents=True)

            bad_rc = autofind_cli.cmd_add_vault("../evil", "Bad path", af_dir, no_home=True)
            self.assertNotEqual(bad_rc, 0)

            good_rc = autofind_cli.cmd_add_vault(
                "api-smoke-check",
                "Validate HTTP status codes and payloads before deploy.",
                af_dir,
                no_home=True,
            )
            self.assertEqual(good_rc, 0)

            # Doctor lists broken indexed paths cleanly
            idx_path = af_dir / "local-index.json"
            idx_data = json.loads(idx_path.read_text(encoding="utf-8"))
            idx_data["skills"].append(
                {
                    "name": "deleted-ghost-skill",
                    "source": "vault",
                    "description": "Missing",
                    "path": str(af_dir / "vault" / "deleted-ghost-skill" / "SKILL.md"),
                }
            )
            idx_path.write_text(json.dumps(idx_data), encoding="utf-8")

            agy_skill = home_dir / ".gemini" / "config" / "skills" / "autofind" / "SKILL.md"
            agy_skill.parent.mkdir(parents=True)
            agy_skill.write_text("# skill", encoding="utf-8")
            (af_dir / "machine-profile.json").write_text(
                json.dumps({"os": "windows", "arch": "amd64", "ramGB": 8.0, "freeDiskGB": 50.0, "runtimes": ["git"]}),
                encoding="utf-8",
            )
            (af_dir / "catalog.json").write_text(json.dumps({"tools": []}), encoding="utf-8")

            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                doc_rc = autofind_cli.cmd_doctor(home_dir, af_dir)
            self.assertEqual(doc_rc, 0)
            out = buf.getvalue()
            self.assertIn("brokenPaths=1", out)
            self.assertIn("missing: deleted-ghost-skill", out)

            # Verify --repo actionable error when missing
            missing_repo = tmp_path / "no-such-repo"
            err_buf = io.StringIO()
            with contextlib.redirect_stderr(err_buf):
                ver_rc = autofind_cli.cmd_verify(missing_repo)
            self.assertNotEqual(ver_rc, 0)
            self.assertIn("not found", err_buf.getvalue().lower())

            # Verify --repo succeeds with stub repo checkout
            stub_repo = tmp_path / "stub-repo"
            (stub_repo / "scripts").mkdir(parents=True)
            (stub_repo / "scripts" / "verify.py").write_text("print('STUB_VERIFY_OK')\n", encoding="utf-8")
            self.assertEqual(autofind_cli.cmd_verify(stub_repo), 0)

    def test_isolated_install_and_uninstall(self) -> None:
        ps = shutil.which("powershell")
        bash = shutil.which("bash")

        with tempfile.TemporaryDirectory() as tmp:
            fake_home = pathlib.Path(tmp)
            env = dict(os.environ)
            env["USERPROFILE"] = str(fake_home)
            env["HOME"] = str(fake_home)

            if os.name == "nt" and ps:
                subprocess.run(
                    [
                        ps,
                        "-NoProfile",
                        "-ExecutionPolicy",
                        "Bypass",
                        "-File",
                        str(ROOT / "install.ps1"),
                        "-ForceAntigravity",
                        "-ForceClaude",
                        "-ForceCodex",
                    ],
                    env=env,
                    check=True,
                    capture_output=True,
                )
                expected = [
                    fake_home / ".gemini" / "config" / "skills" / "autofind" / "SKILL.md",
                    fake_home / ".gemini" / "config" / "rules" / "autofind-trigger.md",
                    fake_home / ".claude" / "skills" / "autofind" / "SKILL.md",
                    fake_home / ".claude" / "commands" / "autofind.md",
                    fake_home / ".codex" / "skills" / "autofind" / "SKILL.md",
                    fake_home / ".agents" / "skills" / "autofind" / "SKILL.md",
                    fake_home / ".autofind" / "scripts" / "runtime_specs.py",
                    fake_home / ".autofind" / "machine-profile.json",
                    fake_home / ".autofind" / "local-index.json",
                ]
                for p in expected:
                    self.assertTrue(p.exists(), f"Missing installed file: {p}")

                subprocess.run(
                    [
                        ps,
                        "-NoProfile",
                        "-ExecutionPolicy",
                        "Bypass",
                        "-File",
                        str(ROOT / "uninstall.ps1"),
                        "-RemoveVault",
                    ],
                    env=env,
                    check=True,
                    capture_output=True,
                )
                for p in expected:
                    self.assertFalse(p.exists(), f"Expected uninstall cleanup of {p}")
            elif bash:
                env["FORCE_ANTIGRAVITY"] = "1"
                env["FORCE_CLAUDE"] = "1"
                env["FORCE_CODEX"] = "1"
                subprocess.run([bash, str(ROOT / "install.sh")], env=env, check=True, capture_output=True)
                self.assertTrue((fake_home / ".agents" / "skills" / "autofind" / "SKILL.md").exists())
                subprocess.run([bash, str(ROOT / "uninstall.sh"), "--remove-vault"], env=env, check=True, capture_output=True)
                self.assertFalse((fake_home / ".autofind").exists())

    def test_v13_cli_version_ansi_no_color_and_json(self) -> None:
        env_no_color = dict(os.environ)
        env_no_color["NO_COLOR"] = "1"

        ver = subprocess.run(
            [sys.executable, str(SCRIPTS / "autofind_cli.py"), "--version"],
            env=env_no_color,
            check=True,
            capture_output=True,
            text=True,
            encoding="utf-8",
        )
        self.assertIn("◈ autofind", ver.stdout)
        self.assertIn(runtime_specs.VERSION, ver.stdout)
        self.assertIn("Piyush Singh", ver.stdout)
        self.assertIn("@Piyush-Thakur7", ver.stdout)
        self.assertIn("Discover smarter. Execute better.", ver.stdout)
        self.assertNotIn("\x1b[", ver.stdout)

        # Ensure query --json remains clean valid JSON even without NO_COLOR
        with tempfile.TemporaryDirectory() as tmp:
            idx = pathlib.Path(tmp) / "idx.json"
            idx.write_text(
                json.dumps(
                    {
                        "schemaVersion": 1,
                        "count": 1,
                        "skills": [
                            {
                                "name": "postgres-tuning",
                                "source": "vault",
                                "description": "Optimize Postgres indexes and queries.",
                                "path": "/tmp/pg/SKILL.md",
                            }
                        ],
                    }
                ),
                encoding="utf-8",
            )
            q_json = subprocess.run(
                [sys.executable, str(SCRIPTS / "query_index.py"), "postgres", "--index", str(idx), "--json"],
                check=True,
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            self.assertNotIn("\x1b[", q_json.stdout)
            parsed = json.loads(q_json.stdout)
            self.assertEqual(parsed["skills"][0]["name"], "postgres-tuning")

    def test_v13_skill_presentation_contract(self) -> None:
        skill_text = (ROOT / ".agents" / "skills" / "autofind" / "SKILL.md").read_text(encoding="utf-8")
        claude_text = (ROOT / ".claude" / "skills" / "autofind" / "SKILL.md").read_text(encoding="utf-8")
        self.assertEqual(skill_text, claude_text)
        self.assertIn("### ◈ autofind", skill_text)
        self.assertIn("details", skill_text)
        self.assertIn("**`yes`** · **`yes + install`** · **`edit`** · **`details`**", skill_text)
        self.assertNotIn("```text", skill_text)
        # Ensure no wide Markdown table pipes inside the audit structure section
        audit_section = skill_text.split("### ◈ autofind")[1].split("## Phase 2")[0]
        self.assertNotIn("\n|", audit_section)


if __name__ == "__main__":
    unittest.main()
