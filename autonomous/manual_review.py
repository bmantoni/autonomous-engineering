"""Import one owner-selected child commit as data through normal verification."""
import difflib
import json
import re
import tempfile
from pathlib import Path

from .controller import number, require
from .implementation import candidate, targets


MILESTONE = re.compile(r"/handoff-milestone ([a-f0-9]{40}) ([a-f0-9]{40})")
HANDOFF = re.compile(r"/handoff-(?:review|fix) ([a-f0-9]{40}) ([a-f0-9]{40})")
PROCEED = re.compile(r"(?:/proceed-review|Proceed despite findings on) ([a-f0-9]{40}) ([a-f0-9]{40})")
HEADER = re.compile(r"### Independent Codex review\n\nDraft `([a-f0-9]{40})` against main `([a-f0-9]{40})`\.")
FINDING = re.compile(r"^- \*\*(blocker|major|minor)\*\* `(head|base)/([^`\n]+)#L([1-9][0-9]*)` (.+)$", re.M)


def latest(comments, head):
    for comment in reversed(comments):
        user = comment["user"]
        match = HEADER.match(comment["body"])
        if match and user["type"] == "Bot" and user["login"] == "github-actions[bot]":
            require(match[1] == head and comment["created_at"] == comment["updated_at"]
                    and FINDING.search(comment["body"]), "No current unedited findings")
            return comment, match[2]
    raise ValueError("Missing review")


def instructions(pr, head, base, scope):
    from .planning_context import safe_path
    require(all(safe_path(path) for path in scope), "Invalid handoff scope")
    branch = f"ae-fix-{number(pr)}-{head[:10]}"
    require(all(re.fullmatch("[a-f0-9]{40}", s) for s in (head, base)), "Invalid revision")
    return f"""**Finish locally with Codex or by hand**

Use a clean clone with this repository as origin. The optional staged check needs Docker and a trusted sibling AE checkout. Stop on errors. Edit only approved paths. Check the diff for private data before pushing. Keep one commit directly on the draft. Never push to the task branch.

```sh
git fetch origin main refs/pull/{pr}/head
git switch -c {branch} {head}
# Make fixes and stage the intended files with git add
git diff --cached --check
git diff --cached --stat\ngit diff --cached
python -B ../autonomous-engineering/check_staged.py {head} {base}
git commit -m "Address review findings for #{pr}"
git push -u origin HEAD:refs/heads/{branch}
git rev-parse HEAD
```

For verification only, reply with `/handoff-fix {head} FIX_SHA`. No model call. For verification and one paid review, reply with `/handoff-review {head} FIX_SHA` using the printed full SHA. AE checks the patch, verifies it independently, publishes passing edits and requests one review. No automatic follow-up edits.

**Accept remaining risk and continue** by replying `/proceed-review {head} {base}`. This acknowledges the latest findings for these revisions. It cannot bypass verification, start operations or merge.

Approved paths: """ + ", ".join(f"`{p}`" for p in sorted(scope))


def tree(api, sha):
    result = api(f"/git/trees/{sha}?recursive=1")
    require(result["truncated"] is False, "Incomplete handoff tree")
    entries = {e["path"]: e for e in result["tree"] if e["type"] != "tree"}
    require(len(entries) == len({p.casefold() for p in entries}), "Ambiguous handoff paths")
    return entries


def edits(path, old, new):
    # Expand each hunk until its anchor is unique in the intermediate file.
    a, b = old.splitlines(True), new.splitlines(True)
    groups = list(difflib.SequenceMatcher(None, a, b).get_grouped_opcodes(3))
    require(len(groups) <= 24, "Too many edit groups")
    current = old
    changes = []
    for group in reversed(groups):
        start, end = group[0][1], group[-1][2]
        offset = sum(map(len, a[:start]))
        stop = offset + sum(map(len, a[start:end]))
        replacement = "".join(b[group[0][3]:group[-1][4]])
        left, right = offset, stop
        while current and (left == right or current.find(current[left:right]) != current.rfind(current[left:right])):
            left, right = max(0, left-128), min(len(current), right+128)
        changes.append(dict(path=path, before=current[left:right],
                            after=current[left:offset]+replacement+current[stop:right]))
        current = current[:offset] + replacement + current[stop:]
    require(current == new, "Cannot reconstruct edits")
    return changes


def implementation_item(state, item):
    """Only the first worker after a signed failed-step handoff may import it."""
    if state["activity"] == "dialogue":
        entry = state["dialogue"][-1]
        match = MILESTONE.fullmatch(entry.get("reply") or "")
        if match and entry["intent"] == "resume":
            require(match[1] == entry["parent"], "Wrong handoff base")
            return dict(item, manual=match[2], manual_parent=match[1])
    return item


def proposal(api, head, request):
    head = request["milestone"].get("manual_parent", head)
    sha = request["milestone"]["manual"]
    require(re.fullmatch("[a-f0-9]{40}", sha), "Invalid fix SHA")
    commit = api("/git/commits/" + sha)
    require(commit["sha"] == sha and [p["sha"] for p in commit["parents"]] == [head],
            "Expected one commit directly on the reviewed draft")
    old, new = tree(api, head), tree(api, sha)
    paths = sorted(p for p in old.keys() | new.keys() if old.get(p) != new.get(p))
    require(0 < len(paths) <= 24 and set(paths) <= request["targets"].keys(), "Outside approved scope")
    sources, updates = {}, {}
    original = targets(api, head, paths, originals=sources)
    require(all(original[p] == request["targets"][p] for p in paths), "Base changed")
    require(all(targets(api, sha, paths, originals=updates).values()), "Unsupported deletion")
    changes = []
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        for path in paths:
            if path in sources:
                target = root / path
                target.parent.mkdir(exist_ok=True, parents=True)
                target.write_bytes(sources[path])
            changes.extend(edits(path, sources.get(path, b"").decode(), updates[path].decode()))
        answer = dict(summary=f"Owner handoff {sha}", blockers=[], edits=changes)
        _, files, _ = candidate(root, request, json.dumps(answer, separators=(",", ":")))
        require({p: v.encode() for p, v in files.items()} == updates, "Handoff mismatch")
    return answer
