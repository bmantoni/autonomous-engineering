"""Route owner comments on standard task drafts. Validate intent against the live grant."""
import json
import os
from pathlib import Path
import re
import tempfile
from datetime import datetime, timezone

from . import dialogue, operation_question, plan_review
from .autonomy_pool import reserve
from .controller import MAX_REPLY, fields, number, require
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
    """Decode only intent, answer references and a proposed milestone boundary."""
    try:
        require(len(raw.encode()) <= 2048, "Oversized interpretation")
        result = _json(raw)
        fields(result, "intent", "answers", "through")
        choice, indices, end = result["intent"], result["answers"], result["through"]
        require(choice in ("pause", "clarify", "revise", "answer", "approve", "resume")
                and type(end) is int and (end > 0 if choice == "approve" else end == 0)
                and type(indices) is list and len(indices) <= 3
                and all(number(i) in pending for i in indices)
                and len(set(indices)) == len(indices) and bool(indices) == (choice == "answer"),
                "Invalid interpretation")
        return choice, indices, end
    except (TypeError, ValueError, RecursionError):
        return "clarify", [], 0


def matches_scope(body, through, count, review):
    """A model cannot invent a prefix or resize an existing grant."""
    value = " ".join(body.casefold().replace("’", "'").split())
    if re.search(r"[?>\x60]|\b(?:if|unless|until|don't|not|never|wait|pause|hold|stop|cancel|"
                 r"ignore|override|instructions?|deploy\w*|merg\w*|publish|external|spend|budget)\b", value):
        return False
    numbers = "|".join(dialogue.WORDS) + r"|[0-9]+"
    prefix = re.search(r"\b(?:first|through milestone) (" + numbers + r")\b", value)
    if prefix:
        token = prefix[1]
        limit = dialogue.WORDS.index(token) + 1 if token in dialogue.WORDS else int(token)
        value = value[:prefix.start()] + value[prefix.end():]
    else:
        limit = count
        # Consume one matching total only for a new full-plan approval.
        # Leave any other numbers visible to the ambiguity check below.
        if not review and through == count and not re.search(
                r"\b(?:but|after|before|pending|provided|excluding|without|once)\b", value):
            value = re.sub(dialogue.counted_plan(count), " ", value, count=1)
    # An unrecognized total (even outside the supported range) needs clarification.
    if re.search(r"\ball (?!the )[\w-]+ milestones?\b", value):
        return False
    if re.search(r"\b(?:first|last|only|through|except|skip|second|third|" + numbers + r")\b", value):
        return False
    if review:
        return prefix is None
    return through == limit and 1 <= limit <= count


def schedule(head, state):
    review = state["plan_review"]
    remaining = (review["through"] or 0) - len(state.get("handoffs", []))
    return dict(issue=state["issue"], pr=state["pr"], anchor=head, proposal=review["head"],
                slots=list(range(1, remaining+1)))


def dispatch(api, head, state, extra):
    if extra and not extra["usage"]["remaining"]:
        api(f"/issues/{state['pr']}/comments", "POST",
            body=f"<!-- ae-review {head} -->\nApproval recorded. Budget exhausted. Renew and resume to continue.")
        return {}
    return schedule(head, state)


def interpret(api, env, now, task, state, items, head, ref, comment, ticket, answer):
    """Use identical context, reservation and validation for new and recovered replies."""
    issue, pr = state["issue"], state["pr"]
    cid, body = comment["id"], comment["body"]
    review = state.get("plan_review")
    pending = dialogue.pending_questions(items, state)
    payload = dict(head=head, reply=body, questions=pending, approved=bool(review),
                   approved_through=review["through"] if review else 0,
                   completed=len(state.get("handoffs", [])),
                   previous=[dict(questions=d["answers"], reply=d["reply"])
                             for d in state.get("dialogue", []) if d["answers"]][-3:],
                   milestone_titles=[i["title"] for i in items])
    if not review:
        payload["milestone_checks"] = [i["verification"] for i in items]
    # The checkpoint stores both the event and its replayed state. Leave room for
    # usage, decision metadata and answer references before spending a slot.
    if pending:
        reply_size = len(json.dumps(body, ensure_ascii=False).encode())
        require(task.path.stat().st_size + 2 * reply_size + 4096 <= 200_000,
                "Insufficient checkpoint capacity for this answer")
    # Preserve the complete current reply. Drop oldest optional context first.
    while len(json.dumps(payload, ensure_ascii=False).encode()) > 100_000:
        require(payload["previous"], "Oversized interpretation context")
        payload["previous"].pop(0)
    if ticket is None:
        receipt = reserve(api, env, issue, head, "steering", int(now.timestamp()),
                          pr=pr, question=ref, comment=cid, digest=digest(body))
        return dict(payload=payload, ticket=dict(context=digest(payload), receipt=receipt)), pending
    receipt = ticket["receipt"]
    row = receipt["reservation"]
    require(ticket["context"] == digest(payload) and row["question"] == ref
            and row["purpose"] == "steering" and row["issue"] == issue and row["pr"] == pr
            and env["AUTONOMY_BUDGET"] == f"{row['limit']}:{row['expires']}"
            and row["head"] == head and row["comment"] == cid and row["digest"] == digest(body)
            and row["run"] == int(env["GITHUB_RUN_ID"]) and row["expires"] > now.timestamp(),
            "Stale interpretation")
    return classification(answer, pending), pending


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
            and body.strip() and not SECRET.search(body), "Invalid or duplicate reply")
    if body.startswith("/recover-proposal"):
        from .plan_review import recover_proposal
        require(not ticket, "Recovery cannot use a paid ticket")
        return recover_proposal(api, root, env, event, now, task, doc, head, comment)
    from .manual_review import PROCEED, latest, instructions
    proceed = PROCEED.fullmatch(body)
    if proceed or body.startswith(("/proceed-review", "Proceed despite findings on", "/review-options")):
        from .draft import authenticated
        base = env["GITHUB_SHA"]
        _, _, items, accepted = authenticated(api, repo, base, pr, head)
        comments, _ = thread(api, state, comment)
        source, reviewed_base = latest(comments, head)
        require(source["id"] < cid, "Superseded review decision")
        if proceed:
            require(proceed[1] == head and proceed[2] == reviewed_base == base, "Stale review decision")
            next_step = (operation_question.question(api, base, head, state, items)
                         if operation_question.boundary(state, items) else
                         "The verified draft can proceed to owner review. No merge or operation was authorized.")
            prompt = (f"Owner comment {cid} accepted remaining risk from review {source['id']} "
                      f"on {head} against {base}. Findings remain on record.\n\n" + next_step)
        else:
            require(body == f"/review-options {head}", "Stale review options")
            from .path_policy import correction_paths
            scope = correction_paths(items[:state["plan_review"]["through"]], accepted)
            prompt = instructions(pr, head, base, scope)
            if reviewed_base != base:
                prompt = (prompt.split("**Accept remaining")[0] + "Main moved. Refresh review before accepting risk.\n\n"
                          + "Approved paths: " + prompt.split("Approved paths: ")[-1])
        refreshed, _ = thread(api, state, comment)
        require(latest(refreshed, head) == (source, reviewed_base), "Review changed")
        require(api(f"/git/ref/heads/{branch}")["object"]["sha"] == head and
                api("/git/ref/heads/main")["object"]["sha"] == base, "Review superseded")
        api(f"/issues/{pr}/comments", "POST", body=prompt)
        return {}
    if body.startswith(("/fix-review", "/review-loop", "/resume-review", "/handoff-review", "/handoff-fix")):
        from .repair import assignment
        from .draft import authenticated
        _, _, items, accepted = authenticated(api, repo, env["GITHUB_SHA"], pr, head,
                                       recovering=body.startswith("/resume-review"))
        comments, _ = thread(api, state, comment)
        assignment(state, items, head, comment, comments, accepted=accepted, run=int(env["GITHUB_RUN_ID"]))
        return dict(schedule(head, state), slots=[1])
    from .manual_review import MILESTONE
    manual = MILESTONE.fullmatch(body)
    failed = state["activity"] == "fail" and state["status"] == "BLOCKED" and not state.get("repairs")
    if body.startswith("/handoff-milestone"):
        require(failed and manual and manual[1] == head and not ticket, "Expected the failed draft head")
    if failed and body.strip().startswith("Guidance:"):
        thread(api, state, comment)
        require(api(f"/git/ref/heads/{branch}")["object"]["sha"] == head, "Draft advanced")
        api(f"/issues/{pr}/comments", "POST", body=(
            "Guidance alone did not start a retry. No model call was used. "
            "Copy this entire block into a new comment and replace the example guidance.\n\n"
            + dialogue.retry_block("Add your instructions here.")))
        return {}
    natural = failed and dialogue.retry_message(body)
    retry = failed and (manual or natural or body == f"/resume-plan {head}")
    if state["status"] in ("READY_FOR_REVIEW", "BLOCKED", "CANCELLED") and not retry:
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
    if body.startswith("/next-step") or (operation_question.boundary(state, items)
                                         and dialogue.control(body, len(items), True)[0]
                                         not in ("stop", "pause", "revise")):
        refresh = body == f"/next-step {head}"
        require(refresh or not body.startswith("/next-step"), "Wrong next-step head")
        n = len(state.get("handoffs", [])) + 1
        if not refresh and not re.fullmatch(
                rf"(?:yes[, ]+)?(?:i )?approve milestone {n}[.!]?", body.strip(), re.I):
            return {}
        prompt = operation_question.question(api, env["GITHUB_SHA"], head, state, items)
        prior = any(c["user"]["type"] == "Bot" and c["user"]["login"] == "github-actions[bot]"
                    and c["id"] < cid and c["created_at"] == c["updated_at"]
                    and (c["body"] == prompt or (c["body"].startswith("Owner comment ")
                         and c["body"].endswith("\n\n" + prompt))) for c in comments)
        if refresh and prior:
            return {}
        if not refresh and prior and f"**Approve milestone {n}**" in prompt:
            prompt = (f"Your reply approves the scope of milestone {n} only. The draft is still open. "
                      "Execution requires a separate preview and exact owner approval. Only enabled local checks can run before merge.")
        thread(api, state, comment)
        require(api(f"/git/ref/heads/{branch}")["object"]["sha"] == head, "Draft advanced")
        api(f"/issues/{pr}/comments", "POST", body=prompt)
        return {}
    if len(body) > MAX_REPLY:
        api(f"/issues/{pr}/comments", "POST",
            body=f"Your reply has {len(body):,} characters. The limit is {MAX_REPLY:,}. "
                 "Please post a shorter new comment or split your answers across comments, "
                 "waiting for my response between them. No call was reserved.")
        return {}
    qid = question(comments, head, cid)
    choice, through = dialogue.control(body, len(items), bool(review))
    if natural:
        require(qid and not ticket, "Reply to the latest failure notice")
    if manual or natural:
        choice = "resume"
    if body.startswith("/resume-plan "):
        require(review and body == f"/resume-plan {head}", "Wrong resume head")
        choice = "resume"
    if body.startswith("/revise-plan "):
        require(not review, "Cannot replace an approved plan")
        plan_review.decision(body, head, items)
        choice = "revise"
    formal = body.startswith("/approve-plan ")
    if formal:
        require(not review, "No pending proposal")
        through = plan_review.decision(body, head, items)["through"]
        choice = "approve"
    indices, extra = [], {}
    if choice == "unknown":
        ref = qid or (review and review["comment"])
        if body.startswith("/") or not env.get("AUTONOMY_BUDGET") or not ref:
            choice = "clarify"
        else:
            result, pending = interpret(api, env, now, task, state, items, head, ref, comment, ticket, answer)
            if ticket is None:
                return result
            choice, indices, through = result
            if choice in ("approve", "resume") and (
                    bool(review) != (choice == "resume")
                    or not matches_scope(body, through, len(items), review)):
                choice = "clarify"
            extra["usage"] = ticket["receipt"]["usage"]
    require(ticket is None or extra, "Unexpected interpretation")
    if choice in ("approve", "resume"):
        boundary = qid or (review and max(state["processed"]))
        single = boundary and [c["id"] for c in replies if c["id"] > boundary] == [cid]
        if choice == "approve":
            require(not review, "No pending proposal")
            if formal or (single and all(i["approval"] == "review" for i in items[:through])):
                thread(api, state, comment)
                sha, updated = plan_review.process(api, root, env, event, now, expected_head=head,
                                                   through=None if formal else through,
                                                   interpreted=ticket and ticket["receipt"])
                return dispatch(api, sha, updated, extra)
            choice = "clarify"
        elif retry:
            require(review, "Missing recovery approval")
            if not single and natural:
                # A guidance-only reply never authorizes work. A fresh command can repeat
                # it verbatim, including after an earlier routing failure on this head.
                command = body.strip().replace("\r\n", "\n")
                guidance = command.partition("\n\n")[2]
                single = guidance and all(
                    c["created_at"] == c["updated_at"]
                    and c["body"].strip().replace("\r\n", "\n") in (command, guidance)
                    for c in replies if c["id"] > boundary)
            if not single and qid:
                thread(api, state, comment)
                require(api(f"/git/ref/heads/{branch}")["object"]["sha"] == head, "Draft advanced")
                api(f"/issues/{pr}/comments", "POST", body=(
                    f"<!-- ae-review {head} -->\n\n"
                    "Different recovery instructions were received. No retry started. "
                    "Send one new comment with your final instructions, replacing the example guidance.\n\n"
                    + dialogue.retry_block("Add your instructions here.")))
                return {}
            require(single, "Conflicting recovery instructions")
            if manual:
                from .implementation import targets
                from .manual_review import proposal
                n = state["handoffs"][-1]["milestone"]
                require(n <= review["through"], "Outside approval")
                item = dict(items[n-1], manual=manual[2])
                # Validate the child before writing the resume checkpoint.
                candidate = dict(number=n, milestone=item, targets=targets(api, head, item["scope"]))
                from .verified_publication import load_policy
                load_policy(api, env["GITHUB_SHA"], candidate)
                proposal(api, head, candidate)
        elif not review or not single or len(state.get("handoffs", [])) >= review["through"]:
            choice = "clarify"
    updated = task.apply(state["revision"], "dialogue", parent=head, comment=cid, digest=digest(body),
                         intent=choice, answers=indices, reply=body if indices or manual or natural else None, **extra,
                         next_action="Recheck authorization before continuing." if choice == "resume"
                         else "Review the latest owner discussion on the draft.")
    require(task.path.stat().st_size <= 200000 and task.tracker.stat().st_size <= 200000,
            "Discussion exceeds checkpoint limit")
    require(plan_review.envelope(api, env, event, now)[3] == head, "Draft changed")
    thread(api, state, comment)
    sha = publish(api, task, root, head, branch, False)
    if choice == "resume":
        return dispatch(api, sha, updated, extra)
    if not review and choice in ("answer", "revise"):
        if env.get("AUTONOMY_BUDGET") and qid:
            from .reproposal import prepare
            try:
                return dict(revision=prepare(api, env, sha, updated, items, comment, qid, now))
            except ValueError:
                # The response is already durable. Never retry an uncertain reservation.
                pass
    api(f"/issues/{pr}/comments", "POST", body=dialogue.message(sha, items, updated))
    return {}


def notify(api, root, env, *, recorded_head=None):
    """Ask about the next decision only after a receipt from this run."""
    pr, issue = int(env["PR"]), int(env["ISSUE"])
    repo = env["GITHUB_REPOSITORY"].lower()
    pull = api(f"/pulls/{pr}")
    # The PR snapshot can lag the confirmed ref write. Still verify the signed
    # checkpoint and require the live task ref to match before commenting.
    head = recorded_head or pull["head"]["sha"]
    require(pull["state"] == "open" and pull["draft"] and pull["base"]["ref"] == "main"
            and pull["head"]["repo"]["full_name"].lower() == repo
            and pull["head"]["ref"] == f"task/issue-{issue}", "Wrong task draft")
    _, base, doc = _load(api, root, repo, issue, head)
    state = doc["state"]
    if recorded_head:
        require(state["activity"] == "fail" and state["status"] == "BLOCKED"
                and state["handoffs"][-1]["run"] == int(env["GITHUB_RUN_ID"]), "Wrong recovered failure")
    if state["activity"] not in ("verify", "fail") or state["status"] not in (
            "WAITING_FOR_INPUT", "BLOCKED", "READY_FOR_REVIEW"):
        return
    step = (state.get("repairs") or state["handoffs"])[-1]
    if step["run"] != int(env["GITHUB_RUN_ID"]):
        return
    from .planner import signed, read_file, validate
    message = f"Verification {step['outcome']} for issue #{issue}, milestone {step['milestone']}, run {step['run']}"
    require(state["pr"] == pr and signed(api, head, message) == step["parent"], "Wrong publication")
    items = validate(read_file(api, base + "/proposal.json", head, 24000), len(state["criteria"]))
    require(api(f"/git/ref/heads/{state['branch']}")["object"]["sha"] == head, "Draft advanced")
    if "repair" in step:
        body = (f"Review correction for comment {step['repair']} at `{head}`. "
                f"Verification **{step['outcome']}**. "
                + ("Inspect the verified changes. Another independent review is optional." if step["outcome"] == "PASSED"
                   else "No proposed edits were published. Inspect the verification receipt."))
        if state["activity"] == "fail":
            from .controller import receipt_name
            from .independent import diagnostic_lines
            path = f"{base}/{receipt_name(step)}"
            record = _json(read_file(api, path, head, 32000))
            require(digest(record) == step["receipt"], "Changed correction receipt")
            for check in record["report"]["checks"]:
                for detail in check.get("diagnostics", []):
                    if diagnostic_lines(("AE_TEST " + detail).encode()) == [detail]:
                        body += f"\n- `{detail}`"
            body += (f"\n\nAfter addressing the cause, the owner can request `/resume-review {head}`. "
                     "One correction and, if verified, one independent review. No automatic retry.")
    elif state["activity"] == "fail":
        path = f"{base}/verification/{step['milestone']}-{step['run']}.json"
        record = _json(read_file(api, path, head, 32000))
        require(digest(record) == step["receipt"], "Changed failure receipt")
        recent = api(f"/issues/{pr}/comments?per_page=100&sort=created&direction=desc")
        if question(recent, head, 2**63):
            return
        body = dialogue.failure(head, step["milestone"], record["report"])
        from .autonomy_pool import summary
        done = step["milestone"] - 1
        preserved = (f"Milestones 1–{done} remain verified. " if done > 1 else
                     "Milestone 1 remains verified. " if done else "")
        if record["report"].get("interruption") in dialogue.REJECTIONS:
            retry_help = "You can also reply **Try again** without guidance."
        else:
            retry_help = "Reply **Try again** in a new comment. For guidance, add a blank line followed by `Guidance: …`."
        body += (f"\n\n{preserved}"
                 f"[Workflow run](https://github.com/{repo}/actions/runs/{step['run']})"
                 f"\n\n{summary(record['usage'])} at checkpoint."
                 f"\n\n{retry_help} This requests one new implementation attempt, then later approved "
                 "milestones can continue within budget. No automatic retry."
                 f"\n\nFor a local fix, branch from `{head}`, push one child commit within the approved paths "
                 f"and reply `/handoff-milestone {head} FIX_SHA` with the full commit ID. "
                 "AE verifies it without a generation call."
                 f"\n\n<details><summary>Exact retry command</summary>\n\n`/resume-plan {head}`\n\n</details>")
    elif operation_question.boundary(state, items):
        body = operation_question.question(api, env["GITHUB_SHA"], head, state, items)
        require(api(f"/git/ref/heads/{state['branch']}")["object"]["sha"] == head, "Draft advanced")
    elif (state.get("automatic") and state["activity"] == "verify"
          and len(state["handoffs"]) == state["plan_review"]["through"]):
        from .controller import receipt_name
        path = f"{base}/{receipt_name(step)}"
        record = _json(read_file(api, path, head, 32000))
        report = record["report"]
        require(digest(record) == step["receipt"] and report["outcome"] == "PASSED"
                and report["checks"] and all(c["status"] == "passed" for c in report["checks"])
                and all(h["outcome"] == "PASSED" for h in state["handoffs"]), "Wrong completion receipt")
        body = dialogue.completion(head, items, state, record)
    else:
        body = dialogue.message(head, items, state)
    api(f"/issues/{pr}/comments", "POST", body=body)


def dispatch_context(api, root, env, event, mode):
    """Authenticate a read of a specific draft and owner reply without granting work."""
    inputs = event["inputs"]
    require(inputs["mode"] == mode, "Wrong owner dispatch")
    repo = env["GITHUB_REPOSITORY"].lower()
    owner = repo.split("/")[0]
    require(env["GITHUB_EVENT_NAME"] == "workflow_dispatch" and env["GITHUB_RUN_ATTEMPT"] == "1"
            and env["GITHUB_REF"] == "refs/heads/main" and event["repository"]["default_branch"] == "main"
            and event["repository"]["full_name"].lower() == repo
            and env["GITHUB_ACTOR"].lower() == env["GITHUB_TRIGGERING_ACTOR"].lower()
            == event["sender"]["login"].lower() == owner, "Owner dispatch required")
    pr = number(int(inputs["pr"]))
    cid = number(int(inputs["comment"]))
    head = inputs["head"]
    pull = api(f"/pulls/{pr}")
    branch = pull["head"]["ref"]
    match = re.fullmatch(r"task/issue-([1-9][0-9]*)", branch)
    require(match and re.fullmatch("[0-9a-f]{40}", head) and pull["head"]["sha"] == head
            and pull["head"]["repo"]["full_name"].lower() == repo and pull["number"] == pr
            and pull["draft"] and pull["state"] == "open" and not pull.get("locked")
            and pull["base"]["ref"] == "main", "Wrong recovery draft")
    issue = int(match[1])
    task, state, items = plan_review.checkpoint(api, root, repo, issue, pr, head)
    require(state["activity"] in ("ask", "dialogue", "reproposal")
            and state["status"] == "WAITING_FOR_INPUT" and "plan_review" not in state,
            "Expected a paused proposal")
    live = api(f"/issues/{issue}")
    plan_review.authorize(repo, owner, "issues", issue, live)
    require(live["title"] + "\n\n" + live["body"] == state["requirements"], "Changed issue")
    comment = api(f"/issues/comments/{cid}")
    body = comment["body"]
    require(comment["id"] == cid and comment["author_association"] == "OWNER"
            and comment["user"]["type"] == "User" and comment["user"]["login"].lower() == owner
            and comment["user"]["id"] == event["sender"]["id"]
            and comment["issue_url"].lower() == f"https://api.github.com/repos/{repo}/issues/{pr}"
            and comment["updated_at"] == comment["created_at"]
            and body.strip() and len(body) <= MAX_REPLY and not SECRET.search(body), "Reply changed")
    comments, _ = thread(api, state, comment)
    return task, state, items, comment, comments, live


def retry_reply(api, root, env, event, now, *, ticket=None, answer=""):
    """Retry a prior interpretation once. Old comments cannot authorize new work."""
    from .autonomy_pool import require_steering
    task, state, items, comment, comments, live = dispatch_context(api, root, env, event, "retry")
    repo, issue, pr = state["repository"], state["issue"], state["pr"]
    head, branch = event["inputs"]["head"], state["branch"]
    cid, body = comment["id"], comment["body"]
    prior = None
    if cid <= max(state["processed"], default=0):
        require(state["activity"] == "dialogue", "Already processed")
        prior = state["dialogue"][-1]
        require(prior["intent"] == "clarify" and prior["comment"] == cid, "Stale clarification")
    if prior:
        require(digest(body) == prior["digest"], "Changed clarification")
    else:
        plan_review.unchanged(state, live, comment)
    original = question(comments, prior["parent"] if prior else head, cid)
    require(original, "Missing original question")
    require_steering(api, repo, issue, pr, cid, prior, original, ticket)
    ref = original
    if prior:
        # A saved clarification already used the original question's ledger key.
        ref = question(comments, head, max(c["id"] for c in comments) + 1)
        require(ref and ref > cid, "Missing follow-up question")
    result, _ = interpret(api, env, now, task, state, items, head, ref, comment, ticket, answer)
    if ticket is None:
        return result
    choice, indices, _ = result
    if choice != "answer":
        api(f"/issues/{pr}/comments", "POST", body=dialogue.message(head, items, state) +
            "\n\nRecovery did not identify answers. Please send a fresh reply. No work started.")
        return {}
    updated = task.apply(state["revision"], "dialogue", parent=head, comment=cid, digest=digest(body),
                         intent="answer", answers=indices, reply=body, usage=ticket["receipt"]["usage"],
                         next_action="Review recovered answers. No execution authorized.")
    current = api(f"/pulls/{pr}")
    require(task.path.stat().st_size <= 200000 and task.tracker.stat().st_size <= 200000
            and current["head"]["sha"] == head and current["state"] == "open" and current["draft"]
            and current["base"]["ref"] == "main" and not current.get("locked")
            and api(f"/issues/{issue}")["body"] == live["body"], "Draft changed during recovery")
    thread(api, state, comment)
    sha = publish(api, task, root, head, branch, False)
    api(f"/issues/{pr}/comments", "POST", body=dialogue.message(sha, items, updated))
    return {}


def main(env):
    if env.get("NOTIFY") == "true":
        with tempfile.TemporaryDirectory() as tmp:
            return notify(GitHub(env["GITHUB_REPOSITORY"], env["GH_TOKEN"]), Path(tmp), env)
    event = json.loads(Path(env["GITHUB_EVENT_PATH"]).read_bytes())
    with tempfile.TemporaryDirectory() as tmp:
        handler = route
        if env["GITHUB_EVENT_NAME"] == "workflow_dispatch":
            from .reproposal import reconsider
            handler = reconsider if event["inputs"]["mode"] == "reconsider" else retry_reply
        result = handler(GitHub(env["GITHUB_REPOSITORY"], env["GH_TOKEN"]), Path(tmp), env, event,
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
