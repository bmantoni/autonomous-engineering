"""Trusted controller for the single PR #6 fixture. Never execute task files."""
import base64
import hashlib
import json
import os
import subprocess
import time
from pathlib import Path

REPO = "bmantoni/autonomous-engineering"
BRANCH = "task/5-recovery"
OWNER = "bmantoni"
PR = 6
N = 37872
QUESTION = f"Should I double {N} or square it? Please answer in ordinary language."
WAIT = "WAITING_FOR_INPUT"


def api(path, method="GET", **data):
    command = ["gh", "api", f"repos/{REPO}/{path}", "--method", method]
    if data:
        command += ["--input", "-"]
    return json.loads(subprocess.check_output(command, input=json.dumps(data) if data else None,
                                              text=True))


def check_pr(pr):
    if (pr["state"] != "open" or pr["base"]["ref"] != "main" or
            pr["head"]["repo"]["full_name"] != REPO or pr["head"]["ref"] != BRANCH):
        raise ValueError("Unexpected fixture PR")


def render(s):
    return (f"# Recovery experiment · #5\n\n**{s['status']}** · Input {N:,} "
            f"from [run 2](https://github.com/{REPO}/actions/runs/49179642988).\n\n"
            f"{QUESTION}\n\nNext action: {s['next']}\n\n"
            f"[Latest activity](https://github.com/{REPO}/actions/runs/{s['run']})\n\n"
            "## Checkpoint\n\n```json\n" + json.dumps(s, indent=2) + "\n```\n")


def parse(body):
    s = json.loads(body.split("```json\n", 1)[1].split("\n```", 1)[0])
    if s["input"] != N or s["question"] != QUESTION or render(s) != body:
        raise ValueError("Inconsistent checkpoint")
    return s


def eligible(c, s):
    return (s["status"] == WAIT and c["user"]["login"] == OWNER
            and c["user"]["type"] == "User"
            and c["issue_url"] == f"https://api.github.com/repos/{REPO}/issues/{PR}"
            and c["id"] > s["question_id"] and c["id"] not in s["processed"]
            and c["updated_at"] == c["created_at"] and 0 < len(c["body"].strip()) <= 1000)


def decide(raw):
    try:
        answer = json.loads(raw)
    except ValueError:
        return "clarify"
    for choice in ("double", "square"):
        if answer == {"choice": choice}:
            return choice
    return "clarify"


def post(message):
    return api(f"issues/{PR}/comments", "POST", body=message)["id"]


def main():
    mode = os.environ["MODE"]
    run = int(os.environ["GITHUB_RUN_ID"])
    pr = api(f"pulls/{PR}")
    check_pr(pr)
    head = pr["head"]["sha"]
    file = api("contents/TASK.md?ref=" + head)
    body = base64.b64decode(file["content"]).decode("utf-8-sig")

    def save():
        s["run"] = run
        api("contents/TASK.md", "PUT", branch=BRANCH, sha=file["sha"],
            message=f"Checkpoint #5: {s['status']} (run {run})",
            content=base64.b64encode(render(s).encode()).decode())

    if mode == "start":
        if not body.startswith("# Recovery fixture for issue 5") or "PLANNED." not in body:
            raise ValueError("Already initialized")
        s = dict(status=WAIT, input=N, question=QUESTION, processed=[], history=[],
                 question_id=post(QUESTION), next="Await an owner reply on PR #6.")
        save()
        return

    s = parse(body)
    if mode == "inspect":
        print("Recovered", s["status"], "from run", int(s["run"]))
        return
    if mode == "arm":
        if (os.environ.get("APPROVED") != "true" or s["status"] != "VERIFIED"
                or os.environ.get("GITHUB_EVENT_NAME") != "workflow_dispatch"):
            raise ValueError("Requires explicit one-use approval after verification")
        expires = int(time.time()) + 86400
        qid = post(f"{QUESTION}\n\nThe next eligible owner comment within 24 hours "
                   "will automatically use one approved Codex invocation. "
                   "Please post only your answer. Edits are ignored.")
        for key in ("result", "reply", "digest"):
            s.pop(key, None)
        s.update(status=WAIT, question_id=qid, approval=dict(run=run, expires=expires),
                 next="Await one owner reply. Automatic approval expires after 24 hours.")
        save()
        return
    if mode == "disarm":
        if s["status"] != WAIT or not s.pop("approval", None):
            raise ValueError("No unused automatic approval")
        s.update(status="VERIFIED", next="Automatic approval canceled. Review prior history.")
        save()
        return
    if mode == "capture":
        event = json.loads(Path(os.environ["GITHUB_EVENT_PATH"]).read_text())
        if event["issue"]["number"] != PR or not event["issue"].get("pull_request"):
            return
        c = event["comment"]
        if not eligible(c, s):
            return
        approval = s.pop("approval", None)
        s.update(status="PENDING_APPROVAL", reply=c["id"],
                 digest=hashlib.sha256(c["body"].encode()).hexdigest(),
                 next="Approve interpretation of this comment ID by manual dispatch.")
        if not approval or time.time() >= approval["expires"]:
            save()
            return
        # Never let a task-branch edit grant a paid invocation.
        commit = api(f"commits/{head}")
        expected = f"Checkpoint #5: {WAIT} (run {approval['run']})"
        if ((commit.get("author") or {}).get("login") != "github-actions[bot]"
                or not commit["commit"]["verification"]["verified"]
                or commit["commit"]["message"].strip() != expected
                or approval["run"] != s["run"]):
            raise ValueError("Untrusted approval checkpoint")
        cid = c["id"]
        mode = "claim"
    else:
        approval = None
        cid = int(os.environ["COMMENT_ID"])
    if mode == "claim":
        if s["status"] != "PENDING_APPROVAL" or s["reply"] != cid:
            raise ValueError("Stale or duplicate approval")
        c = api(f"issues/comments/{cid}")
        if (c["id"] != cid or not eligible(c, dict(s, status=WAIT))
                or hashlib.sha256(c["body"].encode()).hexdigest() != s["digest"]):
            raise ValueError("Reply changed or unauthorized")
        if approval:
            if time.time() >= approval["expires"]:
                save()
                return
            s["consumed_approval"] = approval["run"]
        s["processed"].append(cid)
        s.update(status="IN_PROGRESS", next="Verify model classification. Review failed runs manually.")
        save()
        with open(os.environ["GITHUB_OUTPUT"], "a") as out:
            print(f"claimed={cid}", file=out)
            print("payload=" + json.dumps(dict(question=QUESTION, reply=c["body"])), file=out)
        return
    if mode != "finish" or (s["status"], s["run"], s["reply"]) != ("IN_PROGRESS", run, cid):
        raise ValueError("Unexpected completion")
    if os.environ["OUTCOME"] != "success":
        s.update(status="BLOCKED", next="Inspect failed inference before any new authorization.")
        save()
        return
    choice = decide(os.environ["ANSWER"])
    s["history"].append(dict(comment=cid, choice=choice, run=run))
    if choice == "clarify":
        s.update(status=WAIT, question_id=post("I need a clearer choice. " + QUESTION),
                 next="Await clarification on PR #6.")
    else:
        value = N * 2 if choice == "double" else N ** 2
        if value != {"double": 75744, "square": 1434288384}[choice]:
            raise ValueError("Verification failed")
        s.update(status="VERIFIED", result=value, next="Review the interpretation and result.")
    save()
    if choice != "clarify":
        post(f"Verified {choice} of {N} = {value}. [Evidence](https://github.com/{REPO}/actions/runs/{run})")


if __name__ == "__main__":
    main()
