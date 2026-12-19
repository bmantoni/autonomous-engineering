"""Recover one authenticated task head and select at most one fresh worker per run."""
import json
import re
import tempfile
from dataclasses import asdict
from pathlib import Path

from .controller import number, replay, require
from .planner import read_file, signed, validate
from .scoped_worker import _prepare, digest, reviewed
from .store import TaskStore, matches_report


def _load(api, root, repo, issue, head):
    require(re.fullmatch("[a-f0-9]{40}", head), "Invalid task head")
    task = TaskStore(root, repo, issue)
    task.directory.mkdir(parents=True)
    base = task.directory.relative_to(root).as_posix()
    task.path.write_bytes(read_file(api, base + "/state.json", head, 200000).encode())
    doc = task.inspect()
    require(matches_report(doc["state"], read_file(api, base + "/progress.md", head, 200000)),
            "Stale progress report")
    return task, base, doc


def checkpoint_files(api, state, record):
    row = record["scope"]
    n, outcome = row["milestone"], record["report"]["outcome"]
    passed = outcome == "PASSED"
    if not passed:
        step = "Inspect the failure receipt. No automatic retry."
    elif n == len(state["milestones"]):
        step = "Review the completed draft."
    elif n == row["through"]:
        step = "Owner review required before additional work."
    else:
        step = f"Check authorization and budget for milestone {n+1}."
    with tempfile.TemporaryDirectory() as tmp:
        task, base, doc = _load(api, Path(tmp), state["repository"], state["issue"], row["head"])
        require(digest(doc["state"]) == digest(state), "Mismatched publication state")
        task.apply(state["revision"], "verify" if passed else "fail", next_action=step,
                   milestone=n, run=row["run"], parent=row["head"], outcome=outcome,
                   receipt=digest(record), usage=record["usage"],
                   **({"cycle": row["cycle"]} if "cycle" in row else {}),
                   **({"repair": row["repair"]} if "repair" in row else {}),
                   **({"stage": row["stage"]} if "stage" in row else {}))
        require(task.path.stat().st_size <= 200000 and task.tracker.stat().st_size <= 200000,
                "Checkpoint exceeds recovery limits")
        return [dict(path=base + "/" + p.name, type="blob", mode="100644",
                     content=p.read_bytes().decode()) for p in (task.path, task.tracker)]


def _check(checks, state, n):
    require(1 <= n <= len(checks), "Missing trusted check")
    check = checks[n-1]
    policy = check.policy
    require((policy.repository, policy.issue, policy.proposal, policy.milestone) ==
            (state["repository"], state["issue"], state["plan_review"]["head"], n),
            "Wrong milestone policy")
    return check


def select(state, items, checks):
    if state["status"] in ("BLOCKED", "READY_FOR_REVIEW", "CANCELLED") or (
            state["activity"].startswith("steer_") and state["activity"] != "steer_resume"):
        return None
    n = len(state.get("handoffs", [])) + 1
    if n > number(state["plan_review"]["through"]):
        return None
    require(state["active"] is None and
            ((n == 1 and state["activity"] == "plan_review" and state["status"] == "WAITING_FOR_INPUT")
             or (state["activity"] == "steer_resume" and state["status"] == "IMPLEMENTING")
             or (n > 1 and state["activity"] == "verify" and state["status"] == "IMPLEMENTING")),
            "Task is not eligible for a worker")
    item = items[n-1]
    require(item["approval"] == "review" and all(
        0 < dep < n and state["milestones"][dep-1]["status"] == "VERIFIED"
        for dep in item["depends_on"]), "Owner gate or unmet dependency")
    return _check(checks, state, n)


def recover(api, checks, head, pr):
    """Walk signed publication parents back to the exact review, never a branch tip guess."""
    from .publication import reservation

    require(checks and checks[0].policy.milestone == 1, "Missing initial check")
    first = checks[0].policy
    with tempfile.TemporaryDirectory() as tmp:
        _, base, doc = _load(api, Path(tmp), first.repository, first.issue, head)
    state = doc["state"]
    events = doc["events"]
    start = next(i + 1 for i, e in enumerate(events) if e["action"] == "plan_review")
    history = events[start:]
    cursor = head
    for entry in reversed(history):
        event = entry["data"]
        if entry["action"].startswith("steer_"):
            from .owner_replies import message
            require(signed(api, cursor, message(first.issue, entry)) == event["parent"],
                    "Unexpected steering parent")
            cursor = event["parent"]
            continue
        require(entry["action"] in ("verify", "fail"), "Unknown handoff")
        n, run, outcome = event["milestone"], event["run"], event["outcome"]
        check = _check(checks, state, n)
        message = f"Verification {outcome} for issue #{first.issue}, milestone {n}, run {run}"
        parent = signed(api, cursor, message)
        path = f"{base}/verification/{n}-{run}.json"
        receipt = json.loads(read_file(api, path, head, 32000))
        row, report = receipt["scope"], receipt["report"]
        review = state["plan_review"]
        require(parent == event["parent"] == row["head"] and digest(receipt) == event["receipt"]
                and (row["issue"], row["pr"], row["proposal"], row["comment"], row["through"],
                     row["milestone"], row["run"], row["attempt"]) ==
                    (first.issue, pr, first.proposal, review["comment"], review["through"], n, run, 1)
                and event.get("stage") == row.get("stage")
                and report["outcome"] == outcome and report["check"] == digest(asdict(check))
                and receipt["check_name"] == check.name, "Invalid verification receipt")
        reservation(api, first.repository, receipt)
        if outcome == "PASSED":
            require(digest(receipt["verified_facts"]) == digest(check.expected), "Wrong verified facts")
            if check.policy.output:
                content = read_file(api, check.policy.output, head, 16000)
                require(digest(content) == receipt["file_digest"], "Verified file changed")
        cursor = parent
    initial = reviewed(api, first, cursor, pr, current=head)
    if state["activity"] == "steer_resume":
        from .owner_replies import validate_resume
        validate_resume(api, state, state["resume_reply"])
    require(len(doc["events"]) == initial["revision"] + len(history)
            and digest(replay(doc["events"][:initial["revision"]])) == digest(initial),
            "History diverged from approved review")
    raw = read_file(api, base + "/proposal.json", head, 24000)
    require(raw == read_file(api, base + "/proposal.json", first.proposal, 24000), "Proposal changed")
    return state, validate(raw, len(state["criteria"]))


def advance(api, env, checks, head, pr, clock):
    """Start one eligible handoff. None means a durable stop. Exceptions must stop the caller."""
    state, items = recover(api, checks, head, pr)
    check = select(state, items, checks)
    if check is None:
        return None
    return _prepare(api, env, check.policy, state, head, clock)


def drive(api, checks, head, pr, clock, next_run, execute):
    """Coordinate trusted run adapters. Never infer success from the adapter's verdict."""
    state, items = recover(api, checks, head, pr)
    while True:
        check = select(state, items, checks)
        if check is None:
            return dict(head=head, status=state["status"], verified=sum(
                m["status"] == "VERIFIED" for m in state["milestones"]))
        env = next_run(head, check.policy.milestone)
        request = _prepare(api, env, check.policy, state, head, clock)
        run = request["scope"]["run"]
        # The adapter returns a commit ID only. Reauthenticate the resulting branch
        # and its evidence before permitting another reservation.
        child = execute(check, request)
        updated, items = recover(api, checks, child, pr)
        require(updated["revision"] == state["revision"] + 1 and updated.get("handoffs")
                and updated["handoffs"][-1]["parent"] == head
                and updated["handoffs"][-1]["run"] == run, "Unexpected worker commit")
        state, head = updated, child
