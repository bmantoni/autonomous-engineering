"""Inspect a local checkpoint without invoking a worker or repairing files."""
import argparse
import json
import sys

from .inspection import select, tracker_matches


def inspect(args):
    task = select(".", args.issue, args.repository)
    doc = task.inspect()
    state = doc["state"]
    if args.command == "validate":
        from .validation import validation_result
        return validation_result(state, tracker_matches(task, state))
    from .views import task_view
    return task_view(args.command, doc)


def display(result):
    if "error" in result:
        return result["error"]
    if "events" in result:
        return "\n".join(f"{e['revision']} {e['at']} {e['action']}" for e in result["events"])
    prefix = "Valid " if result.get("valid") else ""
    return (f"{prefix}{result['repository']} #{result['issue']} {result['status']} "
            f"(revision {result['revision']})\n"
            f"{result['verified']}/{result['total']} verified\nNext: {result['next']}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("status", "history", "validate"))
    parser.add_argument("--issue", required=True, type=int)
    parser.add_argument("--repository", metavar="OWNER/REPO")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    if args.issue <= 0:
        parser.error("--issue must be positive")
    try:
        result = inspect(args)
        code = 0 if result.get("valid", True) else 1
    except OSError as exc:
        result, code = {"error": str(exc)}, 3
    except (ValueError, TypeError, KeyError, OverflowError, RecursionError) as exc:
        result, code = {"error": str(exc)}, 1
    if args.json:
        print(json.dumps(result))
    else:
        print(display(result), file=sys.stderr if code else sys.stdout)
    return code


if __name__ == "__main__":
    sys.exit(main())
