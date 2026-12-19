"""Read-only checkpoint discovery for local inspection."""
from pathlib import Path

from .store import TaskStore, matches_report


def select(root, issue, repository=None):
    if repository is not None:
        return TaskStore(root, repository, issue)
    if type(issue) is not int or issue < 1:
        raise ValueError("Expected a positive issue number")
    tasks = Path(root) / ".autonomous" / "tasks"
    matches = list(tasks.glob(f"owner-*/repo-*/issue-{issue}/state.json"))
    if not matches:
        raise FileNotFoundError("Checkpoint not found")
    if len(matches) > 1:
        raise ValueError("Ambiguous issue number. Specify --repository OWNER/REPO")
    path = matches[0]
    owner = path.parents[2].name.removeprefix("owner-")
    repo = path.parents[1].name.removeprefix("repo-")
    task = TaskStore(root, f"{owner}/{repo}", issue)
    if task.path != path:
        raise ValueError("Unexpected checkpoint path")
    return task


def tracker_matches(task, state):
    try:
        return matches_report(state, task.tracker.read_text(encoding="utf-8"))
    except (FileNotFoundError, UnicodeDecodeError):
        return False
