import unittest
from unittest.mock import patch

from autonomous import autonomy_pool as pool
from autonomous.controller import _handoff
from autonomous.visualizer_trial import authorize, preflight, REPO, REVIEW
from examples.visualizer_policy import PROPOSAL
from test_execution_pool import ExecutionLedger, END, NOW


class Trial(unittest.TestCase):
    def setUp(self):
        self.env = dict(GITHUB_REPOSITORY=REPO, GITHUB_EVENT_NAME="workflow_dispatch",
                        GITHUB_REF="refs/heads/main", GITHUB_RUN_ATTEMPT="1",
                        GITHUB_ACTOR="bmantoni", GITHUB_TRIGGERING_ACTOR="bmantoni",
                        MODE="preflight", AUTONOMY_BUDGET=f"3:{END}")

    def test_dispatch(self):
        authorize(self.env, "preflight", 0)
        with self.assertRaises(ValueError):
            authorize(self.env, "claim", 1)
        self.env["MODE"] = "execute"
        authorize(self.env, "claim", 3)
        for changes in [dict(GITHUB_ACTOR="visitor"), dict(GITHUB_RUN_ATTEMPT="2"),
                        dict(GITHUB_REF="refs/heads/other"), dict(GITHUB_EVENT_NAME="issues"), {}]:
            with self.assertRaises(ValueError):
                authorize({**self.env, **changes}, "claim", 1 if changes else 4)

    def test_one_dispatch_three_slots(self):
        ledger = ExecutionLedger()
        ledger.task_head = REVIEW
        env = dict(self.env, GITHUB_RUN_ID="100", GITHUB_SHA="a"*40)
        state = dict(repository=REPO, issue=39, milestones=[dict(evidence=[]) for _ in range(4)],
                     plan_review=dict(through=3), active=None, activity="plan_review")
        for n in range(1, 4):
            result = pool.reserve(ledger, env, 39, REVIEW, "execution", NOW,
                                  stage=n, milestone=n, proposal=PROPOSAL,
                                  through=3, pr=40, comment=7731398097)
            self.assertEqual(result["usage"]["remaining"], 3-n)
            _handoff(state, "verify", dict(stage=n, milestone=n, run=100, parent=REVIEW,
                                            receipt="d"*64, outcome="PASSED"))
            state["activity"] = "verify"
        self.assertEqual(state["status"], "WAITING_FOR_INPUT")
        a,b,c = ledger.records()
        for rows in ([a,c], [a,a], [a,dict(b, proposal="a"*40)], [a,dict(b, stage=1)],
                     [a, {k:v for k,v in b.items() if k != "stage"}], [a,b,c,dict(c, stage=4)]):
            with self.assertRaises(ValueError):
                pool._check(rows)

    @patch("autonomous.visualizer_trial.inspect_task")
    def test_preflight_no_debit(self, inspect):
        ledger = ExecutionLedger()
        with self.assertRaisesRegex(ValueError, "three free"):
            preflight(ledger, dict(self.env, AUTONOMY_BUDGET=f"2:{END}"), NOW, None)
        self.assertIsNone(ledger.head)

    def test_pinned_job_boundaries(self):
        from pathlib import Path
        import yaml

        def load(path):
            return yaml.load(Path(path).read_text(), Loader=yaml.BaseLoader)

        caller = load("examples/visualizer-local.yml")
        self.assertEqual(list(caller["on"]), ["workflow_dispatch"])
        self.assertEqual(caller["on"]["workflow_dispatch"]["inputs"]["mode"]["default"], "preflight")
        jobs = caller["jobs"]
        self.assertEqual(list(jobs), ["preflight", "inventory", "storyboard", "preview"])
        self.assertEqual(jobs["preflight"]["permissions"]["contents"], "read")
        for n, (name, job) in enumerate(jobs.items()):
            self.assertRegex(job["uses"], "@[0-9a-f]{40}$")
            if n:
                self.assertEqual(job["with"]["stage"], str(n))
                prior = list(jobs)[n-1]
                self.assertEqual(job["needs"], prior)
                self.assertEqual(job["with"]["parent"], REVIEW if n == 1 else
                                 "${{ needs." + prior + ".outputs.head }}")
                self.assertIn("inputs.mode == 'execute'", job["if"])
        for workflow in ("preview", "visualizer"):
            doc = load(".github/workflows/reusable-" + workflow + ".yml")
            self.assertEqual(doc["permissions"], {})
            for name, job in doc["jobs"].items():
                self.assertEqual(job.get("permissions", {}).get("contents") == "write",
                                 name in ("claim", "publish"))
                for step in job["steps"]:
                    if "uses" in step:
                        self.assertRegex(step["uses"], "@[0-9a-f]{40}$")
                        if step["uses"].startswith("actions/checkout"):
                            self.assertRegex(step["with"]["ref"], "^[0-9a-f]{40}$")
                            self.assertEqual(step["with"]["persist-credentials"], "false")
                        else:
                            self.assertEqual(name, "model")
                    self.assertNotIn("${{", step.get("run", ""))
        self.assertEqual(doc["jobs"]["publish"]["steps"][-1]["env"]["REPORT"],
                         "${{ needs.verify.outputs.report }}")
