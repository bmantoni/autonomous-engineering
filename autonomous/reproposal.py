"""Prepare a new reviewable proposal before any milestone is approved."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import tempfile

from .autonomy_pool import reserve
from .collaboration import thread
from .controller import require
from .operation_catalog import discover
from .dialogue import message
from .intake import GitHub, publish
from .plan_review import checkpoint, envelope
from .planner import evidence, milestone_title, read_blob, validate
from .scoped_worker import digest, _json


def prepare(api, env, head, state, items, comment, qid, now):
    require("plan_review" not in state and state["activity"] == "dialogue", "Already approved")
    answers = {d["comment"]: d["reply"] for d in state["dialogue"]
               if d["comment"] in state.get("answers", {}).values()}
    packet = dict(request=state["requirements"], criteria=state["criteria"], previous=items,
                  answers=answers, feedback=comment["body"], operations=discover(api, evidence(api, head)))
    require(len(json.dumps(packet, ensure_ascii=False).encode()) <= 100000, "Revision context too large")
    receipt = reserve(api, env, state["issue"], head, "replanning", int(now.timestamp()),
                      pr=state["pr"], question=qid, comment=comment["id"], digest=digest(comment["body"]))
    return dict(scope=receipt["reservation"], usage=receipt["usage"], packet=packet)


def finish(api, env, root, event, now, revision, raw):
    repo, issue, pr, head, branch, live, comment = envelope(api, env, event, now)
    row = revision["scope"]
    require(row["purpose"] == "replanning" and row["run"] == int(env["GITHUB_RUN_ID"])
            and (row["issue"], row["pr"], row["head"], row["comment"], row["digest"]) ==
            (issue, pr, head, comment["id"], digest(comment["body"])) and row["expires"] > now.timestamp(),
            "Stale revision request")
    task, state, _ = checkpoint(api, root, repo, issue, pr, head)
    require(state["processed"][-1] == comment["id"] and "plan_review" not in state
            and state["requirements"] == live["title"] + "\n\n" + live["body"], "Changed task")
    thread(api, state, comment)
    entries = evidence(api, head)
    items = validate(raw, len(state["criteria"]), sources=set(entries), operations=discover(api, entries))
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
    require(envelope(api, env, event, now)[3] == head, "Draft moved")
    thread(api, state, comment)
    sha = publish(api, task, root, head, branch, False, proposal=proposal)
    link = f"https://github.com/{repo}/blob/{sha}/{proposal.relative_to(root).as_posix()}"
    api(f"/issues/{pr}/comments", "POST", body=message(sha, items, updated) +
        f"\n\n[Review the revised proposal]({link}). Prior answers grant no execution authority.")
    return sha


if __name__ == "__main__":
    env = os.environ
    with tempfile.TemporaryDirectory() as tmp:
        finish(GitHub(env["GITHUB_REPOSITORY"], env["GH_TOKEN"]), env, Path(tmp),
               json.loads(Path(env["GITHUB_EVENT_PATH"]).read_bytes()), datetime.now(timezone.utc),
               _json(env["REVISION"]), env["ANSWER"])
