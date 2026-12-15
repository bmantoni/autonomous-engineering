"""One immutable allowance per expiry. Git ref updates arbitrate competing claims."""
import base64
import json
import re

from .controller import fields, number, require


def allowance(raw, now):
    require(re.fullmatch(r"[1-9][0-9]{0,2}:[0-9]{10}", raw), "Expected calls:expiry")
    limit, deadline = map(int, raw.split(":"))
    require(limit <= 100 and now + 600 <= deadline <= now + 30 * 86400,
            "Invocation pool outside limits or expired")
    return limit, deadline


def reserve(api, repo, issue, run, base, pool):
    limit, deadline = pool
    branch = f"planning-budget/{deadline}"
    path = ".autonomous/planning-budget.json"
    ref = api(f"/git/ref/heads/{branch}")
    parent = ref["object"]["sha"] if ref else base
    records = []
    if ref:
        commit = api(f"/commits/{parent}")
        require((commit.get("author") or {}).get("login") == "github-actions[bot]"
                and commit["commit"]["verification"]["verified"], "Unsigned budget commit")
        blob = api(f"/contents/{path}?ref={parent}")
        require(blob["type"] == "file" and blob["encoding"] == "base64"
                and blob["size"] <= 32000, "Invalid budget file")
        ledger = json.loads(base64.b64decode(blob["content"]))
        fields(ledger, "repository", "expires", "limit", "reservations")
        require(ledger["repository"] == repo and number(ledger["expires"]) == deadline
                and number(ledger["limit"]) == limit, "Budget configuration changed")
        records = ledger["reservations"]
        require(type(records) is list and 0 < len(records) <= limit, "Invalid reservation count")
        issues, runs = set(), set()
        for entry in records:
            fields(entry, "issue", "run")
            issues.add(number(entry["issue"]))
            runs.add(number(entry["run"]))
        require(len(issues) == len(runs) == len(records), "Corrupt budget history")
        require(issue not in issues and run not in runs, "Already reserved")
    require(len(records) < limit, "Standing planning budget exhausted")
    records.append(dict(issue=number(issue), run=number(run)))
    ledger = dict(repository=repo, expires=deadline, limit=limit, reservations=records)
    tree = api(f"/git/commits/{parent}")["tree"]["sha"]
    update = api("/git/trees", "POST", base_tree=tree, tree=[
        dict(path=path, type="blob", mode="100644", content=json.dumps(ledger, indent=2) + "\n")])
    message = f"Reserve planning slot {len(records)}/{limit} for issue {issue}, run {run}"
    sha = api("/git/commits", "POST", tree=update["sha"], parents=[parent], message=message)["sha"]
    # A competing first creation or sibling commit must fail. Never retry an uncertain write.
    if ref:
        result = api(f"/git/refs/heads/{branch}", "PATCH", force=False, sha=sha)
    else:
        result = api("/git/refs", "POST", ref=f"refs/heads/{branch}", sha=sha)
    require(result["object"]["sha"] == sha, "Unconfirmed budget write")
    print(f"{message}. Audit branch: {branch} at {sha}")
    return sha
