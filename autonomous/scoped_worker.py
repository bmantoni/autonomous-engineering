"""Bounded data interface between the trusted controller and an isolated worker."""
import hashlib
import json
import re
from dataclasses import dataclass

from .controller import fields, identity, number, require, text
from .planner import read_file


def digest(value):
    raw = json.dumps(value, sort_keys=True, separators=(",", ":"), allow_nan=False).encode()
    return hashlib.sha256(raw).hexdigest()


@dataclass(frozen=True)
class Policy:
    repository: str
    issue: int
    proposal: str
    milestone: int
    inputs: tuple
    metadata: tuple = ()
    output: str | None = None

    def __post_init__(self):
        identity(self.repository, self.issue)
        require(number(self.milestone) <= 16 and re.fullmatch("[0-9a-f]{40}", self.proposal),
                "Invalid policy scope")
        paths = self.inputs + self.metadata
        require(0 < len(self.inputs) <= len(paths) <= 16 and len(set(paths)) == len(paths),
                "Invalid input set")
        if self.output is not None:
            require(self.output.endswith(".json") and self.output not in paths, "Only new JSON files")
            paths += (self.output,)
        for path in paths:
            require(len(path) <= 180 and all(re.fullmatch("[a-zA-Z0-9_][a-zA-Z0-9_.-]*", part)
                                             and not part.endswith(".") for part in path.split("/")),
                    "Unsafe policy path")


def snapshot(api, policy, head):
    """Only ordinary files at the immutable task commit can enter the prompt."""
    require(re.fullmatch("[0-9a-f]{40}", head), "Invalid task head")
    tree = api(f"/git/trees/{head}?recursive=1")
    require(tree["truncated"] is False, "Incomplete task tree")
    entries = {entry["path"]: entry for entry in tree["tree"]}
    if policy.output:
        names = {p.casefold() for p in entries}
        require(policy.output.casefold() not in names and
                not any(p.startswith(policy.output.casefold() + "/") for p in names),
                "Target already exists")
        parts = policy.output.split("/")
        for n in range(1, len(parts)):
            parent = "/".join(parts[:n])
            require(parent.casefold() not in names or entries.get(parent, {}).get("type") == "tree",
                    "Unsafe output parent")
    files = {}
    for path in policy.inputs + policy.metadata:
        entry = entries.get(path)
        require(entry and entry["type"] == "blob" and entry["mode"] == "100644",
                "Missing or non-regular input")
        if path in policy.metadata:
            files[path] = dict(blob=entry["sha"], bytes=number(entry["size"]))
        else:
            require(number(entry["size"]) <= 48000, "Oversized input")
            files[path] = read_file(api, path, head, 48000)
    return files


def candidate(request, raw):
    """Validate untrusted model output. A handoff is never verification evidence."""
    require(type(raw) is str and len(raw.encode()) <= 24000, "Oversized worker response")
    response = json.loads(raw)
    fields(response, "summary", "path", "content")
    summary = text(response["summary"])
    require(summary.isprintable() and len(summary) <= 1600, "Invalid handoff summary")
    target = request["output"]
    require(response["path"] == target, "Unapproved target")
    if target is None:
        require(response["content"] is None, "Report-only milestone")
    else:
        content = text(response["content"])
        require(len(content.encode()) <= 16000 and type(json.loads(content)) is dict,
                "Expected a bounded JSON object")
    return dict(request_sha256=digest(request), scope=request["scope"], candidate=response,
                status="UNVERIFIED")
