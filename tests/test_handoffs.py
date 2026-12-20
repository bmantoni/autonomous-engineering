"""Exercise fresh runner handoffs with an in-memory GitHub API and no inference."""
import json
import secrets
import unittest
from dataclasses import replace
from unittest.mock import patch

from tests import test_plan_review
from tests import test_verification
from autonomous.execution_pool import BRANCH
from autonomous.handoffs import advance, drive, recover, select
from autonomous.publication import publish
from autonomous.scoped_worker import Policy, run
from autonomous.verification import Check, verify
from tests.test_execution_pool import ExecutionLedger, NOW, END
from tests.test_planner import item


class Chain(unittest.TestCase):
    def setUp(self):
        self.initialize((item(1), item(2), dict(item(2), title="Remote work", approval="deployment")))

    def initialize(self, plan):
        f = self.fixture = test_plan_review.Review()
        f.plan = plan
        f.scope = 2
        f.setUp()
        original = f.api.trees[f.api.commits[f.head]]
        f.run_review()
        task = self.task = f.api
        self.alias(task, task.head, "c"*40)
        task.head = task.pull["head"]["sha"] = "c"*40
        files = self.files()
        files.update({k:v for k,v in original.items() if k.endswith("proposal.json")})
        files["input.json"] = '{"value": 4}'
        self.ledger = ExecutionLedger()
        self.env = dict(f.env, GITHUB_SHA="b"*40, AUTONOMY_BUDGET=f"2:{END}")
        p = Policy("org/project", 11, f.head, 1, ("input.json",), output="records.json")
        self.checks = (
            Check(p, "count", test_verification.HARNESS, {"count":4, "keys":["records"]}),
            Check(replace(p, milestone=2, inputs=("records.json",), output=None),
                  "read-previous", 'import json,sys; print(json.dumps({"count":len(json.loads('
                  'json.load(sys.stdin)["files"]["records.json"])["records"])}))', {"count":4}))
        self.lost = False
        self.calls = []

    def alias(self, store, old, new):
        store.commits[new] = store.commits[old]
        if store is self.task:
            store.history[new] = store.history[old]

    def files(self):
        return self.task.trees[self.task.commits[self.task.head]]

    def api(self, path, method="GET", **data):
        if path.startswith("/git/trees/"):
            sha = path.split("/")[-1].split("?")[0]
            files = self.task.trees[self.task.commits[sha]]
            return dict(truncated=False, tree=[dict(path=p, type="blob", mode="100644", size=len(v))
                                              for p,v in files.items()])
        if path.startswith("/compare/") and "main" not in path:
            return {"status": "ahead"}
        ledger = (path.startswith("/git/matching-refs/") or BRANCH in path or "autonomy-budget" in path or
                  (path.split("/")[-1].startswith("e") and path.split("/")[-1] in self.ledger.commits) or
                  path == "/git/commits/" + "b"*40 or path == "/git/refs" or
                  (path == "/git/trees" and "autonomy-budget" in data["tree"][0]["path"]) or
                  (path == "/git/commits" and data["message"].startswith("Reserve ")))
        store = self.ledger if ledger else self.task
        if method == "GET":
            if ledger:
                return self.ledger(path)
            return self.fixture.remote(path)
        result = store(path, method, **data)
        if path == "/git/trees" and not ledger:
            store.trees[result["sha"]] = {**store.trees[data["base_tree"]], **store.trees[result["sha"]]}
        if path == "/git/commits":
            sha = ("e" if ledger else "d") + f"{len(store.commits):039x}"
            self.alias(store, result["sha"], sha)
            return {"sha":sha}
        if method == "PATCH" and not ledger:
            if self.lost:
                raise TimeoutError("Lost task acknowledgment")
            return {"object":{"sha":store.head}}
        return result

    def next(self, rid):
        return advance(self.api, dict(self.env, GITHUB_RUN_ID=str(rid)), self.checks,
                       self.task.head, 18, lambda:NOW)

    def step(self, rid, count=4):
        request = self.next(rid)
        if request is None:
            return None
        return self.execute(self.checks[request["scope"]["milestone"]-1], request, count)

    def execute(self, check, request, count=4):
        n = request["scope"]["milestone"]
        key = secrets.token_bytes(32)
        def infer(prompt):
            self.calls.append(n)
            content = json.dumps({"records":list(range(count))}) if n == 1 else None
            return json.dumps(dict(summary="Fixture", path=request["output"], content=content))
        handoff = run(request, infer, lambda:NOW)
        with patch("autonomous.verification.isolated", side_effect=test_verification.fixture):
            proof = verify(check, request, handoff, key)
        return publish(self.api, check, request, handoff, proof, key, checks=self.checks)

    def drive(self, execute=None):
        def fresh(head, n):
            self.assertEqual(self.task.head, head)
            return dict(self.env, GITHUB_RUN_ID=str(700+n))
        return drive(self.api, self.checks, self.task.head, 18, lambda:NOW, fresh,
                     execute or (lambda check, request: self.execute(check, request)["commit"]))

    def test_auto_chain_stops_at_scope(self):
        result = self.drive()
        self.assertEqual(result, dict(status="WAITING_FOR_INPUT", verified=2, head=self.task.head))
        self.assertEqual(self.calls, [1, 2])
        state, _ = recover(self.api, self.checks, self.task.head, 18)
        self.assertEqual([m["status"] for m in state["milestones"]], ["VERIFIED", "VERIFIED", "PLANNED"])
        self.assertEqual(state["status"], "WAITING_FOR_INPUT")
        self.assertEqual([r["run"] for r in self.ledger.records()], [701, 702])
        self.assertIsNone(self.next(705))

    def test_no_progress_does_not_spin(self):
        with self.assertRaisesRegex(ValueError, "Unexpected worker commit"):
            self.drive(lambda check, request: self.task.head)
        self.assertEqual(len(self.ledger.records()), 1)

    def test_auto_stop_on_failed_check(self):
        result = self.drive(lambda check, request: self.execute(check, request, 3)["commit"])
        self.assertEqual(result["status"], "BLOCKED")
        self.assertEqual(result["verified"], 0)
        self.assertEqual(self.calls, [1])

    def test_complete_plan(self):
        self.initialize((item(1), item(2)))
        self.assertEqual(self.drive()["status"], "READY_FOR_REVIEW")
        self.assertEqual(self.calls, [1, 2])

    def test_failed_verification_blocks(self):
        self.assertEqual(self.step(701, 3)["outcome"], "FAILED")
        self.assertNotIn("records.json", self.files())
        self.assertIsNone(self.step(702))
        self.assertEqual(self.calls, [1])
        self.assertEqual(recover(self.api, self.checks, self.task.head, 18)[0]["status"], "BLOCKED")

    def test_lost_write_skips_verified_work(self):
        self.lost = True
        with self.assertRaises(TimeoutError):
            self.step(701)
        self.lost = False
        self.step(702)
        self.assertEqual(self.calls, [1, 2])

    def test_interrupted_after_claim(self):
        self.next(701)
        with self.assertRaisesRegex(ValueError, "Already reserved"):
            self.step(702)
        self.assertFalse(self.calls)
        self.assertEqual(len(self.ledger.records()), 1)

    def test_expired_budget_and_reused_run(self):
        self.step(701)
        with self.assertRaisesRegex(ValueError, "Already reserved"):
            self.step(701)
        self.env["AUTONOMY_BUDGET"] = f"2:{NOW}"
        with self.assertRaisesRegex(ValueError, "expired"):
            self.drive()
        self.assertEqual(self.calls, [1])
        self.assertEqual(len(self.ledger.records()), 1)

    def test_exhaustion_preserves_first_step(self):
        self.env["AUTONOMY_BUDGET"] = f"1:{END}"
        self.step(701)
        with self.assertRaisesRegex(ValueError, "exhausted"):
            self.step(702)
        self.assertEqual(self.calls, [1])
        self.env["AUTONOMY_BUDGET"] = f"1:{END+600}"
        self.step(703)
        self.assertEqual(self.calls, [1, 2])

    def test_revocation(self):
        self.step(701)
        self.fixture.comment["body"] = "stop"
        with self.assertRaisesRegex(ValueError, "revoked"):
            self.step(702)
        self.assertEqual(len(self.ledger.records()), 1)

    def test_modified_evidence_or_output(self):
        self.step(701)
        files = self.files()
        for path in ("records.json", next(p for p in files if "/verification/" in p)):
            old = files[path]
            files[path] = old.replace("PASSED", "FAILED") if path != "records.json" else "{}"
            with self.assertRaises(ValueError):
                self.step(702)
            files[path] = old
        self.assertEqual(self.calls, [1])

    def test_policy_or_signature_change(self):
        self.step(701)
        original = self.checks
        self.checks = (replace(original[0], name="changed"), original[1])
        with self.assertRaises(ValueError):
            self.next(702)
        self.checks = original
        self.task.history[self.task.head]["commit"]["verification"]["verified"] = False
        with self.assertRaises(ValueError):
            self.next(702)

    def test_missing_policy_and_dependencies(self):
        self.step(701)
        state, items = recover(self.api, self.checks, self.task.head, 18)
        with self.assertRaisesRegex(ValueError, "Missing trusted"):
            select(state, items, self.checks[:1])
        state["milestones"][0]["status"] = "PLANNED"
        with self.assertRaisesRegex(ValueError, "dependency"):
            select(state, items, self.checks)
        state["milestones"][0]["status"] = "VERIFIED"
        items[1]["approval"] = "clarify"
        with self.assertRaisesRegex(ValueError, "Owner gate"):
            select(state, items, self.checks)
