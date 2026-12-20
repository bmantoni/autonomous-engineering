import tempfile
import unittest
from copy import deepcopy
from datetime import datetime, timedelta, timezone
from pathlib import Path
import yaml

from autonomous import TaskStore
from autonomous.intake import intake
from autonomous.plan_review import decision, process
from autonomous.planner import process as plan
from tests.test_planner import Service, answer, item


class Workflow(unittest.TestCase):
    def test_minimal_review_permissions(self):
        workflow = yaml.safe_load(Path(".github/workflows/reusable-plan-review.yml").read_text())
        caller = yaml.safe_load(Path("examples/plan-review.yml").read_text())
        self.assertEqual(caller[True]["workflow_dispatch"]["inputs"]["mode"]["default"], "check")
        self.assertTrue(workflow[True]["workflow_call"]["secrets"]["OPENAI_API_KEY"]["required"])
        jobs = workflow["jobs"]
        for call in (caller["jobs"]["review"], jobs["execute"]):
            self.assertEqual(call["secrets"], {"OPENAI_API_KEY": "${{ secrets.OPENAI_API_KEY }}"})
        check = jobs["credential"]
        self.assertEqual(check["environment"], "engineering-planner")
        self.assertEqual(check["permissions"], {})
        self.assertEqual(len(check["steps"]), 1)
        self.assertIn("secrets.OPENAI_API_KEY", str(check["steps"]))
        self.assertEqual(jobs["review"]["needs"], "credential")
        self.assertIn("needs.credential.result == 'success'", jobs["review"]["steps"][1]["env"]["AUTONOMY_BUDGET"])
        self.assertIn("inputs.mode == 'retry'", jobs["review"]["if"])
        self.assertIn("github.event.inputs.pr", jobs["review"]["concurrency"]["group"])
        self.assertIn("reconsider", caller[True]["workflow_dispatch"]["inputs"]["mode"]["options"])
        self.assertIn("inputs.mode == 'reconsider'", jobs["review"]["if"])
        self.assertIn("inputs.mode == 'reconsider'", jobs["replan"]["if"])
        self.assertNotIn("inputs.mode == 'retry'", jobs["replan"]["if"])
        for job in ("replan", "execute", "notify"):
            self.assertIn("github.event_name == 'issue_comment'", jobs[job]["if"])
        self.assertEqual(workflow["permissions"], {})
        job = workflow["jobs"]["review"]
        self.assertEqual(job["permissions"], {"contents": "write", "issues": "read", "pull-requests": "write"})
        self.assertIn("github.actor == github.repository_owner", job["if"])
        self.assertIn("github.event_name == 'issue_comment'", job["if"])
        checkout, review = job["steps"]
        self.assertRegex(checkout["uses"], r"^actions/checkout@[0-9a-f]{40}$")
        self.assertEqual(checkout["with"]["repository"], "bmantoni/autonomous-engineering")
        self.assertRegex(checkout["with"]["ref"], r"^[0-9a-f]{40}$")
        self.assertFalse(checkout["with"]["persist-credentials"])
        self.assertEqual(review["run"], "python -B -m autonomous.collaboration")
        self.assertEqual(set(review["env"]), {"GH_TOKEN", "AUTONOMY_BUDGET"})
        model, record, notify = (workflow["jobs"][k] for k in ("interpret", "record", "notify"))
        self.assertEqual(model["permissions"], {})
        self.assertNotIn("checkout", str(model))
        self.assertIn("needs.review.outputs.ticket", model["if"])
        self.assertNotIn("GH_TOKEN", str(model))
        self.assertNotIn("OPENAI_API_KEY", str([job, record, notify]))
        self.assertEqual(record["steps"][0], checkout)
        self.assertEqual(notify["steps"][0], checkout)
        self.assertEqual(notify["permissions"]["contents"], "read")
        recovery = jobs["recover"]
        self.assertIn("recover", caller[True]["workflow_dispatch"]["inputs"]["mode"]["options"])
        self.assertIn("always()", recovery["if"])
        self.assertIn("github.actor == github.repository_owner", recovery["if"])
        self.assertIn("inputs.mode == 'recover'", recovery["if"])
        self.assertEqual(recovery["steps"][0], checkout)
        self.assertEqual(recovery["steps"][1]["run"], "python -B -m autonomous.interruption")
        self.assertNotIn("OPENAI_API_KEY", str(recovery))
        self.assertNotIn("outputs.answer", str(recovery))
        self.assertEqual(set(record["outputs"]), {"revision", "issue", "pr", "proposal", "anchor", "slots"})
        self.assertTrue(all("steps.resolve.outputs." in v for v in record["outputs"].values()))
        self.assertIn("github.event.comment.user.login == github.repository_owner", job["if"])
        import json
        schema = json.loads(model["steps"][-1]["with"]["output-schema"])
        self.assertEqual(set(schema["required"]), {"intent", "answers", "through"})
        self.assertEqual(set(schema["properties"]["intent"]["enum"]),
                         {"answer", "revise", "clarify", "pause", "approve", "resume"})
        replan, propose = workflow["jobs"]["replan"], workflow["jobs"]["propose"]
        self.assertEqual(replan["permissions"], {"contents": "read"})
        self.assertEqual(replan["steps"][-1]["with"]["permission-profile"], ":read-only")
        self.assertNotIn("GH_TOKEN", str(replan))
        self.assertEqual(propose["steps"][0], checkout)
        self.assertNotIn("outputs", propose)
        worker = workflow["jobs"]["execute"]
        self.assertEqual(worker["uses"], "./.github/workflows/reusable-implementation.yml")
        self.assertEqual(worker["strategy"]["max-parallel"], 1)
        self.assertTrue(worker["strategy"]["fail-fast"])
        self.assertEqual(worker["strategy"]["matrix"]["slot"], "${{ fromJSON(needs.record.outputs.slots || needs.review.outputs.slots || '[]') }}")
        self.assertTrue(worker["with"]["publish"])
        self.assertIn("vars.AUTONOMY_BUDGET", worker["if"])
        self.assertNotIn("startsWith", job["if"])
        self.assertEqual(worker["needs"], ["review", "record"])
        self.assertIn("needs.record.result == 'success'", worker["if"])
        self.assertIn("needs.record.result == 'skipped'", worker["if"])
        self.assertNotIn("needs.interpret", str(worker))
        self.assertIn("needs.record.outputs.anchor", worker["with"]["head"])
        self.assertIn("needs.review.outputs.anchor", worker["with"]["head"])


class Review(unittest.TestCase):
    scope = 1
    plan = (item(1), dict(item(2), approval="spend"))

    def setUp(self):
        api = self.api = Service()
        intake(api, "org/project", "org", "issues", 11)
        env = self.env = dict(ISSUE_NUMBER="11", GITHUB_REPOSITORY="org/project",
                              GITHUB_REF="refs/heads/main", GITHUB_EVENT_NAME="workflow_dispatch", APPROVE="true",
                              GITHUB_ACTOR="org", GITHUB_TRIGGERING_ACTOR="org",
                              GITHUB_RUN_ATTEMPT="1", AUTONOMY_BUDGET="11:1700001800",
                              GITHUB_RUN_ID="101", GITHUB_SHA="base")
        for mode in ("claim", "finish"):
            with tempfile.TemporaryDirectory() as tmp:
                result = plan(api, Path(tmp), env, mode, 1700000000)
                if mode == "claim":
                    env.update(CLAIM=result["claim"], ANSWER=answer(*self.plan))
        env["GITHUB_EVENT_NAME"] = "issue_comment"
        head = self.head = "a" * 40
        api.commits[head] = api.commits[api.head]
        api.history[head] = api.history[api.head]
        api.head = api.pull["head"]["sha"] = head
        self.files = api.trees[api.commits[head]]
        self.now = datetime.now(timezone.utc) + timedelta(seconds=2)
        user = dict(id=3, type="User", login="org")
        self.comment = dict(id=700, user=user, author_association="OWNER",
                            issue_url="https://api.github.com/repos/org/project/issues/18",
                            created_at=self.now.isoformat(), updated_at=self.now.isoformat(),
                            body=f"/approve-plan {head} through {self.scope}")
        self.event = dict(sender=deepcopy(user), action="created", comment=deepcopy(self.comment),
                          repository=dict(full_name="org/project", default_branch="main"),
                          issue=dict(number=18, pull_request={}))
        self.compare = "ahead"
        api.writes.clear()

    def remote(self, path, *args, **kwargs):
        if path == "/issues/comments/700":
            return self.comment
        if path == "/compare/base...main?per_page=1":
            return dict(status=self.compare)
        return self.api(path, *args, **kwargs)

    def run_review(self):
        with tempfile.TemporaryDirectory() as tmp:
            process(self.remote, Path(tmp), self.env, self.event, self.now)
            return TaskStore(tmp, "org/project", 11).load()

    def rejected(self):
        with self.assertRaises(ValueError):
            self.run_review()
        self.assertEqual(self.api.writes, [])

    def test_approval_persists_without_starting(self):
        s = self.run_review()
        self.assertEqual(s["plan_review"], dict(head=self.head, comment=700, through=1, changes=None))
        self.assertEqual(s["status"], "WAITING_FOR_INPUT")
        self.assertIsNone(s["active"])
        self.assertNotIn("budget", s)
        self.assertEqual(self.api.writes, ["/git/trees", "/git/commits", "/git/refs/heads/task/issue-11"])
        self.api.writes.clear()
        self.rejected()

    def test_revision_stays_paused(self):
        self.comment["body"] = self.event["comment"]["body"] = f"/revise-plan {self.head} Check record count"
        s = self.run_review()
        self.assertEqual(s["plan_review"]["changes"], "Check record count")
        self.assertIsNone(s["plan_review"]["through"])
        self.assertEqual(s["status"], "WAITING_FOR_INPUT")

    def test_live_gates(self):
        for target, changes in [
                (self.env, dict(GITHUB_RUN_ATTEMPT="2", GITHUB_TRIGGERING_ACTOR="other",
                                GITHUB_REF="refs/heads/task/issue-11", GITHUB_EVENT_NAME="push")),
                (self.event, dict(action="edited")),
                (self.comment, dict(body="edited", updated_at="edited", author_association="MEMBER",
                                    issue_url="https://api.github.com/repos/org/project/issues/12")),
                (self.comment["user"], dict(login="other", id=7, type="Bot")),
                (self.api.issue, dict(title="different", state="closed", labels=[])),
                (self.api.pull, dict(state="closed", draft=False, locked=True)),
                (self.api.pull["head"], dict(repo=dict(full_name="other/project"))),
                (self.api.history[self.head]["commit"]["verification"], dict(verified=False))]:
            for key, bad in changes.items():
                with self.subTest(key=key):
                    saved = target[key] if key in target else None
                    target[key] = bad
                    self.rejected()
                    target[key] = saved
        self.now += timedelta(seconds=901)
        self.rejected()

    def test_altered_proposal_and_origin(self):
        self.compare = "diverged"
        self.rejected()
        self.compare = "ahead"
        path = next(k for k in self.files if k.endswith("proposal.json"))
        self.files[path] = answer(item(1), item(2))
        self.rejected()

    def test_changed_scope_or_evidence_is_not_the_reviewed_checkpoint(self):
        path = next(k for k in self.files if k.endswith("proposal.json"))
        for change in (dict(scope=["other.py"]), dict(evidence=["main.py"]), dict(capabilities=["test"])):
            self.files[path] = answer(dict(self.plan[0], **change), self.plan[1])
            self.rejected()

    def test_scope(self):
        for tail in ("0", "2", "3", "1 and deploy", "1\n"):
            self.comment["body"] = self.event["comment"]["body"] = f"/approve-plan {self.head} through {tail}"
            self.rejected()
        with self.assertRaises(ValueError):
            decision(f"/approve-plan {'b'*40} through 1", self.head, [item(1)])

    def test_racing_branch(self):
        self.api.head = "b" * 40
        self.rejected()
