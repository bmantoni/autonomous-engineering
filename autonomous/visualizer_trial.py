"""One owner dispatch for the reviewed local portion of visualizer #39."""
import json
import os
import subprocess
import sys
import time

from examples.visualizer_check import CHECKS, storyboard
from examples.visualizer_policy import REPO, REVIEW, TARGET
from . import autonomy_pool as pool
from .controller import require
from .handoffs import recover, select
from .intake import GitHub
from .publication import _publish_authenticated
from .scoped_worker import _prepare, candidate, digest, snapshot
from .verification import binding, evaluate, validate_handoff


def sandbox(harness, payload):
    cmd = ["docker", "run", "--rm", "-i", "--pull=never", "--network=none",
           "--read-only", "--user=65534:65534", "--cap-drop=ALL",
           "--security-opt=no-new-privileges", "--pids-limit=128", "--memory=1g",
           "--cpus=2", "--tmpfs", "/tmp:rw,nosuid,nodev,noexec,size=128m",
           "preview:local", "python", "-I", "-B", "-c", harness]
    return subprocess.run(cmd, input=json.dumps(payload).encode(), stdout=subprocess.PIPE,
                          timeout=120, check=True).stdout


def inspect_task(api, head, stage):
    state, items = recover(api, CHECKS, head, 40)
    history = state.get("handoffs", [])
    require((history[0]["parent"] if history else head) == REVIEW
            and state["plan_review"]["comment"] == 7731398097
            and state["plan_review"]["through"] == 3
            and len(history) == stage - 1 and select(state, items, CHECKS) == CHECKS[stage-1],
            "Unexpected draft or milestone")
    return state


def preflight(api, env, now, runner):
    state = inspect_task(api, REVIEW, 1)
    limit, expires = pool.allowance(env["AUTONOMY_BUDGET"], now)
    ref = api("/git/ref/heads/" + pool.BRANCH)
    rows = (pool._read(api, REPO, ref["object"]["sha"], pool.PATH)["reservations"]
            if ref else pool._legacy(api, REPO))
    pool._check(rows)
    stats = pool.usage(rows, expires, limit)
    print(pool.summary(stats))
    require(stats["remaining"] >= 3 and all(
        (r["expires"] != expires or "legacy" in r or r["limit"] == limit)
        and not (r["purpose"] == "execution" and r["issue"] == 39) for r in rows),
        "Need three free slots and no prior issue 39 worker reservations")
    files = snapshot(api, CHECKS[1].policy, REVIEW)
    board = json.dumps(storyboard(files))
    for check in CHECKS:
        target = check.policy.output
        request = dict(scope=dict(issue=39, proposal=check.policy.proposal,
                                  milestone=check.policy.milestone), output=target, files=files)
        raw = json.dumps(dict(summary="Offline fixture", path=target, content=board if target else None))
        report = evaluate(check, request, candidate(request, raw), runner)
        require(report["outcome"] == "PASSED", "Preflight failed for " + check.name)
        print("Fixture passed", check.name, check.expected)
        if target:
            files[TARGET] = board
    print("Reviewed revision", state["revision"], "No worker reserved.")


def output(name, value):
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as stream:
        print(name + "=" + value, file=stream)


def authorize(env, action, stage):
    require(env["GITHUB_REPOSITORY"] == REPO and env["GITHUB_EVENT_NAME"] == "workflow_dispatch"
            and env["GITHUB_REF"] == "refs/heads/main" and env["GITHUB_RUN_ATTEMPT"] == "1"
            and env["GITHUB_ACTOR"] == env["GITHUB_TRIGGERING_ACTOR"] == "bmantoni"
            and env["MODE"] in ("preflight", "execute")
            and ((action == "preflight" and stage == 0) or
                 (action in ("claim", "verify", "publish") and env["MODE"] == "execute"
                  and 1 <= stage <= 3)), "Unexpected dispatch")


def main(action, env):
    stage = int(env["VISUALIZER_STAGE"])
    authorize(env, action, stage)
    if action != "verify":
        api = GitHub(REPO, env["GH_TOKEN"])
    if action == "preflight":
        return preflight(api, env, int(time.time()), sandbox)
    check = CHECKS[stage-1]
    if action == "claim":
        head = env["PARENT"]
        state = inspect_task(api, head, stage)
        require(all(h["run"] == int(env["GITHUB_RUN_ID"]) and h.get("stage") == h["milestone"]
                    for h in state.get("handoffs", [])), "Different dispatch")
        packet = _prepare(api, env, check.policy, state, head, time.time)
        output("packet", json.dumps(packet, separators=(",", ":")))
        output("deadline", str(packet["scope"]["expires"]))
        print(pool.summary(packet["usage"]))
        return
    packet = json.loads(env["PACKET"])
    row = packet["scope"]
    require(row["run"] == int(env["GITHUB_RUN_ID"]) and row["stage"] == stage,
            "Mismatched worker job")
    handoff = candidate(packet, env["ANSWER"])
    if action == "verify":
        report = evaluate(check, packet, handoff, sandbox)
        output("report", json.dumps(report))
        print(check.name, report["outcome"])
        return
    # Only the dedicated verifier job supplies REPORT via needs, never a dispatch input.
    report = json.loads(env["REPORT"])
    validate_handoff(check, packet, handoff)
    require(report["outcome"] in ("PASSED", "FAILED", "CHECK_ERROR") and
            digest(report) == digest(dict(binding(check, packet, handoff), outcome=report["outcome"])),
            "Wrong verifier output")
    result = _publish_authenticated(api, check, packet, handoff, report, CHECKS)
    print(result)
    require(result["outcome"] == "PASSED", "Worker stopped at failed verification")
    output("head", result["commit"])
    if stage == 3:
        state, items = recover(api, CHECKS, result["commit"], 40)
        require(state["status"] == "WAITING_FOR_INPUT" and select(state, items, CHECKS) is None,
                "Expected owner gate")
        print("Stopped before milestone four. Owner review required.")


if __name__ == "__main__":
    main(sys.argv[1], os.environ)
