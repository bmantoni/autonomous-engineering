"""Offline installation and migration checks for the standard callers."""
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from autonomous import adopt as ae


OLD = "1" * 40
NEW = "2" * 40
FIRST, SECOND = ae.CALLERS


class Adoption(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        (self.root / ".git").mkdir()
        self.source = {path: ae.normalized((ae.SOURCE / "examples" / Path(path).name).read_bytes())
                       for path in ae.CALLERS}
        self.git = patch.object(ae, "git", side_effect=self.lookup)
        self.git.start()
        self.addCleanup(self.git.stop)

    def lookup(self, *args):
        if args[0] == "rev-parse":
            return NEW.encode()
        revision, _, path = args[-1].partition(":")
        if revision not in (OLD, NEW):
            raise subprocess.CalledProcessError(1, "git")
        if args[1] == "-t":
            return b"commit\n"
        self.assertTrue(path.startswith("examples/"))
        return self.source[".github/workflows/" + Path(path).name] + (
            b"# previous release\n" if revision == OLD else b"")

    def run_command(self, command, revision=None):
        return ae.adopt(command, self.root, revision)[0]

    def write(self, name, data):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)

    def snapshot(self):
        return {p.relative_to(self.root).as_posix(): p.read_bytes()
                for p in self.root.rglob("*") if p.is_file()}

    def test_fresh_and_repeat(self):
        self.assertEqual(self.run_command("check"), 1)
        self.assertEqual(list(self.root.iterdir()), [self.root / ".git"])
        self.assertEqual(self.run_command("install"), 0)
        snapshot = self.snapshot()
        self.assertEqual(snapshot, ae.bundle(NEW))
        for command in ("check", "upgrade", "install"):
            with patch.object(ae, "apply", side_effect=AssertionError):
                self.assertEqual(self.run_command(command), 0)

    def test_import_existing_pair_preserving_settings_and_line_endings(self):
        for path, data in self.source.items():
            self.write(path, data.replace(b"\n", b"\r\n"))
        self.write(".engineering/policy.json", b"project")
        self.write(".github/workflows/build.yml", b"custom")
        before = self.snapshot()
        self.assertEqual(self.run_command("install"), 0)
        after = self.snapshot()
        config = json.loads(after.pop(ae.CONFIG))
        self.assertEqual(config["revision"], NEW)
        self.assertEqual(before, after)
        self.assertEqual(self.run_command("check"), 0)

    def test_conflict_before_first_write(self):
        self.write(SECOND, b"local")
        before = self.snapshot()
        for command in ("install", "upgrade", "check"):
            with self.assertRaises(ValueError):
                self.run_command(command)
            self.assertEqual(before, self.snapshot())

    def test_upgrade_and_rollback(self):
        self.run_command("install", OLD)
        before = self.snapshot()
        self.assertEqual(self.run_command("check"), 1)
        with self.assertRaisesRegex(ValueError, "upgrade"):
            self.run_command("install")
        self.assertEqual(before, self.snapshot())
        self.assertEqual(self.run_command("upgrade", NEW), 0)
        self.assertEqual(self.snapshot(), ae.bundle(NEW))
        self.assertEqual(self.run_command("upgrade", OLD), 0)
        self.assertEqual(self.snapshot(), before)

    def test_local_changes_missing_file_and_forged_record(self):
        self.run_command("install", OLD)
        for name in (SECOND, ae.CONFIG, FIRST):
            original = self.snapshot()[name]
            if name == FIRST:
                (self.root / name).unlink()
            elif name == ae.CONFIG:
                self.write(name, original.replace(b'"schema": 1', b'"extra": true, "schema": 1'))
            else:
                self.write(name, b"local changes")
            before = self.snapshot()
            for command in ("check", "upgrade", "install"):
                with self.assertRaisesRegex(ValueError, "drift"):
                    self.run_command(command)
            self.assertEqual(self.snapshot(), before)
            self.write(name, original)

    def test_invalid_revision_unavailable_history_and_moving_pin(self):
        for revision in ("main", "--help", "a" * 40):
            with self.assertRaises(ValueError):
                self.run_command("install", revision)
        self.source[SECOND] = self.source[SECOND].split(b"@")[0] + b"@main\n"
        with self.assertRaisesRegex(ValueError, "pins"):
            self.run_command("install")
        self.assertFalse(self.snapshot())

    def test_interrupted_write_restores_old_pair(self):
        self.run_command("install", OLD)
        before = self.snapshot()
        replace = ae.replace

        def fail_second(path, data):
            if path == self.root / SECOND:
                raise OSError("simulated failure")
            replace(path, data)

        with patch.object(ae, "replace", fail_second), self.assertRaises(OSError):
            self.run_command("upgrade")
        self.assertEqual(self.snapshot(), before)

    def test_reparse_point_rejected_even_without_symlink_privileges(self):
        info = type("Info", (), {"st_mode": ae.stat.S_IFDIR,
                                  "st_file_attributes": ae.stat.FILE_ATTRIBUTE_REPARSE_POINT})
        with patch.object(Path, "lstat", return_value=info), self.assertRaisesRegex(ValueError, "Unsafe"):
            ae.read(self.root, FIRST)

    def test_equivalent_revision_does_not_churn_config(self):
        self.run_command("install", NEW)
        before = self.snapshot()
        with patch.object(ae, "git", side_effect=lambda *args: self.lookup(
                *[arg.replace("3"*40, NEW) for arg in args])):
            self.assertEqual(self.run_command("upgrade", "3"*40), 0)
        self.assertEqual(before, self.snapshot())

    def test_linked_directory_is_not_followed(self):
        outside = self.root / "other"
        outside.mkdir()
        try:
            (self.root / ".github").symlink_to(outside, target_is_directory=True)
        except OSError:
            self.skipTest("Creating a symlink requires OS permission")
        with self.assertRaisesRegex(ValueError, "Unsafe"):
            self.run_command("install")
        self.assertFalse(list(outside.iterdir()))



class FrameworkInstallation(unittest.TestCase):
    def test_installed_pair_matches_recorded_release(self):
        # The working examples may already target a future release.
        record = json.loads((ae.SOURCE / ae.CONFIG).read_bytes())
        for path, expected in ae.bundle(record["revision"]).items():
            with self.subTest(path=path):
                self.assertEqual(ae.normalized(ae.read(ae.SOURCE, path)), expected)

    def test_standard_intake_replaces_trial_listener(self):
        import yaml

        self.assertFalse((ae.SOURCE / ".github/workflows/intake.yml").exists())
        workflow = ae.SOURCE / ".github/workflows/engineering.yml"
        triggers = yaml.load(workflow.read_bytes(), Loader=yaml.BaseLoader)["on"]
        self.assertIn("labeled", triggers["issues"]["types"])
        self.assertEqual(triggers["workflow_dispatch"]["inputs"]["approve"]["default"], "false")
