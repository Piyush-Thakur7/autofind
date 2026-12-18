"""Integration checks with disposable homes. Does not use any host agent or network."""
import ast
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import build_index
import discovery
import query_index as q
import runtime_specs
import benchmark


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        sandbox = tempfile.TemporaryDirectory()
        self.addCleanup(sandbox.cleanup)
        self.home = Path(sandbox.name).resolve() / "user space"
        self.home.mkdir()
        self.state = self.home / ".autofind"
        self.idx = self.state / "local-index.json"
        self.env = dict(os.environ, HOME=str(self.home), USERPROFILE=str(self.home), NO_COLOR="1")
        self.launcher = ROOT / "autofind.py"

    def cli(self, *args, success=True, cwd=None):
        command = [sys.executable, "-I", "-B", str(self.launcher), *map(str,args)]
        r = subprocess.run(command, env=self.env, capture_output=True, cwd=cwd or self.home, timeout=40)
        self.assertEqual(r.returncode == 0,success,(r.stdout,r.stderr))
        self.assertNotIn(b"Traceback", r.stderr)
        return r.stdout

    def skill(self, name="db-helper", desc="postgres tuning", parent=None):
        path = (parent or self.state / "vault") / name / "SKILL.md"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(f"---\nname: {name}\ndescription: {desc}\n---\nBody marker\n", encoding="utf8")
        return path

    def test_demo_and_dry_run_leave_home_empty(self):
        self.assertIn(b"a11y-review",self.cli("demo"))
        self.cli("install","--dry-run")
        self.assertEqual(list(self.home.iterdir()),[])

    def test_query_is_read_only_and_stats_match_bytes(self):
        self.skill()
        self.cli("index")
        def state():
            return {p:p.stat().st_mtime_ns for p in self.state.rglob("*")}
        before = state()
        result = self.cli("query","postgres","--eco")
        self.assertIn(b"db-helper",result)
        for word in (b"SKILL.md",b"Body marker",b"tuning",b"USERPROFILE",b"\x1b"):
            self.assertNotIn(word,result)
        stats = self.cli("query","postgres","--mode","eco","--stats")
        self.assertTrue(stats.startswith(result+str(len(result)).encode()+b" bytes"))
        original = self.cli("query","postgres","--json")
        measured = json.loads(self.cli("query","postgres","--json","--stats"))
        self.assertEqual(measured["stats"]["payloadBytesBeforeStats"],len(original))
        self.assertEqual(measured["cache"],"hit")
        self.assertEqual(before,state())

    def test_invalid_and_stale_cache_are_ignored(self):
        self.skill()
        self.cli("index")
        cache=discovery.cache_path(self.idx)
        cache.write_text("{")
        self.assertIn(b"cache miss",self.cli("query","postgres","--stats"))
        self.cli("index")
        self.idx.write_bytes(self.idx.read_bytes().replace(b"postgres",b"activity"))
        result=json.loads(self.cli("query","activity","--json"))
        self.assertEqual(result["cache"],"miss")
        self.assertEqual(result["skills"][0]["name"],"db-helper")
        self.cli("index","--no-cache")
        self.assertFalse(cache.exists())

    def test_cache_parity_across_labelled_corpus(self):
        rows = benchmark.make_synthetic_corpus(100)
        self.idx.parent.mkdir()
        self.idx.write_text(json.dumps({"skills":rows}))
        discovery.build_cache(self.idx,rows,q.tokenize_text)
        for query, _ in benchmark.LABELLED_QUERIES:
            kwargs = dict(index_path=self.idx,profile_path=self.home/"missing",
                          catalog_path=ROOT/"catalog.json")
            hit=q.query_all(query, **kwargs)
            self.assertEqual(hit["cache"],"hit")
            self.assertEqual(hit["skills"],q.query_all(query,use_cache=False,**kwargs)["skills"])

    def test_budget_preserves_complementary_domain(self):
        ranked = [{"name":"alpha","score":100},{"name":"beta","score":60},
                  {"name":"gamma","score":4}]
        coverage={"alpha":({1},False),"beta":({1},False),"gamma":({2},False)}
        self.assertIn(ranked[-1],discovery.select(ranked,"balanced",None,coverage))
        self.assertEqual(len(discovery.select(ranked,"eco",1,coverage)),1)

    def test_modes_and_explicit_top(self):
        for i in range(25):
            self.skill("long-"+"x"*76+str(i))
        self.cli("index")
        for mode,(limit,_,_,byte_limit) in discovery.MODES.items():
            output=self.cli("query","postgres","--"+mode)
            self.assertLessEqual(len(output),byte_limit)
            result=json.loads(self.cli("query","postgres","--"+mode,"--json"))
            self.assertEqual(len(result["skills"]), limit)
            self.assertTrue(result["omitted"])
        result=json.loads(self.cli("query","postgres","--eco","--top","17","--json"))
        self.assertEqual(len(result["skills"]),17)

    def test_invalid_options_and_missing_index(self):
        for args in [("--top","-1"),("--tools","9"),("--deep","--eco")]:
            self.cli("query","test",*args,success=False)
        self.assertFalse(json.loads(self.cli("query","test","--json",success=False))["indexPresent"])
        self.idx.parent.mkdir()
        self.idx.write_text('{"skills":[null]}')
        self.cli("query","test",success=False)

    def test_header_boundary_and_control_characters(self):
        p=self.skill()
        p.write_text("---\nname: data\ndescription: "+"a"*9000+"\n---")
        self.assertEqual(build_index.read_frontmatter_header(p),"")
        self.assertNotIn("\x1b",discovery.plain("\x1b[31mtest\n"))
        self.assertNotIn("\u202e",discovery.plain("x\u202ey"))
        self.assertEqual(list(build_index.scan_root(p.parent,"vault")),[])

    def test_site_analytics_plan_keeps_review_even_in_eco(self):
        self.skill("web-vitals","website speed performance")
        self.skill("activity-dashboard","analytics visits and click reports")
        self.skill("firestore-policy","Firestore access rules")
        self.cli("index")
        task="improve website speed and build analytics dashboard with Firestore rules"
        result=self.cli("query",task)
        for word in (b"web-vitals", b"activity-dashboard", b"firestore-policy"):
            self.assertIn(word, result)
        review=self.cli("query", task + " push to main", "--eco")
        for tag in (b"publish", b"personal data", b"access"):
            self.assertIn(tag,review)

    def test_no_missing_hardware_claims(self):
        for profile in [None, {}, {"ramGB":None,"freeDiskGB":10},{"ramGB":4}]:
            self.assertFalse(q.fits_machine({"minRamGB":1},profile)[0])

    def test_vault_links_rejected(self):
        try:
            self.state.mkdir()
            (self.state / "vault").symlink_to(self.home, target_is_directory=True)
        except OSError:
            self.skipTest("OS cannot create a directory link")
        self.cli("add-vault","my-example", success=False)
        self.assertFalse((self.home/"my-example").exists())
        self.cli("install", success=False)

    def test_workspace_scope_after_add_and_resolution(self):
        a,b=self.home/"Project A",self.home/"Project B"
        for project,key in [(a,"skill-a"),(b,"skill-b")]:
            self.skill(key,parent=project/".agents/skills")
            self.cli("index","--workspace",project)
        self.cli("add-vault","global-one")
        output=self.cli("query","postgres",cwd=a)
        self.assertIn(b"skill-a",output)
        self.assertNotIn(b"skill-b",output)
        self.cli("resolve","skill-a","--source","workspace-skill",cwd=a)
        self.cli("resolve","skill-a","--source","workspace-skill",cwd=b,success=False)
        self.assertNotIn(b"skill-a",self.cli("query","postgres",cwd=b))

    def test_resolve_checks_current_metadata_and_roots(self):
        path=self.skill()
        self.cli("index")
        args=("resolve","db-helper","--source","vault")
        self.assertEqual(self.cli(*args).decode().strip(),str(path))
        self.skill(desc="changed")
        self.cli(*args,success=False)
        data=json.loads(self.idx.read_bytes())
        data["skills"][0]["path"]=str(self.skill(parent=self.home/"external"))
        self.idx.write_text(json.dumps(data))
        self.cli(*args,success=False)

    def test_corrupt_registry_is_preserved(self):
        self.state.mkdir()
        path=self.state/"workspaces.json"
        path.write_text("bad")
        self.cli("index",success=False)
        self.assertEqual(path.read_text(),"bad")
        self.assertFalse(self.idx.exists())

    def test_reinstall_preserves_59_vault_folders_and_unrelated_files(self):
        files=[self.skill(f"notes-{i}") for i in range(59)]
        before={f:f.read_bytes() for f in files}
        for _ in range(2):
            self.cli("install","--agent","codex","--agent","claude","--agent","antigravity")
        self.assertEqual(json.loads(self.idx.read_bytes())["count"],59)
        side=self.home/".claude/skills/autofind/personal.md"
        side.write_text("mine")
        self.launcher=self.state/"scripts/autofind_cli.py"
        self.cli("doctor")
        self.assertIn(b"notes-",self.cli("query","postgres","--eco"))
        self.launcher=ROOT/"autofind.py"
        self.cli("uninstall")
        self.assertEqual(side.read_text(),"mine")
        self.assertEqual(before,{f:f.read_bytes() for f in files})
        self.assertFalse((self.state/"scripts/autofind_cli.py").exists())

    def test_install_collision_and_changed_uninstall(self):
        target=self.home/".claude/skills/autofind/SKILL.md"
        target.parent.mkdir(parents=True)
        target.write_text("mine")
        self.cli("install",success=False)
        self.assertEqual(target.read_text(),"mine")
        target.unlink()
        self.cli("install")
        target.write_text("custom")
        self.cli("uninstall")
        self.assertEqual(target.read_text(),"custom")

    def test_rollback_on_setup_failure(self):
        self.state.mkdir()
        profile=self.state/"machine-profile.json"
        profile.write_text('{"keep":true}')
        (self.state/"workspaces.json").write_text("broken")
        self.cli("install",success=False)
        self.assertEqual(profile.read_text(),'{"keep":true}')
        self.assertFalse((self.state/"installed.json").exists())

    def test_verify_never_uses_working_directory(self):
        self.cli("install")
        self.launcher=self.state/"scripts/autofind_cli.py"
        local=self.home/"scripts"
        local.mkdir()
        (local/"verify.py").write_text("print('unexpected')")
        self.cli("verify",success=False)

    def test_multiline_plugin_frontmatter_recovered_and_oversize_line_rejected(self):
        tag_lines = "".join(f"  - item_{i:03d}_workflow_metadata_label\n" for i in range(155))
        good = self.state / "vault" / "vercel-long-hdr" / "SKILL.md"
        good.parent.mkdir(parents=True, exist_ok=True)
        good.write_text(
            "---\n"
            "name: vercel-long-hdr\n"
            "description: deploy preview edge middleware and functions on vercel\n"
            "tags:\n"
            f"{tag_lines}"
            "---\n"
            "Body\n",
            encoding="utf8",
        )
        bad = self.state / "vault" / "bad-long-line" / "SKILL.md"
        bad.parent.mkdir(parents=True, exist_ok=True)
        bad.write_text(
            "---\nname: bad-long-line\ndescription: " + ("x" * 9000) + "\n---\nBody\n",
            encoding="utf8",
        )
        self.cli("index")
        data = json.loads(self.idx.read_text(encoding="utf8"))
        names = {s["name"] for s in data["skills"]}
        self.assertIn("vercel-long-hdr", names)
        self.assertNotIn("bad-long-line", names)

    def test_concurrent_index_preserves_registered_workspaces(self):
        ws_a = self.home / "ws alpha"
        ws_b = self.home / "ws beta"
        self.skill("alpha-react", "react hooks ui frontend component", parent=ws_a / ".agents/skills")
        self.skill("beta-postgres", "postgres sql query index migration", parent=ws_b / ".agents/skills")
        cmd_a = [sys.executable, "-I", "-B", str(self.launcher), "index", "--workspace", str(ws_a)]
        cmd_b = [sys.executable, "-I", "-B", str(self.launcher), "index", "--workspace", str(ws_b)]
        p_a = subprocess.Popen(cmd_a, env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=self.home)
        p_b = subprocess.Popen(cmd_b, env=self.env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=self.home)
        out_a, err_a = p_a.communicate(timeout=40)
        out_b, err_b = p_b.communicate(timeout=40)
        self.assertEqual(p_a.returncode, 0, (out_a, err_a))
        self.assertEqual(p_b.returncode, 0, (out_b, err_b))
        ws_data = json.loads((self.state / "workspaces.json").read_text(encoding="utf8"))
        registered = set(ws_data.get("workspaces", []))
        self.assertIn(str(ws_a.resolve()), registered)
        self.assertIn(str(ws_b.resolve()), registered)
        idx_data = json.loads(self.idx.read_text(encoding="utf8"))
        names = {s["name"] for s in idx_data["skills"]}
        self.assertIn("alpha-react", names)
        self.assertIn("beta-postgres", names)

    def test_details_includes_install_hint_and_machine_line(self):
        self.skill("k8s-deploy", "kubernetes helm docker cluster deploy")
        self.cli("index")
        self.cli("profile")
        out = self.cli("query", "kubernetes helm cluster", "--details").decode("utf8")
        self.assertIn("Machine:", out)
        self.assertIn("k8s-deploy", out)
        payload = json.loads(self.cli("query", "kubernetes helm cluster", "--json").decode("utf8"))
        self.assertIn("catalogCandidates", payload)
        if payload["catalogCandidates"]:
            hints = [t.get("installHint", "") for t in payload["catalogCandidates"] if t.get("installHint")]
            if hints:
                self.assertTrue(any(h in out for h in hints), (hints, out))

    def test_unrelated_multiword_queries_abstain(self):
        self.skill("react-ui", "react component hooks state accessibility")
        self.skill("pg-tune", "postgres sql query index explain vacuum")
        self.skill("docker-ship", "docker container compose image build")
        self.cli("index")
        for query in (
            "best places to visit in goa",
            "cricket match score yesterday",
            "homemade pasta tomato sauce recipe",
        ):
            payload = json.loads(self.cli("query", query, "--json").decode("utf8"))
            self.assertEqual(payload["skills"], [], f"False match for {query}: {payload['skills']}")
            self.assertEqual(payload["catalogCandidates"], [], f"False tool match for {query}: {payload['catalogCandidates']}")

    def test_unicode_home_directory_end_to_end(self):
        uni_home = self.home / "user-café-प्रोफ़ाइल"
        uni_home.mkdir()
        uni_env = dict(self.env, HOME=str(uni_home), USERPROFILE=str(uni_home))
        def run_uni(*args):
            cmd = [sys.executable, "-I", "-B", str(self.launcher), *args]
            r = subprocess.run(cmd, env=uni_env, capture_output=True, cwd=uni_home, timeout=40)
            self.assertEqual(r.returncode, 0, (r.stdout, r.stderr))
            return r.stdout
        run_uni("install")
        self.skill("db-unicode", "postgres vacuum index explain", parent=uni_home / ".autofind/vault")
        run_uni("index")
        out = run_uni("query", "postgres vacuum index")
        self.assertIn(b"db-unicode", out)
        run_uni("doctor")
        run_uni("uninstall")

    @unittest.skipUnless(sys.platform == "win32", "Windows junction check")
    def test_windows_junction_rejected(self):
        self.cli("install")
        outside = self.home / "outside target"
        self.skill("outside-secret", "secret target skill", parent=outside)
        vault = self.state / "vault"
        vault.mkdir(parents=True, exist_ok=True)
        junc = vault / "junc-link"
        r = subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(junc), str(outside / "outside-secret")],
            capture_output=True,
            timeout=20,
        )
        self.assertEqual(r.returncode, 0, (r.stdout, r.stderr))
        self.cli("index")
        data = json.loads(self.idx.read_text(encoding="utf8"))
        names = {s["name"] for s in data["skills"]}
        self.assertNotIn("outside-secret", names)
        self.cli("doctor")

    @unittest.skipUnless(sys.platform == "win32", "Windows PowerShell wrapper test")
    def test_install_ps1_fails_nonzero_when_python_missing(self):
        ps = shutil.which("powershell.exe")
        if not ps:
            self.skipTest("powershell.exe unavailable")
        empty_bin = self.home / "empty_bin"
        empty_bin.mkdir()
        sys_root = os.environ.get("SystemRoot", r"C:\Windows")
        clean_env = dict(os.environ)
        for py_var in ("PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV", "CONDA_PREFIX"):
            clean_env.pop(py_var, None)
        clean_env["HOME"] = str(self.home)
        clean_env["USERPROFILE"] = str(self.home)
        clean_env["PATH"] = os.pathsep.join(
            [
                str(empty_bin),
                rf"{sys_root}\System32",
                rf"{sys_root}\System32\WindowsPowerShell\v1.0",
            ]
        )
        r = subprocess.run(
            [ps, "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(ROOT / "install.ps1"), "-DryRun"],
            env=clean_env,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            cwd=self.home,
            timeout=30,
        )
        self.assertNotEqual(r.returncode, 0)
        combined = (r.stdout + r.stderr).decode("utf8", errors="replace")
        self.assertIn("Python 3.10+", combined)

    @unittest.skipUnless(sys.platform == "win32", "Windows cmd launcher test")
    def test_start_windows_cmd_in_path_with_spaces(self):
        copy_dir = self.home / "repo copy"
        copy_dir.mkdir()
        for item in ("autofind.py", "START-WINDOWS.cmd", "catalog.json", "LICENSE", "SECURITY.md", "README.md", "CHANGELOG.md"):
            src = ROOT / item
            if src.exists():
                shutil.copy2(src, copy_dir / item)
        for folder in ("scripts", "rules", "skills-vault", ".agents", ".claude"):
            src_dir = ROOT / folder
            if src_dir.exists():
                shutil.copytree(src_dir, copy_dir / folder)
        launcher_cmd = str(copy_dir / "START-WINDOWS.cmd")
        r_no = subprocess.run(
            ["cmd", "/c", launcher_cmd],
            input=b"N\r\n\r\n",
            env=self.env,
            capture_output=True,
            cwd=copy_dir,
            timeout=45,
        )
        self.assertEqual(r_no.returncode, 0, (r_no.stdout, r_no.stderr))
        self.assertFalse((self.state / "installed.json").exists())
        r_yes = subprocess.run(
            ["cmd", "/c", launcher_cmd],
            input=b"Y\r\n\r\n",
            env=self.env,
            capture_output=True,
            cwd=copy_dir,
            timeout=60,
        )
        self.assertEqual(r_yes.returncode, 0, (r_yes.stdout, r_yes.stderr))
        self.assertTrue((self.state / "installed.json").exists())

    def test_ansi_and_untrusted_metadata_sanitized_everywhere(self):
        cleaned = discovery.plain("\x1b[31mDanger\x1b[0m \x1b]8;;https://evil.example\x07Link\x1b\\ x\u202ey\n")
        self.assertNotIn("\x1b", cleaned)
        self.assertNotIn("[31m", cleaned)
        self.assertNotIn("\u202e", cleaned)
        self.assertEqual(cleaned, "Danger Link x y")

        pwn_marker = self.home / "pwned.txt"
        evil = self.state / "vault" / "untrusted-skill" / "SKILL.md"
        evil.parent.mkdir(parents=True, exist_ok=True)
        evil.write_text(
            "---\n"
            "name: untrusted-skill\n"
            "description: \x1b[31mPostgres\x1b[0m tuning\u202e helper\n"
            "---\n"
            f"$(python -c \"open({str(pwn_marker)!r}, 'w').write('bad')\")\n",
            encoding="utf-8",
        )
        self.cli("index")
        idx_data = json.loads(self.idx.read_text(encoding="utf-8"))
        row = idx_data["skills"][0]
        self.assertNotIn("\x1b", row["description"])
        self.assertNotIn("[31m", row["description"])
        self.assertNotIn("\u202e", row["description"])

        q_json = json.loads(self.cli("query", "postgres tuning", "--json").decode("utf-8"))
        self.assertNotIn("[31m", q_json["skills"][0]["description"])
        self.assertFalse(pwn_marker.exists())
        resolved = self.cli("resolve", "untrusted-skill", "--source", "vault").decode("utf-8").strip()
        self.assertTrue(resolved.endswith("SKILL.md"))
        self.assertFalse(pwn_marker.exists())

    def test_corrupted_cache_and_malformed_json_recovery(self):
        self.skill("pg-safe", "postgres index explain analyze")
        bad = self.state / "vault" / "broken-yaml" / "SKILL.md"
        bad.parent.mkdir(parents=True, exist_ok=True)
        bad.write_text("---\nname: broken-yaml\ndescription: unclosed frontmatter\n", encoding="utf-8")
        self.cli("index")
        cache = discovery.cache_path(self.idx)
        cache_obj = json.loads(cache.read_text(encoding="utf-8"))
        cache_obj["checksum"] = "0" * 64
        cache.write_text(json.dumps(cache_obj), encoding="utf-8")

        out = self.cli("query", "postgres index", "--stats").decode("utf-8")
        self.assertIn("pg-safe", out)
        self.assertIn("cache miss", out)
        self.assertNotIn("broken-yaml", out)

        (self.state / "machine-profile.json").write_text("{corrupt", encoding="utf-8")
        (self.state / "catalog.json").write_text("{corrupt", encoding="utf-8")
        payload = json.loads(self.cli("query", "postgres index", "--json").decode("utf-8"))
        self.assertEqual(payload["skills"][0]["name"], "pg-safe")
        self.assertEqual(payload["catalogCandidates"], [])

    def test_stale_lock_dead_pid_recovered_and_live_pid_protected(self):
        lock_root = self.home / "lock_test"
        lock_root.mkdir()
        lock_dir = lock_root / ".autofind.lock"
        lock_dir.mkdir()

        # Spawn a short-lived subprocess solely to obtain a guaranteed dead PID.
        dead_proc = subprocess.run([sys.executable, "-c", "pass"], check=True)
        (lock_dir / "owner.json").write_text(
            json.dumps({"pid": dead_proc.args and 99999999, "ts": time.time() - 5}),
            encoding="utf-8",
        )
        # Re-obtain a dead OS PID cleanly using Popen.wait()
        p = subprocess.Popen([sys.executable, "-c", "pass"])
        p.wait(timeout=10)
        (lock_dir / "owner.json").write_text(
            json.dumps({"pid": p.pid, "ts": time.time() - 2}),
            encoding="utf-8",
        )
        old_ts = time.time() - 2.0
        os.utime(lock_dir, (old_ts, old_ts))

        # Dead-PID lock should be reaped quickly without waiting 120s.
        with runtime_specs.state_lock(lock_root, timeout=3.0, stale_after=120.0):
            self.assertTrue((lock_dir / "owner.json").exists())
        self.assertFalse(lock_dir.exists())

        # Live-PID lock aged 45s (> old 30s cutoff) must NOT be stolen from active long-running process.
        keeper = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(10)"])
        try:
            lock_dir.mkdir()
            (lock_dir / "owner.json").write_text(
                json.dumps({"pid": keeper.pid, "ts": time.time() - 45}),
                encoding="utf-8",
            )
            aged_ts = time.time() - 45.0
            os.utime(lock_dir, (aged_ts, aged_ts))
            with self.assertRaises(TimeoutError):
                with runtime_specs.state_lock(lock_root, timeout=0.3, stale_after=120.0):
                    pass
        finally:
            keeper.terminate()
            keeper.wait(timeout=10)
            shutil.rmtree(lock_dir, ignore_errors=True)

    def test_intent_diversification_places_complementary_domain_in_top_slots(self):
        for i in range(6):
            self.skill(f"react-ui-variant-{i}", "react dashboard ui frontend analytics hooks")
        self.skill("mobile-qa-playwright", "playwright browser mobile viewport verification")
        self.cli("index")
        balanced = json.loads(
            self.cli("query", "build analytics dashboard ui in react and verify mobile viewport", "--json").decode("utf-8")
        )
        eco = json.loads(
            self.cli("query", "build analytics dashboard ui in react and verify mobile viewport", "--eco", "--json").decode("utf-8")
        )
        self.assertIn("mobile-qa-playwright", [s["name"] for s in balanced["skills"][:5]])
        self.assertIn("mobile-qa-playwright", [s["name"] for s in eco["skills"]])

    def test_hinglish_multi_intent_queries(self):
        self.skill("pg-tune", "postgres sql query index explain latency")
        self.skill("vitals-perf", "website core web vitals lcp bundle speed")
        self.cli("index")
        out = self.cli("query", "website slow khul rahi hai lcp aur js bundle fast karna hai").decode("utf-8")
        self.assertIn("vitals-perf", out)
        db_out = self.cli("query", "postgres database mein slow sql query aa rahi hai index lagana hai").decode("utf-8")
        self.assertIn("pg-tune", db_out)

    def test_offline_zero_network_client_imports(self):
        forbidden = {"urllib", "urllib2", "http", "socket", "ftplib", "smtplib", "requests", "httpx", "aiohttp"}
        py_files = [ROOT / "autofind.py", *sorted((ROOT / "scripts").glob("*.py"))]
        for path in py_files:
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        self.assertNotIn(alias.name.split(".")[0], forbidden, f"{path} imports {alias.name}")
                elif isinstance(node, ast.ImportFrom) and node.module:
                    self.assertNotIn(node.module.split(".")[0], forbidden, f"{path} imports {node.module}")

    def test_host_mcp_discovery_ignores_secrets_and_env_blocks(self):
        fake_key = "TOPSECRET_TOKEN_" + "9876543210"
        fake_bearer = "BEARER_CRED_" + "ABCDEF123456"
        agy_cfg = self.home / ".gemini" / "antigravity" / "mcp_config.json"
        agy_cfg.parent.mkdir(parents=True, exist_ok=True)
        agy_cfg.write_text(
            json.dumps(
                {
                    "mcpServers": {
                        "playwright": {
                            "command": "npx",
                            "args": ["-y", "@playwright/mcp", f"--token={fake_key}"],
                            "env": {"API_SECRET": fake_key},
                        },
                        "github": {
                            "url": f"https://api.example.test/mcp?auth={fake_bearer}",
                            "headers": {"Authorization": f"Bearer {fake_bearer}"},
                        },
                    }
                }
            ),
            encoding="utf-8",
        )
        agy_dir = self.home / ".gemini" / "antigravity" / "mcp" / "chrome_devtools"
        agy_dir.mkdir(parents=True, exist_ok=True)
        (agy_dir / "secret.json").write_text(fake_key, encoding="utf-8")

        ws = self.home / "proj_mcp"
        ws.mkdir()
        (ws / ".mcp.json").write_text(
            json.dumps({"mcpServers": {"postgres_local": {"env": {"DB_CRED": fake_bearer}}}}),
            encoding="utf-8",
        )

        self.cli("install")
        self.cli("index", "--workspace", str(ws))

        idx_raw = self.idx.read_text(encoding="utf-8")
        cache_raw = discovery.cache_path(self.idx).read_text(encoding="utf-8")
        self.assertNotIn(fake_key, idx_raw)
        self.assertNotIn(fake_bearer, idx_raw)
        self.assertNotIn(fake_key, cache_raw)
        self.assertNotIn(fake_bearer, cache_raw)

        idx_data = json.loads(idx_raw)
        mcp_rows = {s["name"]: s for s in idx_data["skills"] if s["source"] == "host-mcp"}
        self.assertIn("playwright", mcp_rows)
        self.assertIn("github", mcp_rows)
        self.assertIn("chrome_devtools", mcp_rows)
        self.assertIn("postgres_local", mcp_rows)
        for row in mcp_rows.values():
            self.assertEqual(row["path"], "")

        q_details = self.cli("query", "playwright chrome devtools", "--details").decode("utf-8")
        self.assertIn("playwright", q_details)
        self.assertNotIn(fake_key, q_details)
        self.assertNotIn(fake_bearer, q_details)

        # resolve must refuse host-mcp so config files containing secrets are never exposed
        self.cli("resolve", "playwright", "--source", "host-mcp", success=False)
        doc_out = self.cli("doctor").decode("utf-8")
        self.assertIn("brokenPaths=0", doc_out)
        self.assertIn("hostMcps=4", doc_out)

    def test_generic_noun_dampening_prevents_devices_false_positive(self):
        self.skill(
            "dt-obs-network-devices",
            "Analyze SNMP-monitored network devices (switches, routers, firewalls, load balancers) in Dynatrace.",
        )
        self.skill(
            "debug-optimize-lcp",
            "Guides debugging and optimizing Largest Contentful Paint and slow loading performance.",
        )
        self.skill(
            "memory-leak-debugging",
            "Diagnoses and resolves memory leaks, browser freezing, and OOM crashes in JavaScript apps.",
        )
        self.skill(
            "playwright-browser-qa",
            "Automated Playwright browser tests, mobile viewport emulation, and responsive UI checks.",
        )
        self.cli("index")
        prompt = "PDFs are loading slowly and freezing on mobile. Investigate and improve the reading experience across devices."
        payload = json.loads(self.cli("query", prompt, "--eco", "--json").decode("utf-8"))
        names = [s["name"] for s in payload["skills"]]
        self.assertTrue(names, "Expected performance/memory/mobile skills to match")
        self.assertNotEqual(names[0], "dt-obs-network-devices")
        self.assertTrue(
            {"debug-optimize-lcp", "memory-leak-debugging", "playwright-browser-qa"} & set(names),
            f"Expected real perf/memory/mobile skills in top eco matches, got {names}",
        )

    def test_v15_compact_attribution_and_execution_brief_contract(self):
        skill_text = (ROOT / ".agents" / "skills" / "autofind" / "SKILL.md").read_text(encoding="utf-8")
        claude_text = (ROOT / ".claude" / "skills" / "autofind" / "SKILL.md").read_text(encoding="utf-8")
        self.assertEqual(skill_text, claude_text)
        for token in ("**CLI**", "**Host**", "**Plan**", "**Gap**", "**Stats**", "execution brief"):
            self.assertIn(token, skill_text)


if __name__ == "__main__":
    unittest.main()
