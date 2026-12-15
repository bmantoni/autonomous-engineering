"""Trusted verifier. Only a controller-selected harness runs in the container."""
import hashlib
import hmac
import json
import subprocess
from dataclasses import asdict, dataclass

from .controller import require
from .scoped_worker import Policy, candidate, digest, _json
from .worker import IMAGE


@dataclass(frozen=True)
class Check:
    policy: Policy
    name: str
    harness: str
    expected: dict


def isolated(harness, payload):
    cmd = ["docker", "run", "--pull=never", "--rm", "-i", "--network=none",
           "--read-only", "--cap-drop=ALL", "--security-opt=no-new-privileges",
           "--user=65534:65534", "--pids-limit=32", "--memory=128m", "--cpus=1",
           IMAGE, "python", "-I", "-S", "-B", "-c", harness]
    return subprocess.run(cmd, input=json.dumps(payload).encode(), stdout=subprocess.PIPE,
                          stderr=subprocess.DEVNULL, timeout=90, check=True).stdout


def validate_handoff(check, request, handoff):
    policy = check.policy
    row = request["scope"]
    require((row["issue"], row["proposal"], row["milestone"], request["output"]) ==
            (policy.issue, policy.proposal, policy.milestone, policy.output)
            and set(request["files"]) == set(policy.inputs + policy.metadata), "Policy mismatch")
    rebuilt = candidate(request, json.dumps(handoff["candidate"], ensure_ascii=False,
                                            separators=(",", ":")))
    require(digest(rebuilt) == digest(handoff), "Handoff changed")


def binding(check, request, handoff):
    return dict(check=digest(asdict(check)), request=digest(request), handoff=digest(handoff))


def sign(key, report):
    require(type(key) is bytes and len(key) == 32, "Expected private attempt key")
    return hmac.new(key, digest(report).encode(), hashlib.sha256).hexdigest()


def verify(check, request, handoff, key):
    """Keep the attempt key outside the sandbox. Never consume a worker verdict."""
    report = evaluate(check, request, handoff, isolated)
    return dict(report=report, signature=sign(key, report))


def evaluate(check, request, handoff, runner):
    validate_handoff(check, request, handoff)
    report = binding(check, request, handoff)
    outcome = "CHECK_ERROR"
    try:
        raw = runner(check.harness, dict(files=request["files"], candidate=handoff["candidate"]))
        require(len(raw) <= 4096, "Oversized check output")
        result = _json(raw.decode("utf-8"))
        require(type(result) is dict, "Malformed check result")
        outcome = "PASSED" if digest(result) == digest(check.expected) else "FAILED"
    except (OSError, subprocess.SubprocessError, ValueError, RecursionError):
        pass
    return dict(report, outcome=outcome)
