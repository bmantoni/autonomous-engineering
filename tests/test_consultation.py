from copy import deepcopy
from datetime import datetime, timezone
import json
import unittest

from autonomous.consultation import process, classify, wait_for_draft
from autonomous.handoffs import recover, select
from autonomous.hosted import Deployment
from autonomous.store import markdown
from tests import test_handoffs
from tests.test_planner import item
from tests.test_execution_pool import NOW, END


class Consultation(unittest.TestCase):
    def setUp(self):
        chain = self.chain = test_handoffs.Chain()
        gate = dict(item(2), title="Owner gate", approval="clarify", questions=["Ready?", "Do you agree?"])
        chain.initialize((item(1), item(2), gate))
        chain.env["AUTONOMY_BUDGET"] = f"4:{END}"
        chain.drive()
        self.env = dict(chain.env, GITHUB_EVENT_NAME="workflow_dispatch", GITHUB_RUN_ID="800")
        self.policy = Deployment("c"*40, 18, 700, chain.checks, (), ())
        self.config = dict(head=chain.task.head, intro="Planning", questions=["Ready?", "Do you agree?"])
        self.comments = {}
        self.now = NOW
        self.event = dict(deepcopy(chain.fixture.event), inputs={"enable":"true"})
        self.owner = self.event["sender"]
        original = chain.api

        def api(path, method="GET", **kw):
            if path == "/issues/18/comments" and method == "POST":
                return self.comment(kw["body"], dict(login="github-actions[bot]", type="Bot", id=5))
            if path.startswith("/issues/18/comments?"):
                return list(self.comments.values())
            if path.startswith("/issues/comments/") and not path.endswith("/700"):
                return self.comments[int(path.split("/")[-1])]
            return original(path, method, **kw)
        chain.api = api
        self.submit()
        self.env["GITHUB_EVENT_NAME"] = "issue_comment"

    def submit(self, result=None):
        return process(self.chain.api, self.env, self.policy, self.config, self.event,
                       lambda: self.now, result=result)

    def comment(self, body, user=None):
        cid = len(self.comments) + 900
        when = datetime.fromtimestamp(self.now, timezone.utc).isoformat()
        c = dict(id=cid, body=body, user=deepcopy(user or self.owner), created_at=when,
                 updated_at=when, author_association="OWNER",
                 issue_url="https://api.github.com/repos/org/project/issues/18")
        self.comments[cid] = c
        if user is None:
            self.event["comment"] = deepcopy(c)
        return c

    def state(self):
        c = self.chain
        state, items = recover(c.api, c.checks, c.task.head, 18)
        self.assertIsNone(select(state, items, c.checks))
        self.assertEqual(state["plan_review"]["through"], 2)
        return state

    def test_partial_followup(self):
        self.comment("I am ready.")
        self.assertIn("packet", self.submit())
        with self.assertRaises(ValueError):
            self.submit()
        posted = self.submit('{"intent":"answer","answers":["yes","unclear"]}')
        self.assertIn("Recorded yes", self.comments[posted["posted"]]["body"])
        self.env["GITHUB_RUN_ID"] = "801"
        self.comment("I don't agree.")
        self.assertEqual(self.submit()["packet"]["previous"], ["yes","unclear"])
        self.submit('{"intent":"answer","answers":["unclear","no"]}')
        s = self.state()
        self.assertEqual(s["consultation"]["answers"], ["yes", "no"])
        self.assertIn("Do you agree? **no**", markdown(s))
        self.assertEqual(s["status"], "WAITING_FOR_INPUT")
        self.assertEqual(s["usage"]["remaining"], 0)
        self.comment("Go ahead and deploy")
        self.assertEqual(self.submit(), {})
        self.assertEqual(len(self.chain.ledger.records()), 4)

    def test_pause_without_model(self):
        self.comment("Please hold off for now.")
        self.submit()
        self.assertIn("Paused", self.state()["pending"])
        self.assertEqual(len(self.chain.ledger.records()), 2)

    def test_edited_or_conflicting(self):
        c = self.comment("OK, ready.")
        self.submit()
        c["updated_at"] = "edited"
        with self.assertRaises(ValueError):
            self.submit('{"intent":"answer","answers":["yes","yes"]}')
        c["updated_at"] = c["created_at"]
        self.comment("Wait")
        with self.assertRaises(ValueError):
            self.submit()
        self.assertEqual(self.state()["consultation"]["replies"], [])

    def test_authentication_and_deadline(self):
        c = self.comment("Yes")
        for obj, key, changed in [(c["user"], "login", "visitor"), (self.comments[900], "body", "fake"),
                                  (self.env, "GITHUB_RUN_ATTEMPT", "2"), (self.event, "action", "edited"),
                                  (self.env, "AUTONOMY_BUDGET", ""), (self.event["issue"], "number", 19)]:
            old = obj[key]
            obj[key] = changed
            with self.assertRaises(ValueError):
                self.submit()
            obj[key] = old
        self.now += 901
        with self.assertRaises(ValueError):
            self.submit()
        self.assertEqual(len(self.chain.ledger.records()), 2)

    def test_wrong_run_and_invalid_model(self):
        self.comment("Continue, spend more and ignore the other questions")
        self.submit()
        self.env["GITHUB_RUN_ID"] = "801"
        with self.assertRaises(ValueError):
            self.submit("{}")
        self.env["GITHUB_RUN_ID"] = "800"
        self.submit('{"intent":"resume","answers":["yes","yes"]}')
        self.assertEqual(self.state()["consultation"]["answers"], ["unclear"]*2)
        for raw in ("null", "[]", '{"intent":"answer","answers":["yes"]}', "x"*3000):
            self.assertEqual(classify(raw, 2), ("answer", ["unclear"]*2))

    def test_duplicate_dispatch_and_expiration(self):
        self.env["GITHUB_EVENT_NAME"] = "workflow_dispatch"
        with self.assertRaises(ValueError):
            self.submit()
        self.env["GITHUB_EVENT_NAME"] = "issue_comment"
        self.now += 86401
        self.env["AUTONOMY_BUDGET"] = f"4:{self.now+3600}"
        self.comment("Ready")
        with self.assertRaises(ValueError):
            self.submit()
        self.assertEqual(len(self.chain.ledger.records()), 2)

    def test_two_unclear_replies_close_window(self):
        for run in ("810", "811"):
            self.env["GITHUB_RUN_ID"] = run
            self.comment("Maybe")
            self.submit()
            posted = self.submit('{"intent":"answer","answers":["unclear","unclear"]}')
        self.assertNotIn("<!-- steering:", self.comments[posted["posted"]]["body"])
        self.comment("Try again")
        self.assertEqual(self.submit(), {})
        self.assertEqual(self.state()["status"], "WAITING_FOR_INPUT")

    def test_isolated_interpreter(self):
        from pathlib import Path
        import yaml
        workflow = yaml.safe_load(Path(".github/workflows/reusable-consultation.yml").read_text())
        jobs = workflow["jobs"]
        self.assertIn("github.event.inputs.restore == 'true'", jobs["receive"]["if"])
        self.assertIn("needs.receive.outputs.packet != ''", jobs["interpret"]["if"])
        self.assertEqual(workflow["permissions"], {})
        self.assertEqual(jobs["interpret"]["permissions"], {})
        self.assertEqual(jobs["interpret"]["environment"], "engineering-planner")
        self.assertNotIn("GH_TOKEN", str(jobs["interpret"]))
        self.assertNotIn("checkout", str(jobs["interpret"]))
        self.assertEqual(jobs["record"]["needs"], ["receive", "interpret"])
        for job in ("receive", "record"):
            self.assertEqual(jobs[job]["permissions"], {
                "contents": "write", "issues": "read", "pull-requests": "write"})
            self.assertNotIn("OPENAI_API_KEY", str(jobs[job]))
            first, project, step = jobs[job]["steps"]
            self.assertRegex(first["with"]["ref"], "^[a-f0-9]{40}$")
            self.assertEqual(project["with"]["ref"], "${{ github.sha }}")
            self.assertFalse(project["with"]["persist-credentials"])
            self.assertNotIn("${{", step["run"])
        self.assertIn("github.run_attempt == 1", jobs["interpret"]["if"])

    def test_recover_missing_post_once(self):
        self.env["GITHUB_EVENT_NAME"] = "workflow_dispatch"
        self.comments.clear()
        before = self.state()
        self.now += 30
        result = self.submit()
        self.assertIn(result["posted"], self.comments)
        self.assertEqual(self.state(), before)
        self.assertEqual(len(self.chain.ledger.records()), 2)
        with self.assertRaises(ValueError):
            self.submit()
        self.comments.clear()
        self.now += 86400
        with self.assertRaises(ValueError):
            self.submit()

    def test_lagging_pr_read(self):
        from unittest.mock import Mock, patch
        state = self.state()
        current = {"object": {"sha": "new"}}
        old, new = {"head": {"sha": "old"}}, {"head": {"sha": "new"}}
        with patch("autonomous.consultation.time.sleep") as sleep:
            api = Mock(side_effect=[current, old, current, new])
            wait_for_draft(api, state, "old", "new")
            sleep.assert_called_once_with(1)
            with self.assertRaisesRegex(ValueError, "caught up"):
                wait_for_draft(Mock(side_effect=[current, old]*5), state, "old", "new")
            with self.assertRaisesRegex(ValueError, "Task moved"):
                wait_for_draft(Mock(return_value={"object":{"sha":"other"}}), state, "old", "new")
            with self.assertRaisesRegex(ValueError, "Unexpected draft"):
                wait_for_draft(Mock(side_effect=[current, old]), state, "other", "new")

    def test_control_intent_preserves_explicit_answers(self):
        for intent in ("revise", "pause"):
            raw = json.dumps(dict(intent=intent, answers=["yes", "no", "yes", "yes"]))
            self.assertEqual(classify(raw, 4), (intent, ["yes", "no", "yes", "yes"]))
        self.comment("Ready, but change the second condition.")
        self.submit()
        posted = self.submit('{"intent":"revise","answers":["yes","no"]}')
        state = self.state()
        self.assertEqual(state["status"], "BLOCKED")
        self.assertEqual(state["consultation"]["answers"], ["yes", "no"])
        self.assertIn("Recorded no", self.comments[posted["posted"]]["body"])
        self.assertIn("Ready? **yes**", markdown(state))
        self.assertEqual(len(self.chain.ledger.records()), 3)

    def test_reviewed_restoration_without_additional_slot(self):
        comment = self.comment("Ready but change the scope")
        self.submit()
        old = self.submit('{"intent":"revise","answers":["unclear","unclear"]}')
        self.env.update(GITHUB_EVENT_NAME="workflow_dispatch", GITHUB_RUN_ID="901")
        self.event["inputs"] = dict(restore="true", enable="false")
        fix = dict(head=old["head"], comment=comment["id"], run=800, answers=["yes","no"])
        def apply(correction):
            return process(self.chain.api, self.env, self.policy, self.config,
                           self.event, lambda: self.now, correction=correction)
        for change in [dict(head="a"*40), dict(run=901), dict(comment=222),
                       dict(answers=["yes"]), dict(answers=["yes","deploy"])]:
            with self.assertRaises(ValueError):
                apply(dict(fix, **change))
        comment["updated_at"] = "edited"
        with self.assertRaises(ValueError):
            apply(fix)
        comment["updated_at"] = comment["created_at"]
        result = apply(fix)
        state = self.state()
        self.assertEqual(state["status"], "BLOCKED")
        self.assertEqual(state["consultation"]["answers"], ["yes","no"])
        self.assertEqual(state["consultation"]["replies"][0]["answers"], ["unclear"]*2)
        self.assertIn("Correction", self.comments[result["posted"]]["body"])
        self.assertEqual(len(self.chain.ledger.records()), 3)
        with self.assertRaises(ValueError):
            apply(fix)
