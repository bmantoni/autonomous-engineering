"""Bind one shared reservation to a verified execution milestone."""
from .controller import identity, number, require
from .autonomy_pool import BRANCH, PATH, MAX_BYTES, reserve as debit


def reserve(api, env, state, head, milestone, now, *, repair=None, cycle=None, interrupted=None, manual=None):
    """Caller supplies a trusted replay after verifying review provenance and worker policy."""
    repo, issue = identity(env["GITHUB_REPOSITORY"], state["issue"])
    review = state.get("plan_review")
    branch = f"task/issue-{issue}"
    activity, status = state["activity"], state["status"]
    if repair:
        from .repair import failed_correction
        recovery = (failed_correction(state) and cycle == 1 and repair == state["repairs"][-1]["repair"])
        if interrupted is not None:
            require(recovery and number(interrupted) != int(env["GITHUB_RUN_ID"]), "Wrong interrupted run")
            prior = api(f"/actions/runs/{interrupted}")
            require(prior["id"] == interrupted and prior["event"] == "issue_comment"
                    and prior["status"] == "completed" and prior["conclusion"] == "failure"
                    and prior["actor"]["login"].lower() == repo.split("/")[0]
                    and prior["repository"]["full_name"].lower() == repo,
                    "Expected a failed owner run in this repository")
        require(review and milestone == review["through"]
                and (recovery or (activity == "verify" and status in ("WAITING_FOR_INPUT", "READY_FOR_REVIEW")))
                and len(state["handoffs"]) == milestone and env.get("ENGINEERING_STAGE"),
                "Expected a completed approval")
    else:
        require((activity in ("steer_resume", "dialogue") and status == "IMPLEMENTING")
                or (milestone == 1 and status == "WAITING_FOR_INPUT" and activity == "plan_review")
                or (milestone > 1 and status == "IMPLEMENTING" and activity == "verify"),
                "Ineligible milestone")
    completed = milestone if repair else milestone - 1
    require(review and review["changes"] is None and state["repository"] == repo
            and state["branch"] == branch and state["active"] is None
            and number(milestone) <= number(review["through"]) <= len(state["milestones"])
            and all(m["status"] == ("VERIFIED" if i <= completed else "PLANNED")
                    for i, m in enumerate(state["milestones"], 1)), "Ineligible milestone")
    extra = {}
    if env.get("ENGINEERING_STAGE"):
        require(env["ENGINEERING_STAGE"] == str(milestone), "Unexpected chain stage")
        extra["stage"] = milestone
        if repair:
            extra["repair"] = number(repair)
            if manual:
                extra["manual"] = manual
            if interrupted is not None:
                extra["interrupted"] = interrupted
            if cycle is not None:
                extra["cycle"] = number(cycle)
        failures = state.get("failures", [])
        if not repair and failures and failures[-1]["milestone"] == milestone:
            extra["retry_of"] = failures[-1]["run"]
            if manual:
                extra["manual"] = manual
    return debit(api, env, issue, head, "execution", now, pr=state["pr"],
                 proposal=review["head"], comment=review["comment"],
                 through=review["through"], milestone=milestone, **extra)
