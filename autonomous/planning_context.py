"""Select bounded planning evidence from an immutable Git tree without a checkout."""
import base64
import binascii
from collections import Counter
import hashlib
import json
import re
from pathlib import PurePosixPath

from .controller import require

LIMIT = 48000
MAX_BLOBS = 12
MAX_BYTES = 128 * 1024
SUFFIXES = set(".md .rst .py .js .jsx .ts .tsx .rs .go .java .kt .rb .cs .cpp .c .h .swift .php .sh".split())
SKIP = set("vendor node_modules dist build generated coverage target fixtures snapshots third_party".split())
SENSITIVE = re.compile(r"secret|credential|password|passwd|private[_-]?key|api[_-]?key|token|\.env", re.I)
SECRET = re.compile(
    r"-----BEGIN [A-Z ]*PRIVATE KEY-----|(?:gh[pousr]_|github_pat_|sk-|hf_)[\w-]{16,}"
    r"|(?:AKIA|ASIA)[A-Z0-9]{16}|://[^/\s]+:[^/\s]+@|Bearer\s+[\w.-]{12,}"
    r"""|(?:password|passwd|token|secret|api[_-]?key)["']?\s*[:=]\s*["']?[a-z0-9_./+=-]{8,}""", re.I)
STOP = set("the for with and from when this that without issue into using use are have under tests test docs spec".split())


def terms(text):
    return set(re.findall("[a-z][a-z0-9]{2,}", text.lower())) - STOP


def safe_path(path):
    return (isinstance(path, str) and len(path) <= 160
            and re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.-]*(?:/[A-Za-z0-9_][A-Za-z0-9_.-]*)*", path)
            and not SENSITIVE.search(path) and not SECRET.search(path)
            and not SKIP.intersection(path.lower().split("/")))


def category(path):
    name = PurePosixPath(path)
    if name.name == "AGENTS.md":
        return "instructions"
    if path == "README.md":
        return "readme"
    if name.suffix.lower() in (".md", ".rst"):
        return "architecture"
    if {"test", "tests", "spec"}.intersection(re.findall("[a-z]+", path.lower())):
        return "test"
    return "source"


def select(tree, keywords, mentions=None):
    groups = {}
    for entry in tree:
        path = entry["path"]
        if (entry.get("mode") not in ("100644", "100755") or entry["type"] != "blob"
                or not safe_path(path) or PurePosixPath(path).suffix.lower() not in SUFFIXES
                or not 0 < entry["size"] <= MAX_BYTES or ".min." in path):
            continue
        kind = category(path)
        score = len(keywords & terms(path))
        if mentions:
            score += min(3, mentions.get(PurePosixPath(path).name, 0))
        if path in ("AGENTS.md", "docs/project-context.md", "ARCHITECTURE.md", "docs/architecture.md"):
            score += 5
        groups.setdefault(kind, []).append((-score, path.count("/"), path, entry))
    # Include each available kind, then give code more room than tests or prose.
    selected = []
    for rows in groups.values():
        rows.sort()
    for kind in ("instructions", "architecture", "source", "test", "readme",
                 "source", "test", "source", "source", "test", "source", "source"):
        if groups.get(kind):
            selected.append(groups[kind].pop(0))
    rest = sorted(row for rows in groups.values() for row in rows)
    return [row[-1] for row in (selected + rest)[:MAX_BLOBS]]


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
    try:
        text = data.decode("utf-8")
    except UnicodeError:
        return None
    if "\0" in text or SECRET.search(text):
        return None
    return text


def excerpt(text, keywords):
    if len(text) <= 3000:
        return 1, text
    lines = text.splitlines(keepends=True)
    # Pick a contiguous window so each citation has a reproducible first line.
    scores = [len(terms(line) & keywords) for line in lines]
    start = max(range(len(lines)), key=lambda i: sum(scores[i:i+25]))
    start = max(0, start - 2)
    return start + 1, "".join(lines[start:])[:3000]


def snapshot(api, base, state):
    request = state["requirements"]
    require(not SECRET.search(request) and not any(SECRET.search(c) for c in state["criteria"]),
            "Possible credential in planning request")
    result = api(f"/git/trees/{base}?recursive=1")
    require(result["truncated"] is False, "Incomplete planning tree")
    tree = result["tree"]
    keywords = terms(request)
    context = dict(repository=state["repository"], base=base, request=request,
                   criteria=state["criteria"], excerpts=[])
    require(len(state["criteria"]) <= 16 and len(json.dumps(context)) <= LIMIT,
            "Request exceeds planning limits")
    # Use document references only to rank known regular files in the same tree.
    mentions = Counter()
    cache = {}
    for entry in select(tree, keywords):
        if entry["path"] in ("README.md", "AGENTS.md"):
            text = read_blob(api, entry)
            cache[entry["path"]] = text
            if text:
                mentions.update(re.findall(r"\b[\w-]+\.[a-zA-Z]{1,5}\b", text))
    # A popular entry point deserves a slot, but documentation should not dominate issue terms.
    hints = dict(mentions.most_common(1))
    for entry in select(tree, keywords, hints):
        text = cache[entry["path"]] if entry["path"] in cache else read_blob(api, entry)
        if not text or not text.strip():
            continue
        line, content = excerpt(text, keywords)
        row = dict(path=entry["path"], kind=category(entry["path"]), blob=entry["sha"],
                   start_line=line, text=content)
        context["excerpts"].append(row)
        if len(json.dumps(context)) > LIMIT:
            context["excerpts"].pop()
    return json.dumps(context, ensure_ascii=True)
