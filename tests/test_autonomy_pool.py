import base64
import hashlib
from concurrent.futures import ThreadPoolExecutor
import json
from threading import Barrier
import unittest

from autonomous.autonomy_pool import reserve, summary
from tests.test_planning_pool import Ledger, END, NOW


class Migration(Ledger):
    def __init__(self):
        super().__init__()
        self.old = {}

    def __call__(self, path, method="GET", **data):
        if path.startswith("/git/matching-refs/"):
            ref = path.removeprefix("/git/matching-refs/heads/")
            return [dict(ref="refs/heads/" + k, object=dict(sha=hashlib.sha256(k.encode()).hexdigest()[:40]))
                    for k in self.old if k.startswith(ref)]
        if path.startswith("/contents/"):
            for name, old in self.old.items():
                if path.endswith("?ref=" + hashlib.sha256(name.encode()).hexdigest()[:40]):
                    raw = json.dumps(old).encode()
                    return dict(type="file", encoding="base64", size=len(raw),
                                content=base64.b64encode(raw))
        return super().__call__(path, method, **data)


class UnifiedTests(unittest.TestCase):
    def setUp(self):
        self.api = Migration()
        self.env = dict(GITHUB_REPOSITORY="org/project", GITHUB_SHA="b"*40, GITHUB_RUN_ATTEMPT="1",
                        GITHUB_ACTOR="org", GITHUB_TRIGGERING_ACTOR="org", GITHUB_REF="refs/heads/main",
                        AUTONOMY_BUDGET=f"4:{END}")

    def debit(self, purpose, run, issue=1):
        context = dict(pr=18, comment=50)
        if purpose == "planning":
            context = {}
        elif purpose == "execution":
            context.update(milestone=1, through=1, proposal="a"*40)
        else:
            context.update(question=49, digest="e"*64)
        return reserve(self.api, dict(self.env, GITHUB_RUN_ID=str(run)), issue, "c"*40,
                       purpose, NOW, **context)

    def test_one_shared_count(self):
        self.debit("planning", 1)
        self.debit("steering", 2)
        self.debit("replanning", 2)
        result = self.debit("execution", 3)
        self.assertEqual(result["usage"]["remaining"], 0)
        self.assertEqual(result["usage"]["counts"],
                         dict(planning=1, steering=1, replanning=1, execution=1))
        self.assertIn("0 of 4", summary(result["usage"]))
        with self.assertRaisesRegex(ValueError, "exhausted"):
            self.debit("planning", 4, issue=2)
        self.env["AUTONOMY_BUDGET"] = f"1:{END+600}"
        for purpose in ("planning", "steering", "replanning", "execution"):
            with self.assertRaisesRegex(ValueError, "Already"):
                self.debit(purpose, 5)
        self.assertEqual(self.debit("planning", 6, issue=2)["slot"], 1)

    def test_cross_purpose_contention(self):
        self.env["AUTONOMY_BUDGET"] = f"2:{END}"
        self.debit("steering", 1)
        self.api.race = Barrier(2)
        with ThreadPoolExecutor(2) as pool:
            results = [pool.submit(self.debit, k, i) for i,k in enumerate(("planning", "execution"), 2)]
            self.assertEqual(sum(r.exception() is None for r in results), 1)
            self.assertEqual(sum(isinstance(r.exception(), RuntimeError) for r in results), 1)
        self.api.race = None
        with self.assertRaisesRegex(ValueError, "exhausted"):
            self.debit("replanning", 4)

    def test_migration(self):
        repo = self.env["GITHUB_REPOSITORY"]
        self.api.old[f"planning-budget/{END}"] = dict(repository=repo, expires=END, limit=5,
            reservations=[dict(issue=42, run=49509161041)])
        self.api.old["execution-budget/ledger"] = dict(repository=repo, reservations=[
            dict(issue=1, pr=18, proposal="a"*40, head="c"*40, comment=50, milestone=1, through=1,
                 attempt=1, expires=END, limit=3, run=100)])
        self.api.signed = False
        with self.assertRaisesRegex(ValueError, "Unsigned"):
            self.debit("steering", 2)
        self.api.signed = True
        self.assertEqual(self.debit("steering", 2)["usage"]["remaining"], 1)
        self.api.old.clear()
        for purpose, issue in (("planning", 42), ("execution", 1)):
            with self.assertRaisesRegex(ValueError, "Already"):
                self.debit(purpose, 5, issue)
        self.assertEqual(self.debit("replanning", 2)["slot"], 4)

    def test_old_permissions_never_authorize(self):
        self.env.pop("AUTONOMY_BUDGET")
        self.env.update(PLAN_BUDGET=f"5:{END}", EXECUTION_BUDGET=f"5:{END}",
                        STEERING_GRANT=f"49:{END}", PLAN_GRANT=f"1:{END}", APPROVE="true")
        for purpose in ("planning", "steering", "replanning", "execution"):
            with self.assertRaises(ValueError):
                self.debit(purpose, 1)
        self.assertIsNone(self.api.head)
