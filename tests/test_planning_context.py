import json
from pathlib import Path
import subprocess
import tempfile
import unittest

from autonomous import planning_context as context
from autonomous.planner import validate
from tests.test_planner import item, answer


class Checkout(unittest.TestCase):
    def test_agent_can_choose_files_across_the_pinned_tree(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "source"
            project = root / "project"

            def git(*args):
                return subprocess.check_output(["git", "-C", source, *args]).decode().strip()

            source.mkdir()
            git("init", "-q")
            paths = ["AGENTS.md", "lib/AGENTS.override.md", ".github/workflows/check.yml",
                     ".engineering/policy.json", "docs/context.md", "tests/example.exs"]
            paths.extend(f"lib/file{i}.ex" for i in range(25))
            files = dict.fromkeys(paths, "tracked")
            files.update({".env": "hidden", ".codex/config.toml": "hooks", "binary": "a\0b",
                          "key.txt": "ghp_" + "x"*24, "big.txt": "x"*(context.MAX_BYTES+1)})
            for name, data in files.items():
                path = source / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(data)
            git("add", "-f", ".")
            git("-c", "user.name=test", "-c", "user.email=test@example.org", "commit", "-qm", "base")
            (source / "AGENTS.md").write_text("local edit")
            (source / "other").write_text("untracked")
            with self.assertRaises(ValueError):
                context.prepare(source, "0"*40, project)
            context.prepare(source, git("rev-parse", "HEAD"), project)
            self.assertEqual({p.relative_to(project).as_posix(): p.read_text()
                              for p in project.rglob("*") if p.is_file()}, dict.fromkeys(paths, "tracked"))
            (source / "AGENTS.md").write_text("ghp_" + "x"*24)
            git("-c", "user.name=test", "-c", "user.email=test@example.org", "commit", "-qam", "unsafe")
            with self.assertRaisesRegex(ValueError, "guidance"):
                context.prepare(source, git("rev-parse", "HEAD"), root / "unsafe")

    def test_bounded_request_and_independent_evidence(self):
        state = dict(repository="org/project", requirements="feature", criteria=["works"])
        for request in ("a"*48001, "ghp_" + "a"*24):
            with self.assertRaises(ValueError):
                context.snapshot("base", dict(state, requirements=request))
        with self.assertRaises(ValueError):
            context.evidence(lambda _: dict(truncated=True), "base")
        entries = [dict(mode=mode, path=path, type="blob", size=1) for mode, path in
                   [("120000", "link"), ("100644", ".env"), ("100644", ".github/workflows/ci.yml")]]
        result = context.evidence(lambda _: dict(tree=entries, truncated=False), "base")
        self.assertEqual(list(result), [".github/workflows/ci.yml"])


class Proposal(unittest.TestCase):
    def test_no_context_only_allows_questions(self):
        question = dict(item(1), approval="clarify", questions=["Which input?"],
                        scope=[], evidence=[], capabilities=["inspect"])
        self.assertEqual(validate(answer(question), 1, sources=set()), [question])
        for changes in (dict(questions=[]), dict(capabilities=["edit"]), dict(scope=["example.py"])):
            with self.assertRaises(ValueError):
                validate(answer(dict(question, **changes)), 1, sources=set())

    def test_reject_unseen_evidence_unsafe_paths_and_ungated_actions(self):
        for change in (dict(scope=["../file"]), dict(scope=[".env"]), dict(scope=[]), dict(scope=[".github/workflows/ci.yml"]),
                       dict(evidence=["elsewhere.py"]), dict(evidence=[]), dict(evidence=[{}]),
                       dict(capabilities=["admin"]), dict(capabilities=["deployment"]),
                       dict(capabilities=["spend"]), dict(capabilities=["destructive"]),
                       dict(capabilities=["edit", "edit"]), dict(questions=["Owner decision?"]),
                       dict(approval="clarify"), dict(risk="ghp_" + "a"*24)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                validate(answer(dict(item(1), **change)), 1, sources={"README.md"})

    def test_old_proposals_replay_only(self):
        legacy = item(1)
        for field in ("scope", "evidence", "capabilities", "questions"):
            del legacy[field]
        self.assertEqual(validate(answer(legacy), 1), [legacy])
        with self.assertRaises(ValueError):
            validate(answer(legacy), 1, sources={"README.md"})
