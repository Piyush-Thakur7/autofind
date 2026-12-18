"""Integration checks with disposable homes. Does not use any host agent or network."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import build_index
import discovery
import query_index as q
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
        clean_env = {
            "HOME": str(self.home),
            "USERPROFILE": str(self.home),
            "SystemRoot": os.environ.get("SystemRoot", r"C:\Windows"),
            "PATH": str(empty_bin),
        }
        r = subprocess.run(
            [ps, "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ROOT / "install.ps1"), "-DryRun"],
            env=clean_env,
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


if __name__ == "__main__":
    unittest.main()
