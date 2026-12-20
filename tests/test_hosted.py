import unittest
from unittest.mock import patch

from autonomous import autonomy_pool as pool
from autonomous.controller import _handoff
from autonomous.hosted import authorize, preflight, load_policy
from pathlib import Path
import tempfile
import json

REPO, REVIEW, PROPOSAL = "sample/library", "c"*40, "b"*40
from tests.test_execution_pool import ExecutionLedger, END, NOW


class Trial(unittest.TestCase):
    def setUp(self):
        self.env = dict(GITHUB_REPOSITORY=REPO, GITHUB_EVENT_NAME="workflow_dispatch",
                        GITHUB_REF="refs/heads/main", GITHUB_RUN_ATTEMPT="1",
                        GITHUB_ACTOR="sample", GITHUB_TRIGGERING_ACTOR="sample",
                        MODE="preflight", AUTONOMY_BUDGET=f"3:{END}")

    def test_dispatch(self):
        authorize(self.env, "preflight", 0, 2)
        with self.assertRaises(ValueError):
            authorize(self.env, "claim", 1, 2)
        self.env["MODE"] = "execute"
        authorize(self.env, "claim", 3, 4)
        for changes in [dict(GITHUB_ACTOR="visitor"), dict(GITHUB_RUN_ATTEMPT="2"),
                        dict(GITHUB_REF="refs/heads/other"), dict(GITHUB_EVENT_NAME="issues"), {}]:
            with self.assertRaises(ValueError):
                authorize({**self.env, **changes}, "claim", 1 if changes else 4, 3)

    def test_one_dispatch_three_slots(self):
        ledger = ExecutionLedger()
        ledger.task_head = REVIEW
        env = dict(self.env, GITHUB_RUN_ID="100", GITHUB_SHA="a"*40)
        state = dict(repository=REPO, issue=11, milestones=[dict(evidence=[]) for _ in range(4)],
                     plan_review=dict(through=3), active=None, activity="plan_review")
        for n in range(1, 4):
            result = pool.reserve(ledger, env, 11, REVIEW, "execution", NOW,
                                  stage=n, milestone=n, proposal=PROPOSAL,
                                  through=3, pr=18, comment=71)
            self.assertEqual(result["usage"]["remaining"], 3-n)
            _handoff(state, "verify", dict(stage=n, milestone=n, run=100, parent=REVIEW,
                                            receipt="d"*64, outcome="PASSED"))
            state["activity"] = "verify"
        self.assertEqual(state["status"], "WAITING_FOR_INPUT")
        a,b,c = ledger.records()
        for rows in ([a,c], [a,a], [a,dict(b, proposal="a"*40)], [a,dict(b, stage=1)], [a,dict(b, pr=19)], [a,dict(b, comment=12)],
                     [a, {k:v for k,v in b.items() if k != "stage"}], [a,b,c,dict(c, stage=4)]):
            with self.assertRaises(ValueError):
                pool._check(rows)

    def policy(self, root):
        config = dict(repository=REPO, issue=11, pr=18, proposal=PROPOSAL,
                      review=REVIEW, comment=71, inputs=["input.json"],
                      stages=[dict(name="first", expected={}, output="new.json",
                                   fixture="data.json", guidance="Use the input schema"),
                              dict(name="second", expected={})])
        for name in ("first", "second"):
            (root / (name + ".py")).write_text("raise AssertionError")
        (root / "data.json").write_text('{"private_fixture": true}')
        (root / "policy.json").write_text(json.dumps(config))
        return config

    def test_policy_is_data_and_repo_bound(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            config = self.policy(root)
            policy = load_policy(root, REPO)
            self.assertEqual(policy.checks[1].policy.inputs, ("input.json", "new.json"))
            self.assertNotIn("private_fixture", str(policy.guidance))
            with self.assertRaises(ValueError):
                load_policy(root, "another/library")
            config["stages"][0]["name"] = "../unsafe"
            (root / "policy.json").write_text(json.dumps(config))
            with self.assertRaises(ValueError):
                load_policy(root, REPO)

    @patch("autonomous.hosted.inspect_task", return_value=({"revision": 1}, {}))
    @patch("autonomous.hosted.snapshot", return_value={"input.json": "{}"})
    def test_preflight_no_debit(self, snapshot, inspect):
        ledger = ExecutionLedger()
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            self.policy(root)
            deployment = load_policy(root, REPO)
            with self.assertRaisesRegex(ValueError, "Insufficient"):
                preflight(ledger, dict(self.env, AUTONOMY_BUDGET=f"1:{END}"), NOW, None, deployment)
            preflight(ledger, self.env, NOW, lambda code, payload: b"{}", deployment)
        self.assertIsNone(ledger.head)

    def test_pinned_job_boundaries(self):
        from pathlib import Path
        import yaml

        def load(path):
            return yaml.load(Path(path).read_text(), Loader=yaml.BaseLoader)

        for workflow in ("preflight", "milestone"):
            doc = load(".github/workflows/reusable-" + workflow + ".yml")
            self.assertEqual(doc["permissions"], {})
            for name, job in doc["jobs"].items():
                self.assertEqual(job.get("permissions", {}).get("contents") == "write",
                                 name in ("claim", "publish"))
                for step in job["steps"]:
                    if "uses" in step:
                        self.assertRegex(step["uses"], "@[0-9a-f]{40}$")
                        if step["uses"].startswith("actions/checkout"):
                            if step["with"].get("path") == "project":
                                self.assertEqual(step["with"]["ref"], "${{ github.sha }}")
                            else:
                                self.assertRegex(step["with"]["ref"], "^[0-9a-f]{40}$")
                            self.assertEqual(step["with"]["persist-credentials"], "false")
                        else:
                            self.assertEqual(name, "model")
                    self.assertNotIn("${{", step.get("run", ""))
        self.assertEqual(doc["jobs"]["publish"]["steps"][-1]["env"]["REPORT"],
                         "${{ needs.verify.outputs.report }}")
