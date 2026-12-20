import base64
import hashlib
import os
import subprocess
import sys
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from autonomous import operations as ops
from autonomous.store import TaskStore
from tests.test_intake import Remote
from tests.test_planner import item, answer


class Operations(unittest.TestCase):
    def setUp(self):
        self.now = 1800000000
        self.sha = "a" * 40
        self.issue = Remote().issue
        self.env = dict(GITHUB_REPOSITORY="org/project", GITHUB_ACTOR="org",
                        GITHUB_TRIGGERING_ACTOR="org", GITHUB_SHA=self.sha, GITHUB_RUN_ID="300",
                        GITHUB_WORKFLOW_REF="org/project/" + ops.WORKFLOW + "@refs/heads/main",
                        GITHUB_REF="refs/heads/main", GITHUB_EVENT_NAME="workflow_dispatch",
                        GITHUB_RUN_ATTEMPT="1", EXECUTION="success", VERIFY="success")
        self.args = dict(issue="11", operation="export", expires=str(self.now+600),
                         approval="preview", parameters='{"count":2,"format":"csv","fast":false}')
        self.event = dict(inputs=self.args, sender=dict(login="org", type="User"),
                          repository=dict(full_name="org/project", default_branch="main"))
        self.spec = dict(purpose="Publish a data export", approval="deployment", inputs=dict(count=dict(min=1, max=5), format=["csv", "json"], fast="boolean"),
                         limits=dict(seconds=120, units=1, max_cost_cents=25), checks=["size", "format"])
        self.files = {self.sha: {}}
        self.refs = {"main": self.sha}
        self.commits = {}
        self.lost = None
        self.task()

    def task(self, gate=None):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            task = TaskStore(root, "org/project", 11)
            task.create(branch="task/issue-11", requirements=self.issue["title"]+"\n\n"+self.issue["body"],
                        criteria=["First"], next_action="Plan")
            def apply(action, **data):
                task.apply(task.load()["revision"], action, next_action="Review", **data)
            apply("attach_pr", pr=18)
            entry = dict(item(1), approval=gate or "review")
            if gate in ("local", "deployment"):
                entry.update(operation="export", capabilities=[gate], scope=[], evidence=[".engineering/operations.json"])
            apply("plan", title=ops.milestone_title(entry), criterion=1)
            if gate:
                (task.directory/"proposal.json").write_text(answer(entry))
                apply("ask", reason="Review")
            else:
                apply("begin", milestone=1)
                for action in ("implement", "test", "verify"):
                    apply(action, evidence="done")
                apply("review")
            self.files[self.sha].update({p.relative_to(root).as_posix(): p.read_text(encoding="utf8")
                                         for p in task.directory.iterdir() if p.suffix in (".md", ".json")})

    def api(self, path, method="GET", **data):
        if path == "/issues/11":
            return self.issue
        if path.startswith("/contents/"):
            name, ref = path[10:].split("?ref=")
            raw = (json.dumps({getattr(self, "operation", "export"):self.spec}) if name == ".engineering/operations.json"
                   else self.files[ref][name]).encode()
            return dict(type="file", size=len(raw), encoding="base64", content=base64.b64encode(raw).decode())
        if path.startswith("/git/ref/heads/"):
            sha = self.refs.get(path.split("/heads/")[1])
            return dict(object=dict(sha=sha)) if sha else None
        if path.startswith("/git/commits/"):
            return dict(tree=dict(sha=path.split("/")[-1]))
        if path == "/git/trees":
            self.tree = data["tree"][0]
            return dict(sha="tree")
        if path == "/git/commits":
            sha = f"{len(self.commits)+1:040x}"
            parent, = data["parents"]
            self.files[sha] = {**self.files[parent], self.tree["path"]: self.tree["content"]}
            self.commits[sha] = dict(author=dict(login="github-actions[bot]"), parents=[dict(sha=parent)],
                                     commit=dict(message=data["message"], verification=dict(verified=True)))
            return dict(sha=sha)
        if path.startswith("/commits/"):
            return self.commits[path.split("/")[-1]]
        if path == "/git/refs":
            name = data["ref"].split("/heads/")[1]
            self.assertEqual(method, "POST")
            if name in self.refs:
                raise RuntimeError("Race")
        else:
            self.assertTrue(path.startswith("/git/refs/heads/"))
            self.assertFalse(data["force"])
            name = path.split("/heads/")[1]
            self.assertEqual(self.refs[name], self.commits[data["sha"]]["parents"][0]["sha"])
        self.refs[name] = data["sha"]
        if self.lost == method:
            raise TimeoutError

    def start(self):
        return ops.start(self.api, self.env, self.event, lambda: self.now)

    def approve(self):
        self.args["approval"] = self.start()["approval"]
        self.assertEqual(list(self.refs), ["main"])

    def dispatch(self):
        self.approve()
        self.work = self.start()
        self.evidence = dict(approval=self.args["approval"], run=300, sha256="f"*64,
                             checks=dict(size=True, format=True))

    def finish(self):
        self.env["EVIDENCE"] = json.dumps(self.evidence)
        return ops.finish(self.api, self.env, self.event, self.work, lambda: self.now)

    def receipt(self):
        files = self.files[self.refs["operations/issue-11/export"]]
        return json.loads(next(v for k,v in files.items() if k.endswith("/operations/export.json")))

    def test_complete_and_replay(self):
        self.dispatch()
        self.assertEqual(self.receipt()["status"], "DISPATCHED")
        self.now += 900
        self.finish()  # Expiry limits dispatch, never suppress reporting.
        self.assertEqual(self.receipt()["evidence"], self.evidence)
        with self.assertRaises(ValueError):
            self.finish()
        self.args["expires"] = str(self.now+600)
        self.args["approval"] = "preview"
        self.args["approval"] = self.start()["approval"]
        with self.assertRaisesRegex(ValueError, "Already claimed"):
            self.start()

    def test_catalog_and_setup_check(self):
        from autonomous.operation_catalog import check, parse
        import contextlib
        import io
        raw = json.dumps(dict(export=self.spec))
        for value in ('{}', '{"export":{},"export":{}}', raw.replace("deployment", "review"),
                      raw.replace("Publish a data export", "ghp_" + "a"*30),
                      raw.replace('"max": 5', '"max": 0')):
            with self.assertRaises(ValueError):
                parse(value)
        with tempfile.TemporaryDirectory() as tmp, contextlib.redirect_stdout(io.StringIO()) as log:
            root = Path(tmp)
            (root/".engineering").mkdir()
            (root/".engineering/operations.json").write_text(raw)
            with self.assertRaisesRegex(ValueError, "Missing regular file"):
                check(root)
            (root/".github/workflows").mkdir(parents=True)
            for path in (ops.WORKFLOW, ".engineering/execute.py", ".engineering/verify.py"):
                (root/path).write_text("raise RuntimeError")
            check(root)
            self.assertIn("export deployment", log.getvalue())

    def test_operation_reference_must_match_catalog(self):
        from autonomous.operation_catalog import PATH
        from autonomous.plan_review import decision
        spec = dict(item(1), operation="export", approval="deployment", capabilities=["deployment"],
                    scope=[], evidence=[PATH])
        for change in (dict(operation="unknown"), dict(operation=""), dict(operation=None),
                       dict(approval="spend", capabilities=["spend"]), dict(evidence=["README.md"]),
                       dict(scope=["main.py"]), dict(capabilities=["deployment", "edit"]),
                       dict(approval="review", capabilities=["inspect"])):
            with self.subTest(change=change), self.assertRaises(ValueError):
                ops.validate(answer(dict(spec, **change)), 1, sources={PATH,"README.md"},
                             operations={"export":self.spec})
        with self.assertRaisesRegex(ValueError, "separate gate"):
            decision(f"/approve-plan {self.sha} through 1", self.sha, [spec])

    def test_wrong_operation_at_boundary(self):
        self.task("deployment")
        self.spec["approval"] = "spend"
        with self.assertRaisesRegex(ValueError, "boundary"):
            self.start()

    def local(self):
        self.spec.update(approval="local", purpose="Package records for review")
        self.spec["limits"]["max_cost_cents"] = 0
        self.task("local")

    def test_local_requires_owner_and_separate_approval(self):
        from autonomous.plan_review import decision
        from autonomous.operation_catalog import PATH
        self.local()
        entry = dict(item(1), operation="export", capabilities=["local"], scope=[],
                     approval="local", evidence=[PATH])
        ops.validate(answer(entry), 1, sources={PATH}, operations={"export":self.spec})
        with self.assertRaisesRegex(ValueError, "separate gate"):
            decision(f"/approve-plan {self.sha} through 1", self.sha, [entry])
        for change in (dict(operation=""), dict(capabilities=["local", "deployment"]),
                       dict(scope=["main.py"]), dict(approval="review")):
            with self.assertRaises(ValueError):
                ops.validate(answer(dict(entry, **change)), 1, sources={PATH}, operations={"export":self.spec})
        self.approve()
        with patch.dict(self.env, GITHUB_ACTOR="visitor"), self.assertRaises(ValueError):
            self.start()
        self.start()
        with self.assertRaisesRegex(ValueError, "Already claimed"):
            self.start()

    def test_local_package_example(self):
        example = Path("examples/local-package").resolve()
        self.operation = "package-docs"
        self.spec = json.loads((example/"operations.json").read_text())[self.operation]
        self.args.update(operation=self.operation, parameters="{}")
        self.dispatch()
        self.env["OPERATION_MODE"] = "local"
        ops.confirm(self.api, self.env, self.event, self.work, lambda: self.now)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            build, verify = root/"build", root/"verify"
            for checkout in (build, verify):
                checkout.mkdir()
                (checkout/"README.md").write_bytes(b"Release notes")
            env = {k:v for k,v in os.environ.items() if k.upper() in ("SYSTEMROOT", "PATH", "TEMP", "TMP")}
            env.update(WORK=json.dumps(self.work), AE_RESULT=str(build/"result.bin"))
            subprocess.run([sys.executable, "-I", "-B", example/"execute.py"], cwd=build, env=env, check=True)
            artifact = (build/"result.bin").read_bytes()
            (verify/"result.bin").write_bytes(artifact)
            env.update(AE_RESULT=str(verify/"result.bin"), GITHUB_OUTPUT=str(root/"output"))
            command = [sys.executable, "-I", "-B", example/"verify.py"]
            subprocess.run(command, cwd=verify, env=env, check=True)
            self.env["ARTIFACT_SHA256"] = hashlib.sha256(artifact).hexdigest()
            self.evidence = json.loads((root/"output").read_text().split("=", 1)[1])
            self.finish()
            (verify/"README.md").write_bytes(b"Different file")
            bad = subprocess.run(command, cwd=verify, env=env, capture_output=True)
            self.assertNotEqual(bad.returncode, 0)

    def test_local_work_order_and_artifact(self):
        self.local()
        self.dispatch()
        self.assertEqual(self.work["order"]["limits"]["max_cost_cents"], 0)
        with self.assertRaisesRegex(ValueError, "Wrong operation runner"):
            ops.confirm(self.api, self.env, self.event, self.work, lambda: self.now)
        self.env.update(OPERATION_MODE="local", ARTIFACT_SHA256=self.evidence["sha256"])
        ops.confirm(self.api, self.env, self.event, self.work, lambda: self.now)
        self.finish()
        self.assertEqual(self.receipt()["status"], "VERIFIED")

    def test_local_rejects_missing_or_changed_artifact(self):
        for value in ("", "c"*64):
            with self.subTest(value=value):
                self.setUp()
                self.local()
                self.dispatch()
                self.env["ARTIFACT_SHA256"] = value
                with self.assertRaisesRegex(ValueError, "failed"):
                    self.finish()
                self.assertEqual(self.receipt()["status"], "FAILED")

    def test_local_cannot_spend_or_change_gate(self):
        for gate, cost in (("local", 1), ("local", False), ("local", 0.0), ("local", -1),
                           ("spend", 0), ("deployment", 0)):
            with patch.dict(self.spec, approval=gate), patch.dict(self.spec["limits"], max_cost_cents=cost):
                with self.assertRaises(ValueError):
                    self.start()
        self.approve()
        self.spec["approval"] = "local"
        self.spec["limits"]["max_cost_cents"] = 0
        with self.assertRaisesRegex(ValueError, "exact operation"):
            self.start()

    def test_boundary(self):
        self.task("review")
        with self.assertRaises(ValueError):
            self.start()
        self.task("deployment")
        self.dispatch()

    def test_public_and_replayed_dispatches(self):
        self.approve()
        for key, value in (("GITHUB_ACTOR", "visitor"), ("GITHUB_TRIGGERING_ACTOR", "visitor"),
                           ("GITHUB_EVENT_NAME", "issue_comment"), ("GITHUB_RUN_ATTEMPT", "2"),
                           ("GITHUB_WORKFLOW_REF", "other"), ("GITHUB_REF", "refs/heads/task")):
            with patch.dict(self.env, {key:value}), self.assertRaises(ValueError):
                self.start()
        for change in (dict(labels=[]), dict(title="changed"), dict(user=dict(login="visitor", type="User"))):
            with patch.dict(self.issue, change), self.assertRaises(ValueError):
                self.start()
        self.assertEqual(list(self.refs), ["main"])

    def test_invalid_types_and_limits(self):
        for params in ('{}', '{"count":true}', '{"count":2,"count":1}', '{"extra":5}'):
            with patch.dict(self.args, parameters=params), self.assertRaises(ValueError):
                self.start()
        for changes in (dict(count=True), dict(count=6), dict(format="exe"), dict(fast=1)):
            values = dict(json.loads(self.args["parameters"]), **changes)
            with patch.dict(self.args, parameters=json.dumps(values)), self.assertRaises(ValueError):
                self.start()
        for changes in (dict(seconds=3601), dict(units=0), dict(max_cost_cents=True)):
            with patch.dict(self.spec["limits"], changes), self.assertRaises(ValueError):
                self.start()

    def test_approval_is_specific_and_expires(self):
        self.approve()
        with patch.dict(self.spec["limits"], seconds=60), self.assertRaises(ValueError):
            self.start()
        for changes in (dict(parameters=self.args["parameters"].replace("csv", "json")),
                        dict(operation="other"), dict(expires=str(self.now+700)), dict(approval="yes")):
            with patch.dict(self.args, changes), self.assertRaises(ValueError):
                self.start()
        self.refs["main"] = "b"*40
        with self.assertRaisesRegex(ValueError, "Stale"):
            self.start()
        self.now += 600
        with self.assertRaisesRegex(ValueError, "expire"):
            self.start()
        self.assertEqual(list(self.refs), ["main"])

    def test_response_lost_before_work_order(self):
        self.approve()
        self.lost = "POST"
        with self.assertRaises(TimeoutError):
            self.start()
        self.assertEqual(self.receipt()["status"], "DISPATCHED")
        with self.assertRaisesRegex(ValueError, "Already claimed"):
            self.start()

    def test_response_lost_after_verification(self):
        self.dispatch()
        self.lost = "PATCH"
        with self.assertRaises(TimeoutError):
            self.finish()
        self.assertEqual(self.receipt()["status"], "VERIFIED")
        with self.assertRaises(ValueError):
            self.start()

    def test_queue_recheck(self):
        self.dispatch()
        def confirm():
            ops.confirm(self.api, self.env, self.event, self.work, lambda: self.now)
        confirm()
        with patch.dict(self.issue, labels=[]), self.assertRaises(ValueError):
            confirm()
        with patch.dict(self.env, GITHUB_RUN_ATTEMPT="2"), self.assertRaises(ValueError):
            confirm()
        self.now += 601
        with self.assertRaises(ValueError):
            confirm()

    def test_simultaneous_dispatches(self):
        self.approve()
        def racing_api(path, method="GET", **data):
            if path == "/git/refs":
                self.work = self.start()
            return self.api(path, method, **data)
        with self.assertRaisesRegex(RuntimeError, "Race"):
            ops.start(racing_api, self.env, self.event, lambda: self.now)
        self.assertEqual(self.refs["operations/issue-11/export"], self.work["claim"])

    def test_partial_failure(self):
        self.dispatch()
        self.env.update(EXECUTION="failure", VERIFY="skipped")
        with self.assertRaisesRegex(ValueError, "failed"):
            self.finish()
        self.assertEqual(self.receipt()["status"], "FAILED")
        with self.assertRaises(ValueError):
            self.start()

    def test_independent_evidence_required(self):
        for change in (dict(run=301), dict(approval="old"), dict(checks=dict(size=True)),
                       dict(checks=dict(size=True, format=False)), dict(sha256="bad"), dict(extra=True)):
            self.setUp()
            self.dispatch()
            self.evidence.update(change)
            with self.assertRaisesRegex(ValueError, "failed"):
                self.finish()
            self.assertEqual(self.receipt()["verification"], "invalid-evidence")
