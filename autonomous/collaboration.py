"""Route owner comments on standard task drafts. Only deterministic controls start work."""
import json
import os
from pathlib import Path
import re
import tempfile
from datetime import datetime, timezone

from . import dialogue, plan_review
from .autonomy_pool import reserve
from .controller import fields, number, require
from .handoffs import _load
from .implementation import Review, output
from .intake import GitHub, publish
from .planning_context import SECRET
from .progression import recover
from .scoped_worker import _json, digest


def thread(api, state, comment):
    """A newer owner reply invalidates a pending decision, even before its job starts."""
    owner = state["repository"].split("/")[0]
    comments = []
    for page in range(1, 11):
        batch = api(f"/issues/{state['pr']}/comments?per_page=100&page={page}")
        comments.extend(batch)
        if len(batch) < 100:
            break
    else:
        raise ValueError("Comment history exceeds review limit")
    replies = [c for c in comments if c["user"]["login"].lower() == owner]
    require(replies and replies[-1]["id"] == comment["id"] and replies[-1]["body"] == comment["body"]
            and replies[-1]["created_at"] == replies[-1]["updated_at"], "Conflicting owner replies")
    by_id = {c["id"]: c for c in replies}
    for entry in state.get("dialogue", []):
        if entry["answers"]:
            previous = by_id.get(entry["comment"])
            require(previous and previous["created_at"] == previous["updated_at"]
                    and digest(previous["body"]) == entry["digest"], "A previous answer changed")
    return comments, replies


def question(comments, head, cid):
    matches = [c for c in comments if c["user"]["login"] == "github-actions[bot]"
               and c["user"]["type"] == "Bot" and c["id"] < cid
               and c["created_at"] == c["updated_at"]
               and c["body"].startswith(f"<!-- ae-review {head} -->\n")]
    return matches[-1]["id"] if matches else None


def classification(raw, pending):
    """A model may identify answered questions. It cannot authorize anything."""
    try:
        require(len(raw.encode()) <= 2048, "Oversized interpretation")
        result = _json(raw)
        fields(result, "intent", "answers")
        choice, indices = result["intent"], result["answers"]
        require(choice in ("pause", "clarify", "revise", "answer")
                and type(indices) is list and len(indices) <= 3
                and all(number(i) in pending for i in indices)
                and len(set(indices)) == len(indices) and bool(indices) == (choice == "answer"),
                "Invalid interpretation")
        return choice, indices
    except (TypeError, ValueError, RecursionError):
        return "clarify", []


def schedule(head, state):
    review = state["plan_review"]
    remaining = (review["through"] or 0) - len(state.get("handoffs", []))
    return dict(issue=state["issue"], pr=state["pr"], anchor=head, proposal=review["head"],
                slots=list(range(1, remaining+1)))


def route(api, root, env, event, now, *, ticket=None, answer=""):
    pr = number(event["issue"]["number"])
    if not re.fullmatch(r"task/issue-[1-9][0-9]*", api(f"/pulls/{pr}")["head"]["ref"]):
        return {}
    repo, issue, pr, head, branch, live, comment = plan_review.envelope(api, env, event, now)
    task, _, doc = _load(api, root, repo, issue, head)
    state = doc["state"]
    plan_review.unchanged(state, live, comment)
    cid, body = comment["id"], comment["body"]
    require(state["pr"] == pr and state["branch"] == branch and cid > max(state["processed"], default=0)
            and 0 < len(body.strip()) <= 1000 and not SECRET.search(body), "Invalid or duplicate reply")
    if state["status"] in ("READY_FOR_REVIEW", "BLOCKED", "CANCELLED"):
        return {}
    review = state.get("plan_review")
    if review:
        require(state.get("automatic"), "A fresh plan approval is required")
        state, items, _ = recover(api, Review(repo, issue, review["head"]), head, pr, env["GITHUB_SHA"])
    else:
        if state["activity"] not in ("ask", "dialogue", "reproposal"):
            return {}
        task, state, items = plan_review.checkpoint(api, root, repo, issue, pr, head)
    comments, replies = thread(api, state, comment)
    qid = question(comments, head, cid)
    choice, through = dialogue.control(body, len(items), bool(review))
    if body.startswith("/resume-plan "):
        require(review and body == f"/resume-plan {head}", "Wrong resume head")
        choice = "resume"
    if body.startswith("/revise-plan "):
        require(not review, "Cannot replace an approved plan")
        plan_review.decision(body, head, items)
        choice = "revise"
    formal = body.startswith("/approve-plan ")
    if formal or choice == "approve":
        require(not review and ticket is None, "No pending proposal")
        if formal:
            plan_review.decision(body, head, items)
        if formal or (qid and [c["id"] for c in replies if c["id"] > qid] == [cid]
                      and all(i["approval"] == "review" for i in items[:through])):
            sha, updated = plan_review.process(api, root, env, event, now, through=None if formal else through)
            return schedule(sha, updated)
        choice = "clarify"
    if choice == "resume":
        require(ticket is None and review, "No active approval")
        boundary = qid or max(state["processed"])
        if len(state.get("handoffs", [])) >= review["through"] or [c["id"] for c in replies
                                                                  if c["id"] > boundary] != [cid]:
            choice = "clarify"

    pending = {i: q for i, q in enumerate(dialogue.questions(items), 1)
               if str(i) not in state.get("answers", {})}
    pending = dict(list(pending.items())[:3])
    indices, extra = [], {}
    if choice == "unknown":
        match = re.fullmatch(r"(?:question )?([1-9][0-9]?)[.):] +(.+)", body.strip(), re.I)
        if match and int(match[1]) in pending and qid:
            choice, indices = "answer", [int(match[1])]
        elif match or body.startswith("/") or not env.get("AUTONOMY_BUDGET"):
            choice = "clarify"
        else:
            payload = dict(head=head, reply=body, questions=pending, approved=bool(review),
                           previous=[dict(questions=d["answers"], reply=d["reply"])
                                     for d in state.get("dialogue", []) if d["answers"]][-3:],
                           milestone_titles=[i["title"] for i in items])
            ref = qid or (review and review["comment"])
            if not ref:
                choice = "clarify"
            elif ticket is None:
                receipt = reserve(api, env, issue, head, "steering", int(now.timestamp()),
                                  pr=pr, question=ref, comment=cid, digest=digest(body))
                return dict(payload=payload, ticket=dict(context=digest(payload), receipt=receipt))
            else:
                receipt = ticket["receipt"]
                row = receipt["reservation"]
                require(ticket["context"] == digest(payload) and row["question"] == ref
                        and row["head"] == head and row["comment"] == cid and row["digest"] == digest(body)
                        and row["run"] == int(env["GITHUB_RUN_ID"]) and row["expires"] > now.timestamp(),
                        "Stale interpretation")
                choice, indices = classification(answer, pending)
                extra["usage"] = receipt["usage"]
    require(ticket is None or extra, "Unexpected interpretation")
    updated = task.apply(state["revision"], "dialogue", parent=head, comment=cid, digest=digest(body),
                         intent=choice, answers=indices, reply=body if indices else None, **extra,
                         next_action="Recheck authorization before continuing." if choice == "resume"
                         else "Review the latest owner discussion on the draft.")
    require(task.path.stat().st_size <= 200000 and task.tracker.stat().st_size <= 200000,
            "Discussion exceeds checkpoint limit")
    require(plan_review.envelope(api, env, event, now)[3] == head, "Draft changed")
    thread(api, state, comment)
    sha = publish(api, task, root, head, branch, False)
    if choice == "resume":
        return schedule(sha, updated)
    if not review and (choice == "revise" or (choice == "answer" and set(indices) == set(pending)
                       and len(updated["answers"]) == len(dialogue.questions(items)))):
        if env.get("AUTONOMY_BUDGET") and qid:
            from .reproposal import prepare
            try:
                return dict(revision=prepare(api, env, sha, updated, items, comment, qid, now))
            except ValueError:
                # The response is already durable. Never retry an uncertain reservation.
                pass
    api(f"/issues/{pr}/comments", "POST", body=dialogue.message(sha, items, updated))
    return {}


def notify(api, root, env):
    """Ask about the next decision only after a receipt from this run."""
    pr, issue = int(env["PR"]), int(env["ISSUE"])
    repo = env["GITHUB_REPOSITORY"].lower()
    pull = api(f"/pulls/{pr}")
    head = pull["head"]["sha"]
    require(pull["state"] == "open" and pull["draft"] and pull["base"]["ref"] == "main"
            and pull["head"]["repo"]["full_name"].lower() == repo
            and pull["head"]["ref"] == f"task/issue-{issue}", "Wrong task draft")
    _, base, doc = _load(api, root, repo, issue, head)
    state = doc["state"]
    if state["activity"] not in ("verify", "fail") or state["status"] not in ("WAITING_FOR_INPUT", "BLOCKED"):
        return
    step = state["handoffs"][-1]
    if step["run"] != int(env["GITHUB_RUN_ID"]):
        return
    from .planner import signed, read_file, validate
    message = f"Verification {step['outcome']} for issue #{issue}, milestone {step['milestone']}, run {step['run']}"
    require(state["pr"] == pr and signed(api, head, message) == step["parent"], "Wrong publication")
    items = validate(read_file(api, base + "/proposal.json", head, 24000), len(state["criteria"]))
    require(api(f"/git/ref/heads/{state['branch']}")["object"]["sha"] == head, "Draft advanced")
    api(f"/issues/{pr}/comments", "POST", body=dialogue.message(head, items, state))


def main(env):
    if env.get("NOTIFY") == "true":
        with tempfile.TemporaryDirectory() as tmp:
            return notify(GitHub(env["GITHUB_REPOSITORY"], env["GH_TOKEN"]), Path(tmp), env)
    event = json.loads(Path(env["GITHUB_EVENT_PATH"]).read_bytes())
    with tempfile.TemporaryDirectory() as tmp:
        result = route(GitHub(env["GITHUB_REPOSITORY"], env["GH_TOKEN"]), Path(tmp), env, event,
                       datetime.now(timezone.utc), ticket=_json(env["TICKET"]) if env.get("TICKET") else None,
                       answer=env.get("ANSWER", ""))
    for key, value in result.items():
        if key in ("anchor", "proposal"):
            with open(env["GITHUB_OUTPUT"], "a", encoding="utf-8") as stream:
                print(f"{key}={value}", file=stream)
        else:
            output(key, value)


if __name__ == "__main__":
    main(os.environ)
