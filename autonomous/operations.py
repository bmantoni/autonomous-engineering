"""Owner-dispatched operations. Provider access belongs only to the adopting project."""
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import time

from .controller import fields, identity, number, require
from .handoffs import _load
from .implementation import output
from .intake import GitHub, authorize
from .planner import milestone_title, read_file, signed, validate
from .operation_catalog import NAME, PATH, declaration, parse
from .scoped_worker import _json, digest

HASH = r"[a-f0-9]{64}"
WORKFLOW = ".github/workflows/project-operation.yml"


def request(api, env, event, now):
    args = event["inputs"]
    fields(args, "issue", "operation", "parameters", "expires", "approval",
           *(["candidate_sha"] if "candidate_sha" in args else []))
    candidate = args.get("candidate_sha", "")
    require(re.fullmatch("[1-9][0-9]{0,9}", args["issue"]) and re.fullmatch(NAME, args["operation"])
            and re.fullmatch("[0-9]{10}", args["expires"]), "Malformed request")
    repo, issue = identity(env["GITHUB_REPOSITORY"], int(args["issue"]))
    owner = repo.split("/")[0]
    sha = env["GITHUB_SHA"]
    require(env["GITHUB_EVENT_NAME"] == "workflow_dispatch" and env["GITHUB_RUN_ATTEMPT"] == "1"
            and env["GITHUB_REF"] == "refs/heads/main" and event["repository"]["default_branch"] == "main"
            and env["GITHUB_WORKFLOW_REF"].lower() == f"{repo}/{WORKFLOW}@refs/heads/main"
            and event["repository"]["full_name"].lower() == repo and event["sender"]["type"] == "User"
            and env["GITHUB_TRIGGERING_ACTOR"].lower() == env["GITHUB_ACTOR"].lower()
            == event["sender"]["login"].lower() == owner and re.fullmatch("[a-f0-9]{40}", sha),
            "Expected an original owner dispatch on main")
    name = args["operation"]
    policy = parse(read_file(api, PATH, sha, 32000))
    require(type(policy) is dict and name in policy and len(args["parameters"].encode()) <= 4096,
            "Unknown operation or oversized inputs")
    spec, values = policy[name], _json(args["parameters"])
    declaration(spec, values)
    expires = int(args["expires"])
    require(now < expires <= now + 86400, "Approval must expire within 24 hours")
    if candidate:
        from .draft import authenticated
        from .operation_question import boundary
        require(spec["approval"] == "local" and re.fullmatch("[a-f0-9]{40}", candidate),
                "Only pinned local operations are eligible")
        allowed = _json(read_file(api, ".engineering/candidate-operations.json", sha, 4096))
        require(type(allowed) is list and name in allowed, "Candidate operation not enabled on main")
        with tempfile.TemporaryDirectory() as root:
            _, _, snapshot = _load(api, Path(root), repo, issue, candidate)
        doc, base, items, _ = authenticated(api, repo, sha, snapshot["state"]["pr"], candidate)
        require(doc == snapshot and doc["state"]["issue"] == issue and boundary(doc["state"], items)
                and parse(read_file(api, PATH, candidate, 32000)).get(name) == spec,
                "Candidate is not at a matching operation boundary")
    else:
        with tempfile.TemporaryDirectory() as root:
            _, base, doc = _load(api, Path(root), repo, issue, sha)
    state = doc["state"]
    live = api(f"/issues/{issue}")
    authorize(repo, owner, "issues", issue, live)
    require(live["title"] + "\n\n" + live["body"] == state["requirements"]
            and state["pr"] and state["branch"] == f"task/issue-{issue}", "Task changed")
    if not candidate and state["status"] != "READY_FOR_REVIEW":
        items = validate(read_file(api, base + "/proposal.json", sha, 24000), len(state["criteria"]))
    if state["status"] != "READY_FOR_REVIEW":
        done = len(state.get("handoffs", []))
        require(state["status"] == "WAITING_FOR_INPUT" and state["activity"] in ("ask", "verify")
                and [m["title"] for m in state["milestones"]] == [milestone_title(i) for i in items]
                and done < len(items) and items[done].get("operation") == name
                and items[done]["approval"] == spec["approval"]
                and all(m["status"] == "VERIFIED" for m in state["milestones"][:done]),
                "Task is not at a project operation boundary")
    order = dict(repository=repo, issue=issue, pr=state["pr"], task=doc["checksum"], revision=sha,
                 operation=name, purpose=spec["purpose"], gate=spec["approval"], inputs=values, limits=spec["limits"], checks=spec["checks"],
                 owner=owner, expires=expires)
    if candidate:
        order.update(candidate_sha=candidate, milestone=done + 1)
    return order, base + "/operations/" + name + ".json"


def write(api, path, parent, record):
    tree = api(f"/git/commits/{parent}")["tree"]["sha"]
    entry = dict(path=path, mode="100644", type="blob", content=json.dumps(record, indent=2) + "\n")
    updated = api("/git/trees", "POST", base_tree=tree, tree=[entry])
    message = f"Operation {record['status']} for run {record['run']}"
    return api("/git/commits", "POST", message=message, parents=[parent], tree=updated["sha"])["sha"]


def branch(order):
    ref = f"operations/issue-{order['issue']}/{order['operation']}"
    if "candidate_sha" in order:
        return ref + "-candidate-" + digest([order["revision"], order["candidate_sha"]])
    return ref


def start(api, env, event, clock=time.time):
    order, path = request(api, env, event, int(clock()))
    fingerprint = digest(order)
    approval = event["inputs"]["approval"]
    if approval == "preview":
        return dict(preview=order, approval=fingerprint)
    require(approval == fingerprint, "Review the exact operation before approving")
    ref = branch(order)
    require(api("/git/ref/heads/" + ref) is None, "Already claimed. Inspect the existing receipt.")
    run = number(int(env["GITHUB_RUN_ID"]))
    record = dict(order=order, approval=approval, run=run, status="DISPATCHED", at=int(clock()))
    sha = write(api, path, order["revision"], record)
    require(api("/git/ref/heads/main")["object"]["sha"] == order["revision"]
            and clock() < order["expires"], "Stale approval")
    # Create-only ref is the serialization point. Never resume a lost acknowledgement.
    api("/git/refs", "POST", ref="refs/heads/" + ref, sha=sha)
    require(api("/git/ref/heads/" + ref)["object"]["sha"] == sha and clock() < order["expires"],
            "Unconfirmed or expired dispatch")
    return dict(order=order, approval=approval, run=run, claim=sha, path=path)


def confirm(api, env, event, work, clock=time.time):
    """Recheck after environment queues and before releasing the project adapter."""
    order, path = request(api, env, event, int(clock()))
    mode = "local" if order["gate"] == "local" else "provider"
    require(env.get("OPERATION_MODE", "provider") == mode, "Wrong operation runner")
    require(path == work["path"] and order == work["order"]
            and digest(order) == work["approval"] == event["inputs"]["approval"]
            and number(int(env["GITHUB_RUN_ID"])) == work["run"]
            and api("/git/ref/heads/main")["object"]["sha"] == order["revision"]
            and api("/git/ref/heads/" + branch(order))["object"]["sha"] == work["claim"]
            and clock() < order["expires"], "Dispatch is no longer current")


def finish(api, env, event, work, clock=time.time):
    order = work["order"]
    ref = "/git/refs/heads/" + branch(order)
    parent = work["claim"]
    run = number(int(env["GITHUB_RUN_ID"]))
    require(env["GITHUB_EVENT_NAME"] == "workflow_dispatch" and env["GITHUB_RUN_ATTEMPT"] == "1"
            and env["GITHUB_WORKFLOW_REF"].lower() == f"{order['repository']}/{WORKFLOW}@refs/heads/main"
            and order["owner"] == env["GITHUB_TRIGGERING_ACTOR"].lower() == env["GITHUB_ACTOR"].lower()
            and work["run"] == run and order["revision"] == env["GITHUB_SHA"]
            and order["repository"] == env["GITHUB_REPOSITORY"].lower()
            and digest(order) == work["approval"] == event["inputs"]["approval"]
            and api("/git/ref/heads/" + branch(order))["object"]["sha"] == parent
            and signed(api, parent, f"Operation DISPATCHED for run {run}") == order["revision"],
            "Wrong operation claim")
    record = _json(read_file(api, work["path"], parent, 32000))
    require(record["status"] == "DISPATCHED" and record["run"] == run and digest(record["order"])
            == record["approval"] == work["approval"], "Mismatched operation")
    record.update(status="FAILED", finished=int(clock()), execution=env["EXECUTION"], verification=env["VERIFY"])
    if env["EXECUTION"] == env["VERIFY"] == "success":
        try:
            if "candidate_sha" in order:
                current, path = request(api, env, event, int(clock()))
                require(current == order and path == work["path"], "Stale candidate result")
            raw = env.get("EVIDENCE", "")
            require(len(raw.encode()) <= 8192, "Oversized evidence")
            evidence = _json(raw)
            fields(evidence, "approval", "run", "sha256", "checks")
            require(evidence["approval"] == work["approval"] and number(evidence["run"]) == run
                    and re.fullmatch(HASH, evidence["sha256"]), "Wrong verification evidence")
            if order["gate"] == "local":
                require(env.get("ARTIFACT_SHA256") == evidence["sha256"], "Local artifact mismatch")
            fields(evidence["checks"], *order["checks"])
            require(all(x is True for x in evidence["checks"].values()), "Verification failed")
            record.update(status="VERIFIED", evidence=evidence)
        except (ValueError, TypeError, RecursionError, RuntimeError):
            record["verification"] = "invalid-evidence"
    sha = write(api, work["path"], parent, record)
    api(ref, "PATCH", sha=sha, force=False)
    require(record["status"] == "VERIFIED", "Operation failed. Inspect receipt and provider. No retry.")
    return sha


def main(mode, env):
    api = GitHub(env["GITHUB_REPOSITORY"], env["GH_TOKEN"])
    event = _json(Path(env["GITHUB_EVENT_PATH"]).read_text(encoding="utf8"))
    if mode == "start":
        result = start(api, env, event)
        if "preview" in result:
            print(json.dumps(result, indent=2))
        else:
            output("work", result)
            order = result["order"]
            link = f"https://github.com/{order['repository']}/blob/{branch(order)}/{result['path']}"
            with open(env["GITHUB_STEP_SUMMARY"], "a", encoding="utf8") as summary:
                print(f"[Operation receipt for issue #{order['issue']}]({link})", file=summary)
    elif mode == "confirm":
        confirm(api, env, event, _json(env["WORK"]))
    elif mode == "finish":
        print(finish(api, env, event, _json(env["WORK"])))
    else:
        raise ValueError("Unknown operation stage")


if __name__ == "__main__":
    main(sys.argv[1], os.environ)
