"""Replayable, one-grant policy. Only trusted controller events can reserve work."""
from .controller import fields, number, require, text

MAX_CALLS = 3
TTL = 86400
MAX_SECONDS = 300


def govern(s, action, d):
    if action == "grant":
        fields(d, "limit", "start", "expires", "run", "question_id")
        require("budget" not in s and s["status"] == "WAITING_FOR_INPUT" and s["pr"],
                "Requires a fresh pending question")
        require(number(d["limit"]) <= MAX_CALLS and
                0 < number(d["expires"]) - number(d["start"]) <= TTL, "Grant out of bounds")
        number(d["question_id"])
        number(d["run"])
        s.update(budget=dict(**d, runs=[], claim=None), feedback=[])
        return
    b = s.get("budget")
    require(b and s["status"] == "WAITING_FOR_INPUT", "No active grant")
    if action == "expire":
        fields(d, "now")
        require(not b["claim"] and (len(b["runs"]) >= b["limit"] or
                number(d["now"]) + MAX_SECONDS > b["expires"]), "Budget still available")
        s.update(status="BUDGET_EXHAUSTED", pending="No further paid calls authorized.")
        return
    if action == "reserve":
        fields(d, "run", "comment", "digest", "now")
        require(not b["claim"] and number(d["run"]) not in b["runs"], "Active or repeated run")
        require(number(d["comment"]) > b["question_id"] and d["comment"] not in s["processed"],
                "Duplicate or stale comment")
        require(b["start"] <= number(d["now"]) <= b["expires"] - MAX_SECONDS
                and len(b["runs"]) < b["limit"], "Budget exhausted")
        require(len(text(d["digest"])) == 64, "Missing comment hash")
        b["runs"].append(d["run"])
        s["processed"].append(d["comment"])
        b["claim"] = d.copy()
        return

    claim = b["claim"]
    require(claim and claim["run"] == number(d["run"]), "No matching claim")
    if action == "abort":
        fields(d, "run", "reason")
        b["claim"] = None
        s.update(status="BLOCKED", pending=text(d["reason"]))
        return
    fields(d, "run", "decision", "feedback", "now")
    require(claim["now"] <= number(d["now"]) <= b["expires"], "Expired result")
    require(d["feedback"] is None or text(d["feedback"]), "Invalid feedback")
    cid = claim["comment"]
    if d["feedback"]:
        s["feedback"].append(dict(comment=cid, decision=d["feedback"]))
    b["claim"] = None
    if d["decision"] is not None:
        s["decisions"].append(dict(comment=cid, question=s["pending"], decision=text(d["decision"])))
        s.update(status=s["suspended"], pending=None, suspended=None)
    elif len(b["runs"]) == b["limit"]:
        s.update(status="BUDGET_EXHAUSTED", pending="No further paid calls authorized.")
