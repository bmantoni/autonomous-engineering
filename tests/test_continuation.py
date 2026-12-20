import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from autonomous import TaskStore
from autonomous import continuation as c

COUNTS = """def milestone_counts(statuses):
    return statuses.count('VERIFIED'), len(statuses)
"""
LABEL = """def progress_label(verified, total):
    pct = verified * 100 // total if total else 0
    return f'{verified}/{total} verified ({pct}%)'
"""


def local(harness, data):
    # Trusted fixtures only. Production candidates run in a fresh offline container.
    return subprocess.check_output([sys.executable, "-I", "-S", "-B", "-c", harness],
                                   input=json.dumps(data), text=True, timeout=10)


class ContinuationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.task = self.reopen()
        self.task.create(requirements="Report\n\nBody", branch=c.BRANCH,
                         criteria=["Counts", "Label"], next_action="Open PR")
        self.task.apply(1, "attach_pr", pr=c.PR, next_action="Plan")

    def reopen(self):
        return TaskStore(self.root, c.REPO, c.ISSUE)

    def first(self):
        self.assertTrue(c.claim(self.task, 1, 71))
        c.finish(self.task, 1, 71, COUNTS)

    def test_two_slots_one_run(self):
        self.first()
        fresh = self.reopen()
        self.assertTrue(c.claim(fresh, 2, 71))
        state = c.finish(fresh, 2, 71, LABEL)
        self.assertEqual(state["status"], "READY_FOR_REVIEW")
        self.assertEqual([m["status"] for m in state["milestones"]], ["VERIFIED"] * 2)
        self.assertFalse(c.claim(fresh, 1, 72))
        self.assertFalse(c.claim(fresh, 2, 72))

    def test_resume_in_new_process(self):
        self.first()
        code = """from autonomous import TaskStore
from autonomous import continuation as c
import sys
t = TaskStore(sys.argv[1], c.REPO, c.ISSUE)
assert not c.claim(t, 1, 72)
assert c.claim(t, 2, 72)
"""
        subprocess.run([sys.executable, "-c", code, str(self.root)], check=True, timeout=12)
        c.finish(self.task, 2, 72, LABEL)
        events = json.loads(self.task.path.read_bytes())["events"]
        self.assertEqual([e["data"]["milestone"] for e in events if e["action"] == "begin"], [1, 2])

    def test_no_retry_after_uncertain_invocation(self):
        c.claim(self.task, 1, 71)
        self.assertFalse(c.claim(self.reopen(), 1, 72))
        self.assertFalse(c.claim(self.reopen(), 2, 72))
        with self.assertRaises(ValueError):
            c.finish(self.task, 1, 72, COUNTS)

    def test_no_skip(self):
        with self.assertRaises(ValueError):
            c.claim(self.task, 2, 71)
        with self.assertRaises(ValueError):
            c.claim(self.task, 3, 71)

    def test_round_trip_from_branch_files(self):
        original = self.task.path.read_bytes()
        self.first()
        api = Mock(side_effect=[{"tree": {"sha": "tree"}}, {"sha": "next"},
                                {"sha": "commit"}, {}])
        c.save(api, self.root, self.task, "claim", 1, 71, COUNTS)
        self.assertFalse(api.call_args.kwargs["force"])
        self.assertEqual(api.call_args_list[2].kwargs["parents"], ["claim"])
        files = {f["path"]: f["content"].encode()
                 for f in api.call_args_list[1].kwargs["tree"]}
        self.assertEqual(len(files), 3)
        self.assertEqual(files[c.PLAN[1][0]], COUNTS.encode())

        def git(command, *args):
            if command == "merge-base":
                return b""
            if command == "diff":
                return "\n".join(files).encode()
            ref, path = args[0].split(":", 1)
            return original if ref == c.BASE else files[path]

        def read(path):
            if path.startswith("/git/ref/"):
                return {"object": {"sha": "commit"}}
            if path.startswith("/pulls/"):
                return dict(state="open", draft=True, base=dict(ref="main"),
                            head=dict(sha="commit", ref=c.BRANCH, repo=dict(full_name=c.REPO)))
            return dict(state="open", title="Report", body="Body")

        with patch.object(c, "git", git):
            restored, head = c.load_task(read, self.root / "fresh")
            self.assertEqual(head, "commit")
            self.assertTrue(c.claim(restored, 2, 72))
            files[c.PLAN[1][0]] += b"# edited"
            with self.assertRaisesRegex(ValueError, "Prior source changed"):
                c.load_task(read, self.root / "edited")

    def test_first_failure(self):
        c.claim(self.task, 1, 71)
        state = c.finish(self.task, 1, 71, None)
        self.assertEqual(state["status"], "BLOCKED")
        self.assertFalse(c.claim(self.reopen(), 2, 71))
        self.assertIn("runs/71", state["pending"])

    def test_only_known_unbilled_checkpoint_can_resume(self):
        c.claim(self.task, 1, 49193412599)
        c.finish(self.task, 1, 49193412599, None)
        self.assertFalse(c.claim(self.task, 1, 72, "unrelated"))
        self.assertTrue(c.claim(self.task, 1, 72, c.UNBILLED_HEAD))
        self.assertFalse(c.claim(self.task, 1, 73, "claimed"))
        c.finish(self.task, 1, 72, COUNTS)
        self.assertTrue(c.claim(self.task, 2, 72))

    def test_second_failure_preserves_first(self):
        self.first()
        c.claim(self.task, 2, 71)
        state = c.finish(self.task, 2, 71, None)
        self.assertEqual(state["status"], "BLOCKED")
        self.assertEqual(state["milestones"][0]["status"], "VERIFIED")

    def test_stop_conditions(self):
        self.first()
        for action in ("exhaust", "block", "cancel"):
            state = self.task.apply(self.task.load()["revision"], action,
                                    reason="Stop", next_action="Review")
            self.assertFalse(c.claim(self.task, 2, 71))
            if action != "cancel":
                self.task.apply(state["revision"], "resume", reason="Test", next_action="Proceed")

    def test_behavior(self):
        c.validate(1, COUNTS, None, local)
        c.validate(2, COUNTS, LABEL, local)
        with self.assertRaises(ValueError):
            c.validate(1, COUNTS.replace("VERIFIED", "TESTED"), None, local)
        with self.assertRaises(ValueError):
            c.validate(2, COUNTS, LABEL.replace("100", "99"), local)

    @unittest.skipUnless(os.getenv("TEST_CONTAINER") == "1", "requires Docker")
    def test_container(self):
        c.validate(1, COUNTS, None)
        c.validate(2, COUNTS, LABEL)
        with self.assertRaises(ValueError):
            c.validate(2, COUNTS, LABEL.replace("100", "99"))
