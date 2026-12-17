"""One reviewed multi-file proposal. No branch writes or acceptance decisions."""
from dataclasses import dataclass
import difflib
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import time
import uuid

from .controller import fields, identity, number, require, text
from .execution_pool import reserve
from .intake import GitHub
from .planning_context import SECRET, prepare, read_blob, safe_path, usable
from .scoped_worker import _json, digest, live, reviewed_plan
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


def targets(api, head, paths):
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
            read_blob(api, entry)
        result[path] = entry["sha"] if entry else None
    names = [name.casefold() for name in paths]
    require(len(set(names)) == len(names) and not any(a.startswith(b + "/") for a in names for b in names),
            "Conflicting targets")
    return result


def claim(api, env, head, proposal, pr, issue, check, clock=time.time):
    """Authenticate the signed review and derive all edit authority from milestone one."""
    repo, issue = identity(env["GITHUB_REPOSITORY"], issue)
    require(env["GITHUB_EVENT_NAME"] == "workflow_dispatch" and check in ("none", "python-unittest"),
            "Expected manual dispatch with a known check")
    policy = Review(repo, issue, proposal)
    state, items = reviewed_plan(api, policy, head, number(pr))
    item = items[0]
    caps = set(item.get("capabilities", []))
    require("edit" in caps and caps <= {"inspect", "edit", "test"}
            and (check == "none" or "test" in caps), "Missing approved capabilities")
    request = dict(requirements=state["requirements"], milestone=item, check=check,
                   targets=targets(api, head, item["scope"]))
    require(len(json.dumps(request)) <= 54000 and not SECRET.search(json.dumps(request)),
            "Unsafe or oversized request")
    receipt = reserve(api, env, state, head, 1, clock())
    live(api, state, head)
    require(clock() + 480 <= receipt["reservation"]["expires"], "Insufficient time for worker")
    return dict(request, scope=receipt["reservation"], ledger=receipt["ledger"])


def difference(path, original, updated):
    lines = difflib.unified_diff(original.splitlines(True), updated.splitlines(True),
                                 "a/" + path if original else "/dev/null", "b/" + path)
    return "".join(line if line.endswith("\n") else line + "\n\\ No newline at end of file\n"
                   for line in lines)


def changes(project, request, edits):
    """Compute the diff ourselves. Never apply an agent-provided patch or command."""
    require(type(edits) is list and len(edits) <= 24, "Too many edits")
    originals, updated = {}, {}
    for edit in edits:
        fields(edit, "path", "before", "after")
        path, before, after = edit["path"], edit["before"], edit["after"]
        require(safe_path(path) and path in request["targets"] and type(before) is str
                and type(after) is str and before != after, "Invalid or unapproved edit")
        if path not in originals:
            target = project / path
            require(not target.is_symlink() and target.resolve() == project.resolve() / path,
                    "Redirected target")
            sha = request["targets"][path]
            if sha is None:
                require(not target.exists(), "Target already exists")
                original = ""
            else:
                require(target.is_file() and target.stat().st_size <= FILE_LIMIT, "Missing target")
                data = target.read_bytes()
                require(hashlib.sha1(f"blob {len(data)}\0".encode() + data).hexdigest() == sha
                        and usable(data), "Wrong source blob")
                original = data.decode()
            originals[path] = updated[path] = original
        current = updated[path]
        require((not before and not current) or (before and current.find(before) >= 0
                and current.find(before) == current.rfind(before)), "Missing or ambiguous edit anchor")
        replacement = current.replace(before, after, 1)
        require(len(replacement.encode()) <= FILE_LIMIT and usable(replacement.encode()), "Unsafe change")
        updated[path] = replacement
    require(all(updated[p] != originals[p] for p in updated), "Empty change")
    diff = "".join(difference(p, originals[p], updated[p]) for p in sorted(updated))
    require(len(diff.encode()) <= DIFF_LIMIT, "Oversized diff")
    return updated, diff
