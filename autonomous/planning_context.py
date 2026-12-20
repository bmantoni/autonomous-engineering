"""Prepare a planning checkout and verify citations at the intake commit."""
import base64
import binascii
import hashlib
import json
from pathlib import Path
import re
import subprocess

from .controller import require

LIMIT = 48000
MAX_BYTES = 2 * 1024 * 1024
PRIVATE = re.compile(r"(^|/)(\.env($|\.)|\.aws/|\.ssh/|\.netrc$|\.npmrc$|id_(rsa|ed25519)$)"
                     r"|\.(pem|p12|pfx|key)$", re.I)
SENSITIVE = re.compile(r"secret|credential|password|passwd|private[_-]?key|api[_-]?key|token|\.env", re.I)
SECRET = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----|(?:gh[pousr]_|github_pat_|sk-|hf_)[\w-]{16,}"
    r"|(?:AKIA|ASIA)[A-Z0-9]{16}|://[^/\s]+:[^/\s]+@|Bearer\s+[\w.-]{12,}"
    r"""|(?:password|passwd|token|secret|api[_-]?key)["']?\s*[:=](?!\s*[a-z_]\w*(?:\.[a-z_]\w*)*\()\s*["']?[a-z0-9_./+=-]{8,}""", re.I)


def safe_path(path):
    return (isinstance(path, str) and len(path) <= 160
            and re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*(?:/[A-Za-z0-9_][A-Za-z0-9_.-]*)*", path)
            and not PRIVATE.search(path) and not SENSITIVE.search(path) and not SECRET.search(path))


def evidence_path(path):
    return safe_path(path) or (isinstance(path, str) and path.startswith((".github/", ".engineering/"))
                               and len(path) <= 160 and safe_path(path[1:]))


def usable(data):
    try:
        text = data.decode("utf-8")
    except UnicodeError:
        return False
    return bool(text.strip()) and "\0" not in text and not SECRET.search(text)


def prepare(source, base, destination):
    """Export regular blobs only. Ignore working tree changes, links and project config."""
    require(re.fullmatch("[0-9a-f]{40}", base), "Invalid planning commit")

    def git(*args):
        return subprocess.check_output(["git", "-C", source, *args])

    require(git("rev-parse", "HEAD").decode().strip() == base, "Wrong project checkout")
    destination.mkdir()
    entries = git("ls-tree", "-rlz", base).split(b"\0")
    with subprocess.Popen(["git", "-C", source, "cat-file", "--batch"],
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE) as blobs:
        for row in filter(None, entries):
            meta, raw = row.split(b"\t", 1)
            mode, kind, sha, size = meta.split()
            path = raw.decode("utf-8", errors="replace")
            guidance = path.split("/")[-1] in ("AGENTS.md", "AGENTS.override.md")
            eligible = (mode in (b"100644", b"100755") and kind == b"blob"
                        and evidence_path(path) and int(size) <= MAX_BYTES)
            if not eligible:
                require(not guidance, "Cannot safely include project guidance")
                continue
            blobs.stdin.write(sha + b"\n")
            blobs.stdin.flush()
            require(blobs.stdout.readline().split() == [sha, kind, size], "Unexpected Git blob")
            data = blobs.stdout.read(int(size))
            require(len(data) == int(size) and blobs.stdout.read(1) == b"\n", "Short Git blob")
            if not usable(data):
                require(not guidance or not data.strip(), "Unsafe project guidance")
                continue
            target = destination / path
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(data)
        blobs.stdin.close()
        require(blobs.wait() == 0, "Failed to prepare project")


def read_blob(api, entry):
    sha = entry["sha"]
    require(re.fullmatch("[a-f0-9]{40}", sha), "Invalid tree blob ID")
    result = api("/git/blobs/" + sha)
    require(result["encoding"] == "base64" and result["size"] == entry["size"]
            and len(result["content"]) <= MAX_BYTES * 2, "Unexpected planning blob")
    try:
        data = base64.b64decode("".join(result["content"].split()), validate=True)
    except binascii.Error as error:
        raise ValueError("Malformed planning blob") from error
    header = f"blob {len(data)}\0".encode()
    require(len(data) == entry["size"] and hashlib.sha1(header + data).hexdigest() == sha,
            "Planning blob mismatch")
    require(usable(data), "Unavailable evidence")
    return data


def evidence(api, base):
    result = api(f"/git/trees/{base}?recursive=1")
    require(result["truncated"] is False, "Incomplete planning tree")
    for entry in result["tree"]:
        if entry["path"] == ".engineering/operations.json":
            require(entry["mode"] in ("100644", "100755") and entry["type"] == "blob"
                    and 0 < entry["size"] <= 32000, "Invalid project operation catalog")
    return {e["path"]: e for e in result["tree"] if e["mode"] in ("100644", "100755")
            and e["type"] == "blob" and evidence_path(e["path"]) and 0 < e["size"] <= MAX_BYTES}


def snapshot(base, state, operations=None):
    request = state["requirements"]
    require(not SECRET.search(request) and not any(SECRET.search(c) for c in state["criteria"]),
            "Possible credential in planning request")
    payload = json.dumps(dict(repository=state["repository"], base=base, request=request,
                              criteria=state["criteria"], operations=operations or {}))
    require(len(state["criteria"]) <= 16 and len(payload) <= LIMIT, "Request exceeds planning limits")
    return payload


if __name__ == "__main__":
    import os
    prepare(Path("../source"), os.environ["GITHUB_SHA"], Path("../project"))
