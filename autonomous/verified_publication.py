"""Trusted publisher for one independent job result. Never execute caller files."""
import os
from pathlib import Path
import tempfile

from .autonomy_pool import usage
from .controller import identity, number, require
from .implementation import Review, targets
from .independent import rebuild, receipt, validate
from .intake import GitHub
from .planning_context import read_blob
from .publication import commit_record, reservation
from .scoped_worker import _json, digest, reviewed_plan


def load_policy(api, revision, request):
    require(api("/git/ref/heads/main")["object"]["sha"] == revision, "Project policy revision moved")
    tree = api(f"/git/trees/{revision}?recursive=1")
    entry = next((e for e in tree["tree"] if e["path"] == ".engineering/verification.json"), None)
    require(tree["truncated"] is False and entry and entry["mode"] == "100644"
            and entry["type"] == "blob" and entry["size"] <= 32000, "Missing trusted policy")
    policy = _json(read_blob(api, entry).decode())
    if set(policy) == {"milestones"}:
        require("repair" not in request.get("milestone", {}), "Repairs require a shared verification policy")
        index = number(request.get("number", 1)) - 1
        stages = policy["milestones"]
        require(type(stages) is list and index < len(stages) <= 16, "Missing milestone policy")
        policy = stages[index]
    for check in policy["checks"]:
        if "script" in check:
            import re
            name = check.pop("script")
            require("python" not in check and re.fullmatch(r"[a-zA-Z0-9_-]+\.py", name),
                    "Invalid trusted script")
            from .planner import read_file
            script = read_file(api, ".engineering/" + name, revision, 8192)
            variable = "PROTECTED" if "protected" in policy else "EDITABLE"
            check["python"] = f"{variable} = {policy[variable.lower()]!r}\n" + script
    if "scope" not in request and "path_policy" in request["milestone"]:
        request["protected"] = policy.get("protected")
    validate(policy, request)
    return policy


def publish(api, env, request, raw, handoff, report):
    """REPORT must come directly from needs.verify, never a caller input or artifact."""
    row = request["scope"]
    repo, issue = identity(env["GITHUB_REPOSITORY"], row["issue"])
    require(env["GITHUB_REF"] == "refs/heads/main"
            and env["GITHUB_ACTOR"].lower() == env["GITHUB_TRIGGERING_ACTOR"].lower() == repo.split("/")[0]
            and env["GITHUB_RUN_ATTEMPT"] == "1" and row["attempt"] == 1
            and number(row["run"]) == int(env["GITHUB_RUN_ID"]) and row["purpose"] == "execution",
            "Unexpected publication run")
    head, n = row["head"], number(row["milestone"])
    review = Review(repo, issue, row["proposal"])
    guard = repair = None
    if env["GITHUB_EVENT_NAME"] == "issue_comment":
        from .progression import authorize_run, recover, select
        state, items, accepted = recover(api, review, head, row["pr"], env["GITHUB_SHA"])
        repair = authorize_run(api, env, state, head, items, accepted)
        def guard():
            require(authorize_run(api, env, state, head, items, accepted) == repair, "Review changed")
        expected = state["plan_review"]["through"] if repair else select(state, items)
        require(row.get("interrupted") == (repair or {}).get("interrupted")
                and row.get("cycle") == (repair or {}).get("cycle")
                and row.get("repair") == (repair or {}).get("repair") and n == expected == row["stage"] == request["number"]
                and request["accepted"] == accepted, "Wrong milestone")
    else:
        require(env["GITHUB_EVENT_NAME"] == "workflow_dispatch" and n == 1, "Unexpected manual run")
        state, items = reviewed_plan(api, review, head, row["pr"])
    from .manual_review import implementation_item
    item = repair or implementation_item(state, items[n-1])
    decision = state["plan_review"]
    require(row["comment"] == decision["comment"] and row["through"] == decision["through"]
            and request["requirements"] == state["requirements"] and request["milestone"] == item
            and "edit" in item["capabilities"], "Review changed")
    require(row.get("manual") == item.get("manual"), "Wrong manual reservation")
    if item.get("manual"):
        from .manual_review import proposal
        require(proposal(api, head, request) == _json(raw), "Handoff changed")
    rows = reservation(api, repo, request)
    policy = load_policy(api, env["GITHUB_SHA"], request)
    originals = {}
    paths = set(item["scope"])
    if "path_policy" in item:
        from .path_policy import allowed
        actual = handoff["paths"]
        require(type(actual) is list and len(actual) <= 24
                and all(allowed(p, policy["protected"]) for p in actual), "Protected edit")
        # Fetch every actual source, including paths discovered after approval.
        paths.update(actual)
    pinned = targets(api, head, sorted(paths), originals=originals)
    require(request["targets"] == {p: pinned[p] for p in item["scope"]}, "Edit authority changed")
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for name, data in originals.items():
            target = root / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        files, blocked = rebuild(root, policy, request, raw, handoff)
    statuses = [dict(status=c["status"], diagnostics=c["diagnostics"])
                if "diagnostics" in c else c["status"] for c in report["checks"]]
    trusted = receipt(policy, request, handoff, files, blocked, statuses)
    require(digest(report) == digest(trusted), "Result does not match candidate")
    record = dict(report=trusted, scope=row, ledger=request["ledger"], policy_revision=env["GITHUB_SHA"],
                  usage=usage(rows, row["expires"], row["limit"]))
    if trusted["outcome"] == "PASSED" and not repair and n == len(items):
        from .dialogue import public_suggestion
        suggestion = public_suggestion(_json(raw).get("next_step"))
        if suggestion:
            # Advisory only. Bind to the signed checkpoint, outside the test report.
            record["next_step"] = suggestion
    return commit_record(api, state, record, files if trusted["outcome"] == "PASSED" else {}, guard=guard)


if __name__ == "__main__":
    env = os.environ
    result = publish(GitHub(env["GITHUB_REPOSITORY"], env["GH_TOKEN"]), env, _json(env["REQUEST"]),
                     env["ANSWER"], _json(env["HANDOFF"]), _json(env["REPORT"]))
    print(result["outcome"], result["path"], result["commit"])
    require(result["outcome"] == "PASSED", "Verification stopped. Inspect the failure receipt.")
    with open(env["GITHUB_OUTPUT"], "a", encoding="utf-8") as stream:
        print("head=" + result["commit"], file=stream)
