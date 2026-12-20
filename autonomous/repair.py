"""One owner-requested correction to the completed edit scope."""
import re

from .controller import require


LOOP = re.compile(r"/review-loop ([0-9a-f]{40}) ([1-9][0-9]{0,18})")


RESUME = re.compile(r"/resume-review ([0-9a-f]{40})(?: after ([1-9][0-9]{0,18}))?")


def failed_correction(state):
    steps = state.get("repairs", [])
    return bool(steps and state["activity"] == "fail" and state["status"] == "BLOCKED"
                and steps[-1]["outcome"] in ("FAILED", "CHECK_ERROR"))


def original_review(state):
    """Failed corrections publish only receipts. Walk back to the reviewed code."""
    require(failed_correction(state), "No failed correction to resume")
    failed = state["repairs"][-1]
    for step in reversed(state["repairs"]):
        if step["outcome"] == "PASSED":
            break
        require(step["repair"] == failed["repair"], "Changed correction source")
        failed = step
    return failed["parent"], failed["repair"]


def eligible(body, scope):
    return any(path in scope for path in re.findall(
        r"(?m)^- \*\*(?:blocker|major)\*\* `head/([^`\n]+)#L[1-9][0-9]*` ", body))


def history(state, run, command):
    steps = [s for s in state.get("repairs", []) if s["run"] == run]
    require(command and len(steps) <= 2 and all(
        s.get("cycle") == i and s["outcome"] == "PASSED" for i, s in enumerate(steps, 1))
        and (not steps or (steps == state["repairs"][-len(steps):]
                           and steps[0]["parent"] == command[1] and steps[0]["repair"] == int(command[2]))),
        "Wrong review loop history")
    return steps


def assignment(state, items, head, owner, comments, *, accepted=(), run=None, base=None, followup=""):
    from .manual_review import HANDOFF, latest
    manual = HANDOFF.fullmatch(owner["body"])
    command = LOOP.fullmatch(owner["body"])
    match = command or re.fullmatch(r"/fix-review ([0-9a-f]{40}) ([1-9][0-9]{0,18})", owner["body"])
    resume = RESUME.fullmatch(owner["body"])
    reviewed = head
    cycle = None
    if manual:
        require(not followup and manual[1] == head, "Stale manual handoff")
        source, _ = latest(comments, head)
        expected, source_id = head, source["id"]
    elif resume:
        require(not followup and resume[1] == head, "Stale recovery command")
        reviewed, source_id = original_review(state)
        expected, cycle = head, 1
    else:
        require(match, "Expected a review command with a pinned head and comment")
        expected, source_id = match.groups()
    if command:
        steps = history(state, run, command)
        cycle = len(steps) + 1
        require(cycle <= 2 and bool(followup) == bool(steps), "Unexpected correction pass")
        if cycle == 2:
            expected, source_id = head, followup
    review = state["plan_review"]
    n = review["through"]
    require(expected == head and state.get("automatic")
            and state["active"] is None
            and (resume or (state["activity"] == "verify"
                            and state["status"] in ("WAITING_FOR_INPUT", "READY_FOR_REVIEW")))
            and len(state["handoffs"]) == n and all(x["outcome"] == "PASSED" for x in state["handoffs"]),
            "Expected a completed approval and exact draft")
    cid = int(source_id)
    source = next((c for c in comments if c["id"] == cid), None)
    require(source and (cid > owner["id"] if cycle == 2 else cid < owner["id"])
            and source["user"]["login"] == "github-actions[bot]"
            and source["user"]["type"] == "Bot" and source["created_at"] == source["updated_at"],
            "Expected an unedited review on this draft")
    body = source["body"]
    require(len(body.encode()) <= 16000 and re.match(
        rf"### Independent Codex review\n\nDraft `{reviewed}` against main `[0-9a-f]{{40}}`\.", body)
        and re.search(r"(?m)^- \*\*(blocker|major|minor)\*\* ", body), "Missing matching findings")
    from .path_policy import correction_paths
    scope = correction_paths(items[:n], accepted)
    for item in items[:n]:
        require(item["approval"] == "review" and {"edit", "test"} <= set(item["capabilities"])
                <= {"inspect", "edit", "test"}, "Only approved edits can be corrected")
    extra = {}
    if manual:
        extra.update(manual=manual[2])
        if owner["body"].startswith("/handoff-review "):
            extra["cycle"] = 1
    elif resume:
        extra.update(cycle=1, recovery_of=state["repairs"][-1]["receipt"])
        if resume[2]:
            extra["interrupted"] = int(resume[2])
    elif cycle:
        require(eligible(body, scope), "No in-scope blocker or major finding")
        if cycle == 2:
            require(body.startswith(f"### Independent Codex review\n\nDraft `{head}` against main `{base}`.")
                    and body.endswith(marker(run, 1)), "Unrelated review")
        extra["cycle"] = cycle
    # Give workers only the actionable section, including for mixed reports.
    findings = body.split("\n\n**Finish locally")[0].split("\n\n<details>")[0]
    findings = findings.split("\n\n**For owner judgment.")[0]
    return dict(title="Address in-scope findings and add regression tests. Report out-of-scope work separately.",
                scope=sorted(set(scope)), approval="review", capabilities=["inspect", "edit", "test"],
                repair=cid, requested_by=owner["id"], findings=findings, **extra)


def marker(run, cycle):
    return f"<!-- ae-loop {run} {cycle} -->"
