import base64
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier, Lock
import unittest

from autonomous.intake import intake
from autonomous.planner import process
from autonomous.planning_pool import allowance, reserve
from test_planner import Service, answer, item


NOW = 1700000000
END = NOW + 3600


class Ledger:
    """Simulate GitHub rejecting a competing creation or a non-fast-forward update."""
    def __init__(self):
        self.head = None
        self.commits = {}
        self.trees = {}
        self.lock = Lock()
        self.race = None
        self.signed = True
        self.lose = False

    def __call__(self, path, method="GET", **data):
        if path.startswith("/git/ref/heads/"):
            head = self.head
            if self.race:
                self.race.wait(timeout=5)
            return {"object": {"sha": head}} if head else None
        if path.startswith("/commits/"):
            return dict(author=dict(login="github-actions[bot]"),
                        commit=dict(verification=dict(verified=self.signed)))
        if path.startswith("/contents/"):
            raw = self.trees[self.commits[path.split("=")[1]]["tree"]]
            return dict(type="file", size=len(raw), encoding="base64",
                        content=base64.b64encode(raw.encode()))
        if path.startswith("/git/commits/"):
            return {"tree": {"sha": "tree"}}
        with self.lock:
            if path == "/git/trees":
                key = f"tree{len(self.trees)}"
                self.trees[key] = data["tree"][0]["content"]
                return dict(sha=key)
            if path == "/git/commits":
                key = f"commit{len(self.commits)}"
                self.commits[key] = data
                return dict(sha=key)
            if path == "/git/refs":
                if self.head or method != "POST":
                    raise RuntimeError("Branch exists")
            elif path.startswith("/git/refs/heads/"):
                if (method != "PATCH" or data["force"] is not False
                        or self.commits[data["sha"]]["parents"] != [self.head]):
                    raise RuntimeError("Non-fast-forward")
            else:
                raise AssertionError(path)
            self.head = data["sha"]
            if self.lose:
                raise TimeoutError("Lost acknowledgment")
            return {"object": {"sha": self.head}}


class PoolTests(unittest.TestCase):
    def setUp(self):
        self.api = Ledger()

    def take(self, issue, limit=2):
        return reserve(self.api, "org/project", issue, issue+10, "base", (limit, END))

    def test_bounds(self):
        self.assertEqual(allowance(f"2:{END}", NOW), (2, END))
        for raw in ("", "1", f"0:{END}", f"101:{END}", f"1:{NOW}", f"1:{NOW+31*86400}"):
            with self.assertRaises(ValueError):
                allowance(raw, NOW)

    def test_history(self):
        self.take(1)
        with self.assertRaisesRegex(ValueError, "Already reserved"):
            self.take(1)
        with self.assertRaisesRegex(ValueError, "configuration"):
            self.take(2, 3)
        self.api.signed = False
        with self.assertRaisesRegex(ValueError, "Unsigned"):
            self.take(2)
        self.api.signed = True
        self.take(2)
        with self.assertRaisesRegex(ValueError, "exhausted"):
            self.take(3)

    def test_competing_creations_and_last_slot(self):
        for pair in [(1, 2), (3, 4)]:
            self.api.race = Barrier(2)
            with ThreadPoolExecutor(2) as workers:
                futures = [workers.submit(self.take, i) for i in pair]
                self.assertEqual(sum(f.exception() is None for f in futures), 1)
                self.assertEqual(sum(isinstance(f.exception(), RuntimeError) for f in futures), 1)
        self.api.race = None
        with self.assertRaisesRegex(ValueError, "exhausted"):
            self.take(5)

    def test_lost_response(self):
        self.api.lose = True
        with self.assertRaises(TimeoutError):
            self.take(1)
        with self.assertRaisesRegex(ValueError, "Already reserved"):
            self.take(1)

    def test_full_handoff(self):
        task = Service()
        intake(task, "org/project", "org", "issues", 11)
        def api(path, method="GET", **data):
            if ("planning-budget" in path or path.startswith("/commits/commit0")
                    or (path == "/git/refs" and "planning-budget" in data["ref"])
                    or path == "/git/commits/base"
                    or (path == "/git/trees" and "planning-budget" in data["tree"][0]["path"])
                    or (path == "/git/commits" and "planning slot" in data["message"])):
                return self.api(path, method, **data)
            return task(path, method, **data)
        env = dict(ISSUE_NUMBER="11", GITHUB_REPOSITORY="org/project", GITHUB_SHA="base",
                   GITHUB_REF="refs/heads/main", GITHUB_EVENT_NAME="issues", GITHUB_RUN_ID="101",
                   GITHUB_ACTOR="org", GITHUB_TRIGGERING_ACTOR="org", GITHUB_RUN_ATTEMPT="1")
        def call(mode="claim", now=NOW, **extra):
            with TemporaryDirectory() as tmp:
                event = Path(tmp) / "event.json"
                event.write_text(json.dumps(dict(action="labeled", label=dict(name="autonomous"),
                    sender=dict(login="org"), issue={**task.issue, "title": "Intake"})))
                env["GITHUB_EVENT_PATH"] = str(event)
                return process(api, Path(tmp), {**env, **extra}, mode, now)
        with self.assertRaises(ValueError):
            call()
        env["PLAN_BUDGET"] = f"1:{END}"
        with self.assertRaises(ValueError):
            call(PLAN_GRANT=f"11:{END}")
        with self.assertRaises(ValueError):
            call(GITHUB_ACTOR="stranger")
        task.issue["title"] = "Replaced"
        with self.assertRaisesRegex(ValueError, "issue content changed"):
            call()
        task.issue["title"] = "Intake"
        self.assertIsNone(self.api.head)
        claim = call()
        self.assertEqual(claim["deadline"], END)
        self.assertIsNotNone(self.api.head)
        with self.assertRaises(ValueError):
            call()
        call("finish", END+1, CLAIM=claim["claim"], ANSWER=answer(item(1), item(2)))
        self.assertEqual(len(task.comments), 1)
        self.assertIn("Execution is paused", task.comments[0])
