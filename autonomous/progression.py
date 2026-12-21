"""Select one fresh worker from authenticated multi-file checkpoints."""
import hashlib
import json
from pathlib import Path
import tempfile

from .controller import receipt_name, number, replay, require
from .handoffs import _load
from .planner import read_file, signed
from .planning_context import safe_path
from .publication import reservation
from .scoped_worker import digest, reviewed_plan


def recover(api, policy, head, pr, revision, *, failures=None, guidance=None):
    """Walk signed parents, validate receipts and check the last accepted bytes for each path."""
    repo, issue = policy.repository, policy.issue
    with tempfile.TemporaryDirectory() as tmp:
        _, base, doc = _load(api, Path(tmp), repo, issue, head)
    state = doc["state"]
    review = state.get("plan_review")
    require(state.get("automatic") and review and review["head"] == policy.proposal
            and state["pr"] == pr and state["activity"] in ("plan_review", "verify", "dialogue", "fail"),
            "No eligible approved checkpoint")
    events = doc["events"]
    cursor = head
    accepted, latest = [], {}
    start = next(i+1 for i, e in enumerate(events) if e["action"] == "plan_review")
    revisions = {revision}
    for entry in reversed(events[start:]):
        event = entry["data"]
        if entry["action"] == "dialogue":
            require(signed(api, cursor, f"Checkpoint dialogue for issue #{issue}") == event["parent"],
                    "Unexpected discussion parent")
            cursor = event["parent"]
            continue
        require(entry["action"] in ("verify", "fail"), "Unsupported continuation")
        n, run = event["milestone"], event["run"]
        outcome = event["outcome"]
        parent = signed(api, cursor, f"Verification {outcome} for issue #{issue}, milestone {n}, run {run}")
        record = json.loads(read_file(api, f"{base}/{receipt_name(event)}", head, 32000))
        row, report = record["scope"], record["report"]
        if record["policy_revision"] not in revisions:
            # Explicit migrations can also accept receipts from different policies.
            from .scoped_worker import _json
            config = _json(read_file(api, ".engineering/verification.json", revision, 32000))
            prior = config.get("accept_history", [])
            require(type(prior) is list, "Invalid policy history")
            if record["policy_revision"] not in prior:
                from .policy_revision import equivalent
                require(equivalent(api, record["policy_revision"], revision), "Unapproved policy migration")
            revisions.add(record["policy_revision"])
        require(event["receipt"] == digest(record) and outcome == report["outcome"]
                and record["policy_revision"] in revisions and parent == event["parent"] == row["head"]
                and row["milestone"] == row["stage"] == event["stage"] == n
                and row.get("repair") == event.get("repair") and row.get("cycle") == event.get("cycle")
                and row["purpose"] == "execution" and row["attempt"] == 1
                and (row["issue"], row["pr"], row["proposal"], row["comment"], row["through"], row["run"])
                == (issue, pr, policy.proposal, review["comment"], review["through"], run)
                and report["checks"], "Invalid milestone receipt")
        reservation(api, repo, record)
        if entry["action"] == "fail":
            require(outcome in ("FAILED", "CHECK_ERROR") and
                    (report["blocked"] or any(c["status"] != "passed" for c in report["checks"])),
                    "Invalid failure receipt")
            if failures is not None:
                failures.setdefault(n, [c for c in report["checks"] if c["status"] != "passed"])
            cursor = parent
            continue
        require(outcome == "PASSED" and report["files"] and not report["blocked"]
                and all(c["status"] == "passed" for c in report["checks"]), "Invalid milestone receipt")
        for path, sha in report["files"].items():
            require(safe_path(path), "Invalid accepted path")
            latest.setdefault(path, sha)
        accepted.append(dict(milestone=n, files=sorted(report["files"]),
                             **({"repair": row["repair"]} if "repair" in row else {}),
                             checks=[c["name"] for c in report["checks"]], receipt=event["receipt"]))
        cursor = parent
    initial, items = reviewed_plan(api, policy, cursor, pr, current=head)
    require(start == initial["revision"]
            and replay(events[:initial["revision"]]) == initial
            and json.loads(read_file(api, base + "/proposal.json", head, 24000)) == {"milestones": items},
            "History diverged from review")
    for path, expected in latest.items():
        content = read_file(api, path, head, 128 * 1024)
        require(hashlib.sha256(content.encode()).hexdigest() == expected, "Accepted file changed")
    if guidance is not None:
        # Only a checked recovery directly after a failed milestone supplies advice.
        # No new checkpoint fields, so older signed histories work after adoption.
        from .dialogue import retry_message
        for previous, current in zip(events[start:], events[start+1:]):
            if previous["action"] != "fail" or current["action"] != "dialogue":
                continue
            data = current["data"]
            reply = (data.get("reply") or "").strip().replace("\r\n", "\n")
            note = reply.partition("\n\n")[2]
            if note and data["intent"] == "resume" and retry_message(reply):
                guidance.append(dict(milestone=previous["data"]["milestone"],
                                     comment=data["comment"], guidance=note))
    return state, items, list(reversed(accepted))


def select(state, items):
    """The planner requires earlier dependencies, so the approved prefix is topologically ordered."""
    n = len(state.get("handoffs", [])) + 1
    if state["status"] in ("CANCELLED", "BLOCKED", "READY_FOR_REVIEW") or n > state["plan_review"]["through"]:
        return None
    require(state["active"] is None and n <= len(items)
            and ((state["activity"] == "dialogue" and state["status"] == "IMPLEMENTING"
                  and state["dialogue"][-1]["intent"] == "resume")
                 or (n == 1 and state["activity"] == "plan_review" and state["status"] == "WAITING_FOR_INPUT")
                 or (n > 1 and state["activity"] == "verify" and state["status"] == "IMPLEMENTING")),
            "Unexpected milestone checkpoint")
    item = items[n-1]
    caps = set(item.get("capabilities", []))
    require(item["approval"] == "review" and {"edit", "test"} <= caps <= {"inspect", "edit", "test"}
            and all(0 < d < n and state["milestones"][d-1]["status"] == "VERIFIED"
                    for d in item["depends_on"]), "Missing prerequisite or separate approval required")
    return n


def authorize_run(api, env, state, head, items=None, accepted=()):
    """Bind fresh workers to the actual owner event and this run's contiguous suffix."""
    event = json.loads(Path(env["GITHUB_EVENT_PATH"]).read_bytes())
    comment = event["comment"]
    owner = state["repository"].split("/")[0]
    pr = state["pr"]
    review = state["plan_review"]
    cid = number(comment["id"])
    live = api(f"/issues/comments/{cid}")
    require(env["GITHUB_EVENT_NAME"] == "issue_comment" and event["action"] == "created"
            and event["issue"]["number"] == pr and "pull_request" in event["issue"]
            and event["repository"]["full_name"].lower() == state["repository"]
            and event["sender"]["login"].lower() == live["user"]["login"].lower() == owner
            and live["author_association"] == "OWNER" and live["user"]["type"] == "User"
            and live["id"] == cid and live["body"] == comment["body"]
            and live["issue_url"].lower() == f"https://api.github.com/repos/{state['repository']}/issues/{pr}"
            and live["created_at"] == live["updated_at"] == comment["created_at"],
            "Stale or unauthorized worker trigger")
    anchor = head
    for step in reversed(state.get("handoffs", [])):
        if step["run"] != int(env["GITHUB_RUN_ID"]):
            break
        anchor = step["parent"]
    from .collaboration import thread
    comments, _ = thread(api, state, live)
    if live["body"].startswith(("/fix-review", "/review-loop", "/resume-review", "/handoff-review", "/handoff-fix")):
        from .repair import assignment
        require(head == env["ANCHOR"] and items, "Stale repair")
        return assignment(state, items, head, live, comments, accepted=accepted, run=int(env["GITHUB_RUN_ID"]),
                          base=env["GITHUB_SHA"], followup=env.get("FOLLOWUP", ""))
    last = state.get("dialogue", [{}])[-1]
    resumed = (last.get("intent") == "resume" and last["comment"] == cid
               and last["digest"] == digest(live["body"]))
    require(anchor == env["ANCHOR"] and (cid == review["comment"] or resumed
                                       or live["body"] == f"/resume-plan {anchor}"),
            "Wrong approval or continuation anchor")
