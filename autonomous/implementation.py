"""One reviewed multi-file proposal. No branch writes or acceptance decisions."""
from dataclasses import dataclass
import difflib
import hashlib
import json
import os
import re
from pathlib import Path
import subprocess
import sys
import time
import uuid

from .controller import fields, identity, number, require, text
from .execution_pool import reserve
from .intake import GitHub
from .planning_context import SECRET, prepare, read_blob, safe_path, usable
from .scoped_worker import _json, approval_context, digest, live, reviewed_plan
from .worker import IMAGE

FILE_LIMIT = 128 * 1024
ANSWER_LIMIT = 48000
DIFF_LIMIT = 64000


@dataclass(frozen=True)
class Review:
    repository: str
    issue: int
    proposal: str
    milestone: int = 1


def targets(api, head, paths, *, originals=None):
    tree = api(f"/git/trees/{head}?recursive=1")
    require(tree["truncated"] is False, "Incomplete task tree")
    entries = {item["path"].casefold(): item for item in tree["tree"]}
    require(len(entries) == len(tree["tree"]), "Ambiguous tree")
    result = {}
    for path in paths:
        require(safe_path(path) and not any(part.endswith(".") for part in path.split("/")),
                "Unsafe target")
        for parent in Path(path).parents:
            key = parent.as_posix()
            entry = entries.get(key.casefold())
            require(entry is None or (entry["path"] == key and entry["type"] == "tree"),
                    "Unsafe parent")
        entry = entries.get(path.casefold())
        if entry is not None:
            require(entry["path"] == path and entry["type"] == "blob" and entry["mode"] == "100644"
                    and 0 < entry["size"] <= FILE_LIMIT, "Unsupported edit target")
            data = read_blob(api, entry)
            if originals is not None:
                originals[path] = data
        result[path] = entry["sha"] if entry else None
    names = [name.casefold() for name in paths]
    require(len(set(names)) == len(names) and not any(a.startswith(b + "/") for a in names for b in names),
            "Conflicting targets")
    return result


REQUEST_LIMIT = 54000


def add_prior_guidance(request, history):
    """Fit the newest distinct notes after all required inputs, including current advice."""
    seen = {request.get("retry_guidance")}
    notes = []
    for entry in reversed(history):
        if entry["guidance"] in seen:
            continue
        candidate = [*notes, entry]
        if len(json.dumps(dict(request, prior_guidance=candidate))) > REQUEST_LIMIT:
            break  # Don't carry older advice past a potentially superseding note.
        notes = candidate
        seen.add(entry["guidance"])
    if notes:
        request["prior_guidance"] = notes


def claim(api, env, head, proposal, pr, issue, check, clock=time.time, *, preflight=None):
    """Reauthenticate the current task head before reserving exactly one attempt."""
    repo, issue = identity(env["GITHUB_REPOSITORY"], issue)
    require(re.fullmatch("[a-f0-9]{40}", proposal), "Invalid proposal revision")
    policy = Review(repo, issue, proposal)
    context = {}
    guidance = []
    repair = None
    if env["GITHUB_EVENT_NAME"] == "issue_comment":
        from .progression import authorize_run, recover, select
        require(env.get("PUBLISH") == "true" and check == "none", "Expected verified execution")
        head = api(f"/git/ref/heads/task/issue-{issue}")["object"]["sha"]
        failures = {}
        state, items, accepted = recover(api, policy, head, number(pr), env["GITHUB_SHA"],
                                         failures=failures, guidance=guidance)
        repair = authorize_run(api, env, state, head, items, accepted)
        require(state["status"] != "BLOCKED" or (repair and repair.get("recovery_of")),
                "Explicit owner recovery required")
        if repair:
            n = state["plan_review"]["through"]
        else:
            n = select(state, items)
        if n is None:
            return None
        env = dict(env, ENGINEERING_STAGE=str(n))
        context = dict(number=n, accepted=accepted, prior_failed_checks=failures.get(n, []),
                       owner_answers=[d["reply"] for d in state.get("dialogue", []) if d["answers"]],
                       remaining=[i["title"] for i in items[n:state["plan_review"]["through"]]])
    else:
        require(env["GITHUB_EVENT_NAME"] == "workflow_dispatch" and check in ("none", "python-unittest"),
                "Expected manual dispatch with a known check")
        state, items = reviewed_plan(api, policy, head, number(pr))
        n = 1
    context.update(approval_context(api, state, items))
    from .manual_review import implementation_item
    item = repair or implementation_item(state, items[n-1])
    if (guidance and state["activity"] == "dialogue" and not repair
            and guidance[-1]["comment"] == state["dialogue"][-1]["comment"]):
        context["retry_guidance"] = guidance.pop()["guidance"]
    caps = set(item.get("capabilities", []))
    require("edit" in caps and caps <= {"inspect", "edit", "test"}
            and (check == "none" or "test" in caps), "Missing approved capabilities")
    request = dict(requirements=state["requirements"], milestone=item, check=check,
                   targets=targets(api, head, item["scope"]), **context)
    if preflight:
        preflight(request)
    if "path_policy" in item:
        require("protected" in request and digest(request["protected"]) == item["path_policy"],
                "Flexible execution requires trusted preflight")
    if not repair and not item.get("manual"):
        add_prior_guidance(request, guidance)
    require(len(json.dumps(request)) <= REQUEST_LIMIT and not SECRET.search(json.dumps(request)),
            "Unsafe or oversized request")
    if item.get("manual"):
        from .manual_review import proposal
        manual_answer = proposal(api, head, request)
    if env["GITHUB_EVENT_NAME"] == "issue_comment":
        require(authorize_run(api, env, state, head, items, accepted) == repair,
                "Review changed")
    receipt = reserve(api, env, state, head, n, clock(), repair=item.get("repair"),
                      cycle=item.get("cycle"), interrupted=item.get("interrupted"), manual=item.get("manual"))
    live(api, state, head)
    require(clock() + 480 <= receipt["reservation"]["expires"], "Insufficient time for worker")
    if item.get("manual"):
        request["manual_answer"] = manual_answer
    return dict(request, scope=receipt["reservation"], ledger=receipt["ledger"])


def difference(path, original, updated):
    lines = difflib.unified_diff(original.splitlines(True), updated.splitlines(True),
                                 "a/" + path if original else "/dev/null", "b/" + path)
    return "".join(line if line.endswith("\n") else line + "\n\\ No newline at end of file\n"
                   for line in lines)


class RejectedEdit(ValueError):
    """Only fixed check identifiers cross the read-only job boundary."""

    def __init__(self, code):
        self.code = code
        super().__init__("Invalid or unapproved edit" if code == "scope" else code)


def changes(project, request, edits):
    """Compute the diff ourselves. Never apply an agent-provided patch or command."""
    require(type(edits) is list and len(edits) <= 24, "Too many edits")
    from .path_policy import allowed
    flexible = "path_policy" in request.get("milestone", {})
    if flexible:
        from .path_policy import exclusions
        require(digest(exclusions(request.get("protected"))) == request["milestone"]["path_policy"],
                "Protected paths changed")
    originals, updated = {}, {}
    for edit in edits:
        fields(edit, "path", "before", "after")
        path, before, after = edit["path"], edit["before"], edit["after"]
        authorized = allowed(path, request["protected"]) if flexible else safe_path(path) and path in request["targets"]
        if not authorized:
            raise RejectedEdit("scope")
        require(type(before) is str and type(after) is str and before != after, "Invalid edit")
        if path not in originals:
            target = project / path
            require(not target.is_symlink() and target.resolve() == project.resolve() / path,
                    "Redirected target")
            sha = request["targets"].get(path)
            discovered = path not in request["targets"]
            missing = not target.exists() if discovered else sha is None
            if missing:
                require(not target.exists(), "Target already exists")
                original = ""
            else:
                require(target.is_file() and target.stat().st_size <= FILE_LIMIT, "Missing target")
                data = target.read_bytes()
                # Discovered originals come from the pinned checkout. Publication
                # independently reconstructs them from verified Git blobs.
                require(usable(data) and (discovered or
                        hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest() == sha),
                        "Wrong source blob")
                original = data.decode()
            originals[path] = updated[path] = original
        current = updated[path]
        unique = before and before in current and current.find(before) == current.rfind(before)
        if not unique and (before or current):
            raise RejectedEdit("anchor")
        replacement = current.replace(before, after, 1)
        if len(replacement.encode()) > FILE_LIMIT:
            raise RejectedEdit("size")
        if SECRET.search(replacement):
            raise RejectedEdit("credential")
        require(usable(replacement.encode()), "Unsafe change")
        updated[path] = replacement
    require(all(updated[p] != originals[p] for p in updated), "Empty change")
    diff = "".join(difference(p, originals[p], updated[p]) for p in sorted(updated))
    if len(diff.encode()) > DIFF_LIMIT:
        raise RejectedEdit("size")
    return updated, diff


def isolated(project):
    """Run a fixed test entry point with no host credentials or writable mount."""
    harness = ("import sys, unittest\nsys.path.insert(0, '.')\n"
               "suite = unittest.defaultTestLoader.discover('tests')\n"
               "result = unittest.TextTestRunner().run(suite)\n"
               "sys.exit(0 if result.wasSuccessful() and result.testsRun > len(result.skipped) else 1)")
    name = "ae-check-" + uuid.uuid4().hex
    cmd = ["docker", "run", "--name", name, "--pull=never", "--rm", "--network=none",
           "--read-only", "--cap-drop=ALL", "--security-opt=no-new-privileges",
           "--user=65534:65534", "--memory=256m", "--cpus=1", "--pids-limit=32",
           "--log-driver=none", "--mount", f"type=bind,src={project.resolve()},dst=/work,readonly",
           "--workdir=/work", IMAGE, "python", "-I", "-B", "-c", harness]
    try:
        result = subprocess.run(cmd, timeout=60, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        return dict(status="passed" if result.returncode == 0 else "failed", exit_code=result.returncode)
    except subprocess.TimeoutExpired:
        subprocess.run(["docker", "rm", "-f", name], timeout=10, stdout=subprocess.DEVNULL,
                       stderr=subprocess.DEVNULL)
        return dict(status="timeout", exit_code=None)


def candidate(project, request, raw):
    if len(raw.encode()) > ANSWER_LIMIT:
        raise RejectedEdit("size")
    require(not raw.startswith("\ufeff"), "Invalid response encoding")
    response = _json(raw)
    fields(response, "summary", "edits", "blockers", *(["next_step"] if "next_step" in response else []))
    blockers = response["blockers"]
    require(type(blockers) is list and len(blockers) <= 4 and
            all(text(s).isprintable() and len(s) <= 400 for s in [response["summary"], *blockers]), "Unsafe handoff")
    if SECRET.search(json.dumps(response)):
        raise RejectedEdit("credential")
    updated, diff = changes(project, request, response["edits"])
    require(updated or blockers, "Missing changes or blocker")
    return response, updated, diff


def handoff(project, request, raw, check_runner=isolated):
    """Use a fresh prepared workspace. Results remain untrusted even if checks pass."""
    response, updated, diff = candidate(project, request, raw)
    blockers = response["blockers"]
    checks = []
    if updated and request["check"] == "python-unittest":
        for path, content in updated.items():
            target = project / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content.encode())
        try:
            result = check_runner(project)
        except (OSError, subprocess.SubprocessError):
            result = dict(status="unavailable", exit_code=None)
        checks.append(dict(name=request["check"], **result))
        if result["status"] != "passed":
            blockers = blockers + ["Worker check " + result["status"]]
    return dict(status="UNVERIFIED", request_sha256=digest(request), scope=request["scope"],
                ledger=request["ledger"], summary=response["summary"], blockers=blockers,
                checks=checks, diff=diff, paths=sorted(updated))


def output(key, data):
    value = json.dumps(data, separators=(",", ":"), allow_nan=False,
                       ensure_ascii=key not in ("payload", "revision"))
    require(len(value.encode()) <= 120000, "Output exceeds worker transport limit")
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as stream:
        print(f"{key}={value}", file=stream)


def main(mode, env):
    if mode == "image":
        subprocess.run(["docker", "pull", IMAGE], timeout=90, check=True)
        return
    if mode == "claim":
        repo = env["GITHUB_REPOSITORY"]
        api = GitHub(repo, env["GH_TOKEN"])

        def preflight(request):
            if env.get("PUBLISH") == "true":
                from .verified_publication import load_policy
                policy = load_policy(api, env["GITHUB_SHA"], request)
                if "test_context" in policy:
                    request["test_context"] = policy["test_context"]
                output("policy", policy)

        request = claim(api, env, env["HEAD_SHA"], env["PROPOSAL"],
                        int(env["PR"]), int(env["ISSUE"]), env["CHECK"], preflight=preflight)
        if request is not None:
            if "manual_answer" in request:
                output("manual_answer", request.pop("manual_answer"))
            output("request", request)
            with open(env["GITHUB_OUTPUT"], "a", encoding="utf-8") as stream:
                print("head=" + request["scope"]["head"], file=stream)
        return
    require(mode in ("workspace", "handoff"), "Unknown operation")
    request = _json(env["REQUEST"])
    project = Path("../project")
    prepare(Path("../source"), request["scope"]["head"], project)
    if mode == "workspace":
        require(time.time() + 480 <= request["scope"]["expires"], "Worker window expired")
    else:
        try:
            output("handoff", handoff(project, request, env["ANSWER"]))
        except RejectedEdit as exc:
            output("rejection", exc.code)
            raise


if __name__ == "__main__":
    main(sys.argv[1], os.environ)
