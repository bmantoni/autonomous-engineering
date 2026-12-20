import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import check_staged
from autonomous import code_review, manual_review


class OwnerReview(unittest.TestCase):
    def test_multiple_edits_and_repeated_context(self):
        old = "unchanged\n" * 150
        new = old.splitlines(True)
        new[11], new[-12] = "first\n", "second\n"
        for before, after in [(old, "".join(new)), ("", "new file\n"), ("no newline", "fixed")]:
            text = before
            for change in manual_review.edits("file.py", before, after):
                if text:
                    self.assertEqual(text.count(change["before"]), 1)
                text = text.replace(change["before"], change["after"], 1)
            self.assertEqual(text, after)

    def test_reviewer_cannot_silently_drop_or_double_count_findings(self):
        packet = dict(previous=[dict(id=1)], source_review=88, head="1"*40, base="a"*40)
        finding = dict(prior=1, severity="major", path="a.py", tree="head", line=1, detail="Open")
        for resolved, findings in [([], []), ([1], [finding]), ([2], []), ([], [finding, finding])]:
            with self.assertRaises(ValueError):
                code_review.render(packet, json.dumps(dict(summary="Check", resolved=resolved, findings=findings)))
        self.assertIn("Reported resolved: 1", code_review.render(packet, json.dumps(
            dict(summary="Checked", resolved=[1], findings=[]))))

    def test_check_staged_uses_index_and_trusted_policy(self):
        for mode, paths in (("editable", ["a.py"]), ("protected", ["release"])):
            with self.subTest(mode=mode):
                self.check_index(mode, paths)

    def check_index(self, mode, paths):
        with tempfile.TemporaryDirectory() as tmp:
            previous = os.getcwd()
            os.chdir(tmp)
            try:
                def git(*args):
                    return subprocess.check_output(["git", *args]).decode().strip()
                git("init", "-q")
                Path(".engineering").mkdir()
                Path(".engineering/verify.py").write_text("print('ok')")
                Path(".engineering/verification.json").write_text(json.dumps({
                    mode: paths, "checks": [dict(name="test", script="verify.py", stdout="ok\n")]}))
                path = Path("a.py")
                path.write_text("old")
                git("add", ".")
                git("-c", "user.name=Test", "-c", "user.email=test@example.org", "commit", "-qm", "base")
                head = git("rev-parse", "HEAD")
                git("update-ref", "refs/remotes/origin/main", head)
                path.write_text("staged")
                git("add", "a.py")
                path.write_text("unstaged")
                Path(".engineering/verification.json").write_text("{}")
                def run(root, spec, image):
                    self.assertEqual((root / "a.py").read_text(), "staged")
                    self.assertEqual(spec["python"], f"{mode.upper()} = {paths!r}\nprint('ok')")
                    return "passed"
                with patch("check_staged.independent.isolated", side_effect=run) as runner, patch(
                        "subprocess.run", side_effect=self.intercept(subprocess.run)):
                    check_staged.check(head, head)
                    runner.assert_called_once()
                    git("add", ".engineering")
                    with self.assertRaises(ValueError):
                        check_staged.check(head, head)
            finally:
                os.chdir(previous)

    @staticmethod
    def intercept(real):
        return lambda cmd, **kwargs: None if cmd[0] == "docker" else real(cmd, **kwargs)
