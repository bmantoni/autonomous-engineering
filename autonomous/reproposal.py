"""Prepare a new reviewable proposal before any milestone is approved."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import tempfile

from .autonomy_pool import reserve, verify_replanning
from .collaboration import dispatch_context, question, thread
from .controller import require
from .operation_catalog import discover
from .dialogue import message
from .intake import GitHub, authorize, publish
from .plan_review import checkpoint, envelope
from .planner import evidence, milestone_title, read_blob, unpack_proposal, validate
from .scoped_worker import digest, _json


def reviewed_answers(api, root, env, event):
    task, state, items, comment, comments, live = dispatch_context(api, root, env, event, "reconsider")
    require(state["activity"] == "dialogue" and state["dialogue"][-1]["intent"] == "answer"
            and state["processed"][-1] == comment["id"]
            and state["dialogue"][-1]["comment"] == comment["id"], "Expected latest recorded answer")
    head = event["inputs"]["head"]
    qid = question(comments, head, max(c["id"] for c in comments) + 1)
    require(qid and qid > comment["id"], "Missing current review prompt")
    return task, state, items, comment, qid, live


def reconsider(api, root, env, event, now, *, ticket=None, answer=""):
    require(ticket is None and not answer, "Reconsideration is planning only")
    _, state, items, comment, qid, _ = reviewed_answers(api, root, env, event)
    return dict(revision=prepare(api, env, event["inputs"]["head"], state, items, comment, qid, now))


def prepare(api, env, head, state, items, comment, qid, now):
    require("plan_review" not in state and state["activity"] == "dialogue", "Already approved")
    answers = {d["comment"]: d["reply"] for d in state["dialogue"]
               if d["answers"]}
    # Only current question IDs refer to this proposal. Earlier answers remain useful
    # after a revision has replaced the questions and reset their numbering.
    from .dialogue import questions
    prompts = questions(items)
    resolved = [dict(question=prompts[int(n)-1], comment=cid)
                for n, cid in state.get("answers", {}).items()]
    packet = dict(resolved=resolved, request=state["requirements"], criteria=state["criteria"], previous=items,
                  answers=answers, feedback=comment["body"], operations=discover(api, evidence(api, head)))
    require(len(json.dumps(packet, ensure_ascii=False).encode()) <= 100000, "Revision context too large")
    receipt = reserve(api, env, state["issue"], head, "replanning", int(now.timestamp()),
                      pr=state["pr"], question=qid, comment=comment["id"], digest=digest(comment["body"]))
    return dict(scope=receipt["reservation"], usage=receipt["usage"], packet=packet)


def finish(api, env, root, event, now, revision, raw):
    row = revision["scope"]
    manual = env["GITHUB_EVENT_NAME"] == "workflow_dispatch"
    if manual:
        task, state, _, comment, qid, live = reviewed_answers(api, root, env, event)
        repo, issue, pr = state["repository"], state["issue"], state["pr"]
        head, branch = event["inputs"]["head"], state["branch"]
        require(row["question"] == qid, "Review prompt changed")
    else:
        repo, issue, pr, head, branch, live, comment = envelope(api, env, event, now)
        task, state, _ = checkpoint(api, root, repo, issue, pr, head)
    require(row["purpose"] == "replanning" and row["run"] == int(env["GITHUB_RUN_ID"])
            and (row["issue"], row["pr"], row["head"], row["comment"], row["digest"]) ==
            (issue, pr, head, comment["id"], digest(comment["body"])) and row["expires"] > now.timestamp(),
            "Stale revision request")
    verify_replanning(api, repo, row)
    require(state["processed"][-1] == comment["id"] and "plan_review" not in state
            and state["requirements"] == live["title"] + "\n\n" + live["body"], "Changed task")
    thread(api, state, comment)
    entries = evidence(api, head)
    raw, briefing = unpack_proposal(raw)
    items = validate(raw, len(state["criteria"]), sources=set(entries), operations=discover(api, entries))
    from .path_policy import stamp
    stamp(api, entries, items)
    for path in {path for item in items for path in item["evidence"]}:
        read_blob(api, entries[path])
    proposal = task.directory / "proposal.json"
    content = json.dumps({"milestones": items}, indent=2) + "\n"
    require(len(content) <= 24000, "Oversized revision")
    proposal.write_text(content, encoding="utf8", newline="\n")
    updated = task.apply(state["revision"], "reproposal", parent=head, run=row["run"], usage=revision["usage"],
                         milestones=[dict(title=milestone_title(i), criterion=i["criterion"]) for i in items],
                         next_action="Review the new plan. No execution until fresh owner approval.")
    require(task.path.stat().st_size <= 200000 and task.tracker.stat().st_size <= 200000,
            "Revised checkpoint too large")
    if manual:
        current = api(f"/pulls/{pr}")
        current_issue = api(f"/issues/{issue}")
        authorize(repo, repo.split("/")[0], "issues", issue, current_issue)
        require(current["head"]["sha"] == head and current["draft"] and current["state"] == "open"
                and current["base"]["ref"] == "main" and not current.get("locked")
                and current_issue["title"] == live["title"] and current_issue["body"] == live["body"],
                "Draft or issue changed")
    else:
        require(envelope(api, env, event, now)[3] == head, "Draft moved")
    thread(api, state, comment)
    sha = publish(api, task, root, head, branch, False, proposal=proposal)
    link = f"https://github.com/{repo}/blob/{sha}/{proposal.relative_to(root).as_posix()}"
    api(f"/issues/{pr}/comments", "POST", body=message(sha, items, updated, briefing) +
        f"\n\n[Review the revised proposal]({link}). Prior answers grant no execution authority.")
    return sha


if __name__ == "__main__":
    env = os.environ
    with tempfile.TemporaryDirectory() as tmp:
        finish(GitHub(env["GITHUB_REPOSITORY"], env["GH_TOKEN"]), env, Path(tmp),
               json.loads(Path(env["GITHUB_EVENT_PATH"]).read_bytes()), datetime.now(timezone.utc),
               _json(env["REVISION"]), env["ANSWER"])
