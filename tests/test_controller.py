import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from autonomous import Conflict, TaskStore
from autonomous.store import _lock, _replace


class ControllerTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = tmp.name
        self.task = TaskStore(self.root, "Org/Repo", 42)
        self.args = dict(requirements="Add export", criteria=["CSV", "Unicode"],
                         branch="task/42", next_action="Plan")
        self.state = self.task.create(**self.args)

    def step(self, action, **kwargs):
        self.state = self.task.apply(self.state["revision"], action, next_action="Continue",
                                     **kwargs)
        self.assertEqual(self.task.load(), self.state)

    def begin(self):
        self.step("plan", title="Writer", criterion=1)
        self.step("plan", title="Encoding", criterion=2)
        self.step("begin", milestone=1)

    def verify(self):
        self.step("implement", evidence="commit abc")
        self.step("test", evidence="test_export passed")
        self.step("verify", evidence="checked output fixture")

    def test_complete(self):
        self.step("attach_pr", pr=99)
        self.begin()
        self.verify()
        with self.assertRaises(ValueError):
            self.step("review")
        self.step("begin", milestone=2)
        self.verify()
        self.step("review")
        self.assertEqual(self.state["status"], "READY_FOR_REVIEW")
        with self.assertRaises(ValueError):
            self.step("cancel", reason="late")
        self.assertIn("checked output fixture", self.task.tracker.read_text(encoding="utf8"))

    def test_partial_plan(self):
        self.step("plan", title="Writer", criterion=1)
        with self.assertRaises(ValueError):
            self.step("begin", milestone=1)

    def test_failure_and_retry(self):
        self.begin()
        self.step("implement", evidence="patch")
        self.step("fail", evidence="wrong delimiter")
        self.assertEqual(self.state["status"], "IMPLEMENTING")
        self.verify()
        self.assertEqual(self.state["milestones"][0]["evidence"][1]["detail"], "wrong delimiter")

    def test_illegal_shortcuts_leave_disk_unchanged(self):
        self.begin()
        before = self.task.path.read_bytes()
        for action, data in [("verify", dict(evidence="premature")), ("review", {}),
                             ("begin", dict(milestone=2)), ("implement", dict(evidence=" ")),
                             ("test", dict(evidence="early")), ("resume", dict(reason="early"))]:
            with self.assertRaises(ValueError):
                self.step(action, **data)
        self.assertEqual(before, self.task.path.read_bytes())

    def test_pause_reply_replay(self):
        self.begin()
        self.step("implement", evidence="patch")
        self.step("ask", reason="Delimiter?")
        with self.assertRaises(ValueError):
            self.step("resume", reason="skip")
        self.step("answer", comment=17, decision="comma")
        self.assertEqual(self.state["status"], "VALIDATING")
        self.step("ask", reason="Header?")
        with self.assertRaises(ValueError):
            self.step("answer", comment=17, decision="yes")
        self.assertEqual(self.task.load()["processed"], [17])

    def test_suspension_and_cancel(self):
        for reason in ("block", "exhaust"):
            self.step(reason, reason="wait")
            self.step("resume", reason="cleared")
            self.assertEqual(self.state["status"], "PLANNING")
        self.step("cancel", reason="owner")
        with self.assertRaises(ValueError):
            self.step("resume", reason="late")

    def test_isolation(self):
        for repo, issue in [("org/repo", 43), ("org/other", 42), ("other/repo", 42)]:
            other = TaskStore(self.root, repo, issue)
            other.create(**self.args)
            other.path.write_bytes(self.task.path.read_bytes())
            with self.assertRaisesRegex(ValueError, "Wrong task"):
                other.load()
        with self.assertRaises(Conflict):
            TaskStore(self.root, "org/repo", 42).create(**self.args)

    def test_invalid_identity(self):
        for repo, issue in [("../repo", 2), ("org/..", 1), ("org/x", True),
                            ("org/x", 0), ("org/x/y", 4), ("org/repo.", 1)]:
            with self.assertRaises(ValueError):
                TaskStore(self.root, repo, issue)

    def test_stale_writer(self):
        self.step("ask", reason="What next?")
        with self.assertRaises(Conflict):
            self.task.apply(1, "cancel", next_action="stop", reason="stale")

    def child(self, command):
        code = ("from autonomous import TaskStore, Conflict\n"
                "import sys\nt = TaskStore(sys.argv[1], 'org/repo', 42)\n" + command)
        return subprocess.check_output([sys.executable, "-c", code, self.root],
                                       text=True, cwd=Path(__file__).resolve().parents[1], timeout=15).strip()

    def test_cross_process_lock_and_restart(self):
        with _lock(self.task.directory):
            result = self.child("try: t.apply(1, 'cancel', next_action='stop', reason='race')"
                                "\nexcept Conflict: print('busy')")
            self.assertEqual(result, "busy")
            TaskStore(self.root, "org/repo", 43).create(**self.args)
        self.assertEqual(self.child("print(t.load()['revision'])"), "1")

    def test_interrupted_tracker(self):
        def interrupted(path, content):
            if path == self.task.tracker:
                raise OSError("simulated interruption")
            _replace(path, content)

        with patch("autonomous.store._replace", interrupted), self.assertRaises(OSError):
            self.step("ask", reason="Which format?")
        self.assertEqual(self.child("print(t.load()['pending'])"), "Which format?")
        self.assertIn("Which format?", self.task.tracker.read_text(encoding="utf8"))

    def test_corruption(self):
        original = self.task.path.read_text(encoding="utf8")
        for field, value in [("state", {}), ("version", 2), ("events", [])]:
            doc = json.loads(original)
            doc[field] = value
            self.task.path.write_text(json.dumps(doc), encoding="utf8")
            with self.assertRaises(ValueError):
                self.task.load()
        self.task.path.write_text("{", encoding="utf8")
        with self.assertRaises(ValueError):
            self.task.load()
