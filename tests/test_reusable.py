"""Run the reviewed workflow entry point against simulated caller endpoints."""
import unittest
from pathlib import Path
from unittest.mock import patch

import yaml

from tests.test_intake import Remote


class Caller(Remote):
    def __init__(self):
        super().__init__()
        self.comments = []
        self.lost = False

    def __call__(self, path, method="GET", **data):
        if path == "/issues/18/comments?per_page=100&page=1":
            return self.comments
        if path == "/issues/18/comments" and method == "POST":
            self.comments.append(dict(user=dict(login="github-actions[bot]"), **data))
            if self.lost:
                raise TimeoutError("Lost comment response")
            return self.comments[-1]
        return super().__call__(path, method, **data)


class Reusable(unittest.TestCase):
    def setUp(self):
        self.api = Caller()
        self.job = yaml.safe_load(Path(".github/workflows/reusable-intake.yml").read_text())["jobs"]["intake"]
        self.scope = {"__name__": "fixture"}
        script = self.job["steps"][-1]["run"].splitlines()
        exec("\n".join(script[1:-1]), self.scope)

    def call(self, raw="11", actor="org", head="abc", event="workflow_dispatch", payload=None):
        with patch("subprocess.check_output", return_value=head):
            return self.scope["start"](self.api, "Org/Project", actor, raw, "abc", event, payload)

    def test_label_and_manual_recovery(self):
        payload = dict(action="labeled", label=dict(name="autonomous"), issue=dict(number=11))
        first = self.call(event="issues", payload=payload)
        head = self.api.head
        self.assertEqual(first, self.call(event="issues", payload=payload))
        self.api.issue["labels"] = []
        self.assertEqual(first, self.call())
        self.assertEqual(head, self.api.head)
        self.assertEqual(len(self.api.comments), 1)

    def test_label_authorization(self):
        payload = dict(action="labeled", label=dict(name="autonomous"), issue=dict(number=11))
        for change in [dict(action="opened"), dict(label=dict(name="other")), dict(issue=dict(number=12))]:
            with self.assertRaises(ValueError):
                self.call(event="issues", payload={**payload, **change})
        with self.assertRaises(ValueError):
            self.call(event="issues", actor="stranger", payload=payload)
        self.api.issue["labels"] = []
        with self.assertRaisesRegex(ValueError, "label removed"):
            self.call(event="issues", payload=payload)
        self.assertFalse(self.api.writes)

    def test_recovery_and_repeat(self):
        self.api.comments.append(dict(user=dict(login="someone"), body="<!-- intake-progress:org/project:11 -->"))
        self.api.lost = True
        with self.assertRaises(TimeoutError):
            self.call()
        head = self.api.head
        pid, tracker = self.call()
        self.assertEqual(pid, 18)
        self.assertIn(tracker, self.api.comments[-1]["body"])
        self.assertEqual(len(self.api.comments), 2)
        self.assertEqual(self.api.head, head)

    def test_refusal_before_writes(self):
        for options in [dict(raw="1;exit"), dict(raw="0"), dict(actor="other"), dict(head="wrong")]:
            with self.assertRaises(ValueError):
                self.call(**options)
        self.assertFalse(self.api.writes)

    def test_interface(self):
        caller = yaml.safe_load(Path("examples/engineering.yml").read_text())["jobs"]["intake"]
        triggers = yaml.load(Path("examples/engineering.yml").read_text(), Loader=yaml.BaseLoader)["on"]
        self.assertEqual(triggers["issues"]["types"], ["labeled"])
        self.assertIn("workflow_dispatch", triggers)
        self.assertIn("github.event.issue.number", caller["with"]["issue"])
        for gate in (caller["if"], self.job["if"]):
            self.assertIn("github.event.label.name == 'autonomous'", gate)
            self.assertIn("github.actor == github.repository_owner", gate)
        self.assertIn("github.event.issue.user.login == github.repository_owner", self.job["if"])
        self.assertIn("github.event.sender.login == github.repository_owner", self.job["if"])
        self.assertRegex(caller["uses"], r"/reusable-intake.yml@[a-f0-9]{40}$")
        self.assertNotIn("secrets", caller)
        self.assertEqual(caller["permissions"], self.job["permissions"])
        self.assertEqual(self.job["permissions"], {"contents": "write", "pull-requests": "write", "issues": "read"})
        self.assertIn("github.triggering_actor == github.repository_owner", self.job["if"])
        for step in self.job["steps"][:2]:
            self.assertRegex(step["uses"], r"^actions/checkout@[a-f0-9]{40}$")
            self.assertFalse(step["with"]["persist-credentials"])
        self.assertRegex(self.job["steps"][1]["with"]["ref"], r"^[a-f0-9]{40}$")
