"""One advisory Codex review per owner-selected draft and main pair."""
import difflib
import json
import os
from pathlib import Path
import re
import sys
import time

from .autonomy_pool import BRANCH, PATH, _read, reserve
from .controller import fields, number, require, text
from .draft import authenticated
from .implementation import output
from .intake import GitHub
from .operation_question import prose
from .planning_context import SECRET, evidence_path, prepare
from .scoped_worker import _json, digest


def context(api, env, event):
    repo = env["GITHUB_REPOSITORY"].lower()
    owner = repo.split("/")[0]
    loop = env["GITHUB_EVENT_NAME"] == "issue_comment"
    args = event.get("inputs", {})
    require((loop or (env["GITHUB_EVENT_NAME"] == "workflow_dispatch" and args["mode"] == "code-review"))
            and env["GITHUB_REF"] == "refs/heads/main" and env["GITHUB_RUN_ATTEMPT"] == "1"
            and event["repository"]["full_name"].lower() == repo and event["repository"]["default_branch"] == "main"
            and env["GITHUB_ACTOR"].lower() == env["GITHUB_TRIGGERING_ACTOR"].lower()
            == event["sender"]["login"].lower() == owner and event["sender"]["type"] == "User",
            "Owner dispatch on main required")
    base = env["GITHUB_SHA"]
    if loop:
        pr, head = number(event["issue"]["number"]), env["REVIEW_HEAD"]
    else:
        pr, head = number(int(args["pr"])), args["head"]
    doc, _, items, accepted = authenticated(api, repo, base, pr, head)
    state = doc["state"]
    common = api(f"/compare/{base}...{head}?per_page=1")["merge_base_commit"]["sha"]
    require(re.fullmatch("[a-f0-9]{40}", common), "Missing merge base")
    packet = dict(base=base, common=common, head=head, pr=pr, issue=state["issue"],
                  requirements=state["requirements"], criteria=state["criteria"], accepted=accepted,
                  plan=items, answers=[d["reply"] for d in state.get("dialogue", []) if d["answers"]])
    if loop:
        from .repair import LOOP, RESUME, history
        from .collaboration import thread
        comment = event["comment"]
        require(event["action"] == "created" and "pull_request" in event["issue"]
                and comment["author_association"] == "OWNER" and comment["user"]["type"] == "User"
                and comment["user"]["login"].lower() == owner
                and comment["created_at"] == comment["updated_at"], "Owner comment required")
        from .manual_review import HANDOFF, FINDING
        comments, _ = thread(api, state, comment)
        manual = HANDOFF.fullmatch(comment["body"])
        resume = RESUME.fullmatch(comment["body"])
        run = int(env["GITHUB_RUN_ID"])
        if manual:
            require(comment["body"].startswith("/handoff-review "), "Verification only")
            steps = state["repairs"][-1:]
            require(steps and steps[0]["run"] == run and steps[0].get("cycle") == 1
                    and steps[0]["parent"] == manual[1] and steps[0]["outcome"] == "PASSED",
                    "Wrong handoff")
            packet["manual"] = manual[2]
        elif resume:
            steps = state["repairs"][-1:]
            require(len(state["repairs"]) >= 2 and steps[0]["run"] == run and steps[0].get("cycle") == 1
                    and steps[0]["parent"] == resume[1] and steps[0]["outcome"] == "PASSED"
                    and state["repairs"][-2]["outcome"] in ("FAILED", "CHECK_ERROR")
                    and state["repairs"][-2]["repair"] == steps[0]["repair"], "Wrong recovery")
            packet["recovery"] = True
        else:
            steps = history(state, run, LOOP.fullmatch(comment["body"]))
        require(steps and state["activity"] == "verify", "Unverified loop draft")
        source = next(c for c in comments if c["id"] == steps[-1]["repair"])
        require(source["user"]["login"] == "github-actions[bot]" and source["user"]["type"] == "Bot"
                and source["created_at"] == source["updated_at"], "Review changed")
        packet["previous"] = [dict(id=i, severity=s, tree=t, path=p, line=int(line), detail=detail)
                              for i, (s,t,p,line,detail) in enumerate(FINDING.findall(source["body"]), 1)]
        packet["source_review"] = source["id"]
        packet["corrected_files"] = accepted[-1]["files"]
        packet.update(cycle=len(steps), through=state["plan_review"]["through"])
    packet.setdefault("through", state["plan_review"]["through"])
    raw = json.dumps(packet)
    require(len(raw) <= 90000 and not SECRET.search(raw), "Unsafe review packet")
    return packet


def claim(api, env, packet, now):
    receipt = reserve(api, env, packet["issue"], packet["head"], "review", now,
                      pr=packet["pr"], base=packet["base"],
                      **({"cycle": packet["cycle"]} if "cycle" in packet else {}))
    return dict(context=digest(packet), ledger=receipt["ledger"], expires=receipt["reservation"]["expires"])


def workspace(root, packet):
    dest = root / "review"
    dest.mkdir()
    for key in ("common", "base", "head"):
        prepare(root / key, packet[key], dest / key)
    # Use exported regular text only. Include deletions and changes since branching.
    paths = {p.relative_to(dest / key) for key in ("common", "head")
             for p in (dest / key).rglob("*") if p.is_file()}
    require(all(Path(path) in paths and (dest / "head" / path).is_file()
                for stage in packet["accepted"] for path in stage["files"]), "Missing accepted file")
    with (dest / "changes.diff").open("w", encoding="utf8") as stream:
        for rel in sorted(paths):
            old, new = dest / "common" / rel, dest / "head" / rel
            def lines(p):
                return [s+"\n" for s in p.read_text(encoding="utf8").splitlines()] if p.exists() else []
            stream.writelines(difflib.unified_diff(lines(old), lines(new), "common/"+str(rel), "head/"+str(rel)))
    (dest / "request.json").write_text(json.dumps(packet, indent=2), encoding="utf8")


def render(packet, raw):
    require(len(raw.encode()) <= 12000, "Oversized report")
    result = _json(raw)
    fields(result, "summary", "findings", "resolved")
    previous = {f["id"] for f in packet.get("previous", [])}
    resolved = result["resolved"]
    require(type(resolved) is list and all(number(i) in previous for i in resolved)
            and len(set(resolved)) == len(resolved), "Invalid resolutions")
    accounted = set(resolved)
    findings = result["findings"]
    require(type(findings) is list and len(findings) <= 10 and not SECRET.search(json.dumps(result, ensure_ascii=False)),
            "Unsafe report")
    def clean(value):
        require(text(value).isprintable() and len(value) <= 700, "Invalid review text")
        return prose(value)
    lines = ["### Independent Codex review",
             f"Draft \x60{packet['head']}\x60 against main \x60{packet['base']}\x60.",
             clean(result["summary"])]
    if previous:
        lines.append(f"Compared with review {packet['source_review']} in original list order. "
                     "Reported resolved: " + (", ".join(map(str, resolved)) or "none") + ".")
    for finding in findings:
        fields(finding, "severity", "tree", "path", "line", "detail", "prior")
        prior = finding["prior"]
        require(type(prior) is int and (prior == 0 or prior in previous - accounted), "Unknown prior finding")
        if prior:
            accounted.add(prior)
        require(finding["tree"] in ("base", "head") and evidence_path(finding["path"])
                and finding["severity"] in ("blocker", "major", "minor")
                and number(finding["line"]) <= 1000000, "Invalid finding")
        lines.append(f"- **{finding['severity']}** \x60{finding['tree']}/{finding['path']}#L{finding['line']}\x60 "
                     + clean(finding["detail"])
                     + ((f" (previous item {prior})" if prior else " (new)") if previous else ""))
    require(accounted == previous, "Unaccounted prior finding")
    lines.append("Advisory source review only. No tests, edits, approvals or operations were performed by the reviewer.")
    return "\n\n".join(lines)


def publish(api, env, packet, ticket, raw, now):
    require(ticket["context"] == digest(packet) and now < ticket["expires"], "Stale review")
    ledger = ticket["ledger"]
    require(re.fullmatch("[a-f0-9]{40}", ledger), "Invalid review ledger")
    from .autonomy_pool import usage
    rows = _read(api, env["GITHUB_REPOSITORY"].lower(), ledger, PATH)["reservations"]
    row = rows[-1]
    remaining = usage(rows, row["expires"], row["limit"])["remaining"]
    require(row["purpose"] == "review" and row["run"] == int(env["GITHUB_RUN_ID"])
            and row["expires"] == ticket["expires"] and all(row[k] == packet[k] for k in ("head","base","pr","issue")),
            "Wrong review reservation")
    require(row.get("cycle") == packet.get("cycle"), "Mismatched pass")
    body = render(packet, raw)
    body += f"\n\nAt review reservation, {remaining} model calls remained in the shared window."
    again = False
    findings = _json(raw)["findings"]
    through = packet.get("through", len(packet["plan"]))
    from .path_policy import correction_paths
    scope = correction_paths(packet["plan"][:through], packet.get("accepted", []))
    if findings:
        from .manual_review import instructions
        body += "\n\n" + instructions(packet["pr"], packet["head"], packet["base"], scope)
    if "cycle" in packet:
        from .repair import marker
        actionable = any(f["tree"] == "head" and f["path"] in scope
                         and f["severity"] in ("major", "blocker") for f in findings)
        cycle = packet["cycle"]
        previous = {f["id"] for f in packet["previous"] if f["tree"] == "head"
                    and f["path"] in scope and f["severity"] in ("major", "blocker")}
        open_ids = {f["prior"] for f in findings if f["severity"] != "minor"}
        stalled = not (previous - open_ids)
        again = cycle == 1 and remaining >= 2 and actionable and not stalled and not (packet.get("recovery") or packet.get("manual"))
        reason = ("A second correction is eligible, subject to budget and authorization." if again else
                  "No progress on prior serious findings. Owner review required." if stalled and actionable else
                  "Pass limit reached. Owner review required." if actionable and cycle == 2 else
                  "Insufficient allowance for another correction and review." if actionable else
                  "Stopped. No in-scope blocker or major finding remains.")
        if packet.get("manual"):
            body += f"\n\n**Owner handoff reviewed** at \x60{packet['manual']}\x60. No further attempts scheduled."
        elif packet.get("recovery"):
            body += "\n\n**Recovery reviewed.** No further attempts scheduled."
        else:
            body += f"\n\n**Correction pass {cycle} of 2.** {reason}\n\n{marker(row['run'], cycle)}"
    if len(body.encode()) > 16000 and "**Finish locally" in body:
        start = body.rindex("Approved paths: ")
        end = body.find("\n\n**", start)
        body = body[:start] + "See the approved milestone paths in the task plan." + (body[end:] if end >= 0 else "")
    live = api(f"/pulls/{packet['pr']}")
    require(api("/git/ref/heads/main")["object"]["sha"] == packet["base"]
            and live["state"] == "open" and live["draft"] and live["base"]["ref"] == "main"
            and live["head"]["sha"] == packet["head"], "Review superseded")
    comment = api(f"/issues/{packet['pr']}/comments", "POST", body=body)
    return number(comment["id"]) if again else None


def main(mode, env):
    if mode == "workspace":
        packet, ticket = _json(env["PACKET"]), _json(env["TICKET"])
        require(digest(packet) == ticket["context"] and time.time()+480 <= ticket["expires"], "Review expired")
        workspace(Path(".."), packet)
        return
    api = GitHub(env["GITHUB_REPOSITORY"], env["GH_TOKEN"])
    packet = context(api, env, _json(Path(env["GITHUB_EVENT_PATH"]).read_text(encoding="utf8")))
    if mode == "claim":
        output("packet", packet)
        output("review_ticket", claim(api, env, packet, time.time()))
    elif mode == "publish":
        followup = publish(api, env, packet, _json(env["TICKET"]), env["ANSWER"], time.time())
        if followup:
            output("followup", followup)
    else:
        raise ValueError("Unknown review action")


if __name__ == "__main__":
    main(sys.argv[1], os.environ)
