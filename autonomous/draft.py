"""Read-only authentication shared by review and pre-merge local operations."""
from pathlib import Path
import re
import tempfile

from .controller import number, require
from .handoffs import _load
from .implementation import Review
from .progression import recover


def authenticated(api, repo, revision, pr, head, *, recovering=False):
    require(re.fullmatch("[a-f0-9]{40}", head) and re.fullmatch("[a-f0-9]{40}", revision)
            and api("/git/ref/heads/main")["object"]["sha"] == revision, "Stale policy revision")
    pull = api(f"/pulls/{number(pr)}")
    match = re.fullmatch(r"task/issue-([1-9][0-9]*)", pull["head"]["ref"])
    require(match and pull["number"] == pr and pull["head"]["sha"] == head
            and pull["head"]["repo"]["full_name"].lower() == repo
            and pull["base"]["ref"] == "main"
            and pull["draft"] and pull["state"] == "open" and not pull.get("locked"), "Wrong draft")
    issue = int(match[1])
    with tempfile.TemporaryDirectory() as tmp:
        _, path, doc = _load(api, Path(tmp), repo, issue, head)
    state = doc["state"]
    from .repair import failed_correction
    eligible = (failed_correction(state) if recovering else
                state["status"] in ("WAITING_FOR_INPUT", "READY_FOR_REVIEW") and state["activity"] == "verify")
    require(eligible and state["handoffs"]
            and len(state["handoffs"]) == state["plan_review"]["through"], "Incomplete approval")
    policy = Review(repo, issue, state["plan_review"]["head"])
    replayed, items, accepted = recover(api, policy, head, pr, revision)
    passed = sum(step["outcome"] == "PASSED" for step in state.get("repairs", []))
    require(replayed == state and len(accepted) == len(state["handoffs"]) + passed, "Incomplete replay")
    return doc, path, items, accepted
