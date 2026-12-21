"""Compare trusted verification inputs across a forward move of main."""
import re

from .controller import require
from .planning_context import read_blob
from .scoped_worker import _json, digest

POLICY = ".engineering/verification.json"


def snapshot(api, revision):
    tree = api(f"/git/trees/{revision}?recursive=1")
    require(tree["truncated"] is False, "Incomplete policy tree")
    files = {e["path"]: e for e in tree["tree"] if e["path"].startswith(".engineering/")}
    entry = files.pop(POLICY, None)
    require(entry and entry["mode"] == "100644" and entry["type"] == "blob"
            and entry["size"] <= 32000, "Missing trusted policy")
    # Inline checks can import helpers or read fixtures. Include the entire
    # policy directory except the standard adoption tool's installation record.
    files.pop(".engineering/ae.json", None)
    inputs = {p: (e["mode"], e["type"], e["sha"]) for p, e in files.items()}
    return _json(read_blob(api, entry).decode()), inputs


def equivalent(api, before, after, *, pinned=None):
    require(all(re.fullmatch("[0-9a-f]{40}", sha) for sha in (before, after)), "Invalid revision")
    if api(f"/compare/{before}...{after}?per_page=1")["status"] != "ahead":
        return False
    original, helpers = pinned or snapshot(api, before)
    current, live_helpers = snapshot(api, after)
    if helpers != live_helpers:
        return False
    # A reviewed upgrade may add historical receipts. Never let that alone
    # authorize publication under changed rules or undo a history revocation.
    old, new = original.copy(), current.copy()
    if "milestones" not in original:
        prior = old.pop("accept_history", [])
        accepted = new.pop("accept_history", [])
        if not (type(prior) is list and type(accepted) is list and len(accepted) <= 16
                and all(isinstance(s, str) and re.fullmatch("[0-9a-f]{40}", s) for s in accepted)
                and all(s in accepted for s in prior)):
            return False
    return digest(old) == digest(new)


def check_main(api, revision, *, pinned=None):
    live = api("/git/ref/heads/main")["object"]["sha"]
    if live != revision:
        require(equivalent(api, revision, live, pinned=pinned), "Project verification policy changed")
        require(api("/git/ref/heads/main")["object"]["sha"] == live, "Main moved during policy comparison")


def current_policy(api, revision):
    pinned = snapshot(api, revision)
    check_main(api, revision, pinned=pinned)
    return pinned[0]
