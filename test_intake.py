import base64
import json
import unittest
from unittest.mock import patch

from autonomous.intake import intake


class Remote:
    """In-memory Git and PR endpoints. Lose a response after a successful write."""

    def __init__(self):
        self.issue = dict(number=11, user=dict(login="Org", type="User"), title="Intake", state="open",
                          labels=[{"name": "autonomous"}],
                          html_url="https://github.com/org/project/issues/11",
                          body="A request\r\n## Acceptance criteria\r\n- [ ] First\r\n"
                               "- [ ] Second\r\n## Notes\r\n- [ ] Ignore")
        self.head = None
        self.pull = None
        self.trees = {}
        self.commits = {"base": "original"}
        self.writes = []
        self.interrupt = None

    def __call__(self, path, method="GET", **data):
        if method == "GET":
            if path == "/issues/11":
                return self.issue
            if path == "/git/ref/heads/main":
                return {"object": {"sha": "base"}}
            if path == "/git/ref/heads/task/issue-11":
                return {"object": {"sha": self.head}} if self.head else None
            if path == "/pulls?state=all&head=org:task/issue-11&per_page=100":
                return [self.pull] if self.pull else []
            if path.startswith("/git/commits/"):
                return {"tree": {"sha": self.commits[path.split("/")[-1]]}}
            if path.startswith("/contents/"):
                name, sha = path[len("/contents/"):].split("?ref=")
                raw = self.trees[self.commits[sha]][name]
                return dict(type="file", encoding="base64", content=base64.b64encode(raw.encode()))
            raise AssertionError(path)
        self.writes.append(path)
        result = {}
        if path == "/git/trees":
            assert data["base_tree"] == self.commits[self.head or "base"]
            key = f"tree{len(self.trees)}"
            self.trees[key] = {item["path"]: item["content"] for item in data["tree"]}
            result = dict(sha=key)
        elif path == "/git/commits":
            assert data["parents"] == [self.head or "base"]
            key = f"commit{len(self.commits)}"
            self.commits[key] = data["tree"]
            result = dict(sha=key)
        elif path == "/git/refs":
            assert not self.head and data["ref"] == "refs/heads/task/issue-11"
            self.head = data["sha"]
        elif path == "/pulls":
            assert self.head and not self.pull
            self.pull = result = dict(number=18, state="open", draft=data["draft"],
                                      base=dict(ref=data["base"]), body=data["body"],
                                      head=dict(ref=data["head"], sha=self.head,
                                                repo=dict(full_name="org/project")))
        elif path == "/git/refs/heads/task/issue-11":
            assert method == "PATCH" and data["force"] is False
            self.head = self.pull["head"]["sha"] = data["sha"]
        else:
            raise AssertionError(path)
        if path == self.interrupt:
            self.interrupt = None
            raise TimeoutError("Lost response")
        return result


class IntakeTests(unittest.TestCase):
    def setUp(self):
        self.api = Remote()

    def run_task(self, actor="org", event="issues"):
        return intake(self.api, "Org/Project", actor, event, 11)

    def test_checkpoint_and_replay(self):
        pid, tracker = self.run_task()
        self.assertEqual(pid, 18)
        files = self.api.trees[self.api.commits[self.api.head]]
        path = tracker.split("task/issue-11/")[1]
        self.assertIn("PR 18", files[path])
        state = json.loads(files[path.replace("progress.md", "state.json")])["state"]
        self.assertEqual(state["criteria"], ["First", "Second"])
        before = list(self.api.writes)
        self.assertEqual(self.run_task(), (pid, tracker))
        self.assertEqual(before, self.api.writes)

    def test_lost_responses(self):
        for path in ["/git/refs", "/pulls", "/git/refs/heads/task/issue-11"]:
            with self.subTest(path=path):
                self.api = Remote()
                self.api.interrupt = path
                with self.assertRaises(TimeoutError):
                    self.run_task()
                self.assertEqual(self.run_task()[0], 18)
                for write in ("/git/refs", "/pulls", "/git/refs/heads/task/issue-11"):
                    self.assertEqual(self.api.writes.count(write), 1)

    def test_public_issue_cannot_be_adopted_even_by_owner(self):
        for user in (None, dict(login="visitor", type="User"), dict(login="org", type="Bot")):
            self.api.issue["user"] = user
            for event in ("issues", "workflow_dispatch"):
                with self.assertRaisesRegex(ValueError, "owner-authored"):
                    intake(self.api, "org/project", "org", event, 11)
        self.assertFalse(self.api.writes)

    def test_ineligible(self):
        for update in [dict(state="closed"), dict(locked=True), dict(pull_request={}),
                       dict(labels=[]), dict(body="no criteria"), dict(number=17),
                       dict(html_url="https://github.com/other/project/issues/11")]:
            with self.subTest(update=update), patch.dict(self.api.issue, update):
                with self.assertRaises(ValueError):
                    self.run_task()
        with self.assertRaises(ValueError):
            self.run_task(actor="outsider")
        with self.assertRaises(ValueError):
            self.run_task(event="issue_comment")
        self.assertFalse(self.api.writes)

    def test_manual_intake(self):
        self.api.issue["labels"] = []
        self.assertEqual(self.run_task(event="workflow_dispatch")[0], 18)

    def test_conflicts(self):
        self.run_task()
        self.api.writes.clear()
        for change in [dict(state="closed"), dict(draft=False), dict(body="wrong")]:
            with patch.dict(self.api.pull, change), self.assertRaises(ValueError):
                self.run_task()
        self.api.issue["title"] = "changed"
        with self.assertRaises(ValueError):
            self.run_task()
        self.assertFalse(self.api.writes)
