import base64
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from autonomous import TaskStore
from autonomous import worker as w


GOOD = """def format_elapsed(seconds):
    if type(seconds) is not int:
        raise TypeError()
    if seconds < 0:
        raise ValueError()
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return f'{hours}:{minutes:02d}:{seconds:02d}'
"""
BAD = "def format_elapsed(seconds): return '0:00:00'"
REPORT = dict(file=w.TARGET, summary="formatter", test_command="python -B", status="tested")


def pack(source=GOOD, path=w.TARGET):
    return base64.b64encode(json.dumps(dict(source=source, path=path)).encode()).decode()


class WorkerTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.task = TaskStore(self.root, w.REPO, w.ISSUE)
        self.task.create(requirements="Title\n\nBody", branch=w.BRANCH, criteria=["format"],
                         next_action="Open PR")
        self.task.apply(1, "attach_pr", pr=w.PR, next_action="Plan")

    def test_candidate(self):
        self.assertEqual(w.candidate(pack(), json.dumps(REPORT)), GOOD)

    def test_path_policy(self):
        for path in ["../elapsed.py", ".github/workflows/x.yml", "autonomous/controller.py"]:
            with self.assertRaises(ValueError):
                w.candidate(pack(path=path), json.dumps(REPORT))

    def test_report_policy(self):
        for update in [dict(status="blocked"), dict(verified=True), dict(file="x"),
                       dict(test_command=""), dict(summary="")]:
            with self.assertRaises(ValueError):
                w.candidate(pack(), json.dumps({**REPORT, **update}))

    def test_source_policy(self):
        for source in ["import sys\n" + GOOD, "@unexpected\n" + GOOD,
                       GOOD + "print('oops')", GOOD.replace("(seconds):", "(seconds=run()):"),
                       GOOD + " " * 8300]:
            with self.assertRaises(ValueError):
                w.candidate(pack(source), json.dumps(REPORT))

    def test_independent_oracle(self):
        # Execute only fixed, trusted test fixtures locally.
        for source in (GOOD, BAD):
            output = subprocess.check_output(
                [sys.executable, "-I", "-S", "-B", "-c", w.HARNESS],
                input=json.dumps([source, w.CHECKS]), text=True, timeout=10)
            if source == GOOD:
                w.verify_answers(output)
            else:
                with self.assertRaises(ValueError):
                    w.verify_answers(output)

    @unittest.skipUnless(os.getenv("TEST_CONTAINER") == "1", "requires Docker")
    def test_container(self):
        w.check(GOOD)
        with self.assertRaises(ValueError):
            w.check(BAD)

    def publish(self, source):
        api = Mock(side_effect=[{"tree": {"sha": "tree"}}, {"sha": "next"},
                                {"sha": "commit"}, {}])
        w.publish(api, self.root, self.task, "42", source)
        self.assertIs(api.call_args.kwargs["force"], False)
        self.assertEqual(api.call_args_list[2].kwargs["parents"], [w.BASE])
        return {row["path"] for row in api.call_args_list[1].kwargs["tree"]}

    def test_failed_check_publishes_evidence_only(self):
        paths = self.publish(None)
        self.assertNotIn(w.TARGET, paths)
        self.assertEqual(len(paths), 2)
        state = self.task.load()
        self.assertEqual(state["status"], "BLOCKED")
        self.assertNotEqual(state["milestones"][0]["status"], "VERIFIED")

    def test_passing_check(self):
        paths = self.publish(GOOD)
        self.assertEqual(len(paths), 3)
        self.assertIn(w.TARGET, paths)
        self.assertEqual(self.task.load()["status"], "READY_FOR_REVIEW")
        self.assertIn("actions/runs/42", self.task.tracker.read_text(encoding="utf-8"))

    def test_stale_branch(self):
        api = Mock(return_value={"object": {"sha": "newer"}})
        with self.assertRaises(ValueError):
            w.fetch(api, self.root)
        self.assertEqual(api.call_count, 1)

    def test_preflight(self):
        pr = dict(state="open", draft=True, base=dict(ref="main"),
                  head=dict(sha=w.BASE, ref=w.BRANCH, repo=dict(full_name=w.REPO)))
        checkpoint = base64.b64encode(self.task.path.read_bytes())
        for title in ("Title", "Changed"):
            api = Mock(side_effect=[{"object": {"sha": w.BASE}}, pr,
                                    {"content": checkpoint}, {"state": "open", "title": title,
                                                              "body": "Body"}])
            if title == "Title":
                self.assertEqual(w.fetch(api, self.root / title).load()["pr"], w.PR)
            else:
                with self.assertRaises(ValueError):
                    w.fetch(api, self.root / title)
