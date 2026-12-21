"""Simulate independent fresh worker and publication jobs against durable Git state."""
import base64
import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from autonomous import implementation, independent, plan_review, progression, verified_publication
from tests import test_handoffs
from tests.test_execution_pool import NOW, END
from tests.test_planner import item


class Progression(unittest.TestCase):
    def setUp(self):
        self.initialize()

    def initialize(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.event = Path(self.tmp.name) / "event.json"
        self.chain = test_handoffs.Chain()
        self.chain.initialize((item(1), item(2)))
        self.f = self.chain.fixture
        self.task = self.chain.task
        self.env = dict(self.chain.env, GITHUB_EVENT_NAME="issue_comment", GITHUB_RUN_ID="202",
                        GITHUB_EVENT_PATH=str(self.event), ANCHOR=self.task.head, PUBLISH="true")
        self.event.write_text(json.dumps(self.f.event))
        self.blobs = {}
        self.main_files = {}
        self.policy = dict(milestones=[
            dict(editable=["main.py"], checks=[dict(name=f"check-{n}", python="print(1)", stdout="1\n")])
            for n in (1, 2)])

    def api(self, path, method="GET", **data):
        if path == "/actions/runs/205":
            return dict(id=205, event="issue_comment", status="completed",
                        conclusion=self.conclusion, actor=dict(login="org"),
                        repository=dict(full_name="org/project"))
        if path == "/git/ref/heads/main":
            return dict(object=dict(sha=self.env["GITHUB_SHA"]))
        if path.startswith("/issues/18/comments?"):
            return [self.f.comment] + getattr(self, "reviews", []) + ([self.resume_comment] if hasattr(self, "resume_comment") else [])
        if hasattr(self, "resume_comment") and path == f"/issues/comments/{self.resume_comment['id']}":
            return self.resume_comment
        if path.startswith("/git/trees/"):
            head = path.split("/")[-1].split("?")[0]
            if head in self.main_files:
                files = self.main_files[head]
            elif head == self.env["GITHUB_SHA"]:
                files = {".engineering/verification.json": json.dumps(self.policy)}
            else:
                files = self.task.trees[self.task.commits[head]]
            tree = []
            for name, content in files.items():
                raw = content.encode()
                sha = hashlib.sha1(f"blob {len(raw)}\0".encode() + raw).hexdigest()
                self.blobs[sha] = raw
                tree.append(dict(path=name, type="blob", mode="100644", size=len(raw), sha=sha))
            return dict(truncated=False, tree=tree)
        if path.startswith("/git/blobs/"):
            raw = self.blobs[path.split("/")[-1]]
            return dict(encoding="base64", content=base64.b64encode(raw).decode(), size=len(raw))
        return self.chain.api(path, method, **data)

    def claim(self):
        def preflight(request):
            self.check = verified_publication.load_policy(self.api, self.env["GITHUB_SHA"], request)
        return implementation.claim(self.api, self.env, self.env["ANCHOR"], self.f.head,
                                    18, 11, "none", lambda: getattr(self, "now", NOW), preflight=preflight)

    def step(self, status="passed", **advice):
        request = self.claim()
        n = request["number"]
        self.assertEqual(self.check["checks"][0]["name"], f"check-{n}")
        before = self.chain.files().get("main.py", "")
        raw = json.dumps(dict(summary="Proposed change", blockers=[], **advice,
                              edits=[dict(path="main.py", before=before, after=f"value = {n}\n")]))
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            if before:
                (project / "main.py").write_text(before, newline="\n")
            hand = implementation.handoff(project, request, raw)
            report = independent.verify(project, self.check, request, raw, hand, lambda *_: status)
        verified_publication.publish(self.api, self.env, request, raw, hand, report)
        return request

    def resume(self):
        self.env.update(GITHUB_RUN_ID="203", ANCHOR=self.task.head)
        self.resume_comment = dict(self.f.comment, id=701, body=f"/resume-plan {self.task.head}")
        event = dict(self.f.event, comment=self.resume_comment)
        self.event.write_text(json.dumps(event))
        with tempfile.TemporaryDirectory() as tmp:
            head, state = plan_review.process(self.api, Path(tmp), self.env, event, self.f.now)
        self.assertEqual(head, self.task.head)
        return state

    def correction(self, limit=4):
        self.env.update(AUTONOMY_BUDGET=f"{limit}:{END}")
        self.step()
        self.step()
        self.policy = self.policy["milestones"][-1]
        self.env.update(GITHUB_RUN_ID="204", ANCHOR=self.task.head)
        self.resume_comment = dict(self.f.comment, id=701, body=f"/fix-review {self.task.head} 699")
        self.event.write_text(json.dumps(dict(self.f.event, comment=self.resume_comment)))
        self.reviews = [dict(self.f.comment, id=699, user=dict(type="Bot", login="github-actions[bot]"),
                             body=f"### Independent Codex review\n\nDraft `{self.task.head}` against main "
                                  f"`{'b'*40}`.\n\n- **major** incorrect value")]

    def flexible(self):
        from unittest.mock import patch
        from tests.test_planner import Service
        policy = dict(protected=["vendor", "docs/frozen.md"], checks=self.policy["milestones"][0]["checks"])
        with patch.object(Service, "extra", {".engineering/verification.json": json.dumps(policy).encode()},
                          create=True):
            # Rebuild the initial signed task using the trusted policy at intake.
            self.initialize()
        self.policy = policy

    def test_discovery_verified_and_published_from_pinned_tree(self):
        from autonomous.path_policy import correction_paths
        self.flexible()
        request = self.claim()
        self.assertEqual(list(request["targets"]), ["main.py"])
        self.assertEqual(request["protected"], self.policy["protected"])
        raw = json.dumps(dict(summary="Fix input fixture and test it", blockers=[], edits=[
            dict(path="input.json", before="4", after="5"),
            dict(path="tests/test_input.py", before="", after="assert True\n")]))
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            (project / "input.json").write_text(self.chain.files()["input.json"])
            hand = implementation.handoff(project, request, raw)
            report = independent.verify(project, self.check, request, raw, hand, lambda *_: "passed")
        self.assertEqual(report["outcome"], "PASSED")
        with self.assertRaises(ValueError):
            verified_publication.publish(self.api, self.env, request, raw, dict(hand, paths=["vendor/x"]), report)
        verified_publication.publish(self.api, self.env, request, raw, hand, report)
        self.assertEqual(self.chain.files()["input.json"], '{"value": 5}')
        self.assertIn("tests/test_input.py", self.chain.files())
        next_request = self.claim()
        self.assertEqual(next_request["number"], 2)
        self.assertEqual(correction_paths([request["milestone"]], next_request["accepted"]),
                         {"input.json", "main.py", "tests/test_input.py"})

    def test_changed_protection_requires_new_plan(self):
        self.flexible()
        self.policy["protected"] = []
        with self.assertRaisesRegex(ValueError, "policy changed"):
            self.claim()
        self.assertIsNone(self.chain.ledger.head)

    def test_no_retroactive_expansion(self):
        self.policy = dict(protected=[], checks=self.policy["milestones"][0]["checks"])
        request = self.claim()
        self.assertNotIn("protected", request)
        with self.assertRaisesRegex(ValueError, "unapproved edit"):
            implementation.changes(Path(self.tmp.name), request, [dict(path="new.py", before="", after="x")])

    def test_correction_routes_once_and_rejects_failed_edits(self):
        from autonomous import collaboration
        self.correction()
        with tempfile.TemporaryDirectory() as tmp:
            result = collaboration.route(self.api, Path(tmp), self.env,
                                         json.loads(self.event.read_text()), self.f.now)
        self.assertEqual(result["slots"], [1])
        self.assertEqual(result["anchor"], self.task.head)
        self.publish_correction("mismatch")
        self.assertEqual(self.chain.files()["main.py"], "value = 2\n")
        with self.assertRaises(ValueError):
            self.claim()

    def test_forward_main_change_between_claim_and_publish_then_replay(self):
        old, new = self.env["GITHUB_SHA"], "d"*40
        policy = {".engineering/verification.json": json.dumps(self.policy)}
        self.main_files[old] = policy
        self.main_files[new] = dict(policy, README="unrelated")
        api = self.api
        def advanced(path, *args, **kwargs):
            if path.startswith("/contents/.engineering/verification.json?"):
                data = json.dumps(self.policy).encode()
                return dict(type="file", encoding="base64", size=len(data),
                            content=base64.b64encode(data).decode())
            if path == "/git/ref/heads/main":
                return dict(object=dict(sha=new))
            return api(path, *args, **kwargs)
        # Move main after the first worker reserves its slot.
        claim = self.claim
        def move_main():
            req = claim()
            self.api = advanced
            return req
        self.claim = move_main
        self.step()
        receipt = next(v for k,v in self.chain.files().items() if k.endswith("/verification/1-202.json"))
        self.assertEqual(json.loads(receipt)["policy_revision"], old)
        self.env["GITHUB_SHA"] = new
        self.assertEqual(self.step()["number"], 2)

    def test_repair_publishes_and_replays_without_advancing(self):
        self.correction()
        self.publish_correction("passed")
        from autonomous.draft import authenticated
        doc, _, _, accepted = authenticated(self.api, "org/project", self.env["GITHUB_SHA"], 18, self.task.head)
        self.assertEqual(len(doc["state"]["handoffs"]), 2)
        self.assertEqual(accepted[-1]["repair"], 699)
        self.assertEqual(self.chain.files()["main.py"], "value = 3\n")
        with self.assertRaises(ValueError):
            self.claim()

    def publish_correction(self, status):
        request = self.claim()
        self.last_request = request
        self.assertEqual(request["milestone"]["findings"], self.reviews[-1]["body"].split("\n\n**Finish locally")[0].split("\n\n<details>")[0])
        self.assertEqual(request["scope"]["repair"], self.reviews[-1]["id"])
        with self.assertRaises(ValueError):
            self.claim()
        before = self.chain.files()["main.py"]
        raw = json.dumps(dict(summary="Correct value", blockers=[],
                              edits=[dict(path="main.py", before=before, after=f"value = {len(self.reviews)+2}\n")]))
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            (project / "main.py").write_text(before, newline="\n")
            hand = implementation.handoff(project, request, raw)
            report = independent.verify(project, self.check, request, raw, hand, lambda *_: status)
        verified_publication.publish(self.api, self.env, request, raw, hand, report)

    def loop(self, limit=6):
        self.correction(limit)
        self.resume_comment["body"] = f"/review-loop {self.task.head} 699"
        self.reviews[0]["body"] = self.reviews[0]["body"].replace("incorrect", "`head/main.py#L1` incorrect")
        self.event.write_text(json.dumps(dict(self.f.event, comment=self.resume_comment)))

    def review_pass(self, severity="major", path="main.py", prior=0):
        from autonomous import code_review
        def remote(route, method="GET", **data):
            if route == f"/compare/{self.env['GITHUB_SHA']}...{self.task.head}?per_page=1":
                return dict(merge_base_commit=dict(sha="a"*40))
            if route == "/issues/18/comments" and method == "POST":
                comment = dict(self.reviews[0], id=701+len(self.reviews), body=data["body"])
                self.reviews.append(comment)
                return comment
            return self.api(route, method, **data)
        self.env.update(REVIEW_HEAD=self.task.head)
        packet = code_review.context(remote, self.env, json.loads(self.event.read_text()))
        ticket = code_review.claim(remote, self.env, packet, NOW)
        raw = json.dumps(dict(summary="Checked.", resolved=[] if prior else [f["id"] for f in packet["previous"]], findings=[dict(prior=prior,
            basis="trace", severity=severity, tree="head", path=path, line=1, detail="Incorrect value.")]))
        return code_review.publish(remote, self.env, packet, ticket, raw, NOW)

    def test_worker_receives_only_material_findings_from_mixed_review(self):
        self.loop()
        self.reviews[0]["body"] += "\n\n**For owner judgment. No retry or acknowledgment required.**\n\n- Check an assumption."
        request = self.claim()
        self.assertIn("incorrect", request["milestone"]["findings"])
        self.assertNotIn("Check an assumption", request["milestone"]["findings"])

    def test_stalled_review_stops_and_offers_local_handoff(self):
        self.loop()
        self.publish_correction("passed")
        self.assertIsNone(self.review_pass(prior=1))
        body = self.reviews[-1]["body"]
        for text in ("No further attempts", "/handoff-fix", "/handoff-review", "/proceed-review", "check_staged.py",
                     "git fetch origin main refs/pull/18/head", "previous item 1"):
            self.assertIn(text, body)

    def test_owner_handoff_replays_with_only_review_charged(self):
        self.owner_handoff(True)

    def test_verification_only_handoff_with_no_paid_slots_left(self):
        self.owner_handoff(False)

    def owner_handoff(self, review):
        from autonomous import collaboration, draft, autonomy_pool
        self.loop(3 if review else 2)
        sha = "9"*40
        parent = self.task.head
        self.task.commits[sha] = "new-tree"
        files = self.task.trees["new-tree"] = dict(self.chain.files(), **{"main.py":"value = 3\n"})
        api = self.api
        def remote(path, *args, **kwargs):
            if path == "/git/commits/" + sha:
                return dict(sha=sha, parents=[dict(sha=parent)])
            return api(path, *args, **kwargs)
        self.api = remote
        self.resume_comment["body"] = ("/handoff-review" if review else "/handoff-fix") + f" {parent} {sha}"
        event = dict(self.f.event, comment=self.resume_comment)
        self.event.write_text(json.dumps(event))
        with tempfile.TemporaryDirectory() as tmp:
            route = collaboration.route(self.api, Path(tmp), self.env, event, self.f.now)
        self.assertEqual(route["slots"], [1])
        files["unapproved"] = "outside"
        with self.assertRaisesRegex(ValueError, "Outside approved"):
            self.claim()
        del files["unapproved"]
        request = self.claim()
        raw = json.dumps(request.pop("manual_answer"))
        self.assertEqual(request["scope"]["manual"], sha)
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp)
            (project / "main.py").write_bytes(b"value = 2\n")
            hand = implementation.handoff(project, request, raw)
            report = independent.verify(project, self.check, request, raw, hand, lambda *_: "passed")
        with self.assertRaisesRegex(ValueError, "Handoff changed"):
            verified_publication.publish(self.api, self.env, request, raw.replace("3", "4"), hand, report)
        verified_publication.publish(self.api, self.env, request, raw, hand, report)
        self.assertEqual(self.chain.files()["main.py"], "value = 3\n")
        if review:
            self.assertIsNone(self.review_pass(prior=1))
            self.assertIn("Owner handoff reviewed", self.reviews[-1]["body"])
        else:
            with self.assertRaisesRegex(ValueError, "Verification only"):
                self.review_pass(prior=1)
            self.assertEqual(len(self.chain.ledger.records()), 3)
        stats = autonomy_pool.usage(self.chain.ledger.records(), END, 3 if review else 2)
        self.assertEqual((stats["remaining"], stats["counts"]["execution"]), (0, 2))
        draft.authenticated(self.api, "org/project", self.env["GITHUB_SHA"], 18, self.task.head)

    def test_owner_proceeds_without_new_authority(self):
        from autonomous import collaboration
        self.loop()
        self.reviews[0]["body"] = self.reviews[0]["body"].replace("b"*40, self.env["GITHUB_SHA"])
        api = self.api
        messages = []
        def remote(path, method="GET", **data):
            if path == "/issues/18/comments" and method == "POST":
                messages.append(data["body"])
                return {}
            return api(path, method, **data)
        def reply(base):
            self.resume_comment["body"] = f"/proceed-review {self.task.head} {base}"
            with tempfile.TemporaryDirectory() as tmp:
                return collaboration.route(remote, Path(tmp), self.env,
                    dict(self.f.event, comment=self.resume_comment), self.f.now)
        with self.assertRaises(ValueError):
            reply("7"*40)
        self.assertEqual(reply(self.env["GITHUB_SHA"]), {})
        self.assertIn("accepted remaining risk from review 699", messages[0])
        self.assertEqual(len(self.chain.ledger.records()), 2)

    def legacy_second_pass(self):
        # Previous releases issued a marker for a second pass. Keep testing replay.
        from autonomous.repair import marker
        self.assertIsNone(self.review_pass())
        self.assertNotIn("ae-loop", self.reviews[-1]["body"])
        self.reviews[-1]["body"] += "\n\n" + marker(204, 1)

    def test_new_major_cannot_chain_another_pair(self):
        self.loop()
        self.publish_correction("passed")
        self.assertIsNone(self.review_pass())
        self.assertIn("No further attempts", self.reviews[-1]["body"])
        self.env.update(ANCHOR=self.task.head, FOLLOWUP="702")
        with self.assertRaisesRegex(ValueError, "Unrelated review"):
            self.claim()
        self.assertEqual(len(self.chain.ledger.records()), 4)

    def test_bounded_loop_replays_both_repairs(self):
        from autonomous.draft import authenticated
        self.loop()
        self.publish_correction("passed")
        self.legacy_second_pass()
        self.env.update(ANCHOR=self.task.head, FOLLOWUP="702")
        self.publish_correction("passed")
        self.assertIsNone(self.review_pass("blocker"))
        self.assertIn("No further attempts", self.reviews[-1]["body"])
        self.env.update(ANCHOR=self.task.head, FOLLOWUP="703")
        with self.assertRaisesRegex(ValueError, "Unexpected correction pass"):
            self.claim()
        doc, _, _, accepted = authenticated(self.api, "org/project", self.env["GITHUB_SHA"], 18, self.task.head)
        self.assertEqual(len(doc["state"]["handoffs"]), 2)
        self.assertEqual(len(accepted), 4)
        self.assertEqual(self.chain.files()["main.py"], "value = 4\n")
        self.assertEqual([r.get("cycle") for r in self.chain.ledger.records()], [None,None,1,1,2,2])

    def test_followup_requires_original_loop_and_current_review(self):
        self.loop()
        self.publish_correction("passed")
        self.legacy_second_pass()
        self.env.update(ANCHOR=self.task.head, FOLLOWUP="702")
        self.reviews[-1]["body"] = self.reviews[-1]["body"].replace("ae-loop 204", "ae-loop 205")
        with self.assertRaisesRegex(ValueError, "Unrelated review"):
            self.claim()
        self.resume_comment["body"] = "Pause"
        with self.assertRaises(ValueError):
            self.claim()
        self.assertEqual(len(self.chain.ledger.records()), 4)

    def recover_comment(self):
        self.env.update(ANCHOR=self.task.head, GITHUB_RUN_ID="205", FOLLOWUP="")
        self.resume_comment = dict(self.f.comment, id=703, body=f"/resume-review {self.task.head}")
        self.event.write_text(json.dumps(dict(self.f.event, comment=self.resume_comment)))

    def test_recover_failed_second_pass_and_stop_after_review(self):
        from autonomous import collaboration, draft
        self.loop(7)
        self.publish_correction("passed")
        self.legacy_second_pass()
        self.env.update(ANCHOR=self.task.head, FOLLOWUP="702")
        diagnostic = "error tests.demo PermissionError L10"
        self.publish_correction(dict(status="nonzero-exit", diagnostics=[diagnostic]))
        self.recover_comment()
        with self.assertRaises(ValueError):
            draft.authenticated(self.api, "org/project", self.env["GITHUB_SHA"], 18, self.task.head)
        with tempfile.TemporaryDirectory() as tmp:
            route = collaboration.route(self.api, Path(tmp), self.env,
                                        json.loads(self.event.read_text()), self.f.now)
        self.assertEqual(route["slots"], [1])
        self.publish_correction("passed")
        self.assertEqual(self.last_request["prior_failed_checks"][0]["diagnostics"], [diagnostic])
        self.assertIsNone(self.review_pass("major"))
        self.assertIn("Recovery reviewed", self.reviews[-1]["body"])
        doc, _, _, accepted = draft.authenticated(self.api, "org/project", self.env["GITHUB_SHA"], 18, self.task.head)
        self.assertEqual(len(accepted), 4)
        self.assertEqual(len(doc["state"]["repairs"]), 3)
        self.assertEqual(doc["state"]["status"], "READY_FOR_REVIEW")
        with self.assertRaises(ValueError):
            self.claim()

    def test_recovery_needs_failed_head_and_original_review(self):
        self.correction(6)
        self.publish_correction("mismatch")
        self.recover_comment()
        self.reviews[0]["updated_at"] = "edited"
        with self.assertRaises(ValueError):
            self.claim()
        self.reviews[0]["updated_at"] = self.reviews[0]["created_at"]
        self.resume_comment["body"] = "/resume-review " + "a"*40
        self.event.write_text(json.dumps(dict(self.f.event, comment=self.resume_comment)))
        with self.assertRaises(ValueError):
            self.claim()
        self.assertEqual(len(self.chain.ledger.records()), 3)

    def test_interrupted_recovery_requires_fresh_authority_and_counts_every_claim(self):
        self.correction(7)
        self.publish_correction("mismatch")
        self.recover_comment()
        self.claim()  # Reservation was committed, then the model job failed.
        def request(run, after):
            self.env.update(GITHUB_RUN_ID=str(run))
            self.resume_comment = dict(self.resume_comment, id=run + 500,
                                       body=f"/resume-review {self.task.head}{after}")
            self.event.write_text(json.dumps(dict(self.f.event, comment=self.resume_comment)))
        request(206, "")
        with self.assertRaisesRegex(ValueError, "Already reserved"):
            self.claim()
        request(207, " after 205")
        self.conclusion = "success"
        with self.assertRaisesRegex(ValueError, "failed owner run"):
            self.claim()
        self.conclusion = "failure"
        self.publish_correction("passed")
        self.assertEqual(self.last_request["scope"]["interrupted"], 205)
        self.assertIsNone(self.review_pass())
        self.assertEqual(len(self.chain.ledger.records()), 6)
        from autonomous.autonomy_pool import _check
        rows = self.chain.ledger.records()
        for change in (dict(interrupted=204), dict(repair=123), dict(head="c"*40)):
            with self.assertRaises(ValueError):
                _check(rows[:4] + [dict(rows[4], **change)])

    def test_minor_stops_after_review(self):
        self.loop()
        self.publish_correction("passed")
        self.assertIsNone(self.review_pass("minor"))
        self.env.update(ANCHOR=self.task.head, FOLLOWUP="702")
        with self.assertRaisesRegex(ValueError, "Missing matching findings"):
            self.claim()

    def test_out_of_scope_does_not_continue(self):
        self.loop()
        self.publish_correction("passed")
        self.assertIsNone(self.review_pass(path="other.py"))
        self.assertEqual(len(self.chain.ledger.records()), 4)

    def test_budget_must_cover_both_calls(self):
        self.loop(3)
        with self.assertRaisesRegex(ValueError, "spare review slot"):
            self.claim()
        self.assertEqual(len(self.chain.ledger.records()), 2)

    def test_untrusted_or_stale_findings_never_debit(self):
        self.correction()
        original = self.reviews[0]
        for change in [dict(updated_at="edited"), dict(user=dict(type="User", login="visitor")),
                       dict(body=original["body"].replace(self.task.head, "a"*40)), dict(id=698)]:
            self.reviews = [dict(original, **change)]
            with self.assertRaises(ValueError):
                self.claim()
        self.assertEqual(len(self.chain.ledger.records()), 2)

    def test_approval_to_review_ready(self):
        first, second = self.step(), self.step()
        self.assertEqual(first["remaining"], ["Step 2"])
        self.assertEqual(second["accepted"][0]["checks"], ["check-1"])
        self.assertEqual(second["accepted"][0]["files"], ["main.py"])
        self.assertEqual(self.chain.files()["main.py"], "value = 2\n")
        self.assertIsNone(self.claim())
        self.assertEqual([(r["stage"], r["run"]) for r in self.chain.ledger.records()], [(1, 202), (2, 202)])
        self.assertIn("READY_FOR_REVIEW", next(v for k, v in self.chain.files().items() if k.endswith("progress.md")))

    def test_lost_publication_ack_resumes_at_second_worker(self):
        self.chain.lost = True
        with self.assertRaises(TimeoutError):
            self.step()
        self.chain.lost = False
        self.resume()
        self.assertEqual(self.step()["number"], 2)
        self.assertEqual([r["run"] for r in self.chain.ledger.records()], [202, 203])

    def test_lost_model_response_never_retries(self):
        self.claim()
        self.resume()
        with self.assertRaisesRegex(ValueError, "Already reserved"):
            self.claim()
        self.assertEqual(len(self.chain.ledger.records()), 1)

    def test_cancellation_revocation_or_tampering(self):
        self.step()
        self.f.api.issue["labels"] = []
        with self.assertRaisesRegex(ValueError, "label removed"):
            self.claim()
        self.f.api.issue["labels"] = [{"name": "autonomous"}]
        self.chain.files()["main.py"] = "unexpected"
        with self.assertRaisesRegex(ValueError, "Accepted file changed"):
            self.claim()
        self.assertEqual(len(self.chain.ledger.records()), 1)

    def test_failed_verification_stops(self):
        self.step("mismatch")
        with self.assertRaises(ValueError):
            self.claim()
        self.assertEqual(len(self.chain.ledger.records()), 1)

    def test_budget_and_missing_policy(self):
        self.env["AUTONOMY_BUDGET"] = f"1:{END}"
        self.step()
        with self.assertRaisesRegex(ValueError, "exhausted"):
            self.claim()
        self.policy["milestones"].pop()
        with self.assertRaisesRegex(ValueError, "Missing milestone policy"):
            self.claim()
        self.assertEqual(len(self.chain.ledger.records()), 1)

    def test_tampered_receipt_cannot_advance(self):
        self.step()
        files = self.chain.files()
        receipt = next(k for k in files if k.endswith("/verification/1-202.json"))
        files[receipt] = files[receipt].replace("check-1", "unchecked")
        with self.assertRaisesRegex(ValueError, "Invalid milestone receipt"):
            self.claim()
        self.assertEqual(len(self.chain.ledger.records()), 1)

    def test_stale_anchor_and_edited_resume(self):
        self.step()
        self.env["GITHUB_RUN_ID"] = "203"
        with self.assertRaisesRegex(ValueError, "anchor"):
            self.claim()
        self.resume()
        self.resume_comment["body"] = "cancel"
        with self.assertRaisesRegex(ValueError, "trigger"):
            self.claim()
        self.assertEqual(len(self.chain.ledger.records()), 1)

    def test_external_or_non_edit_work_cannot_start(self):
        state = dict(status="WAITING_FOR_INPUT", activity="plan_review", active=None,
                     plan_review=dict(through=1))
        for change in (dict(approval="deployment"), dict(capabilities=["inspect"]),
                       dict(capabilities=["edit", "test", "spend"])):
            with self.assertRaisesRegex(ValueError, "prerequisite"):
                progression.select(state, [dict(item(1), **change)])

    def test_prefix_and_dependency_gate(self):
        self.step()
        state = self.resume()
        state["plan_review"]["through"] = 1
        self.assertIsNone(progression.select(state, self.f.plan))
        state["plan_review"]["through"] = 2
        state["milestones"][0]["status"] = "PLANNED"
        with self.assertRaisesRegex(ValueError, "prerequisite"):
            progression.select(state, self.f.plan)
