import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from autonomous import TaskStore, cli_trial as trial


VIEWS = """def task_view(command, doc):
    if command == 'history':
        return dict(events=[dict(revision=i, at=e['at'], action=e['action'])
                            for i, e in enumerate(doc['events'], 1)])
    s = doc['state']
    return dict(repository=s['repository'], issue=s['issue'], revision=s['revision'],
                status=s['status'], next=s['next'], total=len(s['milestones']),
                verified=sum(m['status']=='VERIFIED' for m in s['milestones']))
"""
STRICT = """def validation_result(state, matches):
    if not matches:
        return dict(valid=False, error='Missing or stale progress.md')
    return dict(valid=True, repository=state['repository'], issue=state['issue'],
                revision=state['revision'], status=state['status'], next=state['next'],
                total=len(state['milestones']),
                verified=sum(m['status']=='VERIFIED' for m in state['milestones']))
"""


def fixture(files, tests):
    # Only trusted, fixed test fixtures use the local interpreter.
    with tempfile.TemporaryDirectory() as root:
        script = trial.HARNESS.replace("os.chdir('/tmp')", "")
        subprocess.run([sys.executable, "-B", "-c", script], cwd=root, text=True,
                       input=json.dumps([files, tests]), check=True, capture_output=True)


class Trial(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.root = Path(root.name)
        self.task = TaskStore(self.root, trial.REPO, trial.ISSUE)
        self.task.directory.mkdir(parents=True)
        path = self.task.path.relative_to(self.root).as_posix()
        self.task.path.write_bytes(trial.engine.git("show", f"{trial.BASE}:{path}"))

    def test_restart(self):
        self.assertFalse(trial.claim(self.task, 2, 12))
        self.assertFalse(trial.claim(self.task, 1, 12, "wrong"))
        self.assertTrue(trial.claim(self.task, 1, 12, trial.BASE))
        self.assertFalse(trial.claim(self.task, 1, 12, trial.BASE))
        trial.finish(self.task, 1, 12, VIEWS)
        fresh = TaskStore(self.root, trial.REPO, trial.ISSUE)
        self.assertFalse(trial.claim(fresh, 2, 13))
        self.assertTrue(trial.claim(fresh, 2, 12))
        state = trial.finish(fresh, 2, 12, STRICT)
        self.assertEqual(state["status"], "READY_FOR_REVIEW")
        self.assertFalse(trial.claim(fresh, 2, 12))

    def test_block(self):
        trial.claim(self.task, 1, 12, trial.BASE)
        self.assertEqual(trial.finish(self.task, 1, 12, None)["status"], "BLOCKED")
        self.assertFalse(trial.claim(self.task, 2, 12))

    def test_owner(self):
        reply = dict(user=dict(login="bmantoni"), body="Use strict", updated_at=1, created_at=1,
                     issue_url=f"https://api.github.com/repos/{trial.REPO}/issues/33")
        def api(path):
            if path.startswith("/commits/"):
                return dict(author=dict(login="github-actions[bot]"),
                            commit=dict(verification=dict(verified=True)))
            return reply
        trial.guard(api, self.task, trial.BASE, "inspect", 1)
        trial.guard(api, self.task, "new", "finish", 1)
        for change in (dict(body="No"), dict(updated_at=2), dict(user=dict(login="other"))):
            with self.assertRaises(ValueError):
                trial.guard(lambda path: {**reply, **change}, self.task, trial.BASE, "inspect", 1)

    def test_acceptance(self):
        runner = trial.container if os.getenv("TEST_CONTAINER") == "1" else fixture
        trial.validate(1, VIEWS, None, runner)
        trial.validate(2, VIEWS, STRICT, runner)
        with self.assertRaises(subprocess.CalledProcessError):
            trial.validate(1, VIEWS.replace("VERIFIED", "OTHER"), None, runner)
        with self.assertRaises(subprocess.CalledProcessError):
            trial.validate(2, VIEWS, STRICT.replace("not matches", "False"), runner)
