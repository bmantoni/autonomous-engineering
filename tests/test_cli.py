"""Black-box acceptance checks. Each command starts a fresh interpreter."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from autonomous import TaskStore


class Views(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.task = TaskStore(self.root, "sample/project", 42)
        self.task.create(requirements="Report", criteria=["Show progress"],
                         branch="task/42", next_action="Plan")

    def cli(self, command, code=0, issue=42, human=False, extra=()):
        args = [sys.executable, "-B", "-m", "autonomous", command, "--issue", str(issue), *extra]
        if not human:
            args.append("--json")
        result = subprocess.run(args, cwd=self.root, capture_output=True, text=True,
                                env={**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[1])},
                                timeout=8)
        self.assertEqual(result.returncode, code, result.stderr + result.stdout)
        return result.stdout + result.stderr if human else json.loads(result.stdout)

    def complete(self):
        self.task.apply(1, "plan", title="Report", criterion=1, next_action="Begin")
        self.task.apply(2, "begin", milestone=1, next_action="Write")
        for rev, action in enumerate(("implement", "test", "verify"), 3):
            self.task.apply(rev, action, evidence="Fixture", next_action="Review")

    def test_status(self):
        self.assertEqual(self.cli("status"), dict(repository="sample/project", issue=42,
                         status="PLANNING", revision=1, verified=0, total=0, next="Plan"))
        self.complete()
        self.assertIn("1/1 verified", self.cli("status", human=True))
        self.assertEqual(self.cli("status")["revision"], 6)

    def test_history(self):
        self.complete()
        self.task.tracker.unlink()
        events = self.cli("history")["events"]
        self.assertEqual(events, [dict(revision=i, action=e["action"], at=e["at"])
                                  for i, e in enumerate(self.task.inspect()["events"], 1)])
        self.assertIn("verify", self.cli("history", human=True))
        self.assertEqual(self.cli("status")["verified"], 1)
        self.assertFalse(self.task.tracker.exists())

    def test_selection(self):
        self.assertIn("error", self.cli("status", 3, issue=99))
        self.assertIn("positive", self.cli("status", 2, issue=0, human=True))
        self.assertEqual(self.cli("status", extra=("--repository", "sample/project"))["issue"], 42)


class Strict(Views):
    def test_valid(self):
        self.complete()
        self.assertEqual(self.cli("validate"), {**self.cli("status"), "valid": True})
        self.assertIn("Valid", self.cli("validate", human=True))

    def test_tracker(self):
        for data in (b"stale", b"\xff", None):
            if data is None:
                self.task.tracker.unlink()
            else:
                self.task.tracker.write_bytes(data)
            self.assertEqual(self.cli("validate", 1), {"valid": False, "error": "Missing or stale progress.md"})
            self.assertIn("progress.md", self.cli("validate", 1, human=True))
            self.assertEqual(self.task.tracker.read_bytes() if data else None, data)

    def test_state(self):
        doc = self.task.inspect()
        doc["state"]["revision"] = 100
        for content in (json.dumps(doc), "{"):
            self.task.path.write_text(content, encoding="utf-8")
            for cmd in ("validate", "status", "history"):
                self.assertIn("error", self.cli(cmd, 1))
