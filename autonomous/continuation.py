"""Two bounded slots. The branch checkpoint is the only cross-slot state."""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from .controller import require
from .intake import GitHub
from .store import TaskStore
from .worker import REPO, candidate, isolated

ISSUE, PR = 25, 26
BRANCH = "task/issue-25"
BASE = "1487a87b8e5b6de596e419d9e794c7b060da1364"
# This specific run stopped before model execution (run_codex was skipped).
UNBILLED_HEAD = "c9e0143437268f6bd89a694b49093c164b9fb0a8"
PLAN = {
    1: ("autonomous/counts.py", "milestone_counts", ("statuses",)),
    2: ("autonomous/progress.py", "progress_label", ("verified", "total")),
}
CASES = [[], ["VERIFIED"], ["TESTED"], ["VERIFIED", "UNKNOWN", "VERIFIED"],
         ["IMPLEMENTED", "verified", "BLOCKED"], ["VERIFIED"] * 7 + ["PLANNED"] * 4]
PAIRS = [(0, 0), (0, 5), (1, 3), (2, 3), (7, 11), (99, 100), (10**20-1, 10**20)]
HARNESS = """
import json, sys
counts, label, cases, pairs = json.load(sys.stdin)
ns = {}
exec(counts, ns)
results = []
for items in cases:
    before = list(items)
    value = ns['milestone_counts'](items)
    assert type(value) is tuple and len(value) == 2 and all(type(x) is int for x in value)
    assert before == items
    results.append(value)
labels = []
if label:
    scope = {}
    exec(label, scope)
    labels = [scope['progress_label'](*v) for v in pairs + results]
print(json.dumps([results, labels]))
"""


def validate(slot, counts, label, runner=isolated):
    require(bool(counts) and bool(label) == (slot == 2), "Missing or unexpected source")
    values = [[items.count("VERIFIED"), len(items)] for items in CASES]
    expected = []
    if slot == 2:
        expected = [f"{v}/{t} verified ({100*v//t if t else 0}%)" for v, t in PAIRS + values]
    actual = json.loads(runner(HARNESS, [counts, label, CASES, PAIRS]))
    require(actual == [values, expected], "Independent milestone checks failed")


def decode(slot, env, plan=PLAN):
    path, function, parameters = plan[slot]
    return candidate(env["PAYLOAD"], env["REPORT"], target=path, function=function,
                     parameters=parameters)


def claim(task, slot, run, head=None):
    require(slot in PLAN, "Milestone budget exhausted")
    state = task.load()
    if head == UNBILLED_HEAD and slot == 1:
        require(state["status"] == "BLOCKED" and state["active"] == 1 and
                state["revision"] == 6 and state["pending"].endswith("/49193412599"),
                "Unexpected recovery checkpoint")
        task.apply(6, "resume", reason="Run 49193412599 skipped Codex. Key forwarding repaired.",
                   next_action=f"Run {run} claimed milestone 1. Inspect before retrying.")
        return True
    if state["status"] == "PLANNING":
        require(slot == 1 and state["revision"] == 2 and len(state["criteria"]) == 2,
                "Expected a two-criterion intake")
        for i, (_, function, _) in PLAN.items():
            state = task.apply(state["revision"], "plan", title=function, criterion=i,
                               next_action="Begin first unverified criterion")
    if state["status"] not in {"IMPLEMENTING", "PLANNING"}:
        return False
    if state["active"] is not None:
        return False  # Never bill again for an interrupted claim.
    items = state["milestones"]
    require([(m["title"], m["criterion"]) for m in items] ==
            [(spec[1], i) for i, spec in PLAN.items()], "Plan changed")
    if any(m["status"] != "VERIFIED" for m in items[:slot - 1]):
        return False
    if items[slot - 1]["status"] != "PLANNED":
        return False
    task.apply(state["revision"], "begin", milestone=slot,
               next_action=f"Run {run} claimed milestone {slot}. Inspect before retrying.")
    return True


def finish(task, slot, run, source, plan=PLAN, review=True):
    state = task.load()
    require(state["active"] == slot and state["next"].startswith(f"Run {run} claimed "),
            "Stale invocation")
    url = f"https://github.com/{REPO}/actions/runs/{run}"
    if source is None:
        return task.apply(state["revision"], "block", reason=f"Milestone {slot} failed. {url}",
                          next_action="Review failed job. No automatic retry.")
    digest = hashlib.sha256(source.encode()).hexdigest()
    for action, detail in [("implement", f"{plan[slot][0]} SHA256 {digest}"),
                           ("test", f"Isolated checks passed. {url}"),
                           ("verify", f"Matched independent expectations for criterion {slot}. {url}")]:
        state = task.apply(state["revision"], action, evidence=detail,
                           next_action="Continue to the next unverified criterion.")
    if review and slot == len(plan):
        state = task.apply(state["revision"], "review", next_action="Review both helpers and evidence.")
    return state


def git(*args):
    return subprocess.check_output(["git", *args])


def load_task(api, root, policy=None):
    policy = policy or sys.modules[__name__]
    head = api(f"/git/ref/heads/{policy.BRANCH}")["object"]["sha"]
    pr = api(f"/pulls/{policy.PR}")
    require(pr["draft"] and pr["state"] == "open" and pr["base"]["ref"] == "main"
            and pr["head"]["repo"]["full_name"] == REPO and pr["head"]["ref"] == policy.BRANCH
            and pr["head"]["sha"] == head, "Draft changed")
    task = TaskStore(root, REPO, policy.ISSUE)
    state_path = task.path.relative_to(root).as_posix()
    tracker = task.tracker.relative_to(root).as_posix()
    git("merge-base", "--is-ancestor", policy.BASE, head)
    changed = set(git("diff", "--no-renames", "--name-only", policy.BASE, head).decode().splitlines())
    require(changed <= {state_path, tracker, *(spec[0] for spec in policy.PLAN.values())},
            "Unexpected branch changes")
    task.directory.mkdir(parents=True)
    task.path.write_bytes(git("show", f"{head}:{state_path}"))
    state = task.load()
    issue = api(f"/issues/{policy.ISSUE}")
    initial = json.loads(git("show", f"{policy.BASE}:{state_path}"))
    doc = json.loads(task.path.read_bytes())
    require(doc["events"][:len(initial["events"])] == initial["events"] and state["pr"] == policy.PR
            and state["branch"] == policy.BRANCH and issue["state"] == "open"
            and state["requirements"] == issue["title"] + "\n\n" + issue["body"],
            "Task changed or closed")
    for i, (path, _, _) in policy.PLAN.items():
        items = state["milestones"]
        verified = len(items) >= i and items[i - 1]["status"] == "VERIFIED"
        require((path in changed) == verified, "Unexpected milestone file")
        if verified:
            digest = hashlib.sha256(git("show", f"{head}:{path}")).hexdigest()
            require(items[i - 1]["evidence"][0]["detail"] == f"{path} SHA256 {digest}",
                    "Prior source changed")
    return task, head


def save(api, root, task, head, slot, run, source=None, policy=None):
    policy = policy or sys.modules[__name__]
    files = {p.relative_to(root).as_posix(): p.read_text(encoding="utf-8")
             for p in (task.path, task.tracker)}
    if source is not None:
        files[policy.PLAN[slot][0]] = source
    parent = api(f"/git/commits/{head}")
    tree = api("/git/trees", "POST", base_tree=parent["tree"]["sha"],
               tree=[dict(path=k, content=v, type="blob", mode="100644") for k, v in files.items()])
    commit = api("/git/commits", "POST", parents=[head], tree=tree["sha"],
                 message=f"Milestone {slot} · {task.load()['status']} · run {run}")
    api(f"/git/refs/heads/{policy.BRANCH}", "PATCH", sha=commit["sha"], force=False)
    return commit["sha"]


def main(mode, policy=None):
    policy = policy or sys.modules[__name__]
    env = os.environ
    slot, run = int(env["SLOT"]), int(env["GITHUB_RUN_ID"])
    require(slot in policy.PLAN, "Invalid milestone")
    if mode == "check":
        source = decode(slot, env, policy.PLAN)
        prior = git("show", env["CLAIM"] + ":" + policy.PLAN[1][0]).decode() if slot == 2 else source
        policy.validate(slot, prior, source if slot == 2 else None)
        print(f"Milestone {slot} passed independent checks")
        return
    api = GitHub(REPO, env["GH_TOKEN"])
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        task, head = load_task(api, root, policy)
        if hasattr(policy, "guard"):
            policy.guard(api, task, head, mode, slot)
        if mode == "claim":
            if not policy.claim(task, slot, run, head):
                print("No eligible milestone", slot, task.load()["status"])
                return
            sha = save(api, root, task, head, slot, run, policy=policy)
            with open(env["GITHUB_OUTPUT"], "a") as out:
                print(f"claim={sha}", file=out)
                print(f"target={policy.PLAN[slot][0]}", file=out)
        elif mode == "finish":
            require(head == env["CLAIM"], "Branch moved after claim")
            source = decode(slot, env, policy.PLAN) if env["WORKER"] == env["CHECK"] == "success" else None
            state = policy.finish(task, slot, run, source)
            sha = save(api, root, task, head, slot, run, source, policy)
            print(state["status"], sha)
            summary = task.tracker.read_text(encoding="utf-8")
            with open(env["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as out:
                print(summary, file=out)
            if state["status"] in {"READY_FOR_REVIEW", "BLOCKED"}:
                results = [f"- {m['title']} — {m['status']}" for m in state["milestones"]]
                if state["status"] == "BLOCKED":
                    results[slot - 1] = f"- {policy.PLAN[slot][1]} — FAILED. See the run for details."
                api(f"/issues/{policy.PR}/comments", "POST",
                    body="## Outcome\n\n" + "\n".join(results) + "\n\n" + summary
                    + "\n\nScope: fixed examples only. Human review required.")
        else:
            require(mode == "inspect", "Unknown mode")
            print("Recovered", task.load()["status"], head)


if __name__ == "__main__":
    main(sys.argv[1])
