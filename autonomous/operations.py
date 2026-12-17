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
from .scoped_worker import _json, digest

NAME = r"[a-z][a-z0-9-]{0,39}"
HASH = r"[a-f0-9]{64}"
WORKFLOW = ".github/workflows/project-operation.yml"


def declaration(spec, values):
    fields(spec, "inputs", "limits", "checks")
    limits = spec["limits"]
    fields(limits, "seconds", "units", "max_cost_cents")
    require(number(limits["seconds"]) <= 3600 and number(limits["units"]) <= 1024
            and number(limits["max_cost_cents"]) <= 1000000, "Invalid resource limits")
    checks = spec["checks"]
    require(type(checks) is list and 1 <= len(checks) <= 16
            and all(re.fullmatch(NAME, c) for c in checks) and len(set(checks)) == len(checks),
            "Expected independent checks")
    rules = spec["inputs"]
    require(type(rules) is dict and len(rules) <= 16, "Invalid input policy")
    fields(values, *rules)
    for name, rule in rules.items():
        require(re.fullmatch(NAME, name), "Invalid input name")
        value = values[name]
        if rule == "boolean":
            require(type(value) is bool, "Expected boolean")
        elif type(rule) is list:
            require(1 <= len(rule) <= 32 and all(re.fullmatch(r"[A-Za-z0-9_-]{1,128}", x) for x in rule)
                    and value in rule, "Unknown choice")
        else:
            fields(rule, "min", "max")
            require(all(type(x) is int for x in (rule["min"], rule["max"], value))
                    and 0 <= rule["min"] <= value <= rule["max"] <= 2**31-1, "Outside input limits")


def request(api, env, event, now):
    args = event["inputs"]
    fields(args, "issue", "operation", "parameters", "expires", "approval")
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
    policy = _json(read_file(api, ".engineering/operations.json", sha, 32000))
    require(type(policy) is dict and name in policy and len(args["parameters"].encode()) <= 4096,
            "Unknown operation or oversized inputs")
    spec, values = policy[name], _json(args["parameters"])
    declaration(spec, values)
    expires = int(args["expires"])
    require(now < expires <= now + 86400, "Approval must expire within 24 hours")
    with tempfile.TemporaryDirectory() as root:
        _, base, doc = _load(api, Path(root), repo, issue, sha)
    state = doc["state"]
    live = api(f"/issues/{issue}")
    authorize(repo, owner, "issues", issue, live)
    require(live["title"] + "\n\n" + live["body"] == state["requirements"]
            and state["pr"] and state["branch"] == f"task/issue-{issue}", "Task changed")
    if state["status"] != "READY_FOR_REVIEW":
        items = validate(read_file(api, base + "/proposal.json", sha, 24000), len(state["criteria"]))
        done = len(state.get("handoffs", []))
        require(state["status"] == "WAITING_FOR_INPUT" and state["activity"] in ("ask", "verify")
                and [m["title"] for m in state["milestones"]] == [milestone_title(i) for i in items]
                and done < len(items) and items[done]["approval"] in ("deployment", "spend")
                and all(m["status"] == "VERIFIED" for m in state["milestones"][:done]),
                "Task is not at an external operation boundary")
    order = dict(repository=repo, issue=issue, pr=state["pr"], task=doc["checksum"], revision=sha,
                 operation=name, inputs=values, limits=spec["limits"], checks=spec["checks"],
                 owner=owner, expires=expires)
    return order, base + "/operations/" + name + ".json"


def write(api, path, parent, record):
    tree = api(f"/git/commits/{parent}")["tree"]["sha"]
    entry = dict(path=path, mode="100644", type="blob", content=json.dumps(record, indent=2) + "\n")
    updated = api("/git/trees", "POST", base_tree=tree, tree=[entry])
    message = f"Operation {record['status']} for run {record['run']}"
    return api("/git/commits", "POST", message=message, parents=[parent], tree=updated["sha"])["sha"]


def branch(order):
    return f"operations/issue-{order['issue']}/{order['operation']}"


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
            raw = env.get("EVIDENCE", "")
            require(len(raw.encode()) <= 8192, "Oversized evidence")
            evidence = _json(raw)
            fields(evidence, "approval", "run", "sha256", "checks")
            require(evidence["approval"] == work["approval"] and number(evidence["run"]) == run
                    and re.fullmatch(HASH, evidence["sha256"]), "Wrong verification evidence")
            fields(evidence["checks"], *order["checks"])
            require(all(x is True for x in evidence["checks"].values()), "Verification failed")
            record.update(status="VERIFIED", evidence=evidence)
        except (ValueError, TypeError, RecursionError):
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
