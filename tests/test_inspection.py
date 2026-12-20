import json
import tempfile
import unittest
from pathlib import Path

from autonomous import TaskStore
from autonomous.inspection import select, tracker_matches


class InspectionTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.task = self.create("sample/project")

    def create(self, repo):
        task = TaskStore(self.root, repo, 42)
        task.create(requirements="Read café", criteria=["Preserve Unicode"],
                    branch="task/42", next_action="Plan")
        return task

    def test_selection(self):
        self.assertEqual(select(self.root, 42).path, self.task.path)
        other = self.create("sample/other")
        with self.assertRaisesRegex(ValueError, "Ambiguous"):
            select(self.root, 42)
        self.assertEqual(select(self.root, 42, "Sample/Other").path, other.path)

    def test_missing_does_not_create_task(self):
        with self.assertRaises(FileNotFoundError):
            select(self.root, 7)
        absent = select(self.root, 7, "sample/project")
        with self.assertRaises(FileNotFoundError):
            absent.inspect()
        self.assertFalse(absent.directory.exists())

    def test_no_repair_or_lock(self):
        task = self.task
        state = task.inspect()["state"]
        self.assertTrue(tracker_matches(task, state))
        task.tracker.write_bytes(task.tracker.read_bytes().replace(b"\n", b"\r\n"))
        self.assertTrue(tracker_matches(task, state))
        (task.directory / ".writer.lock").unlink(missing_ok=True)
        for content in (b"stale", b"\xff", None):
            if content is None:
                task.tracker.unlink()
            else:
                task.tracker.write_bytes(content)
            self.assertEqual(task.inspect()["state"], state)
            self.assertFalse(tracker_matches(task, state))
            self.assertEqual(task.tracker.read_bytes() if task.tracker.exists() else None, content)
            self.assertFalse((task.directory / ".writer.lock").exists())

    def test_corruption(self):
        doc = self.task.inspect()
        for key, value in (("version", 2), ("checksum", ""), ("state", {}), ("events", [])):
            with self.subTest(key=key):
                self.task.path.write_text(json.dumps({**doc, key: value}), encoding="utf-8")
                with self.assertRaises(ValueError):
                    self.task.inspect()

    def test_wrong_identity(self):
        other = self.create("sample/other")
        self.task.path.write_bytes(other.path.read_bytes())
        with self.assertRaisesRegex(ValueError, "Wrong task"):
            self.task.inspect()
