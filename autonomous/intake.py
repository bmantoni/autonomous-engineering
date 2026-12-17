"""Bootstrap a single owner-authorized GitHub issue. Never check out the task branch."""

import base64
import json
import os
import re
import tempfile
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .controller import identity, number, require, text
from .store import TaskStore


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args):
        return None  # Never forward the workflow token to a redirected URL.


class GitHub:
    def __init__(self, repo, token):
        self.base = f"https://api.github.com/repos/{repo}"
        self.token = token
        self.client = build_opener(NoRedirect())

    def __call__(self, path, method="GET", **data):
        request = Request(self.base + path, method=method, headers={
            "Authorization": f"Bearer {self.token}",
            "Accept": "application/vnd.github+json",
            "Content-Type": "application/json",
        }, data=json.dumps(data).encode() if data else None)
        try:
            with self.client.open(request, timeout=30) as response:
                return json.load(response)
        except HTTPError as error:
            if error.code == 404 and method == "GET" and path.startswith("/git/ref/heads/"):
                return None
            raise RuntimeError(f"GitHub returned {error.code} for {method} {path}") from error


def criteria(body):
    heading = re.search(r"(?im)^#{1,6}[ \t]+acceptance criteria[ \t]*:?[ \t]*\r?$", body)
    require(heading, "Expected an Acceptance criteria heading")
    section = re.split(r"(?m)^#{1,6}\s", body[heading.end():], maxsplit=1)[0]
    items = re.findall(r"(?m)^[ \t]*[-*][ \t]+\[ \][ \t]+([^\r\n]+)", section)
    require(items, "Expected unchecked acceptance criteria")
    return [text(item.strip()) for item in items]


def authorize(repo, actor, event, issue_id, issue):
    owner = repo.split("/")[0]
    require(actor == owner and event in ("workflow_dispatch", "issues"), "Unauthorized")
    author = issue.get("user") or {}
    require(author.get("type") == "User" and author.get("login", "").lower() == owner,
            "Only owner-authored issues are eligible")
    require(issue["number"] == issue_id and "pull_request" not in issue
            and issue["html_url"].lower() == f"https://github.com/{repo}/issues/{issue_id}"
            and issue["state"] == "open" and not issue.get("locked"), "Ineligible issue")
    if event == "issues":
        require(any(label["name"] == "autonomous" for label in issue["labels"]),
                "Authorization label removed")


def publish(api, task, root, parent, branch, create, *, proposal=None):
    # Publish both files in one commit. The first ref never points to an empty task.
    tree = api(f"/git/commits/{parent}")["tree"]["sha"]
    entries = [dict(path=p.relative_to(root).as_posix(), mode="100644", type="blob",
                    content=p.read_text(encoding="utf-8")) for p in (task.path, task.tracker)]
    if proposal is not None:
        require(proposal == task.directory / "proposal.json" and not create, "Unexpected proposal")
        entries.append(dict(path=proposal.relative_to(root).as_posix(), mode="100644", type="blob",
                            content=proposal.read_text(encoding="utf-8")))
    updated = api("/git/trees", "POST", base_tree=tree, tree=entries)
    state = task.load()
    phase = "planning" if state["revision"] > 2 else "intake"
    if state["activity"] in ("dialogue", "reproposal"):
        phase = "dialogue"
    if state["activity"] == "plan_review":
        phase = "plan review"
    commit = api("/git/commits", "POST", tree=updated["sha"], parents=[parent],
                 message=f"Checkpoint {phase} for issue #{task.key[1]}")
    if create:
        api("/git/refs", "POST", ref=f"refs/heads/{branch}", sha=commit["sha"])
    else:
        api(f"/git/refs/heads/{branch}", "PATCH", sha=commit["sha"], force=False)
    return commit["sha"]


def intake(api, repository, actor, event, issue_id):
    repo, issue_id = identity(repository, issue_id)
    issue = api(f"/issues/{issue_id}")
    authorize(repo, actor.lower(), event, issue_id, issue)
    original = text(issue["title"]) + "\n\n" + text(issue["body"])
    checks = criteria(issue["body"])
    branch = f"task/issue-{issue_id}"
    owner = repo.split("/")[0]
    head = api(f"/git/ref/heads/{branch}")
    pulls = api(f"/pulls?state=all&head={owner}:{branch}&per_page=100")
    require(len(pulls) <= 1 and (head or not pulls), "Conflicting prior task")
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        task = TaskStore(root, repo, issue_id)
        folder = task.directory.relative_to(root).as_posix()
        tracker = f"https://github.com/{repo}/blob/{branch}/{folder}/progress.md"
        marker = f"<!-- autonomous:{repo}:{issue_id} -->"
        if head:
            sha = head["object"]["sha"]
            data = api(f"/contents/{folder}/state.json?ref={sha}")
            require(data["type"] == "file" and data["encoding"] == "base64", "Invalid state")
            task.directory.mkdir(parents=True)
            task.path.write_bytes(base64.b64decode(data["content"]))
            state = task.load()
            require(state["branch"] == branch and state["requirements"] == original
                    and state["criteria"] == checks, "Task or requirements changed")
        else:
            state = task.create(requirements=original, criteria=checks, branch=branch,
                                next_action="Open a draft PR and attach its number.")
            base = api("/git/ref/heads/main")["object"]["sha"]
            sha = publish(api, task, root, base, branch, True)

        if pulls:
            pr = pulls[0]
        else:
            require(state["pr"] is None and state["revision"] == 1, "Missing prior PR")
            pr = api("/pulls", "POST", base="main", head=branch, draft=True,
                     title=f"Engineering task for issue #{issue_id}",
                     body=f"{marker}\n\nTracks #{issue_id}. [Progress and evidence]({tracker})")
        require(pr["state"] == "open" and pr["draft"] and pr["base"]["ref"] == "main"
                and pr["head"]["repo"]["full_name"].lower() == repo
                and pr["head"]["ref"] == branch and pr["head"]["sha"] == sha
                and marker in (pr["body"] or "") and tracker in pr["body"], "Unexpected PR")
        pid = number(pr["number"])
        if state["pr"] is None:
            require(state["revision"] == 1, "Task already modified")
            task.apply(1, "attach_pr", pr=pid, next_action="Plan milestones against the criteria.")
            publish(api, task, root, sha, branch, False)
        else:
            require(state["pr"] == pid, "Conflicting PR number")
        return pid, tracker


def main():
    repo = os.environ["GITHUB_REPOSITORY"]
    raw = os.environ["ISSUE_NUMBER"]
    require(re.fullmatch("[1-9][0-9]{0,9}", raw), "Expected a positive issue number")
    api = GitHub(repo, os.environ["GH_TOKEN"])
    pid, tracker = intake(api, repo, os.environ["GITHUB_ACTOR"],
                          os.environ["GITHUB_EVENT_NAME"], int(raw))
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as summary:
        print(f"[Draft PR #{pid}](https://github.com/{repo}/pull/{pid}) · [Tracker]({tracker})",
              file=summary)


if __name__ == "__main__":
    main()
