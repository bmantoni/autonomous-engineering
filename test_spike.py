"""Exercise the actual workflow validators locally with synthetic model outputs."""
from contextlib import chdir
import os
import tempfile
from pathlib import Path
from unittest.mock import patch
import yaml

jobs = yaml.load(Path(".github/workflows/spike.yml").read_text(encoding="utf-8-sig"), Loader=yaml.BaseLoader)["jobs"]
with tempfile.TemporaryDirectory() as directory, chdir(directory):

    seed = 12345
    for name, expected in [("start", 24690), ("resume", 609596100)]:
        # The pinned action supplies this flag automatically.
        assert "--skip-git-repo-check" not in jobs[name]["steps"][1]["with"].get("codex-args", "")
        check = jobs[name]["steps"][-1]["run"]
        with patch.dict(os.environ, SEED=str(seed), GITHUB_OUTPUT="output", GITHUB_STEP_SUMMARY="summary"):
            for invalid in [b"", b"0\n", f"{expected}\nextra".encode()]:
                Path("result.txt").write_bytes(invalid)
                try:
                    exec(check, {})
                except SystemExit:
                    continue
                raise AssertionError("Accepted invalid checkpoint")
            Path("result.txt").write_bytes(f"{expected}\n".encode())
            exec(check, {})
            seed = int(Path("output").read_text().splitlines()[-1].split("=")[1])
            assert seed == expected
    print("Two valid and six invalid cases passed")
