"""Authenticate an owner decision and emit a bounded schedule without running caller code."""
import json
import re
from datetime import datetime

from .controller import MAX_REPLY, identity, number, require
from .intake import authorize, criteria, publish
from .planner import milestone_title, read_file, signed, validate
from .store import TaskStore, markdown


def decision(body, head, items):
    require(len(body) <= MAX_REPLY, "Review comment too long")
    approve = re.fullmatch(r"/approve-plan ([0-9a-f]{40}) through ([1-9][0-9]?)", body)
    revise = re.fullmatch(r"/revise-plan ([0-9a-f]{40}) (.+)", body)
    require((approve or revise) and (approve or revise)[1] == head, "Expected the exact proposal SHA")
    if revise:
        require(revise[2].strip() and revise[2].isprintable(), "Invalid revision request")
        return dict(head=head, through=None, changes=revise[2])
    end = int(approve[2])
    require(end <= len(items) and all(i["approval"] == "review" for i in items[:end]),
            "Approval crosses a separate gate")
    return dict(head=head, through=end, changes=None)


def checkpoint(api, root, repo, issue, pr, head):
    task = TaskStore(root, repo, issue)
    task.directory.mkdir(parents=True, exist_ok=True)
    path = task.directory.relative_to(root).as_posix()
    task.path.write_bytes(read_file(api, path + "/state.json", head, 200000).encode())
    doc = task.inspect()
    s = doc["state"]
    items = validate(read_file(api, path + "/proposal.json", head, 24000), len(s["criteria"]))
    current = head
    history = list(doc["events"])
    while history and history[-1]["action"] in ("dialogue", "reproposal"):
        entry = history.pop()["data"]
        require(signed(api, head, f"Checkpoint dialogue for issue #{issue}") == entry["parent"],
                "Unexpected discussion parent")
        head = entry["parent"]
    question = re.fullmatch(r"Review proposed plan from run ([1-9][0-9]*)\. What should change\?",
                            history[-1]["data"].get("reason", ""))
    require(question and s["pr"] == pr and s["branch"] == f"task/issue-{issue}"
            and [e["action"] for e in history] ==
            ["create", "attach_pr"] + ["plan"] * (len(history)-3) + ["ask"]
            and len(s["milestones"]) == len(items)
            and all(m["title"] == milestone_title(i) and m["criterion"] == i["criterion"]
                    for m, i in zip(s["milestones"], items))
            and markdown(s) == read_file(api, path + "/progress.md", current, 200000),
            "Proposal and checkpoint must agree")
    claim = signed(api, head, f"Checkpoint planning for issue #{issue}")
    initial = signed(api, claim, f"Reserve one planning call for issue #{issue}, run {question[1]}")
    message = f"Checkpoint intake for issue #{issue}"
    base = signed(api, signed(api, initial, message), message)
    require(api(f"/compare/{base}...main?per_page=1")["status"] in ("identical", "ahead"),
            "Intake base must be on main")
    return task, s, items


def envelope(api, env, event, now):
    pr = number(event["issue"]["number"])
    repo, _ = identity(env["GITHUB_REPOSITORY"], pr)
    owner = repo.split("/")[0]
    require(env["GITHUB_EVENT_NAME"] == "issue_comment" and event["action"] == "created"
            and env["GITHUB_REF"] == "refs/heads/main" and env["GITHUB_RUN_ATTEMPT"] == "1"
            and event["repository"]["full_name"].lower() == repo
            and event["repository"]["default_branch"] == "main" and "pull_request" in event["issue"]
            and env["GITHUB_ACTOR"].lower() == env["GITHUB_TRIGGERING_ACTOR"].lower()
            == event["sender"]["login"].lower() == owner, "Expected a new owner PR comment")
    original = event["comment"]
    cid = number(original["id"])
    pull = api(f"/pulls/{pr}")
    branch = pull["head"]["ref"]
    match = re.fullmatch(r"task/issue-([1-9][0-9]*)", branch)
    head = pull["head"]["sha"]
    require(match and re.fullmatch("[0-9a-f]{40}", head) and pull["number"] == pr
            and pull["head"]["repo"]["full_name"].lower() == repo
            and pull["base"]["ref"] == "main" and pull["state"] == "open" and pull["draft"]
            and not pull.get("locked"), "Expected an open task draft")
    issue = int(match[1])
    live = api(f"/issues/{issue}")
    authorize(repo, owner, "issues", issue, live)
    comment = api(f"/issues/comments/{cid}")
    created = datetime.fromisoformat(comment["created_at"])
    require(comment["id"] == cid and comment["author_association"] == "OWNER"
            and comment["user"]["type"] == "User" and comment["user"]["login"].lower() == owner
            and comment["user"]["id"] == event["sender"]["id"] == original["user"]["id"]
            and comment["issue_url"].lower() == f"https://api.github.com/repos/{repo}/issues/{pr}"
            and comment["body"] == original["body"] and comment["updated_at"] ==
            comment["created_at"] == original["created_at"] == original["updated_at"]
            and 0 <= (now - created).total_seconds() <= 900, "Ineligible review comment")
    return repo, issue, pr, head, branch, live, comment


def unchanged(s, live, comment):
    require(live["title"] + "\n\n" + live["body"] == s["requirements"]
            and criteria(live["body"]) == s["criteria"]
            and datetime.fromisoformat(comment["created_at"]) >= datetime.fromisoformat(s["updated"]),
            "Stale issue or reply")


def process(api, root, env, event, now, *, through=None, interpreted=None, expected_head=None):
    repo, issue, pr, head, branch, live, comment = envelope(api, env, event, now)
    require(expected_head is None or head == expected_head, "Proposal changed")
    cid = comment["id"]
    if comment["body"] == f"/resume-plan {head}":
        from .handoffs import _load
        task, _, doc = _load(api, root, repo, issue, head)
        s = doc["state"]
        unchanged(s, live, comment)
        require(s.get("automatic") and s.get("plan_review") and s["plan_review"]["through"] and
                s["activity"] in ("plan_review", "verify"), "No approved work to resume")
        return head, s
    task, s, items = checkpoint(api, root, repo, issue, pr, head)
    unchanged(s, live, comment)
    body = comment["body"]
    extra = {}
    if through is not None:
        from .dialogue import control
        from .scoped_worker import digest
        if interpreted is None:
            require(control(body, len(items), False) == ("approve", through), "Ambiguous approval")
        else:
            row = interpreted["reservation"]
            require(row["head"] == head and row["comment"] == cid and row["digest"] == digest(body)
                    and row["purpose"] == "steering", "Wrong interpretation receipt")
            extra["usage"] = interpreted["usage"]
        extra["approval_digest"] = digest(body)
        body = f"/approve-plan {head} through {through}"
    review = decision(body, head, items)
    task.apply(s["revision"], "plan_review", comment=cid, **review, **extra,
               **({"automatic": True} if review["through"] else {}),
               next_action="Review the requested changes." if review["changes"] else
                           "Proceed within the approved scope, verification policy and shared budget.")
    latest = api(f"/pulls/{pr}")
    require(latest["draft"] and latest["state"] == "open" and not latest.get("locked")
            and latest["head"]["sha"] == head and latest["head"]["ref"] == branch
            and latest["head"]["repo"]["full_name"].lower() == repo and latest["base"]["ref"] == "main"
            and api(f"/git/ref/heads/{branch}")["object"]["sha"] == head,
            "Draft changed during review")
    return publish(api, task, root, head, branch, False), task.load()
