import json
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
import unittest

from autonomous.execution_pool import BRANCH, PATH, reserve
from tests.test_planning_pool import END, NOW, Ledger
from tests import test_plan_review


class ExecutionLedger(Ledger):
    task_head = "c" * 40

    def __call__(self, path, method="GET", **data):
        if path.startswith("/git/ref/heads/task/"):
            return {"object": {"sha": self.task_head}}
        if path.startswith("/git/ref/heads/"):
            assert path == "/git/ref/heads/" + BRANCH
        if path.startswith("/contents/"):
            assert path.startswith("/contents/" + PATH + "?ref=")
        if path == "/git/trees":
            assert data["tree"][0]["path"] == PATH
        if path == "/git/refs":
            assert data["ref"] == "refs/heads/" + BRANCH
        if method == "PATCH":
            assert path == "/git/refs/heads/" + BRANCH
        return super().__call__(path, method, **data)

    def records(self):
        return json.loads(self.trees[self.commits[self.head]["tree"]])["reservations"]


class ExecutionTests(unittest.TestCase):
    def setUp(self):
        self.api = ExecutionLedger()
        self.env = dict(GITHUB_REPOSITORY="org/project", GITHUB_ACTOR="org",
                        GITHUB_TRIGGERING_ACTOR="org", GITHUB_RUN_ATTEMPT="1",
                        GITHUB_REF="refs/heads/main", GITHUB_SHA="b"*40,
                        AUTONOMY_BUDGET=f"2:{END}")

    def take(self, issue=11, milestone=1, run=None, now=NOW, **env):
        state = dict(issue=issue, repository="org/project", branch=f"task/issue-{issue}", pr=18,
                     active=None, status="WAITING_FOR_INPUT" if milestone == 1 else "IMPLEMENTING",
                     activity="plan_review" if milestone == 1 else "verify",
                     plan_review=dict(through=2, changes=None, comment=700, head="a"*40),
                     milestones=[dict(status="VERIFIED" if i < milestone else "PLANNED")
                                 for i in range(1, 4)])
        return reserve(self.api, {**self.env, "GITHUB_RUN_ID": str(run or issue), **env},
                       state, "c"*40, milestone, now)

    def test_from_real_review_transition(self):
        fixture = test_plan_review.Review()
        fixture.setUp()
        state = fixture.run_review()
        env = dict(self.env, GITHUB_RUN_ID="202")
        receipt = reserve(self.api, env, state, "c"*40, 1, NOW)
        self.assertEqual(receipt["ledger"], self.api.head)
        self.assertEqual(self.api.records(), [dict(
            purpose="execution", issue=11, pr=18, comment=700, proposal="a"*40, head="c"*40,
            through=1, milestone=1, run=202, attempt=1, limit=2, expires=END)])
        for key, value in (("active", 1), ("plan_review", None), ("activity", "ask"),
                           ("repository", "other/project"), ("status", "BLOCKED")):
            with self.assertRaisesRegex(ValueError, "Ineligible"):
                reserve(self.api, env, {**state, key: value}, "c"*40, 1, NOW)

    def test_no_implicit_grant(self):
        self.env.pop("AUTONOMY_BUDGET")
        with self.assertRaises(ValueError):
            self.take(PLAN_BUDGET=f"2:{END}")
        for raw in ("", "abc", f"1:{NOW+599}", f"101:{END}", f"2:{NOW+31*86400}"):
            with self.assertRaises(ValueError):
                self.take(AUTONOMY_BUDGET=raw)
        self.assertFalse(self.api.commits)

    def test_fresh_owner_run_only(self):
        for key, value in (("GITHUB_RUN_ATTEMPT", "2"), ("GITHUB_TRIGGERING_ACTOR", "other"),
                           ("GITHUB_REF", "refs/heads/feature"), ("GITHUB_ACTOR", "other")):
            with self.assertRaises(ValueError):
                self.take(**{key: value})
        with self.assertRaises(ValueError):
            self.take(milestone=3)
        self.api.task_head = "e"*40
        with self.assertRaisesRegex(ValueError, "head changed"):
            self.take()
        self.assertIsNone(self.api.head)

    def test_history_and_renewal(self):
        self.take()
        with self.assertRaisesRegex(ValueError, "Already"):
            self.take(12, run=11)
        with self.assertRaisesRegex(ValueError, "Changed"):
            self.take(12, AUTONOMY_BUDGET=f"3:{END}")
        self.assertEqual(self.take(milestone=2, run=22)["slot"], 2)
        with self.assertRaisesRegex(ValueError, "exhausted"):
            self.take(13)
        with self.assertRaisesRegex(ValueError, "expired"):
            self.take(13, now=END)
        self.env["AUTONOMY_BUDGET"] = f"1:{END+3600}"
        with self.assertRaisesRegex(ValueError, "Already"):
            self.take(11, run=33, now=END)
        self.assertEqual(self.take(13, now=END)["slot"], 1)
        self.assertEqual(len(self.api.records()), 3)

    def test_racing_writers(self):
        for pair in [(11, 12), (13, 14)]:
            self.api.race = Barrier(2)
            with ThreadPoolExecutor(2) as workers:
                pending = [workers.submit(self.take, issue) for issue in pair]
                self.assertEqual(sum(f.exception() is None for f in pending), 1)
                self.assertEqual(sum(isinstance(f.exception(), RuntimeError) for f in pending), 1)
        self.assertEqual(len(self.api.records()), 2)

    def test_lost_ack_and_tampering(self):
        self.api.lose = True
        with self.assertRaises(TimeoutError):
            self.take()
        with self.assertRaisesRegex(ValueError, "Already"):
            self.take(run=12)
        self.api.signed = False
        with self.assertRaisesRegex(ValueError, "Unsigned"):
            self.take(12)
        self.api.signed = True
        tree = self.api.commits[self.api.head]["tree"]
        self.api.trees[tree] = self.api.trees[tree].replace("org/project", "org/other")
        with self.assertRaisesRegex(ValueError, "Invalid autonomy ledger"):
            self.take(12)
