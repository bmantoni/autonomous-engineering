"""Fixed execution policy for the issue 15 draft. Only isolated checks run proposals."""
import json
import subprocess
import sys

from . import continuation as engine
from .controller import require
from .worker import IMAGE, REPO

ISSUE, PR = 15, 33
BRANCH = "task/issue-15"
BASE = "e59ad4047742f4a3630ebd9e1405b8b17656713d"
PLAN = {
    1: ("autonomous/views.py", "task_view", ("command", "doc")),
    2: ("autonomous/validation.py", "validation_result", ("state", "matches")),
}


def guard(api, task, head, mode, slot):
    reply = api("/issues/comments/7694058149")
    require(reply["issue_url"] == f"https://api.github.com/repos/{REPO}/issues/{PR}"
            and reply["user"]["login"] == "bmantoni" and reply["body"].strip() == "Use strict"
            and reply["updated_at"] == reply["created_at"], "Owner decision changed")
    if mode == "inspect" or (mode == "claim" and slot == 1):
        require(head == BASE, "Expected the approved starting checkpoint")
    else:
        commit = api(f"/commits/{head}")
        require(commit["commit"]["verification"]["verified"] and commit["author"]["login"] == "github-actions[bot]",
                "Expected signed Actions publication")
    state = task.load()
    require(state["decisions"][-1]["comment"] == 7694058149 and
            state["decisions"][-1]["decision"] == "Use strict", "Unexpected decision")


def claim(task, slot, run, head=None):
    state = task.load()
    if slot == 1:
        eligible = head == BASE and state["revision"] == 7 and state["status"] == "PLANNING"
    elif slot == 2:
        eligible = (state["revision"] == 11 and state["status"] == "IMPLEMENTING"
                    and state["milestones"][0]["status"] == "VERIFIED"
                    and state["milestones"][0]["evidence"][-1]["detail"].endswith(f"/runs/{run}"))
    else:
        return False
    if not eligible or state["active"] is not None:
        return False
    task.apply(state["revision"], "begin", milestone=slot,
               next_action=f"Run {run} claimed milestone {slot}. Inspect before retrying.")
    return True


def finish(task, slot, run, source):
    state = engine.finish(task, slot, run, source, PLAN, review=False)
    if slot != 2 or source is None:
        return state
    url = f"https://github.com/{REPO}/actions/runs/{run}"
    state = task.apply(state["revision"], "begin", milestone=3, next_action="Record evidence")
    for action, detail in [
        ("implement", f"https://github.com/{REPO}/pull/{PR}#issuecomment-7694058149"),
        ("test", f"Fresh job composed both modules and exercised strict CLI behavior. {url}"),
        ("verify", f"Both independent checks passed on draft #{PR}. {url}"),
    ]:
        state = task.apply(state["revision"], action, evidence=detail, next_action="Review evidence")
    return task.apply(state["revision"], "review", next_action="Owner review of CLI and checks")


HARNESS = """
import json, os, pathlib, subprocess, sys
files, tests = json.load(sys.stdin)
os.chdir('/tmp')
for name, content in files.items():
    path = pathlib.Path(name)
    path.parent.mkdir(exist_ok=True)
    path.write_text(content, encoding='utf-8')
subprocess.run([sys.executable, '-B', '-m', 'unittest', *tests], check=True, timeout=60)
"""


def container(files, tests):
    subprocess.run(["docker", "run", "--rm", "-i", "--network=none", "--read-only",
                    "--tmpfs=/tmp:rw,noexec,nosuid,nodev,size=16m,mode=1777",
                    "--cap-drop=ALL", "--security-opt=no-new-privileges", "--user=65534:65534",
                    "--pids-limit=32", "--memory=128m", "--cpus=1", IMAGE,
                    "python", "-I", "-S", "-B", "-c", HARNESS],
                   input=json.dumps([files, tests]), text=True, check=True, timeout=100,
                   capture_output=True)


def validate(slot, views, validation, runner=container):
    require(slot in PLAN and views and bool(validation) == (slot == 2), "Unexpected sources")
    paths = ["test_cli.py", "test_inspection.py"] + [
        f"autonomous/{name}.py" for name in
        ("__init__", "__main__", "controller", "budget", "store", "inspection")]
    files = {path: engine.git("show", f"{BASE}:{path}").decode() for path in paths}
    files[PLAN[1][0]] = views
    if validation:
        files[PLAN[2][0]] = validation
    runner(files, ["test_inspection", "test_cli.Strict" if validation else "test_cli.Views"])


if __name__ == "__main__":
    engine.main(sys.argv[1], sys.modules[__name__])
