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
    args = event["inputs"]
    require(env["GITHUB_EVENT_NAME"] == "workflow_dispatch" and args["mode"] == "code-review"
            and env["GITHUB_REF"] == "refs/heads/main" and env["GITHUB_RUN_ATTEMPT"] == "1"
            and event["repository"]["full_name"].lower() == repo and event["repository"]["default_branch"] == "main"
            and env["GITHUB_ACTOR"].lower() == env["GITHUB_TRIGGERING_ACTOR"].lower()
            == event["sender"]["login"].lower() == owner and event["sender"]["type"] == "User",
            "Owner dispatch on main required")
    base, pr, head = env["GITHUB_SHA"], number(int(args["pr"])), args["head"]
    doc, _, items, accepted = authenticated(api, repo, base, pr, head)
    state = doc["state"]
    common = api(f"/compare/{base}...{head}?per_page=1")["merge_base_commit"]["sha"]
    require(re.fullmatch("[a-f0-9]{40}", common), "Missing merge base")
    packet = dict(base=base, common=common, head=head, pr=pr, issue=state["issue"],
                  requirements=state["requirements"], criteria=state["criteria"], accepted=accepted,
                  plan=items, answers=[d["reply"] for d in state.get("dialogue", []) if d["answers"]])
    raw = json.dumps(packet)
    require(len(raw) <= 90000 and not SECRET.search(raw), "Unsafe review packet")
    return packet


def claim(api, env, packet, now):
    receipt = reserve(api, env, packet["issue"], packet["head"], "review", now,
                      pr=packet["pr"], base=packet["base"])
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
    fields(result, "summary", "findings")
    findings = result["findings"]
    require(type(findings) is list and len(findings) <= 10 and not SECRET.search(json.dumps(result, ensure_ascii=False)),
            "Unsafe report")
    def clean(value):
        require(text(value).isprintable() and len(value) <= 700, "Invalid review text")
        return prose(value)
    lines = ["### Independent Codex review",
             f"Draft \x60{packet['head']}\x60 against main \x60{packet['base']}\x60.",
             clean(result["summary"])]
    for finding in findings:
        fields(finding, "severity", "tree", "path", "line", "detail")
        require(finding["tree"] in ("base", "head") and evidence_path(finding["path"])
                and finding["severity"] in ("blocker", "major", "minor")
                and number(finding["line"]) <= 1000000, "Invalid finding")
        lines.append(f"- **{finding['severity']}** \x60{finding['tree']}/{finding['path']}#L{finding['line']}\x60 "
                     + clean(finding["detail"]))
    lines.append("Advisory source review only. No tests, edits, approvals or operations were performed by the reviewer.")
    return "\n\n".join(lines)


def publish(api, env, packet, ticket, raw, now):
    require(ticket["context"] == digest(packet) and now < ticket["expires"], "Stale review")
    ledger = ticket["ledger"]
    require(re.fullmatch("[a-f0-9]{40}", ledger), "Invalid review ledger")
    row = _read(api, env["GITHUB_REPOSITORY"].lower(), ledger, PATH)["reservations"][-1]
    require(row["purpose"] == "review" and row["run"] == int(env["GITHUB_RUN_ID"])
            and row["expires"] == ticket["expires"] and all(row[k] == packet[k] for k in ("head","base","pr","issue")),
            "Wrong review reservation")
    body = render(packet, raw)
    live = api(f"/pulls/{packet['pr']}")
    require(api("/git/ref/heads/main")["object"]["sha"] == packet["base"]
            and live["state"] == "open" and live["draft"] and live["base"]["ref"] == "main"
            and live["head"]["sha"] == packet["head"], "Review superseded")
    api(f"/issues/{packet['pr']}/comments", "POST", body=body)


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
        publish(api, env, packet, _json(env["TICKET"]), env["ANSWER"], time.time())
    else:
        raise ValueError("Unknown review action")


if __name__ == "__main__":
    main(sys.argv[1], os.environ)
