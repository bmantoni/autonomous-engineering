"""Independent checks on the reviewed task tree. No model or publication credentials."""
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import threading
import uuid

from .controller import fields, require, text
from .implementation import candidate, output
from .planning_context import PRIVATE, SECRET, safe_path
from .scoped_worker import _json, digest
from .worker import IMAGE


def validate(policy, request):
    """Require exactly one reviewed policy. Old approvals keep exact targets."""
    from .path_policy import allowed, exclusions
    mode = "protected" if "protected" in policy else "editable"
    fields(policy, mode, "checks", *(k for k in ("wheels", "accept_history", "test_context") if k in policy))
    prior = policy.get("accept_history", [])
    require(type(prior) is list and len(prior) <= 16 and all(
        re.fullmatch("[0-9a-f]{40}", sha) for sha in prior), "Invalid historical revision")
    validate_wheels(policy.get("wheels", []))
    paths, checks = policy[mode], policy["checks"]
    item = request["milestone"]
    if mode == "protected":
        exclusions(paths)
        require(all(allowed(p, paths) for p in request["targets"]), "Protected target")
    else:
        require(type(paths) is list and 1 <= len(paths) <= 100 and all(safe_path(p) for p in paths)
                and len(set(paths)) == len(paths) and set(request["targets"]) <= set(paths),
                "Scope exceeds project policy")
    if "path_policy" in item:
        require(mode == "protected" and item["path_policy"] == digest(paths)
                and request.get("protected") == paths, "Protected path policy changed")
    else:
        require("protected" not in request, "Missing flexible approval")
    require("test" in request["milestone"]["capabilities"], "Independent tests require approval")
    require(type(checks) is list and 1 <= len(checks) <= 4 and not SECRET.search(json.dumps(policy)),
            "Invalid verification policy")
    if "test_context" in policy:
        require(text(policy["test_context"]).isprintable() and len(policy["test_context"]) <= 600,
                "Invalid test context")
    require(sum("profile" in c for c in checks) <= 1, "Only one extended check allowed")
    names = set()
    for check in checks:
        fields(check, "name", "python", "stdout", *(["profile"] if "profile" in check else []))
        if "profile" in check:
            require(check["profile"] == "extended", "Unknown verification profile")
        name = check["name"]
        require(re.fullmatch("[A-Za-z0-9_-]{1,60}", name) and name not in names
                and len(text(check["python"]).encode()) <= 8192 and "\0" not in check["python"]
                and len(text(check["stdout"]).encode()) <= 4096, "Invalid trusted check")
        names.add(name)


def sensitive(name, data):
    """Distinguish Python references and fixed dummy values from credential literals."""
    if PRIVATE.search(name):
        return True
    source = data.decode("utf-8", errors="replace")
    for match in SECRET.finditer(source):
        value = match.group()
        suffix = source[match.end():match.end()+1]
        if name.endswith(".py") and suffix.startswith("(") and re.fullmatch(
                r"(?:token|secret)\s*=\s*(?:[a-z_]\w*\.)+[a-z_]\w*", value, re.I):
            continue
        if re.fullmatch(r"""(?:token|secret)\s*=\s*["']test-(?:token|secret)""", value, re.I
                        ) and suffix.startswith(("'", '"')):
            continue
        return True
    return False


def materialize(source, head, project, *, staged=False):
    """Copy only tracked regular blobs. Abort on filters, links or checkout drift."""
    def git(*args):
        return subprocess.check_output(["git", "-C", source, *args])

    require(re.fullmatch("[a-f0-9]{40}", head) and git("rev-parse", "HEAD").decode().strip() == head,
            "Unexpected task checkout")
    revision = git("write-tree").decode().strip() if staged else head
    project.mkdir()
    for row in filter(None, git("ls-tree", "-rz", revision).split(b"\0")):
        meta, raw = row.split(b"\t", 1)
        mode, kind, sha = meta.split()
        name = raw.decode()
        src = source / name
        require(kind == b"blob" and mode in (b"100644", b"100755")
                and not name.startswith("/") and "\\" not in name
                and not any(p.casefold() in (".", "..", ".git") for p in name.split("/"))
                and not Path(name).drive and ":" not in name
                and (staged or (src.is_file() and src.resolve() == source.resolve() / name)),
                "Unsupported task tree entry")
        data = git("cat-file", "blob", sha.decode()) if staged else src.read_bytes()
        require(not sensitive(name, data), "Sensitive file in task tree")
        require(hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest() == sha.decode(),
                "Task checkout bytes differ from Git")
        dest = project / name
        dest.parent.mkdir(parents=True, exist_ok=True)
        with dest.open("xb") as stream:
            stream.write(data)
        dest.chmod(0o755 if mode == b"100755" else 0o644)


def validate_wheels(wheels):
    require(type(wheels) is list and len(wheels) <= 16 and all(
        re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9_.-]{0,79}==[0-9][a-zA-Z0-9.]{0,39} --hash=sha256:[a-f0-9]{64}", w)
        for w in wheels), "Expected pinned binary wheels with SHA-256 hashes")


def build_image(wheels):
    """Build from stdin with no repository context, credentials or candidate code."""
    validate_wheels(wheels)
    if not wheels:
        return IMAGE
    image = "ae-tests-" + uuid.uuid4().hex
    requirements = r"\n".join(wheels)
    dockerfile = (f"FROM {IMAGE}\n"
                  f"RUN printf '%b\\n' '{requirements}' > /tmp/requirements.txt && python -m pip --isolated install "
                  "--disable-pip-version-check --no-cache-dir --only-binary=:all: "
                  "--require-hashes --no-deps -r /tmp/requirements.txt\n")
    subprocess.run(["docker", "build", "--tag", image, "-"], input=dockerfile.encode(),
                   timeout=180, check=True)
    return image


def diagnostic_lines(raw):
    """Only bounded test identifiers and enumerated failure kinds can cross isolation."""
    result = []
    for line in raw.splitlines():
        if re.fullmatch(rb"AE_TEST (failure|error|skip|missing|empty|timeout|import|unexpected_success) "
                        rb"[A-Za-z_]\w{0,62}(?:\.[A-Za-z_]\w{0,99}){0,4}"
                        rb"(?: (?:PermissionError|FileNotFoundError|CalledProcessError|TimeoutExpired|"
                        rb"AssertionError|ImportError|ValueError|TypeError|KeyError|AttributeError|"
                        rb"RuntimeError|OSError|Other)(?: L[1-9][0-9]{0,5})?)?", line) and len(line) <= 200:
            result.append(line[8:].decode("ascii"))
            if len(result) == 5:
                break
    return result


def isolated(project, check, image=IMAGE):
    """Compare bounded bytes outside the container. Never log program output."""
    name = "ae-verify-" + uuid.uuid4().hex
    extended = check.get("profile") == "extended"
    memory, scratch, cpus, pids, seconds = ((2048, 512, 2, 128, 240) if extended
                                           else (256, 96, 1, 32, 60))
    cmd = ["docker", "run", "--name", name, "--pull=never", "--rm", "--network=none",
           "--read-only", "--cap-drop=ALL", "--security-opt=no-new-privileges",
           "--user=65534:65534", f"--memory={memory}m", f"--cpus={cpus}", f"--pids-limit={pids}",
           "--log-driver=none", "--mount", f"type=bind,src={project.resolve()},dst=/work,readonly",
           f"--tmpfs=/tmp:rw,noexec,nosuid,nodev,size={scratch}m,mode=1777",
           "--workdir=/work", image, "python", "-I", "-B", "-c",
           "import sys\nsys.path.insert(0, '/work')\n" + check["python"]]
    with subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL) as proc:
        timer = threading.Timer(seconds, proc.kill)
        timer.start()
        try:
            raw = proc.stdout.read(4097)
            if len(raw) > 4096:
                proc.kill()
            code = proc.wait()
        finally:
            timer.cancel()
            timer.join()
        if code < 0:
            subprocess.run(["docker", "rm", "-f", name], timeout=10, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL)
            return "excess-output" if len(raw) > 4096 else "timeout"
        if code in (125, 126, 127):
            return "unavailable"
        if code == 137:
            return "killed"
        if code != 0:
            details = diagnostic_lines(raw)
            return dict(status="nonzero-exit", diagnostics=details) if details else "nonzero-exit"
        return "passed" if raw == check["stdout"].encode() else "mismatch"


def rebuild(project, policy, request, raw, handoff):
    validate(policy, request)
    response, files, diff = candidate(project, request, raw)
    require(handoff["status"] == "UNVERIFIED" and digest(request) == handoff["request_sha256"]
            and handoff["scope"] == request["scope"] and handoff["ledger"] == request["ledger"]
            and handoff["paths"] == sorted(files) and handoff["diff"] == diff
            and (request["check"] != "none" or handoff["blockers"] == response["blockers"])
            and handoff["summary"] == response["summary"], "Worker handoff changed")
    blocked = bool(response["blockers"] or handoff["blockers"] or not files)
    return files, blocked


def receipt(policy, request, handoff, files, blocked, statuses):
    checks = []
    for spec, result in zip(policy["checks"], statuses):
        row = dict(name=spec["name"], status=result)
        if isinstance(result, dict):
            fields(result, "status", "diagnostics")
            details = result["diagnostics"]
            require(result["status"] == "nonzero-exit" and type(details) is list and 1 <= len(details) <= 5
                    and all(type(d) is str and d.isascii() and d.isprintable()
                            and diagnostic_lines(("AE_TEST " + d).encode()) == [d] for d in details),
                    "Invalid test diagnostics")
            row.update(result)
        checks.append(row)
    require(len(statuses) == len(policy["checks"]), "Missing check results")
    statuses = [c["status"] for c in checks]
    require(all(
        s in ("passed", "mismatch", "nonzero-exit", "killed", "excess-output", "timeout", "unavailable")
        for s in statuses), "Invalid check results")
    outcome = "PASSED"
    if "timeout" in statuses or "unavailable" in statuses:
        outcome = "CHECK_ERROR"
    elif blocked or any(s != "passed" for s in statuses):
        outcome = "FAILED"
    return dict(outcome=outcome, request=digest(request), policy=digest(policy), handoff=digest(handoff),
                files={p: hashlib.sha256(v.encode()).hexdigest() for p, v in files.items()},
                blocked=blocked, blockers=handoff.get("blockers", []), image=IMAGE, checks=checks)


def verify(project, policy, request, raw, handoff, runner=isolated):
    files, blocked = rebuild(project, policy, request, raw, handoff)
    for name, content in files.items():
        target = project / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content.encode())
    if runner is isolated and policy.get("wheels"):
        try:
            image = build_image(policy["wheels"])
        except (OSError, subprocess.SubprocessError):
            return receipt(policy, request, handoff, files, blocked, ["unavailable"] * len(policy["checks"]))
        runner = lambda root, spec: isolated(root, spec, image)
    statuses = []
    for check in policy["checks"]:
        try:
            statuses.append(runner(project, check))
        except (OSError, subprocess.SubprocessError):
            statuses.append("unavailable")
    return receipt(policy, request, handoff, files, blocked, statuses)


if __name__ == "__main__":
    request = _json(os.environ["REQUEST"])
    project = Path("../candidate")
    materialize(Path("../source"), request["scope"]["head"], project)
    output("report", verify(project, _json(os.environ["POLICY"]), request, os.environ["ANSWER"],
                            _json(os.environ["HANDOFF"])))
