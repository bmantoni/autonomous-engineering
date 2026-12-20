import base64
import json
from unittest import TestCase
from unittest.mock import Mock

from autonomous.scoped_worker import Policy, candidate, prepare, run, snapshot
from tests.test_execution_pool import ExecutionLedger, NOW, END
from tests import test_plan_review


class WorkerTests(TestCase):
    def setUp(self):
        fixture = self.fixture = test_plan_review.Review()
        fixture.setUp()
        original = fixture.api.trees[fixture.api.commits[fixture.head]]
        self.state = fixture.run_review()
        api = fixture.api
        self.head = "c"*40
        api.history[self.head] = api.history[api.head]
        api.commits[self.head] = api.commits[api.head]
        api.head = api.pull["head"]["sha"] = self.head
        files = api.trees[api.commits[self.head]]
        files.update({k:v for k,v in original.items() if k.endswith("proposal.json")})
        files["demo.json"] = '{"demo":true}'
        self.tree = dict(truncated=False, tree=[
            dict(path="demo.json", type="blob", mode="100644", size=13),
            dict(path="fixture.bin", type="blob", mode="100644", size=900000, sha="d"*40)])
        self.ledger = ExecutionLedger()
        self.policy = Policy("org/project", 11, fixture.head, 1, ("demo.json",), ("fixture.bin",), "new.json")
        gh, ai = "never-forward-this", "never-send-this"
        self.env = dict(fixture.env, GITHUB_SHA="b"*40, AUTONOMY_BUDGET=f"2:{END}",
                        GH_TOKEN=gh, OPENAI_API_KEY=ai)

    def api(self, path, method="GET", **data):
        if path == f"/git/trees/{self.head}?recursive=1":
            return self.tree
        if (path.startswith("/git/matching-refs/") or "autonomy-budget" in path or method != "GET" or path == "/git/commits/" + "b"*40):
            return self.ledger(path, method, **data)
        return self.fixture.remote(path, method, **data)

    def packet(self):
        return prepare(self.api, self.env, self.policy, self.head, 18, lambda: NOW)

    def test_worker_boundary(self):
        packet = self.packet()
        adapter = Mock(return_value=json.dumps(dict(summary="Proposed only", path="new.json",
                                                    content='{"value": 7}')))
        result = run(packet, adapter, lambda: NOW)
        adapter.assert_called_once()
        self.assertNotIn("never-", adapter.call_args.args[0])
        self.assertEqual(packet["files"]["fixture.bin"], dict(bytes=900000, blob="d"*40))
        self.assertEqual(result["status"], "UNVERIFIED")
        self.assertEqual(result["scope"], self.ledger.records()[0])
        self.assertEqual(result["scope"]["head"], self.head)

    def test_report_and_rejections(self):
        packet = self.packet()
        report = dict(summary="Observed input", path=None, content=None)
        read_only = dict(packet, output=None)
        self.assertEqual(candidate(read_only, json.dumps(report))["candidate"], report)
        with self.assertRaises(ValueError):
            candidate(read_only, json.dumps(dict(report, content="{}")))
        accepted = dict(report, path="new.json", content="{}")
        for changes in [dict(path="../new.json"), dict(path=".github/workflows/x.yml"),
                        dict(content='{"a":1,"a":2}'), dict(content='{"a":NaN}'),
                        dict(content="[]"), dict(content=" " * 16001 + "{}"),
                        dict(summary="x"*1601), dict(command="deploy"), dict(status="VERIFIED")]:
            with self.subTest(keys=list(changes)), self.assertRaises(ValueError):
                candidate(packet, json.dumps({**accepted, **changes}))

    def test_no_retry_or_late_launch(self):
        packet = self.packet()
        adapter = Mock(side_effect=TimeoutError)
        with self.assertRaises(ValueError):
            run(packet, adapter, lambda: END)
        adapter.assert_not_called()
        with self.assertRaises(TimeoutError):
            run(packet, adapter, lambda: NOW)
        adapter.assert_called_once()
        self.assertEqual(len(self.ledger.records()), 1)

    def test_revocation_and_stale_scope(self):
        self.fixture.comment["body"] = "stop"
        with self.assertRaisesRegex(ValueError, "Approval revoked"):
            self.packet()
        self.assertIsNone(self.ledger.head)

    def test_stop_after_reservation(self):
        def revoke(path, *args, **kwargs):
            result = self.api(path, *args, **kwargs)
            if path == "/git/refs":
                self.fixture.comment["updated_at"] = "changed"
            return result
        with self.assertRaisesRegex(ValueError, "Approval revoked"):
            prepare(revoke, self.env, self.policy, self.head, 18, lambda: NOW)
        self.assertEqual(len(self.ledger.records()), 1)

    def test_expiry_after_reservation(self):
        with self.assertRaisesRegex(ValueError, "expired"):
            prepare(self.api, self.env, self.policy, self.head, 18, iter([NOW, END]).__next__)
        self.assertEqual(len(self.ledger.records()), 1)

    def test_no_continuation_from_initial_review(self):
        policy = Policy("org/project", 11, self.fixture.head, 2, ("demo.json",))
        with self.assertRaisesRegex(ValueError, "continuation"):
            prepare(self.api, self.env, policy, self.head, 18, lambda: NOW)
        self.assertIsNone(self.ledger.head)

    def test_changed_review_parent(self):
        self.fixture.api.history[self.head]["parents"][0]["sha"] = "d"*40
        with self.assertRaisesRegex(ValueError, "Wrong review parent"):
            self.packet()
        self.assertIsNone(self.ledger.head)

    def test_no_unsafe_files(self):
        self.tree["truncated"] = True
        with self.assertRaises(ValueError):
            self.packet()
        self.tree["truncated"] = False
        self.tree["tree"][0]["mode"] = "120000"
        with self.assertRaises(ValueError):
            self.packet()
        self.tree["tree"].append(dict(path="NEW.json"))
        with self.assertRaisesRegex(ValueError, "Target already exists"):
            snapshot(self.api, self.policy, self.head)
        self.assertIsNone(self.ledger.head)
        for path in ("/tmp/x.json", "../x.json", "x.py", ".github/config.json", "a\\b.json"):
            with self.assertRaises(ValueError):
                Policy("org/project", 11, self.fixture.head, 1, ("demo.json",), output=path)
