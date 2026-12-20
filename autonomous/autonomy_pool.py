"""One repository-wide invocation allowance. A confirmed Git update precedes inference."""
import base64
from datetime import datetime, timezone
import json
import re

from .controller import fields, identity, number, require

BRANCH = "autonomy-budget/ledger"
PATH = ".autonomous/autonomy-budget.json"
MAX_BYTES = 900000
PURPOSES = ("planning", "steering", "replanning", "execution")


def allowance(raw, now):
    require(re.fullmatch(r"[1-9][0-9]{0,2}:[0-9]{10}", raw), "Expected calls:expiry")
    limit, expires = map(int, raw.split(":"))
    require(limit <= 100 and now + 600 <= expires <= now + 30 * 86400,
            "Autonomy budget outside limits or expired")
    return limit, expires


def _read(api, repo, sha, path):
    commit = api(f"/commits/{sha}")
    require((commit.get("author") or {}).get("login") == "github-actions[bot]"
            and commit["commit"]["verification"]["verified"] is True, "Unsigned budget commit")
    blob = api(f"/contents/{path}?ref={sha}")
    require(blob["type"] == "file" and blob["encoding"] == "base64"
            and blob["size"] <= MAX_BYTES, "Invalid budget file")
    data = json.loads(base64.b64decode(blob["content"]))
    require(data["repository"] == repo and type(data["reservations"]) is list
            and data["reservations"], "Invalid autonomy ledger")
    return data


def _legacy(api, repo):
    rows = []
    for prefix in ("planning-budget/", "execution-budget/ledger"):
        refs = api("/git/matching-refs/heads/" + prefix)
        require(type(refs) is list, "Cannot inventory previous ledgers")
        for ref in refs:
            name = ref["ref"].removeprefix("refs/heads/")
            sha = ref["object"]["sha"]
            if name == "execution-budget/ledger":
                data = _read(api, repo, sha, ".autonomous/execution-budget.json")
                fields(data, "repository", "reservations")
                rows.extend(dict(r, purpose="execution", legacy=sha) for r in data["reservations"])
            else:
                require(re.fullmatch("planning-budget/[0-9]{10}", name), "Unknown legacy ledger")
                data = _read(api, repo, sha, ".autonomous/planning-budget.json")
                fields(data, "repository", "reservations", "limit", "expires")
                require(data["expires"] == int(name.split("/")[1])
                        and len(data["reservations"]) <= number(data["limit"]) <= 100,
                        "Invalid planning history")
                for r in data["reservations"]:
                    fields(r, "issue", "run")
                    rows.append(dict(r, purpose="planning", legacy=sha, expires=data["expires"],
                                     limit=data["limit"], attempt=1))
    return rows


def _check(rows):
    keys, runs, limits, counts = set(), set(), {}, {}
    chains, prefixes, previous, loops, repairs = {}, {}, {}, {}, {}
    for r in rows:
        kind, issue, run = r["purpose"], number(r["issue"]), number(r["run"])
        expires, limit = number(r["expires"]), number(r["limit"])
        require(kind in (*PURPOSES, "review") and number(r["attempt"]) == 1 and limit <= 100, "Invalid reservation")
        names = ["purpose", "issue", "run", "attempt", "limit", "expires"]
        if "legacy" in r:
            require(kind in ("execution", "planning") and re.fullmatch("[0-9a-f]{40}", r["legacy"]),
                    "Invalid migration origin")
            names.append("legacy")
        if "legacy" not in r or kind == "execution":
            names.append("head")
            require(re.fullmatch("[a-f0-9]{40}", r["head"]), "Invalid task SHA")
        key = (kind, issue)
        attempt = (kind, run)
        cycle = r.get("cycle")
        if "cycle" in r:
            names.append("cycle")
            require(number(cycle) <= 2 and (kind == "review" or (kind == "execution" and "repair" in r)),
                    "Invalid review loop reservation")
            sequence = loops.setdefault(run, [])
            expected = [("execution", 1), ("review", 1), ("execution", 2), ("review", 2)]
            require(len(sequence) < 4 and expected[len(sequence)] == (kind, cycle)
                    and (not sequence or all(r[k] == sequence[0][k] for k in ("issue", "pr", "expires", "limit")))
                    and (not sequence or kind == "review" or sequence[-1]["head"] == r["head"]),
                    "Invalid review loop sequence")
            sequence.append(r)
            attempt += (cycle,)
        if kind == "review":
            names.extend(("pr", "base"))
            number(r["pr"])
            require(re.fullmatch("[a-f0-9]{40}", r["base"]), "Invalid review base")
            key += (r["pr"], r["head"], r["base"])
        if kind == "execution":
            names.extend(("milestone", "through", "proposal"))
            require(number(r["milestone"]) <= number(r["through"]) <= 16
                    and re.fullmatch("[0-9a-f]{40}", r["proposal"]), "Invalid execution scope")
            key += (r["milestone"],)
            retry = "retry_of" in r
            repair = "repair" in r
            if repair:
                if "manual" in r:
                    names.append("manual")
                    require(cycle in (None, 1) and "interrupted" not in r and re.fullmatch("[a-f0-9]{40}", r["manual"]),
                            "Invalid manual correction")
                names.append("repair")
                number(r["repair"])
                require(not retry and "stage" in r and key in keys and (run not in chains or cycle == 2)
                        and r["milestone"] == r["through"], "Invalid repair")
                key += ("repair", r["head"])
                prior = repairs.get(key)
                repairs[key] = r
                if "interrupted" in r:
                    names.append("interrupted")
                    require(prior and prior["run"] == number(r["interrupted"]) != run
                            and cycle == prior.get("cycle") == 1 and len(loops[prior["run"]]) == 1
                            and all(r[k] == prior[k] for k in ("pr", "repair", "proposal", "comment", "through")),
                            "Expected latest interrupted correction on this exact draft")
                    key += ("after", r["interrupted"])
            if retry:
                if "manual" in r:
                    names.append("manual")
                    require(re.fullmatch("[a-f0-9]{40}", r["manual"]), "Invalid manual retry")
                names.append("retry_of")
                require("stage" in r and key in keys and run not in chains, "Invalid retry")
                key += (number(r["retry_of"]),)
            require(key not in keys, "Already reserved. Inspect the existing attempt before recovery.")
            # A fresh run can continue a contiguous prefix under the same approval.
            # Authentication of the actual checkpoints precedes the reservation.
            if "stage" in r:
                names.append("stage")
                stage = number(r["stage"])
                scope = (issue, r["pr"], r["proposal"], r["comment"], r["through"])
                if retry:
                    require(previous.get(scope) == r["retry_of"] and run != r["retry_of"],
                            "Wrong failed run")
                previous[scope] = run
                require(stage == r["milestone"] and (kind, run) not in runs
                        and prefixes.get(scope, 0) == (stage if retry or repair else stage-1)
                        and chains.get(run, (scope, stage-1)) == (scope, stage if cycle == 2 else stage-1),
                        "Invalid chain stage")
                prefixes[scope] = stage
                chains[run] = (scope, stage)
                attempt += (stage,)
            else:
                require(run not in chains, "Already reserved")
        if kind in ("steering", "replanning"):
            names.extend(("question", "digest"))
            require(re.fullmatch("[a-f0-9]{64}", r["digest"]), "Invalid reply digest")
            key += (number(r["question"]),)
        if kind not in ("planning", "review"):
            names.extend(("pr", "comment"))
            number(r["pr"])
            number(r["comment"])
        fields(r, *names)
        if not r.get("legacy"):
            require(limits.setdefault(expires, limit) == limit, "Changed budget configuration")
        require(key not in keys and attempt not in runs, "Already reserved")
        keys.add(key)
        runs.add(attempt)
        counts[expires] = counts.get(expires, 0) + int("manual" not in r)
    require(all(counts[e] <= cap for e, cap in limits.items()), "Autonomy budget exhausted")


def usage(rows, expires, limit):
    counts = {k: 0 for k in PURPOSES}
    for row in rows:
        if row["expires"] == expires and "manual" not in row:
            if row["purpose"] == "review":
                counts.setdefault("review", 0)
            counts[row["purpose"]] += 1
    return dict(expires=expires, limit=limit, remaining=limit-sum(counts.values()), counts=counts)


def summary(stats):
    deadline = datetime.fromtimestamp(stats["expires"], timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    counts = " · ".join(f"{k.title()} {stats['counts'][k]}" for k in (*PURPOSES, "review") if k in stats["counts"])
    return (f"Autonomy budget — {stats['remaining']} of {stats['limit']} calls remaining"
            f" · {counts} · Expires {deadline}")


def reserve(api, env, issue, head, purpose, now, **scope):
    limit, expires = allowance(env.get("AUTONOMY_BUDGET", ""), now)
    repo, issue = identity(env["GITHUB_REPOSITORY"], issue)
    require(env["GITHUB_RUN_ATTEMPT"] == "1" and env["GITHUB_REF"] == "refs/heads/main"
            and env["GITHUB_ACTOR"].lower() == env["GITHUB_TRIGGERING_ACTOR"].lower()
            == repo.split("/")[0] and re.fullmatch("[1-9][0-9]*", env["GITHUB_RUN_ID"]),
            "Expected first owner run on main")
    run = int(env["GITHUB_RUN_ID"])
    record = dict(**scope, issue=issue, head=head, purpose=purpose, run=run,
                  attempt=1, limit=limit, expires=expires)
    ref = api(f"/git/ref/heads/{BRANCH}")
    parent = ref["object"]["sha"] if ref else env["GITHUB_SHA"]
    if ref:
        data = _read(api, repo, parent, PATH)
        fields(data, "repository", "reservations")
        rows = data["reservations"]
    else:
        rows = _legacy(api, repo)
    rows.append(record)
    _check(rows)
    stats = usage(rows, expires, limit)
    if purpose == "execution" and "cycle" in scope:
        require(stats["remaining"] >= 1, "Need a spare review slot before correcting")
    slot = limit - stats["remaining"]
    content = json.dumps(dict(repository=repo, reservations=rows), indent=2) + "\n"
    require(len(content.encode()) <= MAX_BYTES, "Autonomy ledger needs archival review")
    tree = api(f"/git/commits/{parent}")["tree"]["sha"]
    update = api("/git/trees", "POST", base_tree=tree, tree=[
        dict(path=PATH, type="blob", mode="100644", content=content)])
    message = f"Reserve {purpose} slot {slot}/{limit} for issue #{issue}, run {run}"
    if "manual" in record:
        message = f"Reserve owner handoff for issue #{issue}, run {run} (no model call)"
    sha = api("/git/commits", "POST", tree=update["sha"], parents=[parent], message=message)["sha"]
    require(api(f"/git/ref/heads/task/issue-{issue}")["object"]["sha"] == head, "Task head changed")
    if ref:
        result = api(f"/git/refs/heads/{BRANCH}", "PATCH", sha=sha, force=False)
    else:
        result = api("/git/refs", "POST", ref=f"refs/heads/{BRANCH}", sha=sha)
    require(result["object"]["sha"] == sha, "Unconfirmed budget write")
    return dict(ledger=sha, slot=slot, reservation=record, usage=stats)


def require_steering(api, repo, issue, pr, cid, prior, original, ticket):
    """Bind a retry to its first reservation and reject a second recovery."""
    ref = api(f"/git/ref/heads/{BRANCH}")
    require(ref or (prior is None and ticket is None), "Missing steering ledger")
    rows = _read(api, repo, ref["object"]["sha"], PATH)["reservations"] if ref else []
    _check(rows)
    matches = [r for r in rows if r["purpose"] == "steering" and r["issue"] == issue
               and r["pr"] == pr and r["comment"] == cid]
    if ticket is not None:
        require(matches and matches.pop() == ticket["receipt"]["reservation"],
                "Unconfirmed retry receipt")
    if prior is None:
        require(not matches, "Already reserved for this reply")
        return
    require(len(matches) == 1 and matches[0]["digest"] == prior["digest"]
            and matches[0]["head"] == prior["parent"] and matches[0]["question"] == original,
            "Missing or previously retried interpretation")


def verify_replanning(api, repo, row):
    """Check that the proposed revision corresponds to a committed ledger entry."""
    ref = api(f"/git/ref/heads/{BRANCH}")
    require(ref, "Missing replanning ledger")
    rows = _read(api, repo, ref["object"]["sha"], PATH)["reservations"]
    _check(rows)
    require(row["purpose"] == "replanning" and row in rows, "Unconfirmed replanning reservation")


def report_for(api, repo, issue, run, head):
    ref = api(f"/git/ref/heads/{BRANCH}")
    rows = _read(api, repo, ref["object"]["sha"], PATH)["reservations"]
    _check(rows)
    matches = [r for r in rows if r["purpose"] == "planning" and r["issue"] == issue
               and r["run"] == run and r.get("head") == head]
    require(len(matches) == 1, "Missing planning reservation")
    row = matches[0]
    return usage(rows, row["expires"], row["limit"])
