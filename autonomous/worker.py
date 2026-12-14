"""Controller for one approved file addition. Only the check job runs candidate code."""
import ast
import base64
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from .controller import fields, require, text
from .intake import GitHub
from .store import TaskStore

REPO = "bmantoni/autonomous-engineering"
ISSUE = 22
PR = 24
BRANCH = "task/issue-22"
BASE = "b15c0056be096cad2fbce877f33b4f7b07219263"
TARGET = "autonomous/elapsed.py"
# Docker Official Image, python:3.12-slim, linux/amd64.
IMAGE = "python@sha256:4a68d3169325c47e1bafbb86425220f03fbdff6f079a419e8d39407183288217"
CHECKS = [0, 1, 59, 60, 61, 3599, 3600, 3661, 86400, 360000, 10**24 + 7,
          -1, -3600, True, False, 2.5, "60", None, [], {}]


def expected(value):
    if type(value) is not int:
        return "TypeError"
    if value < 0:
        return "ValueError"
    return f"{value // 3600}:{value // 60 % 60:02}:{value % 60:02}"


def candidate(payload, report, *, target=TARGET, function="format_elapsed", parameters=("seconds",)):
    require(len(payload) <= 24000 and len(report) <= 4096, "Oversized worker output")
    change = json.loads(base64.b64decode(payload, validate=True))
    fields(change, "path", "source")
    result = json.loads(report)
    fields(result, "file", "summary", "test_command", "status")
    require(result["file"] == change["path"] == target, "Unexpected path")
    require(result["status"] == "tested", "Worker reported a blocker")
    text(result["summary"])
    text(result["test_command"])
    source = text(change["source"])
    require(len(source.encode()) <= 8192 and "\0" not in source, "Invalid source")
    tree = ast.parse(source)
    functions = [node for node in tree.body if isinstance(node, ast.FunctionDef)]
    require(len(functions) == 1 and functions[0].name == function
            and not functions[0].decorator_list, "Expected one plain formatter")
    fn = functions[0]
    args = fn.args
    require(tuple(a.arg for a in args.args) == parameters
            and not (args.defaults or args.vararg or args.kwarg or args.kwonlyargs
                     or args.posonlyargs or any(a.annotation for a in args.args) or fn.returns
                     or getattr(fn, "type_params", None)), "Unexpected signature")
    for node in tree.body:
        require(node is functions[0] or (isinstance(node, ast.Expr)
                and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str)),
                "Unexpected module statement")
    for node in ast.walk(tree):
        require(not isinstance(node, (ast.Import, ast.ImportFrom, ast.Global, ast.Nonlocal)),
                "Unexpected imports or global writes")
    return source


# Only standard input crosses into the disposable, offline container.
HARNESS = """
import json, sys
source, values = json.load(sys.stdin)
scope = {}
exec(compile(source, 'elapsed.py', 'exec'), scope)
answers = []
for value in values:
    try:
        result = scope['format_elapsed'](value)
    except (ValueError, TypeError) as exc:
        answers.append(type(exc).__name__)
    else:
        answers.append(['return', result])
print(json.dumps(answers))
"""


def isolated(harness, inputs):
    cmd = ["docker", "run", "--rm", "-i", "--network=none", "--read-only",
           "--cap-drop=ALL", "--security-opt=no-new-privileges", "--user=65534:65534",
           "--pids-limit=32", "--memory=128m", "--cpus=1", IMAGE,
           "python", "-I", "-S", "-B", "-c", harness]
    result = subprocess.run(cmd, input=json.dumps(inputs), text=True,
                            capture_output=True, timeout=90, check=True)
    return result.stdout


def check(source):
    verify_answers(isolated(HARNESS, [source, CHECKS]))


def verify_answers(raw):
    wanted = [expected(v) if type(v) is not int or v < 0 else ["return", expected(v)]
              for v in CHECKS]
    require(json.loads(raw) == wanted, "Independent elapsed-time checks failed")


def fetch(api, root):
    ref = api(f"/git/ref/heads/{BRANCH}")
    require(ref and ref["object"]["sha"] == BASE, "Task head changed")
    pr = api(f"/pulls/{PR}")
    require(pr["state"] == "open" and pr["draft"] and pr["base"]["ref"] == "main"
            and pr["head"]["repo"]["full_name"] == REPO and pr["head"]["ref"] == BRANCH
            and pr["head"]["sha"] == BASE, "Wrong or stale draft PR")
    task = TaskStore(root, REPO, ISSUE)
    task.directory.mkdir(parents=True)
    path = task.path.relative_to(root).as_posix()
    raw = api(f"/contents/{path}?ref={BASE}")
    task.path.write_bytes(base64.b64decode(raw["content"]))
    state = task.load()
    issue = api(f"/issues/{ISSUE}")
    require(issue["state"] == "open" and state["requirements"] ==
            issue["title"] + "\n\n" + issue["body"], "Issue changed")
    require(state["pr"] == PR and state["branch"] == BRANCH and state["revision"] == 2
            and state["status"] == "PLANNING" and len(state["criteria"]) == 1,
            "Not a fresh intake")
    return task


def record(task, run, source=None):
    require(run.isdecimal(), "Invalid run")
    link = f"https://github.com/{REPO}/actions/runs/{run}"
    state = task.load()

    def step(action, next_action, **params):
        nonlocal state
        state = task.apply(state["revision"], action, next_action=next_action, **params)

    step("plan", "Implement formatter", title="Format elapsed seconds", criterion=1)
    step("begin", "Run independent checks", milestone=1)
    if source is None:
        step("block", "Inspect logs before any fresh approval.", reason=f"Worker or checks failed. {link}")
    else:
        digest = hashlib.sha256(source.encode()).hexdigest()
        step("implement", "Check behavior", evidence=f"{TARGET} SHA256 {digest}")
        step("test", "Compare results", evidence=f"{len(CHECKS)} cases passed. {link}")
        step("verify", "Prepare review", evidence=f"Controller matched all expected results. {link}")
        step("review", "Owner review required. No automatic merge.")
    return state


def publish(api, root, task, run, source):
    state = record(task, run, source)
    files = {p.relative_to(root).as_posix(): p.read_text(encoding="utf-8")
             for p in (task.path, task.tracker)}
    if source is not None:
        files[TARGET] = source
    parent = api(f"/git/commits/{BASE}")
    tree = api("/git/trees", "POST", base_tree=parent["tree"]["sha"],
               tree=[dict(path=k, content=v, type="blob", mode="100644") for k, v in files.items()])
    commit = api("/git/commits", "POST", tree=tree["sha"], parents=[BASE],
                 message=f"Worker #{ISSUE} {state['status']} (run {run})")
    api(f"/git/refs/heads/{BRANCH}", "PATCH", sha=commit["sha"], force=False)
    print(state["status"], commit["sha"])


def main(mode):
    env = os.environ
    if mode == "check":
        source = candidate(env["PAYLOAD"], env["REPORT"])
        check(source)
        print(f"{len(CHECKS)} independent checks passed")
        return
    api = GitHub(REPO, env["GH_TOKEN"])
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        task = fetch(api, root)
        if mode == "prepare":
            with open(env["GITHUB_OUTPUT"], "a") as out:
                print(f"base={BASE}", file=out)
        elif mode == "publish":
            source = None
            if env["WORKER"] == env["CHECK"] == "success":
                source = candidate(env["PAYLOAD"], env["REPORT"])
            publish(api, root, task, env["GITHUB_RUN_ID"], source)
        else:
            raise ValueError("Unsupported operation")


if __name__ == "__main__":
    main(sys.argv[1])
