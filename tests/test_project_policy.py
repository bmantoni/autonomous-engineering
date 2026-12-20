"""Exercise this repository's policy independently of the adoption examples."""
import json
from pathlib import Path
import unittest

from autonomous import independent, path_policy
from autonomous.scoped_worker import digest


class ProjectPolicy(unittest.TestCase):
    def test_scope_and_checks(self):
        root = Path(".engineering")
        policy = json.loads((root / "verification.json").read_bytes())
        protected = policy["protected"]
        for path in ("AGENTS.md", ".github/workflows/engineering.yml", ".engineering/verify.py",
                     "examples/plan-review.yml", "tests/fixtures/workflows/worker.yml",
                     "check_staged.py", "autonomous/path_policy.py", "autonomous/independent.py",
                     "autonomous/verified_publication.py", "autonomous/autonomy_pool.py",
                     "autonomous/adopt.py"):
            self.assertFalse(path_policy.allowed(path, protected), path)
        for check in policy["checks"]:
            if "script" in check:
                check["python"] = f"PROTECTED = {protected!r}\n" + (
                    root / check.pop("script")).read_text(encoding="utf8")
            compile(check["python"], check["name"], "exec")
        request = dict(targets=["docs/guide.md", "autonomous/views.py", "tests/test_views.py"],
                       protected=protected,
                       milestone=dict(capabilities=["edit", "test"], path_policy=digest(protected)))
        independent.validate(policy, request)
        request["targets"].append("examples/engineering.yml")
        with self.assertRaisesRegex(ValueError, "Protected target"):
            independent.validate(policy, request)

    def test_workflow_declarations_are_safe_to_materialize(self):
        for workflow in Path(".github/workflows").glob("*.yml"):
            self.assertFalse(independent.sensitive(workflow.as_posix(), workflow.read_bytes()),
                             workflow.name)
