"""Shared project operation declarations for planning, setup and manual dispatch."""
import argparse
import json
from pathlib import Path
import re

from .controller import fields, number, require
from .planning_context import SECRET, read_blob

GATES = ("local", "deployment", "spend")
PATH = ".engineering/operations.json"
NAME = r"[a-z][a-z0-9-]{0,39}"


def declaration(spec, values=None, *, planning=False):
    fields(spec, "purpose", "approval", "inputs", "limits", "checks")
    purpose = spec["purpose"]
    require(isinstance(purpose, str) and purpose.isprintable() and purpose.strip()
            and len(purpose) <= 240 and spec["approval"] in GATES,
            "Expected a short purpose and local, deployment or spend approval")
    limits = spec["limits"]
    fields(limits, "seconds", "units", "max_cost_cents")
    cost = limits["max_cost_cents"]
    require(type(cost) is int and (cost == 0 if spec["approval"] == "local" else 0 < cost <= 1000000),
            "Local operations require a zero ceiling, other gates require a positive ceiling")
    require(number(limits["seconds"]) <= 3600 and number(limits["units"]) <= 1024, "Invalid resource limits")
    checks = spec["checks"]
    require(type(checks) is list and 1 <= len(checks) <= 16
            and all(isinstance(c, str) and re.fullmatch(NAME, c) for c in checks)
            and len(set(checks)) == len(checks), "Expected independent checks")
    rules = spec["inputs"]
    require(type(rules) is dict and len(rules) <= 16, "Invalid input policy")
    if not planning:
        fields(values, *rules)
    for name, rule in rules.items():
        require(re.fullmatch(NAME, name), "Invalid input name")
        if rule == "boolean":
            require(planning or type(values[name]) is bool, "Expected boolean")
        elif type(rule) is list:
            require(1 <= len(rule) <= 32 and all(isinstance(x, str) and
                    re.fullmatch(r"[A-Za-z0-9_-]{1,128}", x) for x in rule)
                    and (planning or values[name] in rule), "Invalid choice")
        else:
            fields(rule, "min", "max")
            low, high = rule["min"], rule["max"]
            require(type(low) is type(high) is int and 0 <= low <= high <= 2**31-1
                    and (planning or type(values[name]) is int and low <= values[name] <= high),
                    "Outside input limits")


def parse(raw):
    from .scoped_worker import _json
    require(len(raw.encode()) <= 32000 and not SECRET.search(raw), "Unsafe or oversized catalog")
    catalog = _json(raw)
    require(type(catalog) is dict and 1 <= len(catalog) <= 32
            and not SECRET.search(json.dumps(catalog, ensure_ascii=False)), "Invalid operation catalog")
    for name, spec in catalog.items():
        require(re.fullmatch(NAME, name), "Invalid operation name")
        declaration(spec, planning=True)
    return catalog


def discover(api, entries):
    if PATH not in entries:
        return {}
    require(entries[PATH]["size"] <= 32000, "Oversized catalog")
    return parse(read_blob(api, entries[PATH]).decode())


def check(root):
    path = root / PATH
    require(not path.parent.is_symlink() and not path.is_symlink() and path.is_file()
            and path.stat().st_size <= 32000,
            "Expected a regular project catalog")
    catalog = parse(path.read_text(encoding="utf8"))
    for name, spec in catalog.items():
        print(name, spec["approval"], spec["purpose"], spec["limits"], spec["checks"])
    for file in (".engineering/execute.py", ".engineering/verify.py", ".github/workflows/project-operation.yml"):
        require((root / file).is_file() and not (root / file).is_symlink(), f"Missing regular file {file}")
    print("Catalog and required files present. Adapter behavior and hosted settings need separate review.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Read-only project operation setup check")
    parser.add_argument("project", type=Path)
    try:
        check(parser.parse_args().project)
    except (ValueError, OSError, RecursionError) as error:
        parser.error(str(error))
