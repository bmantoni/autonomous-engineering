"""One owner-requested correction to the completed edit scope."""
import re

from .controller import require


def assignment(state, items, head, owner, comments):
    match = re.fullmatch(r"/fix-review ([0-9a-f]{40}) ([1-9][0-9]{0,18})", owner["body"])
    review = state["plan_review"]
    n = review["through"]
    require(match and match[1] == head and state.get("automatic")
            and state["activity"] == "verify" and state["active"] is None
            and state["status"] in ("WAITING_FOR_INPUT", "READY_FOR_REVIEW")
            and len(state["handoffs"]) == n and all(x["outcome"] == "PASSED" for x in state["handoffs"]),
            "Expected a completed approval and exact draft")
    cid = int(match[2])
    source = next((c for c in comments if c["id"] == cid), None)
    require(source and cid < owner["id"] and source["user"]["login"] == "github-actions[bot]"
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
    return dict(title="Address all independent review findings and add regression tests",
                scope=sorted(set(scope)), approval="review", capabilities=["inspect", "edit", "test"],
                repair=cid, requested_by=owner["id"], findings=body)
