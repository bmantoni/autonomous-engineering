"""Bind one shared reservation to a verified execution milestone."""
from .controller import identity, number, require
from .autonomy_pool import BRANCH, PATH, MAX_BYTES, reserve as debit


def reserve(api, env, state, head, milestone, now):
    """Caller supplies a trusted replay after verifying review provenance and worker policy."""
    repo, issue = identity(env["GITHUB_REPOSITORY"], state["issue"])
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
    extra = {}
    if env.get("VISUALIZER_STAGE"):
        require(repo == "bmantoni/thematic-evolution-ai-video-generator" and issue == 39
                and env["VISUALIZER_STAGE"] == str(milestone), "Unexpected chain stage")
        extra["stage"] = milestone
    return debit(api, env, issue, head, "execution", now, pr=state["pr"],
                 proposal=review["head"], comment=review["comment"],
                 through=review["through"], milestone=milestone, **extra)
