import base64
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

import yaml
from unittest.mock import Mock, patch

from autonomous import implementation as worker
from tests.test_execution_pool import NOW, END
from tests.test_planner import item
from tests import test_plan_review
from tests import test_scoped_worker


class Workflow(unittest.TestCase):
    def test_manual_single_attempt_and_privilege_separation(self):
        flow = yaml.safe_load(Path(".github/workflows/reusable-implementation.yml").read_text())
        self.assertEqual(list(flow[True]), ["workflow_call"])
        self.assertEqual(flow["permissions"], {})
        jobs = flow["jobs"]
        gate, claim, model, check = [jobs[k] for k in ("credential", "claim", "model", "check")]
        self.assertIn("github.event.inputs.mode == 'execute'", gate["if"])
        self.assertIn("github.triggering_actor == github.repository_owner", gate["if"])
        self.assertEqual(claim["needs"], "credential")
        self.assertEqual(model["needs"], "claim")
        self.assertEqual(check["needs"], ["claim", "model"])
        self.assertNotIn("OPENAI_API_KEY", str([claim, check]))
        self.assertNotIn("GH_TOKEN", str([model, check]))
        self.assertEqual(claim["permissions"]["contents"], "write")
        for job in jobs.values():
            self.assertIn("github.run_attempt == 1", job["if"])
        for job in (model, check):
            self.assertEqual(job["permissions"], {"contents": "read"})
            self.assertEqual(job["steps"][0], claim["steps"][0])
            self.assertEqual(job["steps"][1]["with"]["ref"], "${{ needs.claim.outputs.head }}")
            for step in job["steps"][:2]:
                self.assertFalse(step["with"]["persist-credentials"])
        args = model["steps"][-1]["with"]
        self.assertEqual(args["permission-profile"], ":read-only")
        self.assertEqual(args["safety-strategy"], "drop-sudo")
        self.assertIn("AGENTS.md", args["prompt"])
        self.assertEqual(set(json.loads(args["output-schema"])["required"]), {"edits", "summary", "blockers", "next_step"})
        self.assertIn("outside hosted coverage", args["prompt"])
        self.assertIn("retry_guidance", args["prompt"])
        self.assertIn("prior_guidance", args["prompt"])
        self.assertIn("advice relevant to this milestone", args["prompt"])
        self.assertNotIn("environment", check)
        self.assertFalse(flow[True]["workflow_call"]["inputs"]["publish"]["default"])
        self.assertIn("github.event.inputs.publish == 'true'", gate["if"])
        verify, publish = jobs["verify"], jobs["publish"]
        for job in (verify, publish):
            self.assertIn("inputs.publish", job["if"])
            self.assertEqual(job["steps"][0], claim["steps"][0])
            self.assertNotIn("environment", job)
            self.assertNotIn("OPENAI_API_KEY", str(job))
        self.assertEqual(verify["permissions"], {"contents": "read"})
        self.assertEqual(verify["steps"][1], model["steps"][1])
        self.assertNotIn("GH_TOKEN", str(verify))
        self.assertEqual(verify["steps"][-1]["env"]["POLICY"], "${{ needs.claim.outputs.policy }}")
        self.assertEqual(publish["permissions"]["contents"], "write")
        self.assertIn("verify", publish["needs"])
        self.assertEqual(len(publish["steps"]), 2)
        writer = publish["steps"][-1]
        self.assertEqual(writer["env"]["REPORT"], "${{ needs.verify.outputs.report }}")
        self.assertEqual(writer["run"], "python -B -m autonomous.verified_publication")


class Implementation(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.project = Path(self.tmp.name)
        self.source = b"def value():\n    return 1\n"
        (self.project / "main.py").write_bytes(self.source)
        plan = (dict(item(1), scope=["main.py", "tests/test_value.py"]), item(2))
        self.case = c = test_scoped_worker.WorkerTests()
        with patch.object(test_plan_review.Review, "plan", plan):
            c.setUp()
        c.env.update(GITHUB_EVENT_NAME="workflow_dispatch", GITHUB_RUN_ID="202")
        sha = hashlib.sha1(f"blob {len(self.source)}\0".encode() + self.source).hexdigest()
        c.tree["tree"].append(dict(path="main.py", type="blob", mode="100644",
                                   sha=sha, size=len(self.source)))
        c.fixture.api.blobs[sha] = self.source
        self.edits = [dict(path="main.py", before="return 1", after="return 2"),
                      dict(path="tests/test_value.py", before="", after=(
                          "import unittest\nfrom main import value\nclass Test(unittest.TestCase):\n"
                          "    def test_value(self):\n        self.assertEqual(value(), 2)\n"))]

    def claim(self, check="python-unittest", now=NOW):
        c = self.case
        return worker.claim(c.api, c.env, c.head, c.fixture.head, 18, 11, check, lambda: now)

    def answer(self, **changes):
        return json.dumps(dict(dict(summary="Added a test", edits=self.edits, blockers=[]), **changes))

    def test_prior_guidance_is_optional_newest_first_and_never_truncated(self):
        entries = [dict(milestone=i, comment=i+5, guidance="Guidance: " + note)
                   for i, note in enumerate(["older", "shared", "current", "shared", "latest"], 1)]
        required = dict(retry_guidance="Guidance: current", requirements="Keep the public API.")
        request = required.copy()
        worker.add_prior_guidance(request, entries)
        self.assertEqual(request["prior_guidance"], [entries[4], entries[3], entries[0]])
        limit = len(json.dumps(dict(required, prior_guidance=[entries[4]])))
        with patch.object(worker, "REQUEST_LIMIT", limit):
            request = required.copy()
            worker.add_prior_guidance(request, entries)
            self.assertEqual(request, dict(required, prior_guidance=[entries[4]]))
        with patch.object(worker, "REQUEST_LIMIT", limit - 1):
            request = required.copy()
            worker.add_prior_guidance(request, entries)
            self.assertEqual(request, required)

    def test_recovery_markers_are_closed_and_fail_safe(self):
        from autonomous import dialogue, interruption
        flow = yaml.safe_load(Path(".github/workflows/reusable-implementation.yml").read_text())
        steps = flow["jobs"]["check"]["steps"]
        markers = {s["name"]: s["if"] for s in steps if s.get("name", "").startswith("Rejected edit - ")}
        self.assertEqual(set(markers), {"Rejected edit - " + code for code in dialogue.REJECTIONS})

        def phase(names, status="success"):
            job = dict(name="review / Approved worker 1 / check", conclusion="failure",
                       steps=[dict(name=name, conclusion=status) for name in names])
            return interruption.failed_phase(lambda _: {"jobs": [job]}, 1)

        for code in dialogue.REJECTIONS:
            name = "Rejected edit - " + code
            self.assertEqual(markers[name], f"failure() && steps.result.outputs.rejection == '{json.dumps(code)}'")
            self.assertEqual(phase([name]), code)
            self.assertEqual(phase([name], "skipped"), "check")
            message = dialogue.failure("a"*40, 1, dict(interruption=code))
            self.assertTrue(dialogue.retry_message(message.split("```text")[1].split("```")[0]))
        for names in [[], ["Rejected edit - @owner"], list(markers)]:
            self.assertEqual(phase(names), "check")

    def test_rejection_output_contains_only_category(self):
        request = self.claim()
        for code, raw in [
                ("credential", self.answer(edits=[dict(self.edits[0], after='SECRET="synthetic-example"')])),
                ("credential", self.answer(summary="secret=synthetic-example")),
                ("scope", self.answer(edits=[dict(self.edits[0], path="unapproved.py")])),
                ("anchor", self.answer(edits=[dict(self.edits[0], before="missing")])),
                ("size", "a" * (worker.ANSWER_LIMIT + 1))]:
            with self.subTest(code=code), patch.object(worker, "prepare"), patch.object(worker, "output") as out:
                with patch.object(worker, "Path", return_value=self.project), self.assertRaises(worker.RejectedEdit):
                    worker.main("handoff", dict(REQUEST=json.dumps(request), ANSWER=raw))
                out.assert_called_once_with("rejection", code)

    def test_review_to_diff(self):
        request = self.claim()
        self.assertNotIn("never-", json.dumps(request))
        self.assertEqual(self.case.ledger.records(), [request["scope"]])
        check = Mock(return_value=dict(status="passed", exit_code=0))
        result = worker.handoff(self.project, request, self.answer(), check)
        check.assert_called_once_with(self.project)
        self.assertEqual(result["status"], "UNVERIFIED")
        self.assertEqual(result["paths"], ["main.py", "tests/test_value.py"])
        self.assertIn("+    return 2", result["diff"])
        self.assertIn("--- /dev/null\n+++ b/tests/test_value.py", result["diff"])
        self.assertEqual(result["checks"][0]["status"], "passed")
        self.assertEqual((self.project / "tests/test_value.py").read_text(), self.edits[1]["after"])

    def test_generated_diff_applies_to_clean_base(self):
        result = worker.handoff(self.project, self.claim("none"), self.answer())
        subprocess.run(["git", "apply", "--check", "-"], cwd=self.project, check=True,
                       input=result["diff"].encode(), capture_output=True)
        self.assertEqual((self.project / "main.py").read_bytes(), self.source)

    def test_invalid_proposal_never_reaches_check(self):
        request = self.claim()
        check = Mock()
        for change in [dict(path="../main.py"), dict(path="other.py"), dict(before=""),
                       dict(path=".github/workflows/edit.yml"), dict(before="missing"),
                       dict(before=" "), dict(after="ghp_" + "a"*24), dict(after="x"*49000),
                       dict(after="\0"), dict(command="push")]:
            with self.subTest(keys=list(change)), self.assertRaises(ValueError):
                worker.handoff(self.project, request, self.answer(edits=[dict(self.edits[0], **change)]), check)
        for raw in (self.answer(status="VERIFIED"), self.answer(edits=[]), '{"edits":[],"edits":[]}'):
            with self.assertRaises(ValueError):
                worker.handoff(self.project, request, raw, check)
        (self.project / "main.py").write_text("return 1")
        with self.assertRaises(ValueError):
            worker.handoff(self.project, request, self.answer(), check)
        check.assert_not_called()

    def test_blocker_and_no_check(self):
        request = self.claim("none")
        check = Mock()
        result = worker.handoff(self.project, request, self.answer(edits=[], blockers=["Need an example"]), check)
        self.assertFalse(result["diff"])
        self.assertEqual(result["blockers"], ["Need an example"])
        self.assertFalse(worker.handoff(self.project, request, self.answer(), check)["checks"])
        check.assert_not_called()

    def test_interruption_cannot_reserve_again(self):
        self.claim()
        self.case.env["GITHUB_RUN_ID"] = "203"
        with self.assertRaises(ValueError):
            self.claim()
        self.assertEqual(len(self.case.ledger.records()), 1)

    def test_unsafe_checkout_and_expired_budget_before_spend(self):
        for check, now in [("shell", NOW), ("none", END)]:
            with self.assertRaises(ValueError):
                self.claim(check, now)
        self.case.tree["tree"][-1]["mode"] = "120000"
        with self.assertRaises(ValueError):
            self.claim()
        self.assertIsNone(self.case.ledger.head)

    def test_timed_out_check_is_stopped(self):
        request = self.claim()
        with patch.object(subprocess, "run", side_effect=[subprocess.TimeoutExpired("docker", 60),
                                                        Mock(returncode=0)]) as run:
            result = worker.handoff(self.project, request, self.answer())
        self.assertEqual(result["checks"][0]["status"], "timeout")
        self.assertTrue(result["blockers"])
        first, cleanup = run.call_args_list
        cmd = first.args[0]
        self.assertIn("--network=none", cmd)
        self.assertIn("--read-only", cmd)
        self.assertIn("--cap-drop=ALL", cmd)
        self.assertEqual(cleanup.args[0], ["docker", "rm", "-f", cmd[3]])
        self.assertEqual(len(self.case.ledger.records()), 1)

    def test_harness_on_known_fixture_and_empty_suite(self):
        # Only this fixed local test fixture runs outside Docker.
        with patch.object(subprocess, "run", return_value=Mock(returncode=0)) as run:
            worker.handoff(self.project, self.claim(), self.answer())
        harness = run.call_args.args[0][-1]
        def execute():
            return subprocess.run([sys.executable, "-I", "-B", "-c", harness], cwd=self.project,
                                  timeout=10, capture_output=True).returncode
        self.assertEqual(execute(), 0)
        (self.project / "main.py").write_bytes(self.source)
        self.assertEqual(execute(), 1)
        (self.project / "tests/test_value.py").write_text("")
        self.assertEqual(execute(), 1)

    def test_failed_check_never_claims_success(self):
        result = worker.handoff(self.project, self.claim(), self.answer(),
                                lambda _: dict(status="failed", exit_code=1))
        self.assertEqual(result["checks"][0]["exit_code"], 1)
        self.assertEqual(result["status"], "UNVERIFIED")
        self.assertTrue(result["blockers"])

    @unittest.skipUnless(shutil.which("docker"), "Docker unavailable")
    def test_real_offline_check(self):
        result = worker.handoff(self.project, self.claim(), self.answer())
        self.assertEqual(result["checks"][0]["status"], "passed")
