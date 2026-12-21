"""Exercise the candidate and reviewer boundaries against signed draft fixtures."""
import base64
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

import yaml

from tests import test_collaboration
from tests import test_operations
from autonomous import candidate, code_review, operations
from autonomous.autonomy_pool import usage


class Draft(unittest.TestCase):
    def setUp(self):
        self.chat = test_collaboration.Discussion()
        self.chat.setUp()
        self.addCleanup(self.chat.doCleanups)
        self.chat.operation_boundary()
        chat = self.chat
        self.head = chat.task.head
        self.env = dict(chat.env, GITHUB_EVENT_NAME="workflow_dispatch", GITHUB_RUN_ID="310",
                        GITHUB_WORKFLOW_REF="org/project/.github/workflows/project-operation.yml@refs/heads/main")
        self.main = self.env["GITHUB_SHA"]
        chat.task.pull["base"]["sha"] = "0"*40  # cached PR metadata can predate the live ref
        self.event = dict(repository=dict(full_name="org/project", default_branch="main"),
                          sender=dict(type="User", login="org"),
                          inputs=dict(mode="code-review", pr="18", head=self.head))
        self.allowed = ["probe"]
        self.writer = test_operations.Operations()
        self.writer.setUp()
        self.writer.files[self.main] = {}

    def api(self, path, *args, **kw):
        if "candidate_sha" in self.event["inputs"] and (path.startswith(("/git/ref/heads/operations/", "/git/refs", "/git/commits", "/git/trees"))
                or path.startswith("/commits/") and path[9:] in self.writer.commits
                or path.startswith("/contents/") and "/operations/probe.json?" in path):
            return self.writer.api(path, *args, **kw)
        if path.startswith("/contents/.engineering/candidate-operations.json?"):
            raw = json.dumps(self.allowed).encode()
            return dict(type="file", encoding="base64", size=len(raw),
                        content=base64.b64encode(raw).decode())
        if path == f"/compare/{self.main}...{self.head}?per_page=1":
            return dict(merge_base_commit=dict(sha="1"*40))
        return self.chat.api(path, *args, **kw)

    def test_review_is_one_advisory_debit(self):
        packet = code_review.context(self.api, self.env, self.event)
        ticket = code_review.claim(self.api, self.env, packet, self.chat.flow.now)
        rows = self.chat.flow.chain.ledger.records()
        self.assertEqual(usage(rows, ticket["expires"], 4)["counts"]["review"], 1)
        with self.assertRaises(ValueError):
            code_review.claim(self.api, dict(self.env, GITHUB_RUN_ID="314"), packet, self.chat.flow.now)
        raw = json.dumps(dict(summary="Inspect packaging.", resolved=[], findings=[
            dict(prior=0, basis="trace", severity="major", tree="base", path="build.py", line=12, detail="Missing import.")]))
        code_review.publish(self.api, self.env, packet, ticket, raw, self.chat.flow.now)
        self.assertIn("base/build.py#L12", self.chat.comments[-1]["body"])
        self.assertEqual(self.head, self.chat.task.head)
        with self.assertRaises(ValueError):
            code_review.publish(self.api, self.env, packet, ticket, raw, ticket["expires"])
        with self.assertRaises(ValueError):
            code_review.render(packet, raw.replace("build.py", "../secret"))
        self.chat.task.pull["head"]["sha"] = "a"*40
        with self.assertRaises(ValueError):
            code_review.publish(self.api, self.env, packet, ticket, raw, self.chat.flow.now)

    def test_uncertain_major_and_minor_never_request_correction(self):
        from autonomous.manual_review import FINDING
        packet = code_review.context(self.api, self.env, self.event)
        now = self.chat.flow.now
        ticket = code_review.claim(self.api, self.env, packet, now)
        raw = json.dumps(dict(summary="Supported use checks out.", resolved=[], findings=[
            dict(prior=0, basis="uncertain", severity="major", tree="head", path="main.py",
                 line=1, detail="Check the platform command on the target machine."),
            dict(prior=0, basis="trace", severity="minor", tree="head", path="main.py",
                 line=2, detail="Clarify the message.")]))
        code_review.publish(self.api, self.env, packet, ticket, raw, now)
        body = self.chat.comments[-1]["body"]
        self.assertIsNone(FINDING.search(body))
        self.assertIn("No correction requested", body)
        self.assertNotIn("/handoff", body)
        self.assertNotIn("**major**", body)
        self.assertIn("Check the platform", body)
        with self.assertRaisesRegex(ValueError, "Invalid review basis"):
            code_review.render(packet, raw.replace("uncertain", "guessed"))

    def test_owner_and_current_revision_required(self):
        for change in (dict(GITHUB_ACTOR="other"), dict(GITHUB_RUN_ATTEMPT="2"),
                       dict(GITHUB_REF="refs/heads/dev"), dict(GITHUB_SHA="a"*40)):
            with self.assertRaises(ValueError):
                code_review.context(self.api, dict(self.env, **change), self.event)
        self.assertEqual(len(self.chat.flow.chain.ledger.records()), 1)

    def approved_candidate(self):
        self.event["inputs"] = dict(issue="11", operation="probe", parameters="{}",
                                    candidate_sha=self.head, expires="1700003600", approval="preview")
        now = lambda: 1700000000
        preview = operations.start(self.api, self.env, self.event, now)
        self.event["inputs"]["approval"] = preview["approval"]
        work = operations.start(self.api, self.env, self.event, now)
        self.env.update(OPERATION_MODE="local", ARTIFACT_SHA256="f"*64, EXECUTION="success",
                        VERIFY="success", EVIDENCE=json.dumps(dict(approval=preview["approval"],
                        sha256="f"*64, run=310, checks=dict(health=True))))
        operations.confirm(self.api, self.env, self.event, work, now)
        with self.assertRaisesRegex(ValueError, "Already claimed"):
            operations.start(self.api, self.env, self.event, now)
        return work, now

    def test_verified_candidate_receipt_does_not_advance_draft(self):
        work, now = self.approved_candidate()
        sha = operations.finish(self.api, self.env, self.event, work, now)
        receipt = json.loads(self.writer.files[sha][work["path"]])
        self.assertEqual(receipt["status"], "VERIFIED")
        self.assertEqual(receipt["order"]["candidate_sha"], self.head)
        self.assertEqual(self.chat.task.head, self.head)

    def test_superseded_candidate_is_not_verified(self):
        work, now = self.approved_candidate()
        self.chat.task.pull["head"]["sha"] = "0"*40
        with self.assertRaisesRegex(ValueError, "Wrong draft"):
            operations.confirm(self.api, self.env, self.event, work, now)
        with self.assertRaisesRegex(ValueError, "Operation failed"):
            operations.finish(self.api, self.env, self.event, work, now)

    def test_local_candidate_preview(self):
        args = self.event["inputs"] = dict(issue="11", operation="probe", parameters="{}",
                                            candidate_sha=self.head, expires="1700003600", approval="preview")
        preview = operations.start(self.api, self.env, self.event, lambda: 1700000000)
        order = preview["preview"]
        self.assertEqual((order["revision"], order["candidate_sha"], order["milestone"]),
                         (self.main, self.head, 2))
        self.assertNotEqual(operations.branch(order), operations.branch(dict(order, revision="e"*40)))
        args["approval"] = "a"*64
        with self.assertRaisesRegex(ValueError, "exact operation"):
            operations.start(self.api, self.env, self.event, lambda: 1700000000)
        self.allowed.clear()
        with self.assertRaisesRegex(ValueError, "not enabled"):
            operations.request(self.api, self.env, self.event, 1700000000)
        self.allowed.append("probe")
        args["candidate_sha"] = "bad"
        with self.assertRaises(ValueError):
            operations.request(self.api, self.env, self.event, 1700000000)
        args["candidate_sha"] = self.head
        self.chat.catalog["probe"].update(approval="deployment")
        self.chat.catalog["probe"]["limits"]["max_cost_cents"] = 1
        with self.assertRaisesRegex(ValueError, "Only pinned local"):
            operations.request(self.api, self.env, self.event, 1700000000)


class Isolation(unittest.TestCase):
    def test_review_workspace_covers_fork_and_integration(self):
        def export(source, revision, dest):
            dest.mkdir()
            (dest / "app.py").write_text("new" if revision == "draft" else "old")
            if revision == "main":
                (dest / "build.py").write_text("package")
        packet = dict(common="fork", base="main", head="draft", accepted=[dict(files=["app.py"])])
        with tempfile.TemporaryDirectory() as tmp, patch.object(code_review, "prepare", export):
            code_review.workspace(Path(tmp), packet)
            root = Path(tmp) / "review"
            self.assertIn("+new", (root / "changes.diff").read_text())
            self.assertEqual((root / "base/build.py").read_text(), "package")
            self.assertEqual(json.loads((root / "request.json").read_text()), packet)

    def test_operation_process(self):
        spawn = subprocess.Popen
        work = dict(order=dict(candidate_sha="a"*40, expires=int(time.time())+100, gate="local",
                               limits=dict(seconds=20, max_cost_cents=0)))
        def launch(args, **kwargs):
            for option in ("--network=none", "--read-only", "--cap-drop=ALL", "--user=65534:65534"):
                self.assertIn(option, args)
            self.assertNotIn("GH_TOKEN", str(args))
            self.assertIn("dst=/work/.engineering,readonly", str(args))
            return spawn([sys.executable, "-I", "-c", program], **kwargs)
        with tempfile.TemporaryDirectory() as tmp, patch.object(subprocess, "Popen", side_effect=launch):
            out = Path(tmp) / "report"
            for program in ("print('x'*5000)", "print('not json')", "raise SystemExit(1)"):
                with self.assertRaises(ValueError):
                    candidate.run(Path("."), Path("."), "image", work, out)
                self.assertFalse(out.exists())
            program = "print('{}')"
            candidate.run(Path("."), Path("."), "image", work, out)
            self.assertEqual(json.loads(out.read_bytes()), {})

    def test_workflow(self):
        jobs = yaml.safe_load(Path(".github/workflows/reusable-code-review.yml").read_text())["jobs"]
        self.assertIn("code-review", jobs["review_claim"]["if"])
        self.assertEqual(jobs["reviewer"]["permissions"], {"contents": "read"})
        self.assertEqual(jobs["reviewer"]["steps"][-1]["with"]["permission-profile"], ":read-only")
        prompt = jobs["reviewer"]["steps"][-1]["with"]["prompt"]
        for principle in ("acceptance criteria", "documented operating model", "observable impact",
                          "Zero findings is valid", "demonstrably inapplicable", "Keep credible unresolved"):
            self.assertIn(principle, prompt)
        schema = json.loads(jobs["reviewer"]["steps"][-1]["with"]["output-schema"])
        item = schema["properties"]["findings"]["items"]
        self.assertIn("basis", item["required"])
        self.assertEqual(set(item["properties"]["basis"]["enum"]), {"recorded", "trace", "uncertain"})
        for phrase in ("whole change in one pass", "regressions introduced by the fix", "use uncertain"):
            self.assertIn(phrase, prompt)
        self.assertNotIn("OPENAI_API_KEY", str(jobs["post_review"]))
        self.assertNotIn("contents: write", str(jobs["reviewer"]))

    def test_bounded_jobs_use_verified_heads(self):
        jobs = yaml.safe_load(Path(".github/workflows/reusable-plan-review.yml").read_text())["jobs"]
        first = jobs["first_review"]
        self.assertEqual(first["uses"], "./.github/workflows/reusable-code-review.yml")
        self.assertEqual(first["with"]["head"], "${{ needs.execute.outputs.head }}")
        self.assertIn("needs.execute.result == 'success'", first["if"])
        self.assertIn("/review-loop ", jobs["first_review"]["if"])
        self.assertNotIn("final_correction", jobs)
        self.assertNotIn("final_review", jobs)
        self.assertNotIn("/handoff-fix", jobs["first_review"]["if"])
        self.assertIn("/handoff-review ", jobs["first_review"]["if"])
        for name in ("reusable-plan", "reusable-plan-review"):
            text = Path(f".github/workflows/{name}.yml").read_text()
            self.assertIn("shortest supported user journey", text)
            self.assertIn("Defer optional hardening", text)
            self.assertIn("trace the existing user path", text)
            self.assertIn("reuse point", text)
            self.assertIn("what exists and what will change", text)
