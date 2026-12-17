"""Example project adapter. Run from the project root after controller confirmation."""
import json
import os
from pathlib import Path
from zipfile import ZipFile

order = json.loads(os.environ["WORK"])["order"]
if (order["operation"] != "package-docs" or order["gate"] != "local"
        or order["limits"]["max_cost_cents"] != 0 or order["inputs"]):
    raise SystemExit("Unexpected packaging order")
with ZipFile(os.environ["AE_RESULT"], "x") as package:
    package.writestr("README.md", Path("README.md").read_bytes())
    package.writestr("REVISION", order["revision"])
