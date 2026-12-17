"""Install and compare the standard callers from a trusted local AE checkout."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile

SOURCE = Path(__file__).resolve().parents[1]
UPSTREAM = "bmantoni/autonomous-engineering"
CONFIG = ".engineering/ae.json"
CALLERS = {
    ".github/workflows/engineering.yml": ["reusable-intake.yml", "reusable-plan.yml"],
    ".github/workflows/plan-review.yml": ["reusable-plan-review.yml"],
}


def git(*args):
    # Only the trusted checkout supplies commands and workflow content.
    return subprocess.run(["git", "--no-replace-objects", *args], cwd=SOURCE,
                          env=dict(os.environ, GIT_NO_LAZY_FETCH="1"), check=True,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE).stdout


def normalized(data):
    return data.replace(b"\r\n", b"\n")


def bundle(revision):
    if not isinstance(revision, str) or not re.fullmatch("[0-9a-f]{40}", revision):
        raise ValueError("Use a full lowercase AE commit SHA")
    try:
        if git("cat-file", "-t", revision).strip() != b"commit":
            raise ValueError("Expected an AE commit")
        files = {}
        for path, expected in CALLERS.items():
            data = normalized(git("cat-file", "blob", f"{revision}:examples/{Path(path).name}"))
            uses = re.findall(r"(?m)^\s*uses:\s*(\S+)", data.decode("utf8"))
            prefix = UPSTREAM + "/.github/workflows/"
            if len(uses) != len(expected) or any(
                not re.fullmatch(re.escape(prefix + name) + "@[0-9a-f]{40}", ref)
                for ref, name in zip(uses, expected)
            ):
                raise ValueError(f"Unexpected reusable workflow pins in {path}")
            files[path] = data
    except subprocess.CalledProcessError as error:
        raise ValueError(f"Missing AE commit or examples at {revision}. Check local history.") from error
    record = dict(schema=1, source=UPSTREAM, revision=revision,
                  workflows={path: hashlib.sha256(data).hexdigest() for path, data in files.items()})
    files[CONFIG] = (json.dumps(record, indent=2) + "\n").encode()
    return files


def read(root, name):
    path = root
    parts = Path(name).parts
    for i, part in enumerate(parts):
        path /= part
        try:
            info = path.lstat()
        except FileNotFoundError:
            return None
        linked = getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
        expected = stat.S_ISREG if i == len(parts) - 1 else stat.S_ISDIR
        if linked or not expected(info.st_mode):
            raise ValueError(f"Unsafe managed path: {path}")
    return path.read_bytes()


def replace(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = tempfile.NamedTemporaryFile(dir=path.parent, delete=False)
    staged = Path(tmp.name)
    try:
        with tmp:
            tmp.write(data)
        os.replace(staged, path)
    finally:
        staged.unlink(missing_ok=True)


def apply(root, before, changes):
    # Write the installation record last. Never roll back over a concurrent edit.
    written = []
    try:
        for name, data in changes.items():
            if read(root, name) != before[name]:
                raise ValueError(f"Changed during adoption: {name}")
            replace(root / name, data)
            written.append(name)
    except (OSError, ValueError):
        for name in reversed(written):
            if read(root, name) == changes[name]:
                if before[name] is None:
                    (root / name).unlink()
                else:
                    replace(root / name, before[name])
        raise


def adopt(command, root, revision=None):
    if command not in ("check", "install", "upgrade"):
        raise ValueError("Unknown adoption command")
    root = root.resolve(strict=True)
    if not root.is_dir() or not (root / ".git").exists():
        raise ValueError("Select the root of a local Git checkout")
    if root.samefile(SOURCE):
        raise ValueError("Select a separate adopting repository")
    if revision is None:
        revision = git("rev-parse", "HEAD").decode().strip()
    target = bundle(revision)
    before = {name: read(root, name) for name in target}
    current = {name: normalized(data) if data is not None else None for name, data in before.items()}
    if current[CONFIG] is None:
        if command == "upgrade":
            raise ValueError("Run install first to record the existing version")
        for name in CALLERS:
            if current[name] is not None and current[name] != target[name]:
                raise ValueError(f"Unmanaged conflict: {name}. Compare with the original AE revision.")
        action = "install"
    else:
        record = json.loads(current[CONFIG])
        if not isinstance(record, dict) or record.get("schema") != 1 or record.get("source") != UPSTREAM:
            raise ValueError(f"Unknown installation record: {CONFIG}")
        installed = bundle(record.get("revision"))
        for name in installed:
            if current[name] != installed[name]:
                raise ValueError(f"Local drift: {name}. Review the diff before upgrading.")
        if all(installed[name] == target[name] for name in CALLERS):
            return 0, f"Current: standard callers match {revision} (installed from {record['revision']})"
        if command == "install":
            raise ValueError("Already installed. Use upgrade to change versions.")
        action = "upgrade"

    changes = {name: data for name, data in target.items() if current[name] != data}
    details = f"{action} to {revision}: " + ", ".join(changes)
    if command == "check":
        return 1, "Would " + details
    apply(root, before, changes)
    return 0, "Prepared " + details + "\nReview the working tree and open a PR."


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("install", "check", "upgrade"))
    parser.add_argument("repository", type=Path)
    parser.add_argument("--revision", help="Reviewed full AE commit SHA (default: local AE HEAD)")
    args = parser.parse_args()
    try:
        code, message = adopt(args.command, args.repository, args.revision)
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        print(error, file=sys.stderr)
        return 2
    print(message)
    return code


if __name__ == "__main__":
    sys.exit(main())
