"""Run the workflow collector against a disposable copy of the pinned Git checkout."""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml

from autonomous import worker
from tests.test_worker import GOOD, REPORT


def main():
    flow = yaml.safe_load(Path("tests/fixtures/workflows/worker.yml").read_text())
    code = flow["jobs"]["implement"]["steps"][2]["run"]
    with tempfile.TemporaryDirectory() as tmp:
        repo = Path(tmp) / "checkout"
        subprocess.run(["git", "clone", "--local", "--quiet", ".", repo], check=True)
        subprocess.run(["git", "checkout", "--quiet", worker.BASE], cwd=repo, check=True)
        (repo / worker.TARGET).write_text(GOOD, encoding="utf8")
        out = Path(tmp) / "outputs"

        def collect():
            return subprocess.run([sys.executable, "-c", code], cwd=repo,
                                  env=dict(os.environ, BASE=worker.BASE, GITHUB_OUTPUT=str(out)),
                                  capture_output=True, text=True, timeout=20)

        result = collect()
        assert result.returncode == 0, result.stderr
        payload = out.read_text().strip().split("=", 1)[1]
        assert worker.candidate(payload, json.dumps(REPORT)) == GOOD
        for extra in ["README.md", "untracked.py", "__pycache__/ignored.pyc"]:
            file = repo / extra
            file.parent.mkdir(exist_ok=True)
            old = file.read_bytes() if file.exists() else None
            file.write_bytes(b"temporary test")
            assert "Expected exactly one new file" in collect().stderr, extra
            if old is None:
                file.unlink()
            else:
                file.write_bytes(old)
        print("Accepted target and rejected tracked, untracked and ignored edits")


if __name__ == "__main__":
    main()
