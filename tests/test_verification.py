import json
import secrets
import shutil
import subprocess
import sys
import unittest
from copy import deepcopy
from dataclasses import replace
from unittest.mock import patch

from tests import test_scoped_worker
from autonomous.publication import publish
from autonomous.scoped_worker import candidate
from autonomous.verification import Check, verify


HARNESS = """
import json, sys
doc = json.load(sys.stdin)
obj = json.loads(doc["candidate"]["content"])
print(json.dumps({"count": len(obj.get("records", [])), "keys": sorted(obj)}))
"""


def fixture(harness, payload):
    # Execute only this fixed source. No candidate or repository code runs.
    return subprocess.check_output([sys.executable, "-I", "-S", "-B", "-c", harness],
                                   input=json.dumps(payload).encode(), timeout=10)


class VerificationTests(unittest.TestCase):
    def setUp(self):
        w = self.worker = test_scoped_worker.WorkerTests()
        w.setUp()
        self.request = w.packet()
        sha = "f" * 40
        w.ledger.commits[sha] = w.ledger.commits[w.ledger.head]
        self.request["ledger"] = w.ledger.head = sha
        self.key = secrets.token_bytes(32)
        self.check = Check(w.policy, "fixture", HARNESS, {"count": 4, "keys": ["records"]})
        self.hand = self.change(4)
        self.task = w.fixture.api
        self.task.writes.clear()
        self.race = False

    def change(self, n):
        return candidate(self.request, json.dumps(dict(path="new.json", summary="Worker says passed",
                                                       content=json.dumps({"records": list(range(n))}))))

    def api(self, path, method="GET", **kwargs):
        if path == "/commits/" + self.worker.ledger.head:
            return self.worker.ledger(path)
        if path == "/git/ref/heads/task/issue-11" and self.race:
            return {"object": {"sha": "d"*40}}
        if method != "GET":
            result = self.task(path, method, **kwargs)
            return {"object": {"sha": self.task.head}} if method == "PATCH" else result
        return self.worker.api(path, method, **kwargs)

    def verify(self):
        with patch("autonomous.verification.isolated", side_effect=fixture):
            return verify(self.check, self.request, self.hand, self.key)

    def publish(self, evidence):
        return publish(self.api, self.check, self.request, self.hand, evidence, self.key)

    def files(self):
        files = self.task.trees[self.task.commits[self.task.head]]
        self.assertEqual(sum(p.endswith(("/state.json", "/progress.md")) for p in files), 2)
        parent = self.task.trees[self.task.commits[self.worker.head]]
        self.assertTrue(parent.keys() <= files.keys())
        return {p: v for p, v in files.items()
                if not p.endswith(("/state.json", "/progress.md")) and v != parent.get(p)}

    def test_verified_exact_candidate(self):
        result = self.publish(self.verify())
        self.assertEqual(result["outcome"], "PASSED")
        files = self.files()
        self.assertEqual(set(files), {"new.json", result["path"]})
        self.assertEqual(files["new.json"], self.hand["candidate"]["content"])
        record = json.loads(files[result["path"]])
        self.assertEqual(record["verified_facts"], self.check.expected)
        self.assertNotIn("Worker says", files[result["path"]])

    def test_failure_keeps_only_evidence(self):
        self.hand = self.change(3)
        result = self.publish(self.verify())
        self.assertEqual(result["outcome"], "FAILED")
        self.assertEqual(list(self.files()), [result["path"]])
        self.assertNotIn("records", self.files()[result["path"]])

    def test_report_only_publishes_trusted_facts(self):
        policy = replace(self.check.policy, output=None)
        self.check = replace(self.check, policy=policy,
                             harness='import json,sys; print(json.dumps({"files":len(json.load(sys.stdin)["files"])}))',
                             expected={"files": 2})
        self.request["output"] = None
        self.hand = candidate(self.request, json.dumps(dict(path=None, content=None,
                                                            summary="Unsupported claims")))
        result = self.publish(self.verify())
        self.assertEqual(result["outcome"], "PASSED")
        self.assertEqual(list(self.files()), [result["path"]])
        record = self.files()[result["path"]]
        self.assertNotIn("Unsupported claims", record)
        self.assertEqual(json.loads(record)["verified_facts"], {"files": 2})

    def test_bad_signature_or_unsigned_ledger(self):
        proof = self.verify()
        for bad in (None, True, "é"*64):
            with self.assertRaises(ValueError):
                self.publish(dict(proof, signature=bad))
        self.worker.ledger.signed = False
        with self.assertRaisesRegex(ValueError, "Unsigned"):
            self.publish(proof)
        self.assertFalse(self.task.writes)

    def test_bad_output_or_runner_fails_closed(self):
        with patch("autonomous.verification.isolated") as runner:
            for raw in [b"not-json", b'{"k":1,"k":2}', b"[]", b"x"*4097, b"\xff"]:
                runner.return_value = raw
                self.assertEqual(verify(self.check, self.request, self.hand, self.key)["report"]["outcome"],
                                 "CHECK_ERROR")
            runner.side_effect = subprocess.TimeoutExpired("docker", 90)
            result = self.publish(verify(self.check, self.request, self.hand, self.key))
            self.assertEqual(result["outcome"], "CHECK_ERROR")
            self.assertEqual(list(self.files()), [result["path"]])

    def test_forgery_and_substitutions(self):
        proof = self.verify()
        for mutation in (dict(outcome="FAILED"), dict(extra=True)):
            changed = deepcopy(proof)
            changed["report"].update(mutation)
            with self.assertRaises(ValueError):
                self.publish(changed)
        with self.assertRaises(ValueError):
            self.publish(dict(proof, signature="0"*64))
        original = self.check
        self.check = replace(original, harness="changed")
        with self.assertRaisesRegex(ValueError, "Stale"):
            self.publish(proof)
        self.check = original
        self.hand = self.change(3)
        with self.assertRaisesRegex(ValueError, "Stale"):
            self.publish(proof)
        self.assertFalse(self.task.writes)

    def test_changed_request(self):
        proof = self.verify()
        self.request["files"]["demo.json"] = "changed"
        with self.assertRaisesRegex(ValueError, "Stale"):
            self.publish(proof)
        self.assertFalse(self.task.writes)

    def test_revoked_approval(self):
        proof = self.verify()
        self.worker.fixture.comment["body"] = "cancel"
        with self.assertRaisesRegex(ValueError, "revoked"):
            self.publish(proof)
        self.assertFalse(self.task.writes)

    def test_wrong_receipt(self):
        self.request["scope"]["run"] += 1
        self.hand = self.change(4)
        with self.assertRaisesRegex(ValueError, "Wrong reservation"):
            self.publish(self.verify())
        self.assertFalse(self.task.writes)

    def test_stale_branch_during_publish(self):
        self.race = True
        with self.assertRaisesRegex(ValueError, "head moved"):
            self.publish(self.verify())
        self.assertEqual(self.task.head, self.worker.head)
        self.assertNotIn("/git/refs/heads/task/issue-11", self.task.writes)

    def test_no_credentials_or_tools_in_container(self):
        with patch("autonomous.verification.subprocess.run") as runner:
            runner.return_value.stdout = json.dumps(self.check.expected).encode()
            verify(self.check, self.request, self.hand, self.key)
            cmd = runner.call_args.args[0]
            for flag in ("--network=none", "--pull=never", "--read-only", "--cap-drop=ALL",
                         "--user=65534:65534", "--security-opt=no-new-privileges"):
                self.assertIn(flag, cmd)
            self.assertFalse(set(cmd) & {"-v", "-e", "--env", "--mount"})
            self.assertEqual(cmd[-1], HARNESS)
            self.assertEqual(set(json.loads(runner.call_args.kwargs["input"])), {"files", "candidate"})

    @unittest.skipUnless(shutil.which("docker"), "Docker unavailable")
    def test_container(self):
        proof = verify(self.check, self.request, self.hand, self.key)
        self.assertEqual(proof["report"]["outcome"], "PASSED")
