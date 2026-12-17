"""Verify downloaded bytes against a fresh checkout without extracting or executing them."""
import hashlib
import json
import os
from pathlib import Path
from zipfile import ZipFile

work = json.loads(os.environ["WORK"])
order = work["order"]
if order["operation"] != "package-docs" or order["gate"] != "local":
    raise SystemExit("Wrong operation")
artifact = Path(os.environ["AE_RESULT"])
expected = Path("README.md").read_bytes()
with ZipFile(artifact) as package:
    if sorted(package.namelist()) != ["README.md", "REVISION"]:
        raise SystemExit("Unexpected archive entries")
    if package.getinfo("README.md").file_size != len(expected) or package.getinfo("REVISION").file_size != 40:
        raise SystemExit("Unexpected archive size")
    checks = dict(contents=package.read("README.md") == expected,
                  revision=package.read("REVISION") == order["revision"].encode())
if not all(checks.values()):
    raise SystemExit("Archive does not match the reviewed revision")
with artifact.open("rb") as stream:
    sha = hashlib.file_digest(stream, "sha256").hexdigest()
report = dict(approval=work["approval"], run=work["run"], sha256=sha, checks=checks)
with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf8") as output:
    print("evidence=" + json.dumps(report, separators=(",", ":")), file=output)
