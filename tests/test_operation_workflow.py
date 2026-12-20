from pathlib import Path
import unittest

import yaml


class Workflow(unittest.TestCase):
    def test_project_isolation(self):
        raw = Path("examples/project-operation.yml").read_text()
        workflow = yaml.safe_load(raw)
        self.assertEqual(set(workflow[True]), {"workflow_dispatch"})
        self.assertNotIn("AUTONOMY_BUDGET", raw)
        self.assertEqual(workflow["permissions"], {})
        jobs = workflow["jobs"]
        self.assertEqual(set(jobs), {"claim", "execute", "local_build", "verify", "record"})
        self.assertIn("github.actor == github.repository_owner", jobs["claim"]["if"])
        self.assertIn("github.triggering_actor == github.repository_owner", jobs["claim"]["if"])
        pins = set()
        for name, job in jobs.items():
            self.assertIn("github.run_attempt == 1", job["if"])
            self.assertEqual("secrets." in str(job), name == "execute")
            self.assertEqual(job["permissions"]["contents"], "write" if name in ("claim","record") else "read")
            for step in job["steps"]:
                if "-artifact@" in step.get("uses", ""):
                    self.assertRegex(step["uses"], r"^actions/(upload|download)-artifact@[0-9a-f]{40}$")
                    continue
                if "uses" in step:
                    self.assertRegex(step["uses"], r"^actions/checkout@[0-9a-f]{40}$")
                    self.assertFalse(step["with"]["persist-credentials"])
                    if step["with"]["path"] == "controller":
                        pins.add(step["with"]["ref"])
                    else:
                        self.assertEqual(step["with"]["ref"], "${{ github.sha }}")
            self.assertNotIn("AUTONOMY_BUDGET", str(job))
        self.assertEqual(len(pins), 1)
        self.assertRegex(pins.pop(), r"^[a-f0-9]{40}$")
        local = jobs["local_build"]
        self.assertNotIn("environment", local)
        self.assertNotIn("PROVIDER_TOKEN", str(local))
        self.assertIn("gate == 'local'", local["if"])
        self.assertIn("operations confirm", local["steps"][-3]["run"])
        self.assertIn("timeout --kill-after", local["steps"][-2]["run"])
        upload = local["steps"][-1]
        download = jobs["verify"]["steps"][1]
        self.assertIn("upload-artifact@", upload["uses"])
        self.assertIn("download-artifact@", download["uses"])
        self.assertEqual(upload["with"]["name"], download["with"]["name"])
        self.assertIn("sha256sum", str(jobs["verify"]))
        self.assertIn("needs.verify.outputs.digest", str(jobs["record"]))
        execute = jobs["execute"]
        self.assertNotIn("gate == 'local'", execute["if"])
        for gate in ("deployment", "spend"):
            self.assertIn(f"gate == '{gate}'", execute["if"])
        self.assertIn("needs.claim.outputs.work != ''", execute["if"])
        self.assertIn("operations confirm", execute["steps"][-2]["run"])
        self.assertIn("timeout --kill-after", execute["steps"][-1]["run"])
        self.assertEqual(execute["environment"], "project-operation")
        self.assertNotIn("outputs", execute)
        self.assertIn("needs.verify.outputs.evidence", str(jobs["record"]))
        self.assertIn("always()", jobs["record"]["if"])
