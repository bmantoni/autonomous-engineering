"""Planning questions after the approved prefix. No path here can start a worker."""
import json
import os
import re
import time
from datetime import datetime
from pathlib import Path

from . import autonomy_pool as pool
from .controller import fields, number, require, text
from .handoffs import recover
from .hosted import load_policy, output
from .intake import GitHub
from .owner_feedback import interpret
from .owner_replies import _owner, _pair, _save
from .scoped_worker import _json, digest, live

VALUES = ("yes", "no", "unclear")
NOTICE = "Planning only. Answers cannot authorize workers, remote operations or permission changes."


def validate(config):
    fields(config, "head", "intro", "questions")
    questions = config["questions"]
    require(re.fullmatch("[0-9a-f]{40}", config["head"])
            and type(questions) is list and 1 <= len(questions) <= 8
            and all(len(text(q)) <= 500 and q.isprintable() for q in questions)
            and len(set(questions)) == len(questions) and len(text(config["intro"])) <= 1500,
            "Invalid consultation policy")


def transition(s, action, d):
    through = number(s["plan_review"]["through"])
    if action == "steer_restore":
        fields(d, "parent", "run", "comment", "answers")
        c = s["consultation"]
        original, = c["replies"]
        answers = d["answers"]
        require(s["status"] == "BLOCKED" and s["activity"] == "steer_record"
                and original["intent"] == "revise" and original["run"] == number(d["run"])
                and original["comment"] == number(d["comment"])
                and re.fullmatch("[0-9a-f]{40}", d["parent"])
                and c["answers"] == original["answers"] == ["unclear"] * len(c["config"]["questions"])
                and type(answers) is list and len(answers) == len(c["answers"])
                and all(v in VALUES for v in answers) and any(v != "unclear" for v in answers),
                "Only the first blocked, discarded interpretation can be restored")
        c["answers"] = list(answers)
        s["decisions"].append(dict(comment=d["comment"], question="Reviewed correction",
                                   decision="Answers restored. Revision review still required."))
        return
    require(s["status"] == "WAITING_FOR_INPUT" and s["active"] is None
            and len(s.get("handoffs", [])) == through < len(s["milestones"])
            and all(m["status"] == "VERIFIED" for m in s["milestones"][:through])
            and re.fullmatch("[0-9a-f]{40}", d["parent"]), "Expected completed approval")
    if action == "steer_consult":
        fields(d, "parent", "config", "opened")
        config = d["config"]
        validate(config)
        require(s["activity"] == "verify" and d["parent"] == config["head"]
                and "consultation" not in s, "Unexpected starting checkpoint")
        s["consultation"] = dict(config=config, opened=number(d["opened"]), replies=[],
                                 answers=["unclear"] * len(config["questions"]))
        s["pending"] = "Awaiting planning decisions on the draft."
        return
    fields(d, "parent", "question", "comment", "digest", "intent", "answers", "run")
    c = s["consultation"]
    require(active(c) and s["activity"] in ("steer_consult", "steer_record")
            and number(d["comment"]) > number(d["question"]) > max(s["processed"])
            and re.fullmatch("[a-f0-9]{64}", d["digest"]), "Unexpected reply")
    choice, answers = d["intent"], d["answers"]
    require(choice in ("answer", "pause", "stop", "revise") and type(answers) is list
            and len(answers) == len(c["answers"]) and all(v in VALUES for v in answers)
            and (choice != "stop" or all(v == "unclear" for v in answers)),
            "Invalid planning decision")
    if d["run"] is not None:
        require(number(d["run"]) not in [r["run"] for r in c["replies"]]
                and choice != "stop", "Invalid model decision")
    else:
        require(choice != "answer" and answers == ["unclear"] * len(answers),
                "Missing interpretation receipt")
    c["answers"] = [old if v == "unclear" else v for old, v in zip(c["answers"], answers)]
    c["replies"].append(dict(d))
    s["processed"].append(d["comment"])
    s["decisions"].append(dict(comment=d["comment"], question=f"Planning question {d['question']}",
                               decision=choice))
    if choice == "stop":
        s.update(status="CANCELLED", pending=None, reason="Stopped by owner.")
    elif choice == "revise":
        s.update(status="BLOCKED", pending="Review the requested changes on the draft.")
    elif choice == "pause":
        s["pending"] = "Paused by owner. No work scheduled."
    elif active(c):
        s["pending"] = "Clarify the outstanding planning questions on the draft."
    else:
        s["pending"] = "Owner review required. No additional execution is approved."


def active(c):
    return (len(c["replies"]) < 2 and "unclear" in c["answers"]
            and (not c["replies"] or c["replies"][-1]["intent"] == "answer"))


def render(head, c):
    lines = []
    if active(c):
        lines.append(f"<!-- steering:{head} -->")
    lines.extend(["### Planning review", "", c["config"]["intro"], ""])
    for i, (q, answer) in enumerate(zip(c["config"]["questions"], c["answers"]), 1):
        lines.append(f"{i}. {q}" + (f" **Recorded {answer}**" if answer != "unclear" else ""))
    if active(c):
        lines += ["", "Reply in one new top-level comment within 24 hours of the initial question. "
                  "Answer the unresolved items in your own words. Do not share secrets. "
                  "Up to two replies can use one paid interpretation each from the shared budget. "
                  "Simple pause, stop or revision requests need no model call."]
    else:
        lines += ["", "Recorded " + c["replies"][-1]["intent"] +
                  ". Automatic interpretation has ended. Review any missing or incorrect answers manually."]
    return "\n".join(lines + ["", NOTICE])


def classify(raw, count):
    try:
        require(len(raw.encode()) <= 2048, "Oversized interpretation")
        result = _json(raw)
        fields(result, "intent", "answers")
        intent, answers = result["intent"], result["answers"]
        require(intent in ("answer", "pause", "revise") and type(answers) is list
                and len(answers) == count and all(v in VALUES for v in answers), "Invalid classification")
        return intent, answers
    except (ValueError, RecursionError, TypeError):
        return "answer", ["unclear"] * count


def find_question(api, pr, head, *, missing_ok=False):
    marker = f"<!-- steering:{head} -->"
    found = []
    for page in range(1, 11):
        batch = api(f"/issues/{pr}/comments?per_page=100&page={page}")
        found += [c["id"] for c in batch if c["user"]["login"] == "github-actions[bot]"
                  and c["body"].startswith(marker)]
        if len(batch) < 100:
            if missing_ok and not found:
                return None
            require(len(found) == 1, "Expected one current bot question")
            return found[0]
    raise ValueError("Cannot verify question history")


def wait_for_draft(api, state, parent, sha):
    """Git ref updates can reach the pull request endpoint a few seconds later."""
    for delay in (0, 1, 2, 4, 8):
        if delay:
            time.sleep(delay)
        require(api("/git/ref/heads/" + state["branch"])["object"]["sha"] == sha,
                "Task moved after checkpoint")
        visible = api(f"/pulls/{state['pr']}")["head"]["sha"]
        if visible == sha:
            return
        require(visible == parent, "Unexpected draft revision")
    raise ValueError("Draft has not caught up to checkpoint")


def restore(api, state, head, config, correction):
    """Apply only an owner-reviewed correction from main, never from model output."""
    fields(correction, "head", "run", "comment", "answers")
    c = state["consultation"]
    require(c["config"] == config and head == correction["head"], "Correction target changed")
    reply, = c["replies"]
    parent = reply["parent"]
    original = render(parent, dict(c, replies=[], answers=["unclear"] * len(c["answers"])))

    def guard():
        comment = _pair(api, state, parent, reply["question"], reply["comment"], expected=original)
        require(digest(comment["body"]) == reply["digest"], "Owner reply changed")
        ref = api("/git/ref/heads/" + pool.BRANCH)
        rows = pool._read(api, state["repository"], ref["object"]["sha"], pool.PATH)["reservations"]
        pool._check(rows)
        expected = dict(issue=state["issue"], pr=state["pr"], head=parent, purpose="steering",
                        run=reply["run"], comment=reply["comment"], question=reply["question"],
                        digest=reply["digest"])
        require(any(all(r.get(k) == v for k, v in expected.items()) for r in rows),
                "Missing original steering reservation")

    guard()
    return _save(api, state, head, "steer_restore", guard, run=correction["run"],
                 comment=correction["comment"], answers=correction["answers"],
                 next_action="Review the requested change. Execution remains blocked.")


def process(api, env, deployment, config, event, clock, *, result=None, correction=None):
    repo, pr = env["GITHUB_REPOSITORY"], deployment.pr
    _owner(env, deployment.checks[0].policy.repository)
    validate(config)
    head = api(f"/pulls/{pr}")["head"]["sha"]
    state, items = recover(api, deployment.checks, head, pr)
    review = state["plan_review"]
    require(state.get('handoffs') and review["comment"] == deployment.comment and review["through"] == len(deployment.checks)
            and state["handoffs"][0]["parent"] == deployment.review
            and items[review["through"]]["approval"] == "clarify", "Wrong owner gate")

    def post(sha, updated):
        wait_for_draft(api, updated, head, sha)
        live(api, updated, sha)
        body = render(sha, updated["consultation"])
        if updated["activity"] == "steer_restore":
            body = "Correction to the earlier planning record. No new interpretation ran.\n\n" + body
        response = api(f"/issues/{pr}/comments", "POST", body=body)
        return dict(head=sha, posted=number(response["id"]))

    if env["GITHUB_EVENT_NAME"] == "workflow_dispatch":
        inputs = event.get("inputs", {})
        if inputs.get("restore") == "true":
            require(inputs.get("enable") != "true" and result is None and correction is not None,
                    "Restoration must run alone")
            return post(*restore(api, state, head, config, correction))
        require(inputs.get("enable") == "true", "Owner must enable interpretation")
        require(result is None, "Unexpected interpretation")
        limit, expires = pool.allowance(env["AUTONOMY_BUDGET"], int(clock()))
        ref = api("/git/ref/heads/" + pool.BRANCH)
        rows = pool._read(api, repo, ref["object"]["sha"], pool.PATH)["reservations"]
        pool._check(rows)
        require(pool.usage(rows, expires, limit)["remaining"] >= 1
                and all(r["expires"] != expires or r.get("legacy") or r["limit"] == limit
                        for r in rows), "No available interpretation allowance")
        if head != config["head"]:
            # Recover the original signed question only. Never reset the window or claim a slot.
            c = state.get("consultation")
            require(state["activity"] == "steer_consult" and c and c["config"] == config
                    and not c["replies"] and 0 <= clock() - c["opened"] < 86400
                    and not any(r["purpose"] == "steering" and r["head"] == head for r in rows)
                    and find_question(api, pr, head, missing_ok=True) is None,
                    "Already asked or stale draft")
            return post(head, state)
        return post(*_save(api, state, head, "steer_consult", lambda: None,
                           config=config, opened=int(clock())))
    require(env["GITHUB_EVENT_NAME"] == "issue_comment" and event["action"] == "created"
            and event["repository"]["full_name"].lower() == repo
            and event["repository"]["default_branch"] == "main"
            and event["issue"]["number"] == pr and "pull_request" in event["issue"]
            and event["sender"]["login"].lower() == repo.split("/")[0], "Expected owner reply")
    c = state.get("consultation")
    if not c or not active(c):
        require(result is None, "Stale interpretation")
        return {}
    require(c["config"] == config, "Policy changed")
    original = event["comment"]
    cid = number(original["id"])
    qid = find_question(api, pr, head)
    prompt = render(head, c)
    deadline = c["opened"] + 86400

    def guard():
        current = _pair(api, state, head, qid, cid, expected=prompt)
        now = clock()
        require(current["body"] == original["body"] and current["user"]["id"] ==
                original["user"]["id"] == event["sender"]["id"]
                and current["created_at"] == original["created_at"] == original["updated_at"]
                and 0 <= now - datetime.fromisoformat(current["created_at"]).timestamp() <= 900
                and c["opened"] <= now < deadline, "Stale or modified reply")
        for previous in c["replies"]:
            prior = api("/issues/comments/" + str(previous["comment"]))
            require(prior["updated_at"] == prior["created_at"] and
                    digest(prior["body"]) == previous["digest"], "Earlier answer changed")

    guard()
    body = original["body"]
    data = dict(pr=pr, question=qid, comment=cid, digest=digest(body))
    intent = interpret(body)
    count = len(c["answers"])
    answers, run = ["unclear"] * count, None
    usage = {}
    if intent in ("resume", "clarify"):
        run = number(int(env["GITHUB_RUN_ID"]))
        if result is None:
            require(clock() + 600 <= deadline, "Consultation window closing")
            slot = pool.reserve(api, env, state["issue"], head, "steering", int(clock()), **data)
            guard()
            live(api, state, head)
            return dict(deadline=min(slot["reservation"]["expires"], deadline),
                        packet=dict(questions=config["questions"], context=config["intro"],
                                    previous=c["answers"], reply=body))
        ref = api("/git/ref/heads/" + pool.BRANCH)
        rows = pool._read(api, repo, ref["object"]["sha"], pool.PATH)["reservations"]
        pool._check(rows)
        matches = [r for r in rows if r["run"] == run and r["purpose"] == "steering"]
        require(len(matches) == 1 and all(matches[0][k] == v for k,v in
                dict(data, issue=state["issue"], head=head).items()), "Wrong interpretation slot")
        row = matches[0]
        require(clock() < row["expires"], "Expired interpretation")
        usage["usage"] = pool.usage(rows, row["expires"], row["limit"])
        intent, answers = classify(result, count)
    else:
        require(result is None, "Unexpected model output")
    del data["pr"]
    return post(*_save(api, state, head, "steer_record", guard, intent=intent, answers=answers,
                       run=run, next_action="Review the planning conversation. Execution remains closed.",
                       **data, **usage))


def main(env):
    root = Path("project/.engineering")
    repo = env["GITHUB_REPOSITORY"]
    path = root / "steering.json"
    require(not root.is_symlink() and not path.is_symlink() and path.stat().st_size <= 16000,
            "Invalid steering config")
    config = _json(path.read_text(encoding="utf-8"))
    event = json.loads(Path(env["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))
    correction = None
    if env["GITHUB_EVENT_NAME"] == "workflow_dispatch" and event["inputs"].get("restore") == "true":
        path = root / "answer-correction.json"
        require(not path.is_symlink() and path.stat().st_size <= 2048, "Invalid correction file")
        correction = _json(path.read_text(encoding="utf-8"))
    reply = process(GitHub(repo, env["GH_TOKEN"]), env, load_policy(root, repo), config,
                    event, time.time, result=env.get("INTERPRETATION"), correction=correction)
    if "packet" in reply:
        output("packet", json.dumps(reply["packet"], separators=(",", ":")))
        output("deadline", str(reply["deadline"]))
    else:
        print(reply)


if __name__ == "__main__":
    main(os.environ)
