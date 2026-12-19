"""Ask about operation scope without acquiring execution authority."""
import re

from .controller import require
from .dialogue import pending_questions
from .operation_catalog import PATH, parse
from .planner import read_file


def boundary(state, items):
    done = len(state.get("handoffs", []))
    review = state.get("plan_review") or {}
    return bool(state.get("automatic") and state["status"] == "WAITING_FOR_INPUT"
            and state["activity"] == "verify" and 0 < done == review.get("through") < len(items)
            and all(h["outcome"] == "PASSED" for h in state["handoffs"])
            and all(m["status"] == "VERIFIED" for m in state["milestones"][:done])
            and items[done].get("operation") and not pending_questions(items, state))


def prose(value):
    return re.sub(r"([\\\x60*_\[\]<>!|~])", r"\\\1", value.replace("@", "＠"))


def question(api, revision, head, state, items):
    require(boundary(state, items), "No pending project operation")
    done = len(state["handoffs"])
    item = items[done]
    name = item["operation"]
    require(api("/git/ref/heads/main")["object"]["sha"] == revision, "Project revision moved")
    spec = parse(read_file(api, PATH, revision, 32000)).get(name)
    planned = parse(read_file(api, PATH, head, 32000)).get(name)
    marker = f"<!-- ae-review {head} -->\n"
    n = done + 1
    if not spec or spec != planned or spec["approval"] != item["approval"]:
        return marker + (f"Milestone {n} is paused. The draft and current project policy must agree "
                         f"on the operation `{name}` before review.")
    limits = spec["limits"]
    units, cost = limits["units"], limits["max_cost_cents"] / 100
    inputs = ("Required inputs include " + ", ".join(spec["inputs"]) + "."
              if spec["inputs"] else "No inputs are required.")
    completed = f"Milestones 1\u2013{done} are verified" if done > 1 else "Milestone 1 is verified"
    category = {"local": "local check", "spend": "paid operation", "deployment": "deployment"}[spec["approval"]]
    return marker + "\n".join([
        f"{completed} on this draft. **Do you authorize the proposed scope of milestone {n}?**",
        "",
        f"**{prose(item['title'])}**",
        "",
        prose(spec["purpose"]),
        "",
        f"- The `{name}` operation requires separate approval ({category}).",
        f"- Limits are {units} unit{'s' if units != 1 else ''}, {limits['seconds']} seconds "
        f"and ${cost:.2f} in provider charges.",
        f"- {inputs} Checks cover " + ", ".join(spec["checks"]) + ".",
        "",
        f"Reply here with **Approve milestone {n}** or describe what should change. "
        "Your reply records your decision on this PR. It cannot merge the draft or start the operation.",
        "",
        ("For an enabled local check, preview the pinned draft in GitHub Actions before approving "
         "the exact request. Otherwise a separate merge and owner dispatch are required."
         if spec["approval"] == "local" else
         "Execution requires a separate merge and owner approval of the exact preview in GitHub Actions.")
    ])
