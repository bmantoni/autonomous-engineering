import json
from pathlib import Path
import tempfile
import unittest

from autonomous import implementation, independent, path_policy, planner
from autonomous.scoped_worker import digest
from tests.test_planner import item


class Protected(unittest.TestCase):
    def test_boundaries(self):
        paths = ["Lib/Pinned", "src/trusted.py"]
        for name in ("lib/pinned", "LIB/pinned/x", "src/TRUSTED.py", "lib", ".github/workflows/a.yml",
                     ".engineering/check.py", ".autonomous/state.json", ".git/config", "other/.env",
                     "src/../x", "src\\x", "src/Api_key.txt", "private.pem", "src/AGENTS.md",
                     "CODEOWNERS", "Terraform/x", "infra/config", "example.tf", "deploy/file",
                     "sub/Dockerfile", "keys/id_rsa", "x./a"):
            self.assertFalse(path_policy.allowed(name, paths), name)
        for name in ("lib/pinned2/code.py", "tests/test_value.py", "docs/guide.md"):
            self.assertTrue(path_policy.allowed(name, paths), name)

    def test_approval_discloses_flexible_scope(self):
        from autonomous.dialogue import message
        state = dict(status="WAITING_FOR_INPUT")
        exact = item(1)
        flexible = dict(exact, path_policy=digest([]))
        self.assertIn("unprotected files", message("head", [flexible], state, {}))
        self.assertNotIn("unprotected files", message("head", [exact], state, {}))

    def test_protection_cannot_be_supplied_by_planner_or_weakened(self):
        step = dict(item(1), path_policy=digest(["vendor"]))
        with self.assertRaises(ValueError):
            planner.validate(json.dumps(dict(milestones=[step])), 1, sources={"README.md"})
        request = dict(milestone=step, targets={"main.py": None}, protected=["vendor"])
        checks = [dict(name="unit", python="print(1)", stdout="1\n")]
        independent.validate(dict(protected=["vendor"], checks=checks), request)
        for config in (dict(editable=["main.py"]), dict(protected=[], editable=["main.py"]),
                       dict(protected=["vendor", "Vendor"]), dict(protected=["dir/../a"]),
                       dict(protected=["*"]), dict(protected=None), dict(protected=[])):
            with self.assertRaises(ValueError):
                independent.validate(dict(config, checks=checks), request)
        with tempfile.TemporaryDirectory() as tmp:
            edit = dict(path="vendor/new.py", before="", after="change")
            for req in (request, dict(request, protected=[])):
                with self.assertRaises(ValueError):
                    implementation.changes(Path(tmp), req, [edit])
