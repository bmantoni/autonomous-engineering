"""Reconcile an interrupted approved worker without using its answer or granting a retry."""
import json
import os
from pathlib import Path
import re
import tempfile

from .autonomy_pool import BRANCH, PATH, _check, _read, usage
from .controller import number, require
from .dialogue import REJECTIONS
from .handoffs import _load
from .implementation import Review
from .intake import GitHub
from .progression import recover, select
from .publication import commit_record, reservation
from .scoped_worker import live


def attempt(api, state, head):
    """Locate the signed reservation even if another task has since used the pool."""
    ledger = api(f"/git/ref/heads/{BRANCH}")["object"]["sha"]
    rows = _read(api, state["repository"], ledger, PATH)["reservations"]
    _check(rows)
    matches = [i for i, r in enumerate(rows) if r["purpose"] == "execution"
               and r["issue"] == state["issue"] and r["pr"] == state["pr"]
               and r["head"] == head and "repair" not in r]
    if not matches:
        return None
    require(len(matches) == 1, "Ambiguous worker reservation")
    index, = matches
    row = rows[index]
    for _ in rows[index+1:]:
        parents = api(f"/git/commits/{ledger}")["parents"]
        require(len(parents) == 1, "Unexpected budget history")
        ledger = parents[0]["sha"]
    reservation(api, state["repository"], dict(scope=row, ledger=ledger))
    return row, ledger, usage(rows, row["expires"], row["limit"])


def failed_phase(api, run):
    # GitHub supplies the job names. Never import logs, model text or artifacts.
    for page in range(1, 6):
        jobs = api(f"/actions/runs/{run}/attempts/1/jobs?per_page=100&page={page}")["jobs"]
        for job in jobs:
            match = re.search(r"Approved worker [0-9]+ / (credential|claim|model|check|verify|publish)$",
                              job["name"])
            if match and job["conclusion"] in ("failure", "timed_out", "cancelled"):
                if match[1] == "check" and job["conclusion"] == "failure":
                    allowed = {f"Rejected edit - {code}": code for code in REJECTIONS}
                    markers = [allowed[s["name"]] for s in job.get("steps", [])
                               if s.get("conclusion") == "success" and s.get("name") in allowed]
                    if len(markers) == 1:
                        return markers[0]
                return match[1]
        if len(jobs) < 100:
            break
    return "interrupted"


def reconcile(api, root, env):
    repo = env["GITHUB_REPOSITORY"].lower()
    owner = repo.split("/")[0]
    manual = env["GITHUB_EVENT_NAME"] == "workflow_dispatch"
    require(env["GITHUB_REF"] == "refs/heads/main" and env["GITHUB_RUN_ATTEMPT"] == "1"
            and env["GITHUB_ACTOR"].lower() == env["GITHUB_TRIGGERING_ACTOR"].lower() == owner
            and (manual or env["GITHUB_EVENT_NAME"] == "issue_comment"), "Owner on main required")
    pr = number(int(env["PR"]))
    pull = api(f"/pulls/{pr}")
    head = pull["head"]["sha"]
    branch = re.fullmatch(r"task/issue-([1-9][0-9]*)", pull["head"]["ref"])
    require(branch and pull["draft"] and pull["state"] == "open" and pull["base"]["ref"] == "main"
            and pull["head"]["repo"]["full_name"].lower() == repo, "Wrong draft")
    issue = int(branch[1])
    if manual:
        inputs = json.loads(Path(env["GITHUB_EVENT_PATH"]).read_bytes())["inputs"]
        require(inputs["mode"] == "recover" and inputs["head"] == head and inputs["pr"] == str(pr),
                "Wrong recovery head")
    else:
        require(issue == int(env["ISSUE"]), "Wrong task")
    _, _, doc = _load(api, root, repo, issue, head)
    state = doc["state"]
    require(state["pr"] == pr and state["branch"] == branch[0], "Wrong task state")
    if state.get("repairs"):
        require(not manual, "Use review recovery for a correction")
        return
    if state["activity"] == "fail":
        return (state["handoffs"][-1]["run"], issue, head) if manual else None
    if not manual and state["status"] == "READY_FOR_REVIEW":
        return
    found = attempt(api, state, head)
    if not found:
        require(not manual, "No interrupted reservation at this head")
        if env.get("RESULT") in ("failure", "cancelled") and state["status"] in ("IMPLEMENTING", "WAITING_FOR_INPUT"):
            live(api, state, head)
            run = number(int(env["GITHUB_RUN_ID"]))
            api(f"/issues/{pr}/comments", "POST", body=(
                f"Execution stopped without a new worker reservation on `{head}`. "
                f"Check credentials, budget and policy in the [failed run](https://github.com/{repo}/actions/runs/{run}). "
                "After correcting setup, reply `Resume` to continue within the existing approval."))
        return
    row, ledger, stats = found
    run = row["run"]
    if manual:
        prior = api(f"/actions/runs/{run}")
        require(prior["event"] == "issue_comment" and prior["id"] == run
                and prior["actor"]["login"].lower() == owner and prior["run_attempt"] == 1
                and prior["status"] == "completed" and prior["conclusion"] in ("failure", "cancelled", "timed_out"),
                "Run has not stopped")
    else:
        require(run == int(env["GITHUB_RUN_ID"]), "Wrong worker run")
    state, items, _ = recover(api, Review(repo, issue, row["proposal"]), head, pr, env["GITHUB_SHA"])
    grant = state["plan_review"]
    require(select(state, items) == row["milestone"] == row["stage"]
            and row["attempt"] == 1 and grant["comment"] == row["comment"]
            and grant["through"] == row["through"], "Wrong milestone or approval")
    report = dict(outcome="CHECK_ERROR", blocked=True, interruption=failed_phase(api, run),
                  checks=[dict(name="worker", status="incomplete")], files={})
    record = dict(scope=row, ledger=ledger, report=report, usage=stats, policy_revision=env["GITHUB_SHA"])
    live(api, state, head)
    result = commit_record(api, state, record, {})
    return run, issue, result["commit"]


def main(api, env):
    from .collaboration import notify
    with tempfile.TemporaryDirectory() as tmp:
        result = reconcile(api, Path(tmp), env)
    if result:
        run, issue, head = result
        with tempfile.TemporaryDirectory() as tmp:
            notify(api, Path(tmp), dict(env, ISSUE=issue, GITHUB_RUN_ID=str(run)), recorded_head=head)


if __name__ == "__main__":
    main(GitHub(os.environ["GITHUB_REPOSITORY"], os.environ["GH_TOKEN"]), os.environ)
