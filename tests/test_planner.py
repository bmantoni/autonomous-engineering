import base64
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
import yaml

from autonomous.intake import intake
from autonomous.planner import process, validate
from tests.test_intake import Remote


def item(i):
    return dict(title=f"Step {i}", criterion=i, depends_on=list(range(1, i)),
                verification="Run unit tests", risk="Changed input", approval="review",
                scope=["main.py"], evidence=["README.md"], capabilities=["edit", "test"], questions=[])


def answer(*items):
    return json.dumps(dict(milestones=items))


class Service(Remote):
    def __init__(self):
        super().__init__()
        from tests.test_planning_pool import Ledger
        self.pool = Ledger()
        self.history = {}
        self.comments = []

    def __call__(self, path, method="GET", **data):
        if (path.startswith("/git/matching-refs/") or "autonomy-budget" in path or
                path == "/commits/commit0" or
                (path == "/git/refs" and "autonomy-budget" in data["ref"]) or
                (path == "/git/trees" and "autonomy-budget" in data["tree"][0]["path"]) or
                (path == "/git/commits" and "planning slot" in data["message"])):
            return self.pool(path, method, **data)
        if path == "/pulls/18":
            return self.pull
        if path == "/issues/18/comments":
            self.comments.append(data["body"])
            return {}
        if path.startswith("/commits/"):
            return self.history[path.split("/")[-1]]
        if path == "/git/trees/base?recursive=1":
            self.blobs = {}
            tree = []
            for name, data in {"README.md": b"Hello", "main.py": b"pass", **getattr(self, "extra", {})}.items():
                sha = hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest()
                self.blobs[sha] = data
                tree.append(dict(type="blob", mode="100644", path=name, size=len(data), sha=sha))
            return dict(tree=tree, truncated=False)
        if path.startswith("/git/blobs/"):
            data = self.blobs[path.split("/")[-1]]
            return dict(size=len(data), encoding="base64", content=base64.b64encode(data).decode())
        result = super().__call__(path, method, **data)
        if path == "/git/trees":
            # GitHub preserves unmodified entries when the writer supplies base_tree.
            self.trees[result["sha"]] = {**self.trees.get(data["base_tree"], {}),
                                         **self.trees[result["sha"]]}
        if path.startswith("/contents/"):
            result["size"] = len(base64.b64decode(result["content"]))
        if path == "/git/commits":
            old = result["sha"]
            result["sha"] = f"{len(self.commits):040x}"
            self.commits[result["sha"]] = self.commits[old]
            self.history[result["sha"]] = dict(author=dict(login="github-actions[bot]"),
                commit=dict(message=data["message"], verification=dict(verified=True)),
                parents=[dict(sha=data["parents"][0])])
        return result


class Planner(unittest.TestCase):
    def test_workflow_isolation(self):
        caller = yaml.safe_load(Path("examples/engineering.yml").read_text())
        self.assertFalse(caller[True]["workflow_dispatch"]["inputs"]["approve"]["default"])
        job = caller["jobs"]["plan"]
        self.assertEqual(job["needs"], "intake")
        self.assertEqual(job["secrets"], {"OPENAI_API_KEY": "${{ secrets.OPENAI_API_KEY }}"})
        self.assertFalse(caller[True]["workflow_dispatch"]["inputs"]["check_only"]["default"])
        self.assertIn("!inputs.check_only", caller["jobs"]["intake"]["if"])
        self.assertIn("needs.intake.result == 'success'", job["if"])
        self.assertIn("vars.AUTONOMY_BUDGET != ''", job["if"])
        self.assertEqual(job["if"].count("("), job["if"].count(")"))
        workflow = yaml.safe_load(Path(".github/workflows/reusable-plan.yml").read_text())
        self.assertEqual(workflow[True]["workflow_call"]["secrets"], {"OPENAI_API_KEY": {"required": True}})
        jobs = workflow["jobs"]
        self.assertEqual(workflow["env"]["AUTONOMY_BUDGET"], "${{ vars.AUTONOMY_BUDGET }}")
        self.assertEqual(jobs["claim"]["outputs"]["deadline"], "${{ steps.reserve.outputs.deadline }}")
        self.assertEqual(jobs["propose"]["steps"][0]["env"]["DEADLINE"], "${{ needs.claim.outputs.deadline }}")
        self.assertEqual(jobs["credential"]["permissions"], {})
        self.assertEqual(jobs["credential"]["environment"], "engineering-planner")
        self.assertEqual(jobs["claim"]["needs"], "credential")
        self.assertIn("github.event.inputs.check_only != 'true'", jobs["claim"]["if"])
        self.assertNotIn("GITHUB_EVENT_NAME", jobs["propose"]["steps"][0]["run"])
        self.assertIn('480 ))" -le "$DEADLINE"', jobs["propose"]["steps"][0]["run"])
        self.assertNotIn("PLAN_GRANT", str(workflow))
        self.assertNotIn("PLAN_GRANT", str(caller))
        model = jobs["propose"]
        self.assertEqual(model["permissions"], {"contents": "read"})
        self.assertEqual(model["needs"], "claim")
        self.assertEqual(model["environment"], "engineering-planner")
        _, controller, source, prepare, action = model["steps"]
        for checkout in (controller, source):
            self.assertRegex(checkout["uses"], r"^actions/checkout@[0-9a-f]{40}$")
            self.assertFalse(checkout["with"]["persist-credentials"])
        self.assertEqual(controller["with"]["ref"], jobs["claim"]["steps"][0]["with"]["ref"])
        self.assertEqual(source["with"]["ref"], "${{ github.sha }}")
        self.assertEqual(source["with"]["repository"], "${{ github.repository }}")
        self.assertIn("autonomous.planning_context", prepare["run"])
        self.assertIn("rm -rf -- controller source", prepare["run"])
        self.assertNotIn("GH_TOKEN", str(model))
        self.assertEqual(action["with"]["working-directory"], "${{ github.workspace }}/project")
        self.assertEqual(action["with"]["safety-strategy"], "drop-sudo")
        for phrase in ("AGENTS.md", "AGENTS.override.md", "nested guidance", "local search"):
            self.assertIn(phrase, action["with"]["prompt"])
        self.assertNotIn("OPENAI_API_KEY", str([jobs["claim"], jobs["publish"]]))
        args = model["steps"][-1]["with"]
        self.assertEqual(args["permission-profile"], ":read-only")
        schema = json.loads(args["output-schema"])
        self.assertEqual(set(schema["properties"]["milestones"]["items"]["required"]), set(item(1)) | {"operation"})
        self.assertNotIn("SOURCES", jobs["publish"]["steps"][-1]["env"])
        review = yaml.safe_load(Path(".github/workflows/reusable-plan-review.yml").read_text())
        revision = review["jobs"]["replan"]["steps"][-1]["with"]
        self.assertEqual(json.loads(revision["output-schema"]), schema)
        self.assertEqual(set(schema["properties"]["briefing"]["required"]),
                         {"changes", "recommendations", "handoffs", "deferred"})
        self.assertIn("resolved question mapping", revision["prompt"])
        for model_args in (revision, args):
            self.assertIn("short verb-led title", model_args["prompt"])
            self.assertIn("require owner judgment", model_args["prompt"])
            self.assertIn(".engineering/operations.json", model_args["prompt"])
            self.assertIn("Never run operations", model_args["prompt"])
            for fact in ("autonomous label", "AE handles eligible implementation",
                         "Check prerequisite changes", "fresh owner approval"):
                self.assertIn(fact, model_args["prompt"])
            props = json.loads(model_args["output-schema"])["properties"]["milestones"]["items"]["properties"]
            self.assertIn("local", props["approval"]["enum"])
            self.assertIn("local", props["capabilities"]["items"]["enum"])
        pins = [job["steps"][0]["with"]["ref"] for job in
                (jobs["claim"], jobs["publish"], review["jobs"]["review"])]
        self.assertEqual(len(set(pins)), 1)
        self.assertRegex(pins[0], "^[a-f0-9]{40}$")

    def setUp(self):
        self.api = Service()
        intake(self.api, "org/project", "org", "issues", 11)
        self.env = dict(ISSUE_NUMBER="11", GITHUB_REPOSITORY="org/project",
                        GITHUB_REF="refs/heads/main", GITHUB_EVENT_NAME="issues",
                        GITHUB_ACTOR="org", GITHUB_TRIGGERING_ACTOR="org", GITHUB_RUN_ATTEMPT="1",
                        AUTONOMY_BUDGET="11:1700001800", GITHUB_RUN_ID="101", GITHUB_SHA="base")

    def call(self, mode="claim", **changes):
        with tempfile.TemporaryDirectory() as tmp:
            event = Path(tmp) / "event.json"
            event.write_text(json.dumps(dict(action="labeled", label=dict(name="autonomous"),
                                             sender=dict(login="org"), issue=self.api.issue)))
            return process(self.api, Path(tmp), {**self.env, **changes, "GITHUB_EVENT_PATH":str(event)},
                           mode, 1700000000)

    def test_handoff(self):
        claim = self.call()
        context = json.loads(claim["payload"])
        self.assertEqual(set(context), {"repository", "base", "request", "criteria", "operations"})
        self.assertEqual(context["operations"], {})
        self.assertEqual(context["base"], "base")
        self.call("finish", CLAIM=claim["claim"], ANSWER=answer(item(1), item(2)))
        files = self.api.trees[self.api.commits[self.api.head]]
        self.assertEqual(len(files), 3)
        self.assertIn("WAITING_FOR_INPUT", next(v for k,v in files.items() if k.endswith(".md")))
        self.assertEqual(len(self.api.comments), 1)
        with self.assertRaises(ValueError):
            self.call()

    def test_tampered_cited_blob_blocks_publication(self):
        claim = self.call()
        original = self.api

        def corrupt(path, *args, **kwargs):
            result = original(path, *args, **kwargs)
            if path.startswith("/git/blobs/"):
                result["content"] = base64.b64encode(b"other").decode()
            return result

        corrupt.issue = original.issue
        self.api = corrupt
        with self.assertRaises(ValueError):
            self.call("finish", CLAIM=claim["claim"], ANSWER=answer(item(1), item(2)))
        self.assertIn("blocked", original.comments[-1])

    def test_catalog_reaches_planner_and_verified_proposal(self):
        from autonomous.operation_catalog import PATH
        spec = dict(purpose="Check a remote service", approval="spend", inputs={"fast":"boolean"},
                    limits=dict(seconds=15, units=1, max_cost_cents=2), checks=["health"])
        self.api.extra = {PATH: json.dumps({"probe":spec}).encode()}
        claim = self.call()
        self.assertEqual(json.loads(claim["payload"])["operations"], {"probe":spec})
        operation = dict(item(2), approval="spend", capabilities=["spend"], scope=[],
                         evidence=[PATH], operation="probe")
        self.call("finish", CLAIM=claim["claim"], ANSWER=answer(dict(item(1), operation=""), operation))
        files = self.api.trees[self.api.commits[self.api.head]]
        self.assertIn("Operation: probe", next(v for k,v in files.items() if k.endswith(".md")))
        self.assertIn("WAITING_FOR_INPUT", next(v for k,v in files.items() if k.endswith(".md")))

    def test_bad_catalog_prevents_reservation(self):
        self.api.extra = {".engineering/operations.json": b'{"probe":{}}'}
        head = self.api.head
        with self.assertRaises(ValueError):
            self.call()
        self.assertEqual(head, self.api.head)
        self.assertIsNone(self.api.pool.head)

    def test_unseen_citation_blocks_publication(self):
        claim = self.call()
        with self.assertRaises(ValueError):
            self.call("finish", CLAIM=claim["claim"],
                      ANSWER=answer(dict(item(1), evidence=["private.py"]), item(2)))
        files = self.api.trees[self.api.commits[self.api.head]]
        self.assertFalse(any(path.endswith("proposal.json") for path in files))

    def test_interrupt_and_wrong_run(self):
        claim = self.call()["claim"]
        with self.assertRaises(ValueError):
            self.call(GITHUB_RUN_ID="102")
        with self.assertRaises(ValueError):
            self.call("finish", CLAIM=claim, GITHUB_RUN_ID="102")
        with self.assertRaises(ValueError):
            self.call("finish", CLAIM="changed")
        self.assertEqual(self.api.head, claim)

    def test_owner_recovery_without_another_reservation(self):
        from datetime import datetime, timezone
        from autonomous.collaboration import route
        from autonomous.plan_review import checkpoint
        from unittest.mock import patch

        claim = self.call()["claim"]
        with self.assertRaisesRegex(ValueError, "Milestone 2 verification has 361"):
            self.call("finish", CLAIM=claim, ANSWER=answer(item(1), dict(item(2), verification="x"*361)))
        self.assertIn("maximum 360", self.api.comments[-1])
        self.assertNotIn("xxx", self.api.comments[-1])
        failed = self.api.head
        now = datetime.now(timezone.utc)
        user = dict(login="org", type="User", id=3)
        comment = dict(id=700, user=user, author_association="OWNER",
                       issue_url="https://api.github.com/repos/org/project/issues/18",
                       created_at=now.isoformat(), updated_at=now.isoformat())
        event = dict(sender=user, action="created", comment=comment,
                     repository=dict(full_name="org/project", default_branch="main"),
                     issue=dict(number=18, pull_request={}))

        def remote(path, *args, **kwargs):
            if path == "/issues/comments/700":
                return comment
            if path == "/compare/base...main?per_page=1":
                return dict(status="ahead")
            return self.api(path, *args, **kwargs)

        def recover(raw, head=failed, run=101):
            comment["body"] = f"/recover-proposal {head} {run}\n~~~json\n{raw}\n~~~"
            with tempfile.TemporaryDirectory() as tmp, patch("autonomous.autonomy_pool.reserve",
                                                             side_effect=AssertionError):
                return route(remote, Path(tmp), dict(self.env, GITHUB_EVENT_NAME="issue_comment"),
                             event, now)

        raw = answer(item(1), dict(item(2), verification="x"*303))
        with self.assertRaises(ValueError):
            recover(raw, run=102)
        with self.assertRaises(ValueError):
            recover(raw, head=claim)
        with self.assertRaises(ValueError):
            recover(answer(item(1), dict(item(2), evidence=["unknown.py"])))
        self.assertEqual(self.api.head, failed)
        self.assertEqual(recover(raw), {})
        with tempfile.TemporaryDirectory() as tmp:
            _, state, items = checkpoint(remote, Path(tmp), "org/project", 11, 18, self.api.head)
        self.assertEqual(state["status"], "WAITING_FOR_INPUT")
        self.assertEqual(state["usage"]["counts"]["planning"], 1)
        self.assertEqual(items, json.loads(raw)["milestones"])
        with self.assertRaises(ValueError):
            recover(raw, head=self.api.head)

    def test_owner_view_keeps_the_contract_and_reads_older_drafts(self):
        from autonomous.store import markdown, matches_report
        items = [item(1), item(2)]
        notes = dict(changes=["One outcome.", "More background."],
                     recommendations=["Start small.", "Additional rationale."],
                     handoffs=["Later input."], deferred=["Later decision."])
        claim = self.call()["claim"]
        self.call("finish", CLAIM=claim, ANSWER=json.dumps(dict(milestones=items, briefing=notes)))
        visible, more = self.api.comments[-1].split("<details>", 1)
        self.assertIn("One outcome.\n\n1. Step 1\n2. Step 2\n\n> Start small.", visible)
        self.assertIn("Should I implement", visible)
        for text in ("More background.", "Additional rationale.", "Later input.", "Later decision."):
            self.assertNotIn(text, visible)
            self.assertIn(text, more)
        files = {Path(k).name: v for k, v in self.api.trees[self.api.commits[self.api.head]].items()}
        self.assertEqual(items, json.loads(files["proposal.json"])["milestones"])
        state = json.loads(files["state.json"])["state"]
        old = markdown(state, legacy=True)
        self.assertNotEqual(old, files["progress.md"])
        for report in (old, files["progress.md"]):
            self.assertTrue(matches_report(state, report))
            self.assertFalse(matches_report(state, report.replace("Changed input", "Other")))
        table, details = files["progress.md"].split("<details>", 1)
        self.assertIn("| 1 | Step 1 |", table)
        self.assertNotIn("Run unit tests", table)
        self.assertIn("Run unit tests", details)

    def test_one_blocking_question_no_approval_or_clipped_advice(self):
        from autonomous.dialogue import message
        first = dict(item(1), approval="clarify", questions=["Which format?"])
        later = dict(item(2), approval="clarify", questions=["Which destination?"])
        note = "x"*300
        rendered = message("head", [first, later], {"status":"WAITING_FOR_INPUT"},
                           dict(changes=["A change."], recommendations=[note]))
        visible, more = rendered.split("<details>", 1)
        self.assertIn("Which format?", visible)
        self.assertNotIn("Which destination?", rendered)
        self.assertNotIn("Should I implement", rendered)
        self.assertNotIn(note, visible)
        self.assertIn(note, more)

    def test_failure_blocks(self):
        claim = self.call()["claim"]
        with self.assertRaises(ValueError):
            self.call("finish", CLAIM=claim, ANSWER="invalid")
        files = self.api.trees[self.api.commits[self.api.head]]
        self.assertIn("BLOCKED", next(v for k,v in files.items() if k.endswith(".md")))
        self.assertEqual(len(files), 2)
        with self.assertRaises(ValueError):
            self.call()

    def test_gates(self):
        for key, value in [("AUTONOMY_BUDGET", ""), ("AUTONOMY_BUDGET", "0:1700001800"),
                           ("AUTONOMY_BUDGET", "11:1700000000"), ("GITHUB_ACTOR", "other"),
                           ("GITHUB_RUN_ATTEMPT", "2"), ("GITHUB_TRIGGERING_ACTOR", "other"),
                           ("GITHUB_REF", "refs/heads/pr"), ("GITHUB_SHA", "new")]:
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.call(**{key: value})
        self.api.issue["labels"] = []
        with self.assertRaises(ValueError):
            self.call()
        self.api.issue["title"] = "Rewritten"
        with self.assertRaises(ValueError):
            self.call(GITHUB_EVENT_NAME="workflow_dispatch", APPROVE="true")

    def test_manual(self):
        with self.assertRaises(ValueError):
            self.call(GITHUB_EVENT_NAME="workflow_dispatch", APPROVE="true", AUTONOMY_BUDGET="")
        with self.assertRaises(ValueError):
            self.call(GITHUB_EVENT_NAME="workflow_dispatch", APPROVE="false")
        self.assertIn("claim", self.call(GITHUB_EVENT_NAME="workflow_dispatch", APPROVE="true"))
        self.assertIsNotNone(self.api.pool.head)

    def test_schema(self):
        for change in [dict(title="Step 1"), dict(title="@owner"), dict(criterion=True),
                       dict(criterion=1), dict(depends_on=[2]), dict(depends_on=[1, 1]),
                       dict(depends_on=[False]), dict(command="run"), dict(risk=""),
                       dict(approval="approved"), dict(verification="bad\ntext")]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                validate(answer(item(1), {**item(2), **change}), 2)
