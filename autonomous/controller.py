"""Deterministic transitions. No network, filesystem, credentials or model calls."""

import re
from datetime import datetime


MAX_REPLY = 10_000


def require(condition, message):
    if not condition:
        raise ValueError(message)


def text(value):
    require(isinstance(value, str) and value.strip(), "Expected nonempty text")
    return value


def number(value):
    require(type(value) is int and value > 0, "Expected positive integer")
    return value


def identity(repo, issue):
    require(isinstance(repo, str) and re.fullmatch(r"[a-zA-Z0-9-]+/[a-zA-Z0-9_.-]+", repo)
            and not repo.endswith("."), "Invalid owner/repository")
    return repo.lower(), number(issue)


def fields(data, *names):
    require(isinstance(data, dict) and set(data) == set(names), f"Expected fields {names}")


def initial(data):
    fields(data, "repository", "issue", "requirements", "criteria", "branch")
    repo, issue = identity(data["repository"], data["issue"])
    criteria = data["criteria"]
    require(isinstance(criteria, list) and criteria, "Missing acceptance criteria")
    require(len(set(map(text, criteria))) == len(criteria), "Duplicate criterion")
    return dict(repository=repo, issue=issue, requirements=text(data["requirements"]),
                branch=text(data["branch"]), pr=None, criteria=criteria,
                status="PLANNING", milestones=[], decisions=[], processed=[],
                pending=None, suspended=None, active=None)


def receipt_name(step):
    suffix = f"-pass{step['cycle']}" if "cycle" in step else ""
    return f"verification/{step['milestone']}-{step['run']}{suffix}.json"


def _handoff(s, action, d):
    if "repair" in d:
        fields(d, "repair", "milestone", "stage", "run", "parent", "receipt", "outcome",
               *(["cycle"] if "cycle" in d else []))
        if "cycle" in d:
            require(number(d["cycle"]) <= 2 and d["cycle"] == 1 + sum(
                r["run"] == d["run"] for r in s.get("repairs", [])), "Unexpected repair cycle")
        n = number(d["milestone"])
        from .repair import failed_correction
        recovery = failed_correction(s)
        if recovery:
            prior = s["repairs"][-1]
            require(d.get("cycle") == 1 and d["repair"] == prior["repair"] and d["run"] != prior["run"],
                    "Expected a fresh recovery of the same correction")
        require((recovery or (s["activity"] == "verify" and s["status"] in ("WAITING_FOR_INPUT", "READY_FOR_REVIEW")))
                and n == number(d["stage"]) == len(s["handoffs"]) == s["plan_review"]["through"]
                and number(d["run"]) and number(d["repair"]) and s["active"] is None
                and re.fullmatch("[a-f0-9]{40}", text(d["parent"]))
                and re.fullmatch("[a-f0-9]{64}", text(d["receipt"]))
                and d["outcome"] in (("PASSED",) if action == "verify" else ("FAILED", "CHECK_ERROR")),
                "Invalid review correction")
        s.setdefault("repairs", []).append(dict(d))
        if action == "fail":
            s.update(status="BLOCKED", pending="Inspect failed correction. No automatic retry.")
        elif recovery:
            if n == len(s["milestones"]):
                s.update(status="READY_FOR_REVIEW", suspended=None, pending=None)
            else:
                s.update(status="WAITING_FOR_INPUT", suspended="IMPLEMENTING",
                         pending="Approved milestones complete. Owner review required.")
        return
    staged = "stage" in d
    fields(d, "milestone", "run", "parent", "receipt", "outcome", *(["stage"] if staged else []))
    if staged:
        require(number(d["stage"]) == d["milestone"] <= number(s["plan_review"]["through"]),
                "Unexpected staged handoff")
    if s["activity"] == "dialogue":
        require(s["dialogue"][-1]["intent"] == "resume" and s["status"] == "IMPLEMENTING", "Paused")
    index = number(d["milestone"])
    run = number(d["run"])
    history = s.setdefault("handoffs", [])
    items = s["milestones"]
    require(s["activity"] in ("plan_review", "verify", "steer_resume", "dialogue") and s["active"] is None
            and index == len(history) + 1 and index <= number(s["plan_review"]["through"])
            and all(h["outcome"] == "PASSED" and
                    ("stage" in h if staged else h["run"] != run)
                    for h in history)
            and re.fullmatch("[a-f0-9]{40}", text(d["parent"]))
            and re.fullmatch("[a-f0-9]{64}", text(d["receipt"])), "Invalid handoff")
    passed = action == "verify"
    require(d["outcome"] in (("PASSED",) if passed else ("FAILED", "CHECK_ERROR")),
            "Wrong verification outcome")
    history.append(dict(d))
    item = items[index-1]
    item["evidence"].append(dict(action=action, detail=f"{d['outcome']} · verification/{index}-{run}.json"))
    if not passed:
        s.update(status="BLOCKED", suspended="IMPLEMENTING", pending="Inspect verification failure. No retry.")
        return
    item["status"] = "VERIFIED"
    if index == len(items):
        s.update(status="READY_FOR_REVIEW", suspended=None, pending=None)
    elif index == s["plan_review"]["through"]:
        s.update(status="WAITING_FOR_INPUT", suspended="IMPLEMENTING",
                 pending="Approved milestones complete. Owner review required.")
    else:
        s.update(status="IMPLEMENTING", suspended=None, pending=None)


def transition(s, action, d):
    if "usage" in d:
        from .autonomy_pool import PURPOSES
        d = d.copy()
        stats = d.pop("usage")
        fields(stats, "expires", "limit", "remaining", "counts")
        fields(stats["counts"], *PURPOSES, *(["review"] if "review" in stats["counts"] else []))
        require(number(stats["expires"]) <= 9999999999 and number(stats["limit"]) <= 100
                and all(type(n) is int and n >= 0 for n in stats["counts"].values())
                and type(stats["remaining"]) is int and stats["remaining"] >= 0
                and stats["remaining"] + sum(stats["counts"].values()) == stats["limit"],
                "Invalid budget snapshot")
        s["usage"] = stats
    status = s["status"]
    if action in ("verify", "fail") and "repair" in d and "plan_review" in s:
        _handoff(s, action, d)
        return
    require(status not in {"READY_FOR_REVIEW", "CANCELLED"}, "Task is closed")
    if action == "reproposal":
        fields(d, "parent", "run", "milestones")
        require("plan_review" not in s and s["activity"] == "dialogue" and
                s["dialogue"][-1]["intent"] in ("answer", "revise") and number(d["run"])
                and re.fullmatch("[a-f0-9]{40}", d["parent"]) and 1 <= len(d["milestones"]) <= 16,
                "Revision requires an unapproved proposal")
        milestones = []
        for m in d["milestones"]:
            fields(m, "title", "criterion")
            milestones.append(dict(title=text(m["title"]), criterion=number(m["criterion"]),
                                   status="PLANNED", evidence=[]))
        require({m["criterion"] for m in milestones} == set(range(1, len(s["criteria"]) + 1)),
                "Revised plan does not cover the request")
        s.update(milestones=milestones, status="WAITING_FOR_INPUT", suspended="PLANNING",
                 pending="Review the revised proposal. Fresh approval required.", answers={})
        return
    if action == "dialogue":
        from .dialogue import transition as discuss
        discuss(s, d)
        return
    if "plan_review" in s:
        if action.startswith("steer_"):
            from .owner_feedback import transition as steer
            steer(s, action, d)
            return
        if action in ("verify", "fail"):
            _handoff(s, action, d)
            return
        require(action == "cancel", "Reviewed plans remain paused pending a trusted handoff")
    if action == "plan_review":
        if "approval_digest" in d:
            d = d.copy()
            s["approval_digest"] = d.pop("approval_digest")
            require(re.fullmatch("[a-f0-9]{64}", s["approval_digest"]), "Invalid approval digest")
        if "automatic" in d:
            d = d.copy()
            require(d.pop("automatic") is True and d.get("through"), "Expected an approval")
            s["automatic"] = True
        fields(d, "comment", "head", "through", "changes")
        require(status == "WAITING_FOR_INPUT" and s["suspended"] == "PLANNING"
                and s["activity"] in ("ask", "dialogue", "reproposal") and s["pr"] and s["milestones"]
                and "budget" not in s and number(d["comment"]) not in s["processed"]
                and re.fullmatch("[0-9a-f]{40}", text(d["head"])), "Invalid plan review")
        if d["through"] is None:
            require(len(text(d["changes"])) <= MAX_REPLY, "Revision request too long")
            decision = "Requested changes to " + d["head"] + " — " + d["changes"]
            pending = "Revised proposal required. Execution paused."
        else:
            require(number(d["through"]) <= len(s["milestones"]) and d["changes"] is None,
                    "Invalid review scope")
            decision = f"Approved milestones 1–{d['through']} at {d['head']}"
            pending = ("Approved for verified draft commits within policy and budget." if s.get("automatic")
                       else "Execution policy and separate authorization required.")
        s["decisions"].append(dict(comment=d["comment"], question=s["pending"], decision=decision))
        s["processed"].append(d["comment"])
        s.update(plan_review=dict(d), pending=pending)
        return
    if action in {"grant", "reserve", "resolve", "expire", "abort"}:
        from .budget import govern
        govern(s, action, d)
        return
    if "budget" in s:
        require(action not in {"answer", "resume"} and
                (not s["budget"]["claim"] or action == "cancel"), "Use the budget controller")
    if action == "cancel":
        fields(d, "reason")
        if "budget" in s:
            s["budget"]["claim"] = None
        s.update(status="CANCELLED", reason=text(d["reason"]), pending=None,
                 suspended=None, active=None)
    elif action == "attach_pr" and s["pr"] is None:
        fields(d, "pr")
        s["pr"] = number(d["pr"])
    elif action == "answer" and status == "WAITING_FOR_INPUT":
        fields(d, "comment", "decision")
        cid = number(d["comment"])
        require(cid not in s["processed"], "Comment already processed")
        s["processed"].append(cid)
        s["decisions"].append(dict(comment=cid, question=s["pending"],
                                   decision=text(d["decision"])))
        s.update(status=s["suspended"], suspended=None, pending=None)
    elif action == "resume" and status in {"BLOCKED", "BUDGET_EXHAUSTED"}:
        fields(d, "reason")
        text(d["reason"])
        s.update(status=s["suspended"], suspended=None, pending=None)
    elif action in {"ask", "block", "exhaust"} and not s["suspended"]:
        fields(d, "reason")
        target = {"ask": "WAITING_FOR_INPUT", "block": "BLOCKED",
                  "exhaust": "BUDGET_EXHAUSTED"}[action]
        s.update(status=target, suspended=status, pending=text(d["reason"]))
    elif action == "plan" and status == "PLANNING":
        fields(d, "title", "criterion")
        criterion = number(d["criterion"])
        require(criterion <= len(s["criteria"]), "Unknown criterion")
        s["milestones"].append(dict(title=text(d["title"]), criterion=criterion,
                                    status="PLANNED", evidence=[]))
    elif action == "begin" and status in {"PLANNING", "IMPLEMENTING"}:
        fields(d, "milestone")
        require(s["active"] is None, "Another milestone is active")
        items = s["milestones"]
        require({m["criterion"] for m in items} == set(range(1, len(s["criteria"]) + 1)),
                "Plan must cover all criteria")
        index = number(d["milestone"])
        require(index <= len(items) and items[index-1]["status"] == "PLANNED",
                "Expected planned milestone")
        s.update(active=index, status="IMPLEMENTING")
    elif action == "review" and status == "IMPLEMENTING":
        fields(d)
        require(s["active"] is None and s["milestones"] and
                all(m["status"] == "VERIFIED" for m in s["milestones"]),
                "Unverified milestones")
        s["status"] = "READY_FOR_REVIEW"
    elif s["active"] and status in {"IMPLEMENTING", "VALIDATING"}:
        fields(d, "evidence")
        item = s["milestones"][s["active"]-1]
        targets = {("PLANNED", "implement"): "IMPLEMENTED",
                   ("IMPLEMENTED", "test"): "TESTED",
                   ("IMPLEMENTED", "fail"): "PLANNED",
                   ("TESTED", "fail"): "PLANNED",
                   ("TESTED", "verify"): "VERIFIED"}
        target = targets.get((item["status"], action))
        require(target, "Illegal milestone transition")
        item["evidence"].append(dict(action=action, detail=text(d["evidence"])))
        item["status"] = target
        s["status"] = "VALIDATING" if target in {"IMPLEMENTED", "TESTED"} else "IMPLEMENTING"
        if target == "VERIFIED":
            s["active"] = None
    else:
        raise ValueError(f"Cannot {action} from {status}")


def replay(events):
    require(isinstance(events, list) and events, "Empty history")
    for index, event in enumerate(events):
        fields(event, "at", "action", "data", "next")
        require(datetime.fromisoformat(text(event["at"])).tzinfo, "Missing timezone")
        action = text(event["action"])
        if index == 0:
            require(action == "create", "Missing creation event")
            state = initial(event["data"])
        else:
            transition(state, action, event["data"])
        state.update(revision=index + 1, activity=action, updated=event["at"],
                     next=text(event["next"]))
    return state
