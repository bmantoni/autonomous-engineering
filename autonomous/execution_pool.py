"""Reserve one implementation call for a verified task. Never invoke a worker here."""
import json
import re

from .controller import fields, identity, number, require
from .planner import read_file
from .planning_pool import allowance

BRANCH = "execution-budget/ledger"
PATH = ".autonomous/execution-budget.json"
MAX_BYTES = 900000


def _sha(value):
    require(type(value) is str and re.fullmatch("[a-f0-9]{40}", value), "Invalid commit")
    return value


def _check(records, limit, expires):
    slots = set()
    runs = set()
    limits = {}
    counts = {}
    for row in records:
        fields(row, "issue", "pr", "proposal", "comment", "through", "head", "milestone",
               "run", "attempt", "limit", "expires")
        for key in ("issue", "pr", "comment", "through", "milestone", "run", "attempt", "limit", "expires"):
            number(row[key])
        _sha(row["proposal"])
        _sha(row["head"])
        key = (row["issue"], row["milestone"])
        require(row["attempt"] == 1 and row["milestone"] <= row["through"] <= 16
                and row["limit"] <= 100, "Invalid execution reservation")
        require(key not in slots and row["run"] not in runs, "Already reserved")
        slots.add(key)
        runs.add(row["run"])
        expiry = row["expires"]
        require(limits.setdefault(expiry, row["limit"]) == row["limit"], "Changed execution limit")
        counts[expiry] = counts.get(expiry, 0) + 1
        require(counts[expiry] <= row["limit"], "Execution budget exhausted")
    require(limits[expires] == limit, "Changed execution limit")
    return counts[expires]


def reserve(api, env, state, head, milestone, now):
    """Caller supplies a trusted replay after verifying review provenance and worker policy."""
    limit, expires = allowance(env.get("EXECUTION_BUDGET", ""), now)
    repo, issue = identity(env["GITHUB_REPOSITORY"], state["issue"])
    run = env["GITHUB_RUN_ID"]
    require(env["GITHUB_RUN_ATTEMPT"] == "1" and re.fullmatch("[1-9][0-9]*", run)
            and env["GITHUB_REF"] == "refs/heads/main"
            and env["GITHUB_ACTOR"].lower() == env["GITHUB_TRIGGERING_ACTOR"].lower()
            == repo.split("/")[0], "Expected first owner run on main")
    review = state.get("plan_review")
    branch = f"task/issue-{issue}"
    require(review and review["changes"] is None and state["repository"] == repo
            and state["branch"] == branch and state["active"] is None
            and number(milestone) <= number(review["through"]) <= len(state["milestones"])
            and ((state["activity"] == "steer_resume" and state["status"] == "IMPLEMENTING")
                 or (milestone == 1 and state["status"] == "WAITING_FOR_INPUT"
                  and state["activity"] == "plan_review")
                 or (milestone > 1 and state["status"] == "IMPLEMENTING"
                     and state["activity"] == "verify"))
            and all(m["status"] == ("VERIFIED" if i < milestone else "PLANNED")
                    for i, m in enumerate(state["milestones"], 1)), "Ineligible milestone")
    record = dict(issue=issue, pr=state["pr"], proposal=review["head"], comment=review["comment"],
                  through=review["through"], head=_sha(head), milestone=milestone, run=int(run),
                  attempt=1, limit=limit, expires=expires)
    ref = api(f"/git/ref/heads/{BRANCH}")
    records = []
    parent = _sha(env["GITHUB_SHA"])
    if ref:
        parent = ref["object"]["sha"]
        commit = api(f"/commits/{parent}")
        require((commit.get("author") or {}).get("login") == "github-actions[bot]"
                and commit["commit"]["verification"]["verified"] is True, "Unsigned execution ledger")
        ledger = json.loads(read_file(api, PATH, parent, MAX_BYTES))
        fields(ledger, "repository", "reservations")
        records = ledger["reservations"]
        require(ledger["repository"] == repo and type(records) is list and records,
                "Invalid execution ledger")
    records.append(record)
    slot = _check(records, limit, expires)
    content = json.dumps(dict(repository=repo, reservations=records), indent=2) + "\n"
    require(len(content.encode()) <= MAX_BYTES, "Execution ledger needs archival review")
    tree = api(f"/git/commits/{parent}")["tree"]["sha"]
    updated = api("/git/trees", "POST", base_tree=tree, tree=[
        dict(path=PATH, type="blob", mode="100644", content=content)])
    message = f"Reserve execution slot {slot}/{limit} for issue #{issue}, milestone {milestone}, run {run}"
    sha = api("/git/commits", "POST", tree=updated["sha"], parents=[parent], message=message)["sha"]
    require(api(f"/git/ref/heads/{branch}")["object"]["sha"] == head, "Task head changed")
    if ref:
        result = api(f"/git/refs/heads/{BRANCH}", "PATCH", sha=sha, force=False)
    else:
        result = api("/git/refs", "POST", ref=f"refs/heads/{BRANCH}", sha=sha)
    require(result["object"]["sha"] == sha, "Unconfirmed execution reservation")
    return dict(ledger=sha, slot=slot, reservation=record)
