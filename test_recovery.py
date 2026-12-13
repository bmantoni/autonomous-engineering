import base64
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import recovery as r


class RecoveryTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.event = Path(tmp.name) / "event"
        self.output = Path(tmp.name) / "output"
        self.body = "# Recovery fixture for issue 5\nPLANNED."
        self.comment = dict(id=15, issue_url=f"https://api.github.com/repos/{r.REPO}/issues/6",
                            user=dict(login=r.OWNER, type="User"), body="multiply it by itself",
                            updated_at="a", created_at="a")
        self.pr = dict(state="open", base=dict(ref="main"),
                       head=dict(ref=r.BRANCH, sha="head", repo=dict(full_name=r.REPO)))
        self.signed = True
        self.posts = []
        self.run_id = 0
        mock = patch.object(r, "api", self.api)
        mock.start()
        self.addCleanup(mock.stop)
        self.step("start")

    def api(self, path, method="GET", **data):
        if path == "pulls/6":
            return self.pr
        if path == "issues/6/comments":
            self.posts.append(data["body"])
            return {"id": 10 * len(self.posts)}
        if path == "commits/head":
            run = r.parse(self.body)["run"]
            return dict(author=dict(login="github-actions[bot]"),
                        commit=dict(verification=dict(verified=self.signed),
                                    message=f"Checkpoint #5: {r.WAIT} (run {run})"))
        if path == f"issues/comments/{self.comment['id']}":
            return self.comment
        if method == "PUT":
            self.assertEqual(data["sha"], "sha")
            self.body = base64.b64decode(data["content"]).decode()
            return {}
        return dict(sha="sha", content=base64.b64encode(self.body.encode()).decode())

    def step(self, mode, **kwargs):
        if mode != "finish":
            self.run_id += 1
        self.event.write_text(json.dumps(dict(issue=dict(number=6, pull_request={"url": "x"}),
                                              comment=self.comment)))
        env = dict(MODE=mode, GITHUB_RUN_ID=str(self.run_id), GITHUB_EVENT_PATH=str(self.event),
                   GITHUB_OUTPUT=str(self.output), COMMENT_ID="15", OUTCOME="success",
                   ANSWER='{"choice":"square"}')
        with patch.dict(os.environ, {**env, **kwargs}):
            r.main()

    def test_separate_runs(self):
        self.step("capture")
        self.step("claim")
        self.assertIn(self.comment["body"], self.output.read_text())
        self.step("finish")
        self.assertEqual(r.parse(self.body)["result"], 1434288384)
        self.step("capture")
        with self.assertRaises(ValueError):
            self.step("claim")

    def test_ambiguous(self):
        self.comment["body"] = "maybe"
        self.step("capture")
        self.step("claim")
        self.step("finish", ANSWER='{"choice":"clarify"}')
        self.step("capture")
        self.assertEqual(r.parse(self.body)["status"], r.WAIT)
        self.assertEqual(len(self.posts), 2)

    def test_failure(self):
        self.step("capture")
        self.step("claim")
        self.step("finish", OUTCOME="failure")
        self.assertEqual(r.parse(self.body)["status"], "BLOCKED")

    def test_invalid_response(self):
        for raw in ["", "square", '{"choice":"square","run":"other"}', "null"]:
            self.assertEqual(r.decide(raw), "clarify")

    def test_rejected_comments(self):
        for change in [dict(id=1), dict(updated_at="b"), dict(issue_url="elsewhere"),
                       dict(user=dict(login="other", type="User")), dict(body=" ")]:
            with patch.dict(self.comment, change):
                self.step("capture")
                self.assertEqual(r.parse(self.body)["status"], r.WAIT)

    def test_wrong_approval(self):
        self.step("capture")
        with self.assertRaises(ValueError):
            self.step("claim", COMMENT_ID="22")
        self.assertFalse(self.output.exists())

    def test_edited_reply(self):
        self.step("capture")
        self.comment["body"] = "double"
        with self.assertRaises(ValueError):
            self.step("claim")

    def test_double(self):
        self.comment["body"] = "twice that"
        self.step("capture")
        self.step("claim")
        self.step("finish", ANSWER='{"choice":"double"}')
        self.assertEqual(r.parse(self.body)["result"], 75744)

    def test_fork(self):
        self.pr["head"]["repo"]["full_name"] = "other/fork"
        with self.assertRaises(ValueError):
            self.step("capture")

    def test_changed_input(self):
        with self.assertRaises(ValueError):
            r.parse(self.body.replace("37872", "1"))

    def arm(self, approve="true"):
        self.step("capture")
        self.step("claim")
        self.step("finish")
        self.output.unlink()
        self.step("arm", APPROVED=approve, GITHUB_EVENT_NAME="workflow_dispatch")
        self.comment.update(id=35, body="twice that please")

    def test_auto_once(self):
        self.arm()
        self.step("capture")
        self.assertIn("claimed=35", self.output.read_text())
        self.step("finish", COMMENT_ID="35", ANSWER='{"choice":"double"}')
        self.output.unlink()
        self.step("capture")
        self.comment.update(id=36)
        self.step("capture")
        self.assertFalse(self.output.exists())
        self.assertEqual(r.parse(self.body)["processed"], [15, 35])

    def test_auto_clarification_is_unfunded(self):
        self.arm()
        self.step("capture")
        self.step("finish", COMMENT_ID="35", ANSWER='{"choice":"clarify"}')
        self.output.unlink()
        self.comment.update(id=55)
        self.step("capture")
        self.assertEqual(r.parse(self.body)["status"], "PENDING_APPROVAL")
        self.assertFalse(self.output.exists())

    def test_no_approval(self):
        with self.assertRaises(ValueError):
            self.arm("false")

    def test_expiry(self):
        self.arm()
        with patch("recovery.time.time", return_value=r.parse(self.body)["approval"]["expires"]):
            self.step("capture")
        self.assertFalse(self.output.exists())
        self.assertEqual(r.parse(self.body)["status"], "PENDING_APPROVAL")

    def test_disarm(self):
        self.arm()
        self.step("disarm")
        self.step("capture")
        self.assertFalse(self.output.exists())

    def test_unsigned(self):
        self.arm()
        self.signed = False
        with self.assertRaises(ValueError):
            self.step("capture")
        self.assertFalse(self.output.exists())

    def test_unauthorized_does_not_consume(self):
        self.arm()
        self.comment["user"]["login"] = "other"
        self.step("capture")
        self.assertIn("approval", r.parse(self.body))
        self.assertFalse(self.output.exists())
