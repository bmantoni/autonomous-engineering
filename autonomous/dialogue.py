"""Closed owner controls, question rendering and replayable discussion state."""
import re

from .controller import MAX_REPLY, fields, number, require
from .owner_feedback import interpret


WORDS = "one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen".split()


def counted_plan(count):
    """Match only the full size of the current proposal."""
    total = f"{count}|{WORDS[count - 1]}" if 1 <= count <= len(WORDS) else str(count)
    return rf"\ball (?:{total}) milestones?\b"


def control(body, count, approved):
    """Recognize common unqualified controls without a model call."""
    value = " ".join(body.lower().replace("’", "'").split()).rstrip(".!")
    value = re.sub(r"^(?:ok(?:ay)?|yes)[, ]+", "", value)
    value = re.sub(r"^please ", "", value)
    if re.fullmatch(r"(?:actually[, ]+)?(?:let's )?(?:pause|wait|hold off)(?: here| for now)?", value):
        return "pause", None
    if not approved and value in ("do the first milestone", "let's do the first milestone", "approve the first milestone"):
        return "approve", 1
    if re.fullmatch(r"(?:looks good[, ]+)?(?:go ahead|proceed|continue|resume)(?: with (?:the |this )?(?:approved )?plan)?", value):
        if approved:
            return "resume", None
        return ("clarify", None) if value.startswith(("resume", "continue")) else ("approve", count)
    if not approved:
        if value in ("approve", "approved", "i approve the plan", "approve the plan"):
            return "approve", count
        if re.fullmatch(r"(?:i )?approve " + counted_plan(count), value):
            return "approve", count
        prefix = re.fullmatch(r"(?:let's do|do|approve|go ahead with) (?:the )?first ([a-z]+|[0-9]{1,2}) milestones?", value)
        if prefix:
            token = prefix[1]
            n = WORDS.index(token) + 1 if token in WORDS else int(token) if token.isdigit() else 0
            if 1 <= n <= count:
                return "approve", n
    if re.match(r"^(?:looks good|i like it|yes|go ahead)[, ]+but\b", value):
        return "revise", None
    intent = interpret(body)
    return ("unknown" if intent == "clarify" or (intent == "resume" and not approved) else intent), None


def questions(items):
    return [q for item in items for q in item.get("questions", [])]


def pending_questions(items, state):
    """Ask only about the next unfinished milestone. Keep proposal numbering stable."""
    done = len(state.get("handoffs", []))
    if done >= len(items):
        return {}
    start = 1 + len(questions(items[:done]))
    return {n: q for n, q in enumerate(items[done].get("questions", []), start)
            if str(n) not in state.get("answers", {})}


def retry_message(body):
    """An explicit retry, optionally followed by a separate guidance paragraph."""
    command, _, guidance = body.strip().replace("\r\n", "\n").partition("\n\n")
    return (re.fullmatch(r"(?:please )?(?:try again|retry|retry this milestone)[.!]?", command, re.I)
            and (not guidance or (guidance.startswith("Guidance: ") and len(guidance) <= 800)))


REJECTIONS = {
    "credential": ("The credential scan found text resembling a secret in the proposal. "
                   "Even test values can match.",
                   "Mock credential access without embedding credential values."),
    "anchor": ("An edit could not identify a unique place to apply the change.",
               "Read the current files and use unique surrounding lines for each edit."),
    "scope": ("An edit targeted a protected or unapproved path.",
              "Keep edits within the approved paths and report any required protected change separately."),
    "size": ("The response, resulting file or combined diff exceeded a size limit.",
             "Use smaller targeted edits and omit unrelated changes."),
}


def retry_block(guidance):
    return f"```text\nTry again\n\nGuidance: {guidance}\n```"


def failure(head, milestone, report):
    """Quote untrusted explanations as inert text, separate from check results."""
    lines = [f"<!-- ae-review {head} -->", f"Milestone {milestone} stopped. No edits were published."]
    if report.get("interruption"):
        if report["interruption"] in REJECTIONS:
            reason, guidance = REJECTIONS[report["interruption"]]
            return "\n\n".join(lines + [reason + " Independent verification did not start.",
                                        "To retry with this guidance, copy the entire block into a new comment.",
                                        retry_block(guidance)])
        reason = {
            "claim": "The worker stopped during setup.",
            "model": "The implementation worker did not finish.",
            "check": "AE could not accept the worker handoff. A safety or format check may have rejected the response before independent verification.",
            "verify": "Independent verification did not finish.",
            "publish": "Publication did not finish.",
        }.get(report["interruption"], "The worker stopped before recording a result.")
        return "\n\n".join(lines + [reason])
    if report["blocked"]:
        lines.append("The worker reported a blocker.")
        for reason in report.get("blockers", []):
            lines.append("    " + reason.replace("@", "＠"))
    lines.append("Independent checks")
    hints = {"timeout": "check exceeded its time limit", "killed": "container killed, check memory",
             "unavailable": "check runner or dependency setup unavailable",
             "mismatch": "unexpected standard output", "excess-output": "output exceeded 4096 bytes"}
    for check in report["checks"]:
        status = check["status"]
        detail = [f"- {check['name']} — {status}"]
        if status in hints:
            detail.append(hints[status])
        detail.extend("  - \u0060" + d + "\u0060" for d in check.get("diagnostics", []))
        lines.append("\n".join(detail))
    return "\n\n".join(lines)


def overview(items, notes):
    """Keep the decision visible. Retain longer advice without cutting sentences."""
    visible, extra = [], []

    def section(key, label, *, highlight=False):
        values = notes.get(key, [])
        if highlight and values and len(values[0]) <= 240:
            visible.append("> " + values[0])
            values = values[1:]
        if values:
            extra.append(f"**{label}**\n\n" + "\n".join("> " + v for v in values))

    section("changes", "Summary", highlight=True)
    visible.append("\n".join(f"{i}. {item['title']}" for i, item in enumerate(items, 1)))
    section("recommendations", "Recommendation", highlight=True)
    if any("path_policy" in item for item in items):
        visible.append("Approval covers other unprotected files needed for these steps. "
                       "The listed paths are estimates.")
    section("handoffs", "Inputs and access")
    section("deferred", "Later decisions")
    return visible, extra


def public_suggestion(value):
    """Omit unusable advice without rejecting an otherwise valid implementation."""
    from .planner import line, PlanTextError
    from .planning_context import SECRET
    try:
        line(value, 300)
    except PlanTextError:
        return None
    if SECRET.search(value) or re.search(r"[/\\]|#[0-9]|\bwww\.", value, re.I):
        return None
    return value


def completion(head, items, state, record):
    """Distinguish verified work, advisory guidance and actions the owner controls."""
    from .operation_question import prose
    repo = "https://github.com/" + state["repository"]
    done = len(state["handoffs"])
    total = len(items)
    pr = state["pr"]
    run = state["handoffs"][-1]["run"]
    checks = ", ".join(prose(c["name"]) for c in record["report"]["checks"])
    lines = [f"<!-- ae-review {head} -->",
             f"**{done} of {total} milestones verified** · [View changes]({repo}/pull/{pr}/files)",
             f"Latest milestone · {prose(items[done-1]['title'])}\n\n"
             f"[Checks passed]({repo}/actions/runs/{run}) · {checks}"]
    if done < total:
        lines.append(f"Approval stops here. Milestone {done+1} is still pending — "
                     + prose(items[done]["title"]) + ".")
        pending = pending_questions(items, state)
        if pending:
            lines.append("**Owner decision**\n\n" + "\n".join("> " + prose(q) for q in list(pending.values())[:3]))
        else:
            lines.append("Review the remaining scope before authorizing more work. "
                         "Continuing this run cannot extend the approval.")
    else:
        lines.append("**Next** · Review the draft against the acceptance criteria "
                     f"in [issue #{state['issue']}]({repo}/issues/{state['issue']}).")
        advice = public_suggestion(record.get("next_step"))
        if advice:
            lines.append("**Suggested follow-up from the implementation agent**\n\n> " + prose(advice))
        else:
            lines.append("**From the plan** · Check what the hosted tests may have missed.\n\n> "
                         + prose(items[-1]["risk"]))
        lines.append("Inspect the verified diff and decide whether to merge. Paid review is optional.")
    stats = record.get("usage")
    if stats:
        lines.append(f"{stats['remaining']} of {stats['limit']} calls remained at verification.")
    if stats and not stats["remaining"]:
        lines.append("Review the changes manually or renew the budget before requesting an independent review.")
        return "\n\n".join(lines)
    lines.append(f"For extra scrutiny of a specific risk (one optional independent review call), open "
                 f"[Review engineering plans]({repo}/actions/workflows/plan-review.yml) on main. "
                 f"Select `code-review`, enter PR `{pr}` and draft SHA `{head}`, "
                 "and leave the comment field blank.")
    return "\n\n".join(lines)


def message(head, items, state, briefing=None):
    """Keep the approval request separate from validated advisory text."""
    lines = [f"<!-- ae-review {head} -->"]
    if state["status"] == "CANCELLED":
        return lines[0] + "\nStopped at your request."
    if state.get("activity") == "fail":
        return lines[0] + "\nVerification failed. Please inspect the receipt in the task progress report. No retry will run."
    if state["status"] == "BLOCKED" or state.get("plan_review", {}).get("changes"):
        return lines[0] + "\nWork is blocked. Review the checkpoint. Changed scope requires a new proposal and approval."
    extra = []
    if briefing is not None:
        visible, extra = overview(items, briefing)
        lines.extend(visible)
    answers = state.get("answers", {})
    pending = list(pending_questions(items, state).items())
    if answers:
        lines.append("Recorded answers for questions " + ", ".join(answers) + ".")
    if pending:
        if len(pending) == 1:
            lines.append(pending[0][1])
        else:
            lines.append("\n".join(f"{i}. {q}" for i, q in pending[:3]))
    elif answers:
        lines.append("Answers recorded. The owner can select reconsider in Review engineering plans to request a new proposal within budget.")
    elif state.get("plan_review") and len(state.get("handoffs", [])) == state["plan_review"]["through"]:
        lines.append("The approved milestones are complete. Review the verified draft before proceeding.")
    elif state.get("plan_review"):
        lines.append("Work is paused. Should I continue within the existing approval, request changes or stop?")
    elif any(i["approval"] != "review" or not {"edit", "test"} <= set(i.get("capabilities", []))
             for i in items):
        limit = next(n for n, i in enumerate(items) if i["approval"] != "review"
                     or not {"edit", "test"} <= set(i.get("capabilities", [])))
        prefix = "the first milestone" if limit == 1 else f"the first {limit} milestones"
        lines.append(f"Should I implement {prefix} within budget and stop before milestone {limit+1}?"
                     if limit else "The first step needs a separate decision. What would you like to change?")
    else:
        lines.append("Should I implement this plan? I'll use the shared budget and commit verified changes to this draft.")
    if extra:
        lines.append("<details><summary>More context</summary>\n\n" + "\n\n".join(extra) + "\n\n</details>")
    return "\n\n".join(lines)


def transition(state, data):
    fields(data, "parent", "comment", "digest", "intent", "answers", "reply")
    choice = data["intent"]
    cid = number(data["comment"])
    previous = state.get("dialogue", [])[-1:]
    correction = (choice == "answer" and state["activity"] == "dialogue"
                  and "plan_review" not in state and previous
                  and previous[0]["intent"] == "clarify" and previous[0]["comment"] == cid
                  and previous[0]["digest"] == data["digest"])
    recovering = state["activity"] == "fail" and state["status"] == "BLOCKED"
    if recovering:
        from .manual_review import MILESTONE
        from .scoped_worker import digest
        command = "/resume-plan " + data["parent"]
        if data["reply"] is not None:
            match = MILESTONE.fullmatch(data["reply"])
            require((match and match[1] == data["parent"]) or retry_message(data["reply"]),
                    "Wrong milestone handoff")
            command = data["reply"]
        failed = state["handoffs"][-1]
        require(choice == "resume" and failed.get("stage") == failed["milestone"]
                and failed["outcome"] != "PASSED"
                and data["digest"] == digest(command),
                "Explicit recovery at the failed head required")
        state.setdefault("failures", []).append(state["handoffs"].pop())
    require((recovering or (state["activity"] in ("ask", "plan_review", "verify", "dialogue", "reproposal")
                            and state["status"] in ("WAITING_FOR_INPUT", "IMPLEMENTING")))
            and (correction or cid > max(state["processed"], default=0))
            and re.fullmatch("[a-f0-9]{40}", data["parent"])
            and re.fullmatch("[a-f0-9]{64}", data["digest"])
            and choice in ("clarify", "answer", "pause", "resume", "stop", "revise"),
            "Ineligible discussion")
    answers = data["answers"]
    require(type(answers) is list and len(answers) <= 3 and len(set(answers)) == len(answers)
            and all(number(i) <= 48 for i in answers) and bool(answers) == (choice == "answer"),
            "Invalid answer references")
    if answers:
        from .scoped_worker import digest
        require(isinstance(data["reply"], str) and len(data["reply"]) <= MAX_REPLY
                and digest(data["reply"]) == data["digest"], "Missing answer text")
    elif not recovering:
        require(data["reply"] is None, "Unexpected reply text")
    for i in answers:
        require(str(i) not in state.setdefault("answers", {}), "Conflicting answer")
        state["answers"][str(i)] = cid
    state.setdefault("dialogue", []).append(data)
    if not correction:
        state["processed"].append(cid)
    state["decisions"].append(dict(comment=cid, question="Owner feedback",
                                   decision=choice + (" " + str(answers) if answers else "")))
    if choice == "resume":
        require(state.get("automatic") and len(state.get("handoffs", [])) < state["plan_review"]["through"],
                "No remaining approved work")
        state.update(status="IMPLEMENTING", suspended=None, pending=None)
    elif choice == "stop":
        state.update(status="CANCELLED", pending=None, suspended=None, reason="Stopped by owner.")
    elif choice == "revise":
        state.update(status="BLOCKED", pending=f"Changes requested in comment {cid}. Fresh approval required.")
    else:
        state.update(status="WAITING_FOR_INPUT", pending="Waiting for owner guidance on the draft.")
