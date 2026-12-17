"""Task writer. No inference, container, shell or evaluation of candidate code."""
import hmac
import json
import re
from pathlib import Path

from .controller import fields, number, require
from .execution_pool import BRANCH, PATH, MAX_BYTES
from .planner import read_file
from .scoped_worker import digest, live, reviewed, snapshot
from .store import TaskStore
from .verification import binding, sign, validate_handoff


def authenticate(check, request, handoff, evidence, key):
    fields(evidence, "report", "signature")
    report = evidence["report"]
    fields(report, "check", "request", "handoff", "outcome")
    signature = evidence["signature"]
    require(type(signature) is str and re.fullmatch("[a-f0-9]{64}", signature)
            and hmac.compare_digest(sign(key, report), signature), "Unauthenticated result")
    require(report["outcome"] in ("PASSED", "FAILED", "CHECK_ERROR"), "Invalid outcome")
    require(report == dict(binding(check, request, handoff), outcome=report["outcome"]),
            "Stale result")
    validate_handoff(check, request, handoff)
    return report


def reservation(api, repo, request):
    ledger = request["ledger"]
    require(re.fullmatch("[0-9a-f]{40}", ledger), "Invalid reservation commit")
    row = request["scope"]
    require(row.get("purpose", "execution") == "execution", "Not an execution receipt")
    branch, path = ((BRANCH, PATH) if "purpose" in row else
                    ("execution-budget/ledger", ".autonomous/execution-budget.json"))
    current = api(f"/git/ref/heads/{branch}")["object"]["sha"]
    if current != ledger:
        require(api(f"/compare/{ledger}...{current}?per_page=1")["status"] == "ahead",
                "Detached reservation")
    commit = api(f"/commits/{ledger}")
    require((commit.get("author") or {}).get("login") == "github-actions[bot]"
            and commit["commit"]["verification"]["verified"] is True, "Unsigned reservation")
    data = json.loads(read_file(api, path, ledger, MAX_BYTES))
    require(data["repository"] == repo and digest(data["reservations"][-1]) == digest(request["scope"]),
            "Wrong reservation")
    return data["reservations"]


def publish(api, check, request, handoff, evidence, key, *, checks=None):
    """Receive the original trusted request and check independently of worker output."""
    report = authenticate(check, request, handoff, evidence, key)
    return _publish_authenticated(api, check, request, handoff, report, checks)


def _publish_authenticated(api, check, request, handoff, report, checks):
    policy, row = check.policy, request["scope"]
    head, n = row["head"], number(row["milestone"])
    if checks is None:
        require(n == 1, "Later work requires verified continuation")
        state = reviewed(api, policy, head, row["pr"])
    else:
        from .handoffs import recover, select
        state, items = recover(api, checks, head, row["pr"])
        require(select(state, items, checks) == check, "Unexpected continuation check")
    review = state["plan_review"]
    require(row["attempt"] == 1 and row["comment"] == review["comment"]
            and n <= row["through"] == review["through"]
            and state["requirements"] == request["requirement"]
            and state["milestones"][n-1]["title"] == request["milestone"]
            and digest(snapshot(api, policy, head)) == digest(request["files"]), "Task changed")
    reservation(api, policy.repository, request)
    return _write(api, state, check, request, handoff, report)


def _write(api, state, check, request, handoff, report):
    row = request["scope"]
    files = {}
    passed = report["outcome"] == "PASSED"
    record = dict(report=report, scope=row, ledger=request["ledger"], check_name=check.name, usage=request["usage"],
                  verified_facts=check.expected if passed else None)
    record["file_digest"] = digest(handoff["candidate"]["content"]) if passed and check.policy.output else None
    if passed and check.policy.output is not None:
        files[check.policy.output] = handoff["candidate"]["content"]
    return commit_record(api, state, record, files)


def commit_record(api, state, record, files, *, guard=None):
    """Commit one receipt and checkpoint, including candidate files only on success."""
    row, report = record["scope"], record["report"]
    require(not files or report["outcome"] == "PASSED", "Cannot publish failed changes")
    head, branch = row["head"], state["branch"]
    run = number(row["run"])
    base = TaskStore(Path("."), state["repository"], state["issue"]).directory.as_posix()
    path = f"{base}/verification/{row['milestone']}-{run}.json"
    tree = api(f"/git/trees/{head}?recursive=1")
    require(tree["truncated"] is False and not any(
        entry["path"].casefold() == path.casefold() or
        (path.casefold().startswith(entry["path"].casefold() + "/") and entry["type"] != "tree")
        for entry in tree["tree"]), "Unsafe evidence path")
    entries = [dict(path=path, type="blob", mode="100644", content=json.dumps(record, indent=2) + "\n")]
    from .handoffs import checkpoint_files
    entries.extend(checkpoint_files(api, state, record))
    entries.extend(dict(path=name, type="blob", mode="100644", content=content)
                   for name, content in files.items())
    parent = api(f"/git/commits/{head}")["tree"]["sha"]
    update = api("/git/trees", "POST", base_tree=parent, tree=entries)
    message = f"Verification {report['outcome']} for issue #{state['issue']}, milestone {row['milestone']}, run {run}"
    commit = api("/git/commits", "POST", tree=update["sha"], parents=[head], message=message)
    live(api, state, head)
    if guard:
        guard()
    require(api(f"/git/ref/heads/{branch}")["object"]["sha"] == head, "Task head moved")
    result = api(f"/git/refs/heads/{branch}", "PATCH", sha=commit["sha"], force=False)
    require(result["object"]["sha"] == commit["sha"], "Unconfirmed publication")
    return dict(commit=commit["sha"], path=path, outcome=report["outcome"])
