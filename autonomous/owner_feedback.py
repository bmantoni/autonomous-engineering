"""Closed owner decisions at a reviewed milestone boundary."""
import re

from .controller import fields, number, require, text


def interpret(body):
    """Only an explicit, complete reply can resume existing work."""
    value = " ".join(body.casefold().split()).rstrip(".!")
    value = re.sub(r"^(?:yes[, ]+|ok[, ]+)?(?:please )?", "", value)
    if re.fullmatch(r"(resume|continue|go ahead)( (with )?(the )?(approved work|approved plan|next approved milestone))?", value):
        return "resume"
    if re.fullmatch(r"(pause|wait|hold off|keep (it|this) paused|let's pause)( for now)?", value):
        return "pause"
    if re.fullmatch(r"(stop|cancel)( (this|the) task| entirely| now)?", value):
        return "stop"
    if re.fullmatch(r"(revise|change|update|adjust|rework) .+", value):
        return "revise"
    return "clarify"


def transition(s, action, d):
    if action in ("steer_consult", "steer_record", "steer_restore"):
        from .consultation import transition as consult
        return consult(s, action, d)
    require(re.fullmatch("[a-f0-9]{40}", text(d["parent"])) and not s["active"]
            and len(s.get("handoffs", [])) < number(s["plan_review"]["through"]),
            "No remaining approved work")
    if action == "steer_ask":
        fields(d, "parent")
        require(s["activity"] in ("plan_review", "verify", "steer_resume", "steer_pause",
                                  "steer_clarify", "steer_ask"),
                "No eligible boundary")
        s.update(status="WAITING_FOR_INPUT", pending="Should I continue the approved work?")
        return
    if action == "steer_replan":
        fields(d, "parent", "comment", "proposal", "guidance", "run")
        require(s["activity"] == "steer_revise" and s["status"] == "BLOCKED"
                and number(d["comment"]) == s["processed"][-1] and number(d["run"]),
                "Expected a revision request")
        s.update(revision_proposal=dict(d), pending="Review the proposed revision. Execution remains blocked.")
        return
    require(s["status"] == "WAITING_FOR_INPUT" and s["activity"] in
            ("steer_ask", "steer_pause", "steer_clarify", "steer_claim"), "No pending owner question")
    names = ("parent", "question", "comment", "digest")
    require(number(d["comment"]) > number(d["question"]) > max(s["processed"])
            and re.fullmatch("[a-f0-9]{64}", text(d["digest"])), "Stale steering reply")
    if action == "steer_claim":
        fields(d, *names, "run", "expires", "now")
        require("interpretation" not in s and number(d["run"]) not in s.get("interpretation_runs", [])
                and 0 < number(d["expires"]) - number(d["now"]) <= 30 * 86400,
                "Invalid steering grant")
        s.setdefault("interpretation_runs", []).append(d["run"])
        s["interpretation"] = dict(d)
        s["pending"] = "Interpretation reserved. Do not retry."
        return
    fields(d, *names)
    choice = action.removeprefix("steer_")
    require(choice in ("resume", "pause", "stop", "revise", "clarify"), "Unknown owner decision")
    claim = s.pop("interpretation", None)
    if claim:
        require(choice in ("pause", "revise", "clarify") and
                all(claim[k] == d[k] for k in ("question", "comment", "digest")), "Invalid interpretation")
    s["processed"].append(d["comment"])
    s["decisions"].append(dict(comment=d["comment"], question=f"Owner question {d['question']}",
                               decision=choice))
    if choice == "resume":
        s.update(status="IMPLEMENTING", pending=None, suspended=None, resume_reply=dict(d))
    elif choice == "stop":
        s.update(status="CANCELLED", pending=None, suspended=None, reason="Stopped by owner.")
    elif choice == "revise":
        s.update(status="BLOCKED", pending=f"Review changes requested in comment {d['comment']}.")
    else:
        s["pending"] = ("Paused. Resume the approved work?" if choice == "pause" else
                        "Please clarify whether to resume, pause, revise or stop.")
