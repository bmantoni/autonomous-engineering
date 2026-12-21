"""Policy comparison at the draft publication boundary."""
import base64
import hashlib
import json
import unittest

from autonomous.policy_revision import current_policy, check_main


class Continuity(unittest.TestCase):
    def setUp(self):
        self.old, self.new = "a"*40, "b"*40
        self.status = "ahead"
        self.live = self.new
        self.policy = dict(editable=["app.py"], checks=[dict(name="test", script="test.py")])
        self.files = {".engineering/verification.json": json.dumps(self.policy),
                      ".engineering/test.py": "import helper",
                      ".engineering/helper.py": "assert True",
                      ".engineering/ae.json": "old"}
        self.updated = self.files.copy()
        self.blobs = {}

    def api(self, path):
        if path == "/git/ref/heads/main":
            return {"object": {"sha": self.live}}
        if path == f"/compare/{self.old}...{self.new}?per_page=1":
            return {"status": self.status}
        if path.startswith("/git/blobs/"):
            raw = self.blobs[path.split("/")[-1]]
            return dict(size=len(raw), encoding="base64", content=base64.b64encode(raw).decode())
        self.assertIn(path, [f"/git/trees/{r}?recursive=1" for r in (self.old, self.new)])
        tree = []
        for name, text in (self.files if self.old in path else self.updated).items():
            raw = text.encode()
            sha = hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest()
            self.blobs[sha] = raw
            tree.append(dict(path=name, mode="100644", type="blob", size=len(raw), sha=sha))
        return dict(truncated=False, tree=tree)

    def test_adoption_adds_history_without_changing_active_policy(self):
        self.updated[".engineering/ae.json"] = "upgrade"
        self.updated[".github/workflows/engineering.yml"] = "new caller"
        self.updated[".engineering/verification.json"] = json.dumps(
            dict(self.policy, accept_history=[self.old]), sort_keys=True)
        self.assertEqual(current_policy(self.api, self.old), self.policy)

    def test_history_cannot_enable_changed_live_checks(self):
        for change in (dict(editable=["other.py"]), dict(checks=[]), dict(wheels=["changed"]),
                       dict(test_context="changed"), dict(protected=["secret"])):
            with self.subTest(change=change), self.assertRaisesRegex(ValueError, "policy changed"):
                self.updated[".engineering/verification.json"] = json.dumps(
                    dict(self.policy, accept_history=[self.old], **change))
                check_main(self.api, self.old)

    def test_check_helpers_and_history_revocation(self):
        for name in (".engineering/test.py", ".engineering/helper.py"):
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "policy changed"):
                self.updated = dict(self.files, **{name: "changed"})
                check_main(self.api, self.old)
        self.updated = self.files.copy()
        self.files[".engineering/verification.json"] = json.dumps(dict(self.policy, accept_history=["c"*40]))
        with self.assertRaisesRegex(ValueError, "policy changed"):
            check_main(self.api, self.old)

    def test_rewrites_and_racing_main_stop(self):
        for status in ("diverged", "behind"):
            self.status = status
            with self.assertRaisesRegex(ValueError, "policy changed"):
                check_main(self.api, self.old)
        self.status = "ahead"
        def racing(path):
            result = self.api(path)
            self.live = "c"*40
            return result
        with self.assertRaisesRegex(ValueError, "during policy comparison"):
            check_main(racing, self.old)
