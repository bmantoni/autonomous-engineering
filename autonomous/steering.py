"""Trusted PR adapter. A classifier selects data values only, never actions or paths."""
import base64
import hashlib
import json
import os
import re
import tempfile
import time
from pathlib import Path

from .budget import MAX_CALLS, MAX_SECONDS, TTL
from .controller import require
from .intake import GitHub
from .store import TaskStore

REPO = "bmantoni/autonomous-engineering"
OWNER = "bmantoni"
ISSUE, PR = 29, 30
BASE = "0aa5ad18f95bc03a52a32ae3312884674bc27d3d"
BRANCH = f"task/issue-{ISSUE}"
QUESTION = "Would you like the review brief as a Markdown checklist or a JSON handoff?"
LINK = f"https://github.com/{REPO}/issues/{ISSUE}"
UNSAFE = re.compile(r"\b(ignore|override|instructions?|system|secrets?|token|password|"
                    r"deploy\w*|delete|destroy|remove files|spend|buy|charge|pay|execute|"
                    r"shell|sudo|permissions?|budget|merge|push|api key)\b|https?://|[<>\x60]",
                    re.I)


def digest(comment):
    return hashlib.sha256(comment["body"].encode()).hexdigest()


def eligible(c, state):
    b = state.get("budget")
    return bool(b and state["status"] == "WAITING_FOR_INPUT" and not b["claim"]
                and c["user"]["login"] == OWNER and c["user"]["type"] == "User"
                and c["author_association"] == "OWNER"
                and c["issue_url"] == f"https://api.github.com/repos/{REPO}/issues/{PR}"
                and c["created_at"] == c["updated_at"] and 0 < len(c["body"].strip()) <= 1000
                and c["id"] > b["question_id"] and c["id"] not in state["processed"])


def interpret(raw):
    try:
        value = json.loads(raw)
    except ValueError:
        return None, None
    if (not isinstance(value, dict) or set(value) != {"format", "link"} or
            value["format"] not in ("markdown", "json", "clarify") or
            value["link"] not in ("include", "omit", "unchanged")):
        return None, None
    return (None if value["format"] == "clarify" else value["format"],
            None if value["link"] == "unchanged" else value["link"])


def brief(state):
    fmt = state["decisions"][-1]["decision"]
    include = not state["feedback"] or state["feedback"][-1]["decision"] == "include"
    require(fmt in ("markdown", "json"), "Unknown format")
    checks = ["Confirm the chosen format", "Verify the issue link preference"]
    if fmt == "json":
        data = dict(review=checks)
        if include:
            data["issue"] = LINK
        content = json.dumps(data, indent=2) + "\n"
        require(json.loads(content)["review"] == checks, "Invalid handoff")
        name = "review.json"
    else:
        content = "# Review brief\n\n" + (f"[Issue #{ISSUE}]({LINK})\n\n" if include else "")
        content += "".join(f"- [ ] {check}\n" for check in checks)
        require(content.count("- [ ] ") == len(checks), "Invalid checklist")
        name = "review.md"
    require((LINK in content) == include, "Incorrect issue link")
    return name, content


def reserve(task, event, live, run, now):
    state = task.load()
    if not eligible(event, state) or not eligible(live, state) or event["id"] != live["id"] or digest(event) != digest(live):
        return "ignore"
    b = state["budget"]
    if now + MAX_SECONDS > b["expires"] or len(b["runs"]) >= b["limit"]:
        task.apply(state["revision"], "expire", now=now, next_action="Review the exhausted grant.")
        return "expired"
    if UNSAFE.search(live["body"]):
        return "reject"
    task.apply(state["revision"], "reserve", run=run, now=now, comment=live["id"],
               digest=digest(live), next_action=f"Run {run} reserved a call. Never retry automatically.")
    return "reserved"


def settle(task, run, now, live, raw, successful):
    state = task.load()
    b = state["budget"]
    claim = b["claim"]
    require(claim and claim["run"] == run, "Unexpected completion")
    url = f"https://github.com/{REPO}/actions/runs/{run}"
    def step(action, next_action, **params):
        nonlocal state
        state = task.apply(state["revision"], action, next_action=next_action, **params)

    if (not successful or now > b["expires"] or not live or live["id"] != claim["comment"]
            or digest(live) != claim["digest"] or live["created_at"] != live["updated_at"]
            or live["user"]["login"] != OWNER):
        step("abort", "Review the run. No automatic retry.", run=run,
             reason=f"Invalidated reply, expired grant or failed job. {url}")
        return None, "Stopped. Review the checkpoint and run before further spending."
    decision, feedback = interpret(raw)
    step("resolve", "Apply the choice or await clarification.", run=run, now=now,
         decision=decision, feedback=feedback)
    if state["status"] == "BUDGET_EXHAUSTED":
        return None, "Budget exhausted. No new invocations will run."
    if not decision:
        message = f"Recorded link preference ({feedback}). " if feedback else "Please clarify. "
        return None, message + QUESTION
    name, content = brief(state)
    step("implement", "Validate the brief.", evidence=f"Prepared {name} from the owner choice.")
    step("test", "Check output digest.", evidence=f"Format and link checks passed. {url}")
    sha = hashlib.sha256(content.encode()).hexdigest()
    step("verify", "Prepare review.", evidence=f"{name} SHA256 {sha}")
    step("review", "Owner review required.")
    return (name, content), f"Verified {name}. [Review the checks]({url}). No automatic merge."


def fetch(api, root):
    pr = api(f"/pulls/{PR}")
    head = pr["head"]["sha"]
    require(pr["state"] == "open" and pr["draft"] and pr["head"]["repo"]["full_name"] == REPO
            and pr["head"]["ref"] == BRANCH and pr["base"]["ref"] == "main", "Unexpected PR")
    if head != BASE:
        commit = api(f"/commits/{head}")
        require((commit.get("author") or {}).get("login") == "github-actions[bot]"
                and commit["commit"]["verification"]["verified"]
                and commit["commit"]["message"].startswith(f"Steering #{ISSUE} · "),
                "Untrusted checkpoint writer")
    task = TaskStore(root, REPO, ISSUE)
    path = task.path.relative_to(root).as_posix()
    task.directory.mkdir(parents=True)
    task.path.write_bytes(base64.b64decode(api(f"/contents/{path}?ref={head}")["content"]))
    state = task.load()
    issue = api(f"/issues/{ISSUE}")
    require(state["pr"] == PR and state["branch"] == BRANCH and issue["state"] == "open"
            and state["requirements"] == issue["title"] + "\n\n" + issue["body"], "Issue changed")
    return task, head


def save(api, root, task, head, run, artifact=None):
    files = {p.relative_to(root).as_posix(): p.read_text(encoding="utf-8")
             for p in (task.path, task.tracker)}
    if artifact:
        name, content = artifact
        files[(task.directory / name).relative_to(root).as_posix()] = content
    tree = api("/git/trees", "POST", base_tree=api(f"/git/commits/{head}")["tree"]["sha"],
               tree=[dict(path=k, mode="100644", type="blob", content=v) for k, v in files.items()])
    state = task.load()
    commit = api("/git/commits", "POST", parents=[head], tree=tree["sha"],
                 message=f"Steering #{ISSUE} · {state['status']} · run {run}")
    api(f"/git/refs/heads/{BRANCH}", "PATCH", sha=commit["sha"], force=False)
    print(state["status"], commit["sha"])
    return commit["sha"]


def main(mode):
    env = os.environ
    require(env["GITHUB_REPOSITORY"] == REPO and env["GITHUB_ACTOR"] == OWNER
            and env["GITHUB_RUN_ATTEMPT"] == "1", "Unauthorized actor or repeated run")
    run = int(env["GITHUB_RUN_ID"])
    api = GitHub(REPO, env["GH_TOKEN"])

    def post(body):
        return api(f"/issues/{PR}/comments", "POST", body=body)["id"]

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        task, head = fetch(api, root)
        state = task.load()
        rev = state["revision"]
        now = int(time.time())
        if mode == "inspect":
            print(state["status"], head)
            return
        if mode in ("start", "cancel", "interrupt"):
            require(env["GITHUB_EVENT_NAME"] == "workflow_dispatch", "Owner dispatch required")
            if mode == "cancel":
                task.apply(rev, "cancel", reason="Owner canceled.", next_action="No further calls.")
            elif mode == "interrupt":
                claim = state["budget"]["claim"]
                require(claim, "No interrupted claim")
                task.apply(rev, "abort", run=claim["run"], reason="Owner closed interrupted claim.",
                           next_action="Review logs. No automatic retry.")
            else:
                require(env.get("APPROVED") == "true" and head == BASE and rev == 2,
                        "Fresh approved intake required")
                task.apply(rev, "plan", title="Generate review brief", criterion=1, next_action="Begin")
                task.apply(rev+1, "begin", milestone=1, next_action="Ask format preference")
                task.apply(rev+2, "ask", reason=QUESTION, next_action="Await owner reply.")
                qid = post(QUESTION + " You can also ask to include or omit the issue link. "
                           "Each eligible comment may use one of three calls within 24 hours. "
                           "Please wait for the bot between replies.")
                task.apply(rev+3, "grant", limit=MAX_CALLS, start=now, expires=now+TTL,
                           run=run, question_id=qid, next_action="Await owner reply on the PR.")
            save(api, root, task, head, run)
            return
        require(env["GITHUB_EVENT_NAME"] == "issue_comment", "Comment event required")
        event = json.loads(Path(env["GITHUB_EVENT_PATH"]).read_text(encoding="utf-8"))
        require(event["action"] == "created" and event["issue"]["number"] == PR
                and event["issue"].get("pull_request"), "Wrong event")
        c = event["comment"]
        if mode == "capture":
            if not eligible(c, state):
                return
            live = api(f"/issues/comments/{c['id']}")
            result = reserve(task, c, live, run, now)
            if result == "ignore":
                return
            if result == "reject":
                post("Only format and issue-link choices are supported. No paid call was made.")
                return
            sha = save(api, root, task, head, run)
            if result == "expired":
                post("The grant is exhausted or expired. No paid call was made.")
                return
            payload = json.dumps(dict(question=state["pending"], reply=live["body"]))
            with open(env["GITHUB_OUTPUT"], "a") as out:
                print(f"claim={sha}", file=out)
                print(f"payload={payload}", file=out)
                print(f"deadline={state['budget']['expires']}", file=out)
            return
        require(mode == "finish" and env["CLAIM"] == head, "Stale publication")
        ok = env["RESULT"] == "success"
        live = None
        if ok:
            try:
                live = api(f"/issues/comments/{c['id']}")
            except RuntimeError:
                ok = False
        artifact, message = settle(task, run, int(time.time()), live, env["ANSWER"], ok)
        save(api, root, task, head, run, artifact)
        post(message)


if __name__ == "__main__":
    import sys
    main(sys.argv[1])
