"""Prepare one planning call and publish only a validated proposal for review."""
import base64
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import time

from .controller import fields, identity, number, require
from .intake import GitHub, authorize, criteria, publish
from .store import TaskStore
from .operation_catalog import GATES as OPERATION_GATES, PATH, NAME, discover
from .planning_context import SECRET, evidence, evidence_path, read_blob, safe_path, snapshot
from .autonomy_pool import allowance, reserve, summary, report_for


class PlanTextError(ValueError):
    """Only controller-generated field names and counts may reach public diagnostics."""


def line(value, limit, field="plan text"):
    if type(value) is str and len(value) > limit:
        raise PlanTextError(f"{field} has {len(value)} characters (maximum {limit})")
    if not (type(value) is str and value and value == value.strip() and value.isprintable()
            and not any(c in value for c in "<>@[]`|") and "://" not in value):
        raise PlanTextError(f"{field} is empty, padded or contains unsupported formatting")
    return value


DETAILS = ("scope", "evidence", "questions", "capabilities")
GATES = {*OPERATION_GATES, "destructive"}
CAPABILITIES = GATES | {"inspect", "edit", "test"}


def details(item, sources, index):
    require(not SECRET.search(json.dumps(item)), "Possible credential in proposal")
    for key, limit in zip(DETAILS, (6, 4, 3, 6)):
        values = item[key]
        require(type(values) is list and len(values) <= limit
                and all(isinstance(v, str) for v in values)
                and len(values) == len(set(values)), f"Expected distinct {key}")
    for path in item["scope"]:
        require(safe_path(path) or (len(path) <= 160 and re.fullmatch(r"\.github/workflows/[a-zA-Z0-9_-]+\.ya?ml", path)),
                "Invalid proposed path")
    require(all(evidence_path(p) for p in item["evidence"]), "Unsafe evidence path")
    if sources is not None:
        require(set(item["evidence"]) <= sources, "Unknown evidence")
        if not item["evidence"]:
            require(item["approval"] == "clarify", "Missing evidence")
    for n, question in enumerate(item["questions"], 1):
        line(question, 200, f"Milestone {index} question {n}")
    require(bool(item["questions"]) == (item["approval"] == "clarify"), "Question needs clarification gate")
    caps = set(item["capabilities"])
    require(caps and caps <= CAPABILITIES, "Unknown capability")
    require("edit" not in caps or item["scope"], "Missing change scope")
    gated = caps & GATES
    require(not gated or item["approval"] in gated, "External operation requires separate approval")
    if any(path.startswith(".github/") for path in item["scope"]):
        require(item["approval"] in ("deployment", "clarify"), "Workflow changes need owner review")
    if not item["evidence"]:
        require(caps == {"inspect"} and not item["scope"], "No implementation scope without context")


def validate(raw, count, *, sources=None, operations=None):
    require(0 < len(raw.encode()) <= 24000, "Invalid proposal size")
    from .scoped_worker import _json
    plan = _json(raw)
    fields(plan, "milestones")
    items = plan["milestones"]
    require(type(items) is list and count <= len(items) <= 16, "Invalid milestone count")
    titles, covered = set(), set()
    # Legacy proposals remain replayable. Fresh publication always supplies sources.
    extended = sources is not None or any(isinstance(i, dict) and set(i).intersection(DETAILS) for i in items)
    for index, item in enumerate(items, 1):
        extra = DETAILS if extended else ()
        if extended and isinstance(item, dict) and "operation" in item:
            extra += ("operation",)
        if extended and sources is None and isinstance(item, dict) and "path_policy" in item:
            require(isinstance(item["path_policy"], str) and re.fullmatch("[a-f0-9]{64}", item["path_policy"])
                    and item.get("approval") == "review", "Invalid path policy binding")
            extra += ("path_policy",)
        fields(item, "title", "criterion", "depends_on", "verification", "risk", "approval", *extra)
        # Keep a small margin above the prompt targets. Never truncate instructions.
        title = line(item["title"], 120, f"Milestone {index} title").casefold()
        require(title not in titles, "Duplicate title")
        titles.add(title)
        criterion = number(item["criterion"])
        require(criterion <= count, "Unknown criterion")
        covered.add(criterion)
        deps = item["depends_on"]
        require(type(deps) is list and all(type(d) is int and 0 < d < index for d in deps)
                and len(set(deps)) == len(deps), "Expected distinct earlier dependencies")
        line(item["verification"], 360, f"Milestone {index} verification")
        line(item["risk"], 240, f"Milestone {index} risk")
        require(item["approval"] in ("review", *OPERATION_GATES, "destructive", "clarify"),
                "Unknown review category")
        require(extended or item["approval"] != "local", "Local operation needs a declaration")
        if extended:
            details(item, sources, index)
            operation = item.get("operation", "")
            require(isinstance(operation, str), "Invalid operation")
            require("local" not in item["capabilities"] or item["approval"] == "local",
                    "Local capability requires a local operation")
            if item["approval"] == "local" or (operations and item["approval"] in OPERATION_GATES
                                               and not item["scope"]):
                require(operation, "Name the declared project operation or ask for clarification")
            if operation:
                gate = item["approval"]
                require(re.fullmatch(NAME, operation) and gate in OPERATION_GATES
                        and item["capabilities"] == [gate] and not item["scope"]
                        and PATH in item["evidence"], "Operation requires a separate cited milestone")
                if sources is not None:
                    require(operations and operation in operations and operations[operation]["approval"] == gate,
                            "Unknown operation or wrong gate")
    require(covered == set(range(1, count+1)), "Missing acceptance criterion")
    return items


def unpack_proposal(raw):
    """Validate advisory prose separately. It can never contribute to executable scope."""
    from .scoped_worker import _json
    require(len(raw.encode()) <= 32_000, "Oversized planner response")
    plan = _json(raw)
    if "briefing" not in plan:
        return raw, {}  # Original planning response format.
    fields(plan, "milestones", "briefing")
    notes = plan.pop("briefing")
    labels = {"changes": "Plan summary", "recommendations": "Recommendations",
              "handoffs": "Human handoffs", "deferred": "Decisions for later"}
    fields(notes, *labels)
    require(not SECRET.search(json.dumps(notes)), "Possible credential in briefing")
    for key, title in labels.items():
        values = notes[key]
        require(type(values) is list and len(values) <= 4, "Too many briefing entries")
        for value in values:
            line(value, 600, title)
    require(notes["changes"], "Missing plan summary")
    return json.dumps(plan, ensure_ascii=False, separators=(",", ":")), notes


def milestone_title(item):
    deps = ", ".join(map(str, item["depends_on"])) or "none"
    title = (f"{item['title']} — Depends on {deps}. Check: {item['verification']} "
             f"Risk: {item['risk']} Review: {item['approval']}")
    if "scope" in item:
        title += " " + " ".join(f"{key.title()}: {', '.join(item[key]) or 'none'}" for key in DETAILS)
    if "path_policy" in item:
        title += " Paths are estimates. Project protections apply."
    if item.get("operation"):
        title += " Operation: " + item["operation"]
    return title


def propose(task, raw, run, *, api, base, recovered=False, **snapshot):
    state = task.load()
    require(state["revision"] == (4 if recovered else 2) and state["status"] == "PLANNING" and state["pr"],
            "Expected a fresh linked intake")
    entries = evidence(api, base)
    raw, briefing = unpack_proposal(raw)
    items = validate(raw, len(state["criteria"]), sources=set(entries), operations=discover(api, entries))
    from .path_policy import stamp
    stamp(api, entries, items)
    for path in sorted({p for item in items for p in item["evidence"]}):
        read_blob(api, entries[path])
    serialized = json.dumps({"milestones": items}, indent=2) + "\n"
    require(len(serialized) <= 24000, "Stored proposal too large")
    for item in items:
        state = task.apply(state["revision"], "plan", criterion=item["criterion"],
                           title=milestone_title(item), next_action="Review the complete proposal")
    task.apply(state["revision"], "ask", reason=f"Review proposed plan from run {run}. What should change?",
               next_action="Owner review required. No execution or spending authorized.", **snapshot)
    (task.directory / "proposal.json").write_text(serialized, encoding="utf-8")
    return briefing


def read_file(api, path, sha, maximum):
    data = api(f"/contents/{path}?ref={sha}")
    require(data["type"] == "file" and data["encoding"] == "base64"
            and data["size"] <= maximum, "Invalid snapshot file")
    return base64.b64decode(data["content"]).decode("utf-8")


def gate(env, now, *, finishing=False):
    raw = env["ISSUE_NUMBER"]
    require(re.fullmatch("[1-9][0-9]{0,9}", raw), "Invalid issue")
    repo, issue = identity(env["GITHUB_REPOSITORY"], int(raw))
    require(env["GITHUB_REF"] == "refs/heads/main" and env["GITHUB_RUN_ATTEMPT"] == "1"
            and env["GITHUB_ACTOR"].lower() == env["GITHUB_TRIGGERING_ACTOR"].lower() == repo.split("/")[0],
            "Owner on main, first attempt only")
    event = env["GITHUB_EVENT_NAME"]
    if not finishing:
        allowance(env.get("AUTONOMY_BUDGET", ""), now)
    if event != "issues":
        require(event == "workflow_dispatch" and env["APPROVE"] == "true", "No approval")
    return repo, issue


def signed(api, sha, message):
    commit = api(f"/commits/{sha}")
    require((commit.get("author") or {}).get("login") == "github-actions[bot]"
            and commit["commit"]["verification"]["verified"]
            and commit["commit"]["message"].rstrip() == message and len(commit["parents"]) == 1,
            "Unexpected task commit")
    return commit["parents"][0]["sha"]


def failure(run):
    return f"Planning failed or invalid response in run {run}"


def process(api, root, env, mode, now):
    repo, issue = gate(env, now, finishing=mode == "finish")
    run = number(int(env["GITHUB_RUN_ID"]))
    branch = f"task/issue-{issue}"
    live = api(f"/issues/{issue}")
    authorize(repo, env["GITHUB_ACTOR"].lower(), env["GITHUB_EVENT_NAME"], issue, live)
    if env["GITHUB_EVENT_NAME"] == "issues":
        with open(env["GITHUB_EVENT_PATH"], encoding="utf-8") as stream:
            event = json.load(stream)
        require(event["action"] == "labeled" and event["label"]["name"] == "autonomous"
                and event["sender"]["login"].lower() == repo.split("/")[0]
                and all(event["issue"][key] == live[key] for key in ("number", "title", "body")),
                "Owner label or issue content changed")
    head = api(f"/git/ref/heads/{branch}")["object"]["sha"]
    reservation = f"Reserve one planning call for issue #{issue}, run {run}"
    initial = head
    if mode == "finish":
        require(head == env["CLAIM"], "Task changed during planning")
        initial = signed(api, head, reservation)
    else:
        require(mode == "claim", "Unknown operation")
    message = f"Checkpoint intake for issue #{issue}"
    base = signed(api, signed(api, initial, message), message)
    require(base == env["GITHUB_SHA"], "Intake must match the caller revision")
    task = TaskStore(root, repo, issue)
    task.directory.mkdir(parents=True)
    task.path.write_text(read_file(api, task.path.relative_to(root).as_posix(), head, 200000),
                         encoding="utf-8")
    state = task.load()
    require(state["revision"] == 2 and state["status"] == "PLANNING" and state["branch"] == branch
            and state["requirements"] == live["title"] + "\n\n" + live["body"]
            and state["criteria"] == criteria(live["body"]), "Stale request")
    pid = number(state["pr"])
    pr = api(f"/pulls/{pid}")
    require(pr["draft"] and pr["state"] == "open" and pr["base"]["ref"] == "main"
            and pr["head"]["ref"] == branch and pr["head"]["sha"] == head
            and pr["head"]["repo"]["full_name"].lower() == repo, "Unexpected draft")
    if mode == "claim":
        payload = snapshot(base, state, discover(api, evidence(api, base)))
        receipt = reserve(api, env, issue, head, "planning", now)
        deadline = receipt["reservation"]["expires"]
        if env.get("GITHUB_STEP_SUMMARY"):
            with open(env["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as stream:
                print(summary(receipt["usage"]), file=stream)
        tree = api(f"/git/commits/{head}")["tree"]["sha"]
        claim = api("/git/commits", "POST", message=reservation, parents=[head], tree=tree)["sha"]
        api(f"/git/refs/heads/{branch}", "PATCH", sha=claim, force=False)
        return dict(claim=claim, payload=payload, deadline=deadline)
    stats = report_for(api, repo, issue, run, initial)
    proposal = None
    try:
        briefing = propose(task, env.get("ANSWER", ""), run, api=api, base=base, usage=stats)
        proposal = task.directory / "proposal.json"
    except (ValueError, RecursionError) as error:
        diagnostic = str(error) if isinstance(error, PlanTextError) else "Invalid or unverifiable proposal"
        require(task.load()["revision"] == 2, "Unexpected partial proposal")
        task.apply(2, "block", usage=stats, reason=failure(run),
                   next_action=f"{diagnostic}. Inspect run and usage. No automatic retry.")
    return publish_result(api, task, root, head, branch, proposal, repo, pid, run, stats,
                          briefing if proposal else diagnostic)


def publish_result(api, task, root, head, branch, proposal, repo, pid, run, stats, detail, *, recovered=False):
    sha = publish(api, task, root, head, branch, False, proposal=proposal)
    url = f"https://github.com/{repo}/blob/{sha}/{task.directory.relative_to(root).as_posix()}"
    if proposal:
        from .dialogue import message
        items = json.loads(proposal.read_bytes())["milestones"]
        body = (message(sha, items, task.load(), detail) +
                f"\n\n[Progress]({url}/progress.md) · [Full proposal]({url}/proposal.json)")
        if recovered:
            body += " · Recovered without a new model call."
    else:
        body = f"Planning blocked. {detail}. Inspect the run before considering another call."
    budget = f"{stats['remaining']} of {stats['limit']} calls remaining" if proposal else summary(stats)
    api(f"/issues/{pid}/comments", "POST",
        body=body + f"\n\n{budget} - [Run](https://github.com/{repo}/actions/runs/{run})")
    if not proposal:
        raise ValueError(f"No acceptable proposal. {detail}")
    return {}


if __name__ == "__main__":
    env = os.environ
    with tempfile.TemporaryDirectory() as tmp:
        outputs = process(GitHub(env["GITHUB_REPOSITORY"], env["GH_TOKEN"]), Path(tmp),
                          env, sys.argv[1], int(time.time()))
        with open(env["GITHUB_OUTPUT"], "a") as stream:
            for key, value in outputs.items():
                print(f"{key}={value}", file=stream)
