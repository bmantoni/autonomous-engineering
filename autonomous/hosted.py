"""Reusable owner dispatch. Read policy data from the caller's trusted main commit."""
from dataclasses import dataclass, replace
from pathlib import Path
import re
import json
import os
import subprocess
import sys
import time

from . import autonomy_pool as pool
from .controller import require, number, text
from .handoffs import recover, select
from .intake import GitHub
from .publication import _publish_authenticated
from .scoped_worker import Policy, _json, _prepare, candidate, digest, snapshot
from .verification import Check, binding, evaluate, validate_handoff


@dataclass(frozen=True)
class Deployment:
    review: str
    pr: int
    comment: int
    checks: tuple
    fixtures: tuple
    guidance: tuple


def load_policy(root, repo):
    # No imports or shell evaluation of project code in claim or publication.
    require(not root.is_symlink(), "Unexpected policy directory")

    def read(name):
        require(re.fullmatch("[a-zA-Z0-9_-]+[.][a-zA-Z0-9]+", name), "Invalid policy filename")
        path = root / name
        require(path.resolve().parent == root.resolve() and not path.is_symlink()
                and path.stat().st_size <= 48000, "Invalid policy file")
        return path.read_text(encoding="utf-8")

    config = _json(read("policy.json"))
    stages = config["stages"]
    require(config["repository"] == repo and re.fullmatch("[a-f0-9]{40}", config["review"])
            and type(stages) is list and 1 <= len(stages) <= 16, "Invalid deployment")
    inputs = tuple(config["inputs"])
    checks, fixtures, guidance = [], [], []
    for n, item in enumerate(stages, 1):
        name, target = item["name"], item.get("output")
        require(re.fullmatch("[a-zA-Z0-9_-]+", name) and type(item["expected"]) is dict,
                "Invalid check")
        policy = Policy(repo, config["issue"], config["proposal"], n, inputs,
                        tuple(config.get("metadata", [])), target)
        checks.append(Check(policy, name, read(name + ".py"), item["expected"]))
        hints = item.get("guidance", "")
        require(type(hints) is str and len(hints) <= 2000, "Invalid project guidance")
        guidance.append(hints)
        fixtures.append(read(item["fixture"]) if target else None)
        if target:
            inputs += (target,)
    return Deployment(config["review"], number(config["pr"]), number(config["comment"]),
                      tuple(checks), tuple(fixtures), tuple(guidance))


def sandbox(harness, payload):
    cmd = ["docker", "run", "--rm", "-i", "--pull=never", "--network=none",
           "--read-only", "--user=65534:65534", "--cap-drop=ALL",
           "--security-opt=no-new-privileges", "--pids-limit=128", "--memory=1g",
           "--cpus=2", "--tmpfs", "/tmp:rw,nosuid,nodev,noexec,size=128m",
           "engineering-check:local", "python", "-I", "-B", "-c", harness]
    return subprocess.run(cmd, input=json.dumps(payload).encode(), stdout=subprocess.PIPE,
                          timeout=120, check=True).stdout


def inspect_task(api, head, stage, deployment):
    state, items = recover(api, deployment.checks, head, deployment.pr)
    history = state.get("handoffs", [])
    require((history[0]["parent"] if history else head) == deployment.review
            and state["plan_review"]["comment"] == deployment.comment
            and state["plan_review"]["through"] == len(deployment.checks)
            and len(history) == stage - 1 and select(state, items, deployment.checks) == deployment.checks[stage-1],
            "Unexpected draft or milestone")
    return state, items[stage-1]


def preflight(api, env, now, runner, deployment):
    state, _ = inspect_task(api, deployment.review, 1, deployment)
    first = deployment.checks[0].policy
    repo = first.repository
    limit, expires = pool.allowance(env["AUTONOMY_BUDGET"], now)
    ref = api("/git/ref/heads/" + pool.BRANCH)
    rows = (pool._read(api, repo, ref["object"]["sha"], pool.PATH)["reservations"]
            if ref else pool._legacy(api, repo))
    pool._check(rows)
    stats = pool.usage(rows, expires, limit)
    print(pool.summary(stats))
    require(stats["remaining"] >= len(deployment.checks) and all(
        (r["expires"] != expires or "legacy" in r or r["limit"] == limit)
        and not (r["purpose"] == "execution" and r["issue"] == first.issue) for r in rows),
        "Insufficient slots or prior worker reservation")
    files = snapshot(api, replace(first, output=None), deployment.review)
    for check, fixture in zip(deployment.checks, deployment.fixtures):
        target = check.policy.output
        if target:
            # Check each destination against the reviewed tree before spending.
            snapshot(api, replace(first, output=target), deployment.review)
        request = dict(scope=dict(issue=first.issue, proposal=check.policy.proposal,
                                  milestone=check.policy.milestone), output=target, files=files)
        raw = json.dumps(dict(summary="Offline fixture", path=target, content=fixture))
        report = evaluate(check, request, candidate(request, raw), runner)
        require(report["outcome"] == "PASSED", "Preflight failed for " + check.name)
        print("Fixture passed", check.name, check.expected)
        if target:
            files[target] = fixture
    print("Reviewed revision", state["revision"], "No worker reserved.")


def output(name, value):
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as stream:
        print(name + "=" + value, file=stream)


def authorize(env, action, stage, count):
    require(env["GITHUB_EVENT_NAME"] == "workflow_dispatch"
            and env["GITHUB_REF"] == "refs/heads/main" and env["GITHUB_RUN_ATTEMPT"] == "1"
            and env["GITHUB_ACTOR"] == env["GITHUB_TRIGGERING_ACTOR"] == env["GITHUB_REPOSITORY"].split("/")[0]
            and env["MODE"] in ("preflight", "execute")
            and ((action == "preflight" and stage == 0) or
                 (action in ("claim", "verify", "publish") and env["MODE"] == "execute"
                  and 1 <= stage <= count)), "Unexpected dispatch")


def main(action, env):
    stage = int(env["ENGINEERING_STAGE"])
    repo = env["GITHUB_REPOSITORY"]
    deployment = load_policy(Path("project/.engineering"), repo)
    authorize(env, action, stage, len(deployment.checks))
    if action != "verify":
        api = GitHub(repo, env["GH_TOKEN"])
    if action == "preflight":
        return preflight(api, env, int(time.time()), sandbox, deployment)
    check = deployment.checks[stage-1]
    if action == "claim":
        head = env["PARENT"]
        state, item = inspect_task(api, head, stage, deployment)
        require(all(h["run"] == int(env["GITHUB_RUN_ID"]) and h.get("stage") == h["milestone"]
                    for h in state.get("handoffs", [])), "Different dispatch")
        packet = _prepare(api, env, check.policy, state, head, time.time)
        packet.update(approved_milestone=item, guidance=deployment.guidance[stage-1])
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
    result = _publish_authenticated(api, check, packet, handoff, report, deployment.checks)
    print(result)
    require(result["outcome"] == "PASSED", "Worker stopped at failed verification")
    output("head", result["commit"])
    if stage == len(deployment.checks):
        state, items = recover(api, deployment.checks, result["commit"], deployment.pr)
        require(state["status"] in ("WAITING_FOR_INPUT", "READY_FOR_REVIEW") and select(state, items, deployment.checks) is None,
                "Expected owner gate")
        print("Approved scope complete. Owner review required.")


if __name__ == "__main__":
    main(sys.argv[1], os.environ)
