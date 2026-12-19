"""Local task storage. Git publishes the files, never the machine-local lock."""
import hashlib
import json
import os
import re
import tempfile
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path

from .controller import receipt_name, identity, replay, require


class Conflict(RuntimeError):
    """Another writer owns the task or the caller read an older revision."""


@contextmanager
def _lock(directory):
    directory.mkdir(parents=True, exist_ok=True)
    with (directory / ".writer.lock").open("a+b") as handle:
        try:
            if os.name == "nt":
                import msvcrt
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as error:
            raise Conflict("Task is busy") from error
        yield  # Closing the descriptor releases the lock, including on process exit.


def _replace(path, content):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        name = Path(tmp.name)
        try:
            tmp.write(content.encode("utf-8"))
            tmp.flush()
            os.fsync(tmp.fileno())
        except BaseException:
            tmp.close()
            name.unlink(missing_ok=True)
            raise
    try:
        os.replace(name, path)
    finally:
        name.unlink(missing_ok=True)


def _digest(events):
    raw = json.dumps(events, sort_keys=True, allow_nan=False).encode()
    return hashlib.sha256(raw).hexdigest()


def _event(action, data, next_action):
    return dict(at=datetime.now(timezone.utc).isoformat(), action=action,
                data=data, next=next_action)


def matches_report(state, report):
    """Signed drafts may still contain the pre-disclosure layout."""
    return report == markdown(state) or report == markdown(state, legacy=True)


def markdown(s, *, legacy=False):
    def safe(value):
        # Escape HTML and table delimiters. Markdown is for display only.
        return " ".join(str(value).splitlines()).replace("&", "&amp;").replace(
            "<", "&lt;").replace(">", "&gt;").replace("|", "&#124;")

    lines = [f"# {s['repository']} #{s['issue']}", "",
             f"**{s['status']}** · Revision {s['revision']} · {s['updated']}",
             "", f"Branch {safe(s['branch'])} · PR {s['pr'] or 'pending'}",
             "", f"Latest activity — {s['activity']}", "", f"Next — {safe(s['next'])}"]
    if s["pending"] or s.get("reason"):
        lines += ["", f"Attention — {safe(s['pending'] or s['reason'])}"]
    for repair in s.get("repairs", []):
        lines.extend(["", f"Review correction {repair['repair']} · {repair['outcome']} · "
                      + receipt_name(repair)])
    if "usage" in s:
        from .autonomy_pool import summary
        lines += ["", summary(s["usage"]) + " (at checkpoint)"]
    if "budget" in s:
        b = s["budget"]
        deadline = datetime.fromtimestamp(b["expires"], timezone.utc).isoformat()
        lines += ["", f"Invocations reserved {len(b['runs'])}/{b['limit']} · "
                  f"Expires {deadline} · Paid retries 0"]
        for entry in s["feedback"]:
            lines += ["", f"Comment {entry['comment']} · {safe(entry['decision'])}"]
    request = ["", "## Original request", "", safe(s["requirements"]),
               "", "## Acceptance criteria", ""]
    request.extend(f"{i}. {safe(c)}" for i, c in enumerate(s["criteria"], 1))
    details = []
    marker = " \u2014 Depends on "
    compact = not legacy and any(marker in m["title"] for m in s["milestones"])
    if not compact:
        lines += request
    lines += ["", "## Milestones", "", "| # | Work | Criterion | Status | Evidence |",
              "| --- | --- | --- | --- | --- |"]
    for i, m in enumerate(s["milestones"], 1):
        evidence = " \u00b7 ".join(e["action"] + " \u2014 " + safe(e["detail"]) for e in m["evidence"])
        title = m["title"]
        if compact and marker in title:
            title, _, detail = title.partition(marker)
            body = re.sub(r" (Check|Risk|Review|Scope|Evidence|Questions|Capabilities|Operation): ",
                          r"\n\n\1: ", safe(detail))
            details.extend(["", f"<details><summary>Milestone {i} details</summary>", "",
                            "Depends on " + body, "", "</details>"])
        lines.append(f"| {i} | {safe(title)} | {m['criterion']} | {m['status']} | {evidence} |")
    if compact:
        lines += details + ["", "<details><summary>Request and acceptance criteria</summary>"] + request + ["", "</details>"]
    if "consultation" in s:
        c = s["consultation"]
        lines += ["", "## Planning answers", "", "Execution scope unchanged.", ""]
        for q, answer in zip(c["config"]["questions"], c["answers"]):
            lines.append(f"- {safe(q)} **{answer}**")
    if "revision_proposal" in s:
        lines += ["", "## Proposed revision awaiting review", ""]
        for i, m in enumerate(s["revision_proposal"]["proposal"], 1):
            lines.append(f"{i}. {safe(m['title'])} — {safe(m['verification'])} ({m['approval']})")
    lines += ["", "## Decisions", ""]
    for d in s["decisions"]:
        lines.append(f"- Comment {d['comment']} · {safe(d['question'])} — {safe(d['decision'])}")
    return "\n".join(lines).rstrip() + "\n"


class TaskStore:
    def __init__(self, root, repository, issue):
        self.key = identity(repository, issue)
        owner, repo = self.key[0].split("/")
        self.directory = (Path(root) / ".autonomous" / "tasks" / f"owner-{owner}"
                          / f"repo-{repo}" / f"issue-{issue}")
        self.path = self.directory / "state.json"
        self.tracker = self.directory / "progress.md"

    def inspect(self):
        """Read one validated snapshot and its events without locking or repairing."""
        return self._read()

    def _read(self):
        doc = json.loads(self.path.read_text(encoding="utf-8"))
        require(isinstance(doc, dict) and type(doc.get("version")) is int
                and doc["version"] == 1, "Unsupported checkpoint version")
        events = doc.get("events")
        require(doc.get("checksum") == _digest(events), "Damaged history")
        state = replay(events)
        require(_digest(doc.get("state")) == _digest(state), "Snapshot disagrees with history")
        require((state["repository"], state["issue"]) == self.key, "Wrong task")
        return doc

    def _save(self, events):
        state = replay(events)
        doc = dict(version=1, checksum=_digest(events), events=events, state=state)
        _replace(self.path, json.dumps(doc, indent=2, ensure_ascii=False) + "\n")
        _replace(self.tracker, markdown(state))
        return state

    def create(self, *, requirements, criteria, branch, next_action):
        with _lock(self.directory):
            if self.path.exists():
                raise Conflict("Task already exists")
            data = dict(repository=self.key[0], issue=self.key[1], branch=branch,
                        requirements=requirements, criteria=criteria)
            return self._save([_event("create", data, next_action)])

    def load(self):
        with _lock(self.directory):
            doc = self._read()
            expected = markdown(doc["state"])
            if not self.tracker.exists() or self.tracker.read_bytes() != expected.encode():
                _replace(self.tracker, expected)
            return doc["state"]

    def apply(self, revision, action, *, next_action, **data):
        with _lock(self.directory):
            doc = self._read()
            if type(revision) is not int or doc["state"]["revision"] != revision:
                raise Conflict("Reload the latest revision")
            return self._save(doc["events"] + [_event(action, data, next_action)])
