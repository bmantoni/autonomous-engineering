import base64
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from tests import test_implementation
from autonomous import implementation, independent, verified_publication


class Publication(unittest.TestCase):
    def setUp(self):
        fixture = self.fixture = test_implementation.Implementation()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.case = c = fixture.case
        self.request = fixture.claim("none")
        ledger = c.ledger
        ledger.commits["f"*40] = ledger.commits[ledger.head]
        self.request["ledger"] = ledger.head = "f"*40
        self.raw = fixture.answer()
        self.hand = implementation.handoff(fixture.project, self.request, self.raw)
        self.policy = dict(editable=list(self.request["targets"]),
                           checks=[dict(name="behavior", python="from main import value\nprint(value())",
                                        stdout="2\n")])
        self.task = c.fixture.api
        self.task.writes.clear()
        self.race = False

    def api(self, path, method="GET", **kwargs):
        if path == "/git/ref/heads/main":
            return {"object": {"sha": self.case.env["GITHUB_SHA"]}}
        data = json.dumps(self.policy).encode()
        sha = hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()
        if path == f"/git/trees/{self.case.env['GITHUB_SHA']}?recursive=1":
            return dict(truncated=False, tree=[dict(path=".engineering/verification.json", type="blob",
                        mode="100644", size=len(data), sha=sha)])
        if path == "/git/blobs/" + sha:
            return dict(encoding="base64", size=len(data), content=base64.b64encode(data).decode())
        if path == "/commits/" + self.case.ledger.head:
            return self.case.ledger(path)
        if path == "/git/ref/heads/task/issue-11" and self.race:
            return {"object": {"sha": "d"*40}}
        if method != "GET":
            result = self.task(path, method, **kwargs)
            return {"object": {"sha": self.task.head}} if method == "PATCH" else result
        return self.case.api(path, method, **kwargs)

    def verify(self, status="passed"):
        def runner(root, check):
            self.assertEqual((root / "main.py").read_bytes(), b"def value():\n    return 2\n")
            self.assertTrue((root / "tests/test_value.py").exists())
            self.assertEqual(check["name"], "behavior")
            return status
        return independent.verify(self.fixture.project, self.policy, self.request, self.raw, self.hand, runner)

    def publish(self, report):
        return verified_publication.publish(self.api, self.case.env, self.request, self.raw, self.hand, report)

    def files(self):
        return self.task.trees[self.task.commits[self.task.head]]

    def test_verified_commit_and_duplicate_delivery(self):
        report = self.verify()
        result = self.publish(report)
        files = self.files()
        self.assertEqual(result["outcome"], "PASSED")
        self.assertIn("return 2", files["main.py"])
        self.assertEqual(files["tests/test_value.py"], self.fixture.edits[1]["after"])
        self.assertEqual(json.loads(files[result["path"]])["report"], report)
        self.assertEqual(sum(p.endswith("/verification/1-202.json") for p in files), 1)
        writes = self.task.writes.copy()
        with self.assertRaises(ValueError):
            self.publish(report)
        self.assertEqual(self.task.writes, writes)

    def test_failed_check_preserves_only_sanitized_evidence(self):
        self.hand["checks"] = [{"name": "spoofed", "status": "passed"}]
        result = self.publish(self.verify("mismatch"))
        files = self.files()
        self.assertEqual(result["outcome"], "FAILED")
        self.assertNotIn("main.py", files)
        self.assertNotIn("tests/test_value.py", files)
        evidence = files[result["path"]]
        self.assertIn("behavior", evidence)
        self.assertIn("mismatch", evidence)
        for value in ("spoofed", "Added a test", "return 2", "print(value())", "never-"):
            self.assertNotIn(value, evidence)
        self.assertIn("BLOCKED", next(v for k, v in files.items() if k.endswith("/progress.md")))

    def test_safe_exception_and_line_only(self):
        raw = (b"AE_TEST error tests.demo PermissionError L42\n"
               b"AE_TEST error tests.demo PrivateText L1\n"
               b"AE_TEST error tests.demo ValueError L0\n"
               b"AE_TEST error tests.demo OSError L7 /private/file\n")
        self.assertEqual(independent.diagnostic_lines(raw), ["error tests.demo PermissionError L42"])

    def test_bounded_diagnostics_cannot_authorize_publication(self):
        raw = (b"private trace\nAE_TEST error ../secret\nAE_TEST skip @someone\n"
               b"AE_TEST failure tests.test_value.Example.test_default\n" * 8)
        details = independent.diagnostic_lines(raw)
        self.assertEqual(details, ["failure tests.test_value.Example.test_default"] * 5)
        def malformed(result):
            independent.receipt(self.policy, self.request, self.hand, {}, False, [result])
        for invalid in ["failure bad\n", "skip @all", "error private/path", "passed tests.ok"]:
            with self.assertRaises(ValueError):
                malformed(dict(status="nonzero-exit", diagnostics=[invalid]))
        with self.assertRaises(ValueError):
            malformed(dict(status="passed", diagnostics=details))
        report = self.verify(dict(status="nonzero-exit", diagnostics=details))
        result = self.publish(report)
        self.assertEqual(result["outcome"], "FAILED")
        self.assertNotIn("main.py", self.files())
        self.assertIn("test_default", self.files()[result["path"]])
        self.assertNotIn("private trace", self.files()[result["path"]])

    def test_extended_profile_is_bounded(self):
        check = dict(self.policy["checks"][0], profile="extended")
        independent.validate(dict(self.policy, checks=[check], test_context="Offline"), self.request)
        for specs in [[dict(check, profile="unbounded")], [check, dict(check, name="again")]]:
            with self.assertRaises(ValueError):
                independent.validate(dict(self.policy, checks=specs), self.request)

    def test_unavailable_check_blocks(self):
        self.assertEqual(self.publish(self.verify("timeout"))["outcome"], "CHECK_ERROR")
        self.assertNotIn("main.py", self.files())

    def test_revoked_approval(self):
        report = self.verify()
        self.case.fixture.comment["body"] = "stop"
        with self.assertRaisesRegex(ValueError, "revoked"):
            self.publish(report)
        self.assertFalse(self.task.writes)

    def test_stale_head_at_final_write(self):
        self.race = True
        with self.assertRaisesRegex(ValueError, "head moved"):
            self.publish(self.verify())
        self.assertEqual(self.task.head, self.case.head)
        self.assertFalse(any(p.startswith("/git/refs/") for p in self.task.writes))

    def test_reject_changed_result_context_and_edits(self):
        report = self.verify()
        for key in ("policy", "files", "request", "handoff", "outcome"):
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.publish(dict(report, **{key: "other"}))
        self.policy["checks"][0]["stdout"] = "other"
        with self.assertRaises(ValueError):
            self.publish(report)
        self.policy["checks"][0]["stdout"] = "2\n"
        self.raw = self.raw.replace("return 2", "return 3")
        with self.assertRaises(ValueError):
            self.publish(report)
        self.assertFalse(self.task.writes)

    def test_wheel_pins_and_build_isolation(self):
        pin = "example==1.2.3 --hash=sha256:" + "a"*64
        independent.validate(dict(self.policy, wheels=[pin], accept_history=["c"*40]), self.request)
        for spec in [pin + " -e .", "example==1", pin + "\nRUN echo bad", "../" + pin]:
            with self.assertRaises(ValueError):
                independent.validate(dict(self.policy, wheels=[spec]), self.request)
        with patch.object(subprocess, "run") as run:
            independent.build_image([pin])
        self.assertEqual(run.call_args.args[0][-1], "-")
        dockerfile = run.call_args.kwargs["input"]
        self.assertIn(b"--require-hashes --no-deps", dockerfile)
        self.assertNotIn(b"COPY", dockerfile)

    def test_policy_denial_before_debit(self):
        fixture = test_implementation.Implementation()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        c = fixture.case
        self.policy["editable"] = ["main.py"]
        with self.assertRaisesRegex(ValueError, "project policy"):
            implementation.claim(c.api, c.env, c.head, c.fixture.head, 18, 11, "none",
                                 preflight=lambda req: verified_publication.load_policy(
                                     self.api, c.env["GITHUB_SHA"], req))
        self.assertIsNone(c.ledger.head)

    def test_worker_blocker_prevents_passing_checks_from_releasing_changes(self):
        self.raw = self.fixture.answer(blockers=["Need owner guidance"])
        self.hand = implementation.handoff(self.fixture.project, self.request, self.raw)
        self.assertEqual(self.publish(self.verify())["outcome"], "FAILED")
        self.assertNotIn("main.py", self.files())

    def test_policy_is_an_independent_ceiling(self):
        for paths in (["main.py"], [".github/workflows/x.yml"], [".env"], ["../escape"], []):
            with self.assertRaises(ValueError):
                independent.validate(dict(self.policy, editable=paths), self.request)
        with self.assertRaises(ValueError):
            independent.validate(dict(self.policy, checks=[]), self.request)
        self.hand["diff"] += "unreviewed"
        with self.assertRaises(ValueError):
            self.verify()

    @unittest.skipUnless(shutil.which("docker"), "Docker unavailable")
    def test_container(self):
        result = independent.verify(self.fixture.project, self.policy, self.request, self.raw, self.hand)
        self.assertEqual(result["outcome"], "PASSED")


class Tree(unittest.TestCase):
    def test_failed_test_channel_retains_isolation(self):
        spawn = subprocess.Popen
        def fixture(cmd, **kwargs):
            for flag in ("--network=none", "--read-only", "--cap-drop=ALL", "--user=65534:65534",
                         "--memory=2048m", "--cpus=2", "--pids-limit=128"):
                self.assertIn(flag, cmd)
            return spawn([sys.executable, "-I", "-c",
                          "print('sensitive'); print('AE_TEST skip tests.example'); raise SystemExit(1)"],
                         **kwargs)
        with patch.object(subprocess, "Popen", side_effect=fixture):
            result = independent.isolated(Path("."), dict(python="", stdout="", profile="extended"))
        self.assertEqual(result, dict(status="nonzero-exit", diagnostics=["skip tests.example"]))

    def test_command_isolation_and_host_comparison(self):
        # Substitute fixed local programs only. No project code or worker text runs here.
        spawn = subprocess.Popen
        check = dict(python="print(2)", stdout="2\n")
        for program, expected in [("print(2)", "passed"), ("print(3)", "mismatch"),
                                  ("raise SystemExit(1)", "nonzero-exit")]:
            def fixture(cmd, **kwargs):
                for flag in ("--network=none", "--read-only", "--cap-drop=ALL", "--user=65534:65534"):
                    self.assertIn(flag, cmd)
                self.assertNotIn("2\n", cmd)
                self.assertFalse(any(flag.startswith("--env") for flag in cmd))
                return spawn([sys.executable, "-I", "-B", "-c",
                              "import sys; sys.stdout.reconfigure(newline='\\n'); " + program], **kwargs)

            with patch.object(subprocess, "Popen", side_effect=fixture):
                self.assertEqual(independent.isolated(Path("."), check), expected)

    def test_existing_references_and_test_literals(self):
        code = b'token = token.strip()\nsecret = vault.from_name("example")\nAPI_SECRET="test-secret"'
        self.assertFalse(independent.sensitive("example.py", code))
        for key, value in ((b"secret", b"test-secret-other"), (b"token", b"abcdefghijk")):
            assignment = b'\n%s="%s"' % (key, value)
            self.assertTrue(independent.sensitive("example.py", code + assignment))
        self.assertTrue(independent.sensitive(".env", code))
        for name in ("key.pem", "config/id_rsa", "account.pfx"):
            self.assertFalse(independent.safe_path(name))

    def test_exact_snapshot_and_checkout_drift(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "source"
            source.mkdir()

            def git(*args):
                return subprocess.check_output(["git", "-C", source, *args]).decode().strip()

            git("init", "-q")
            (source / "input.bin").write_bytes(b"\x00\xfe")
            git("add", "-f", "input.bin")
            git("-c", "user.name=test", "-c", "user.email=test@example.org", "commit", "-qm", "base")
            head = git("rev-parse", "HEAD")
            (source / "untracked").write_bytes(b"omit")
            independent.materialize(source, head, root / "project")
            self.assertEqual([p.name for p in (root / "project").iterdir()], ["input.bin"])
            self.assertEqual((root / "project/input.bin").read_bytes(), b"\x00\xfe")
            (source / "input.bin").write_bytes(b"changed")
            with self.assertRaisesRegex(ValueError, "bytes differ"):
                independent.materialize(source, head, root / "changed")
            (source / "input.bin").write_bytes(b"\x00\xfe")
            (source / ".env").write_text("private")
            git("add", "-f", ".env")
            git("-c", "user.name=test", "-c", "user.email=test@example.org", "commit", "-qm", "sensitive")
            with self.assertRaisesRegex(ValueError, "Sensitive"):
                independent.materialize(source, git("rev-parse", "HEAD"), root / "unsafe")
