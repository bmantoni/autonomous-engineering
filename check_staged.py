"""Run the current trusted project checks on a snapshot of the Git index."""
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from autonomous import independent
from autonomous.controller import require
from autonomous.scoped_worker import _json


def check(head, base):
    def git(*args):
        return subprocess.check_output(["git", *args])

    require(all(re.fullmatch("[0-9a-f]{40}", value) for value in (head, base)), "Use full revisions")
    require(git("rev-parse", "HEAD").decode().strip() == head and
            git("rev-parse", "refs/remotes/origin/main").decode().strip() == base,
            "Draft or trusted main changed. Fetch and refresh the handoff.")
    paths = git("diff", "--cached", "--name-only", "-z", "--no-renames", head).decode().split("\0")[:-1]
    require(paths and not git("diff", "--cached", "--diff-filter=D", "--name-only", head),
            "Stage edits or additions only")
    policy = _json(git("show", base + ":.engineering/verification.json").decode())
    for spec in policy["checks"]:
        if "script" in spec:
            name = spec.pop("script")
            require("python" not in spec and re.fullmatch(r"[a-zA-Z0-9_-]+\.py", name), "Invalid script")
            variable = "PROTECTED" if "protected" in policy else "EDITABLE"
            spec["python"] = f"{variable} = {policy[variable.lower()]!r}\n" + git(
                "show", base + ":.engineering/" + name).decode()
    independent.validate(policy, dict(targets=paths, milestone=dict(capabilities=["test"])))
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "candidate"
        independent.materialize(Path.cwd(), head, root, staged=True)
        subprocess.run(["docker", "pull", independent.IMAGE], check=True, timeout=90)
        image = independent.build_image(policy.get("wheels", []))
        try:
            for spec in policy["checks"]:
                status = independent.isolated(root, spec, image)
                print(spec["name"], status)
                require(status == "passed", "Staged verification failed")
        finally:
            if image != independent.IMAGE:
                subprocess.run(["docker", "image", "rm", image], check=False, timeout=30)


if __name__ == "__main__":
    check(*sys.argv[1:])
