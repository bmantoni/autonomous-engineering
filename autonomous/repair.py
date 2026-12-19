"""One owner-requested correction to the completed edit scope."""
import re

from .controller import require


LOOP = re.compile(r"/review-loop ([0-9a-f]{40}) ([1-9][0-9]{0,18})")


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


def assignment(state, items, head, owner, comments, *, run=None, base=None, followup=""):
    command = LOOP.fullmatch(owner["body"])
    match = command or re.fullmatch(r"/fix-review ([0-9a-f]{40}) ([1-9][0-9]{0,18})", owner["body"])
    require(match, "Expected a review command with a pinned head and comment")
    expected, source_id = match.groups()
    cycle = None
    if command:
        steps = history(state, run, command)
        cycle = len(steps) + 1
        require(cycle <= 2 and bool(followup) == bool(steps), "Unexpected correction pass")
        if cycle == 2:
            expected, source_id = head, followup
    review = state["plan_review"]
    n = review["through"]
    require(expected == head and state.get("automatic")
            and state["activity"] == "verify" and state["active"] is None
            and state["status"] in ("WAITING_FOR_INPUT", "READY_FOR_REVIEW")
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
        rf"### Independent Codex review\n\nDraft `{head}` against main `[0-9a-f]{{40}}`\.", body)
        and re.search(r"(?m)^- \*\*(blocker|major|minor)\*\* ", body), "Missing matching findings")
    scope = []
    for item in items[:n]:
        require(item["approval"] == "review" and {"edit", "test"} <= set(item["capabilities"])
                <= {"inspect", "edit", "test"}, "Only approved edits can be corrected")
        scope.extend(item["scope"])
    extra = {}
    if cycle:
        require(eligible(body, scope), "No in-scope blocker or major finding")
        if cycle == 2:
            require(body.startswith(f"### Independent Codex review\n\nDraft `{head}` against main `{base}`.")
                    and body.endswith(marker(run, 1)), "Unrelated review")
        extra["cycle"] = cycle
    return dict(title="Address in-scope findings and add regression tests. Report out-of-scope work separately.",
                scope=sorted(set(scope)), approval="review", capabilities=["inspect", "edit", "test"],
                repair=cid, requested_by=owner["id"], findings=body, **extra)


def marker(run, cycle):
    return f"<!-- ae-loop {run} {cycle} -->"
