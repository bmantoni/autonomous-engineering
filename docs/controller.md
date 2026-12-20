# Local task controller

[Issue #10](https://github.com/bmantoni/autonomous-engineering/issues/10) · [Roadmap #9](https://github.com/bmantoni/autonomous-engineering/issues/9) · [PR #18](https://github.com/bmantoni/autonomous-engineering/pull/18)

| Milestone | Status | Evidence |
| --- | --- | --- |
| State transitions and review gates | Tested locally | Completion, missing coverage, failed validation, retry, suspension, cancellation and reply replay |
| Versioned storage and Markdown | Tested locally | Corrupt history, incompatible versions, wrong task and interrupted tracker replacement |
| Concurrency and restart | Tested locally on Windows | A second Python process loses the writer race. A different task can proceed. A fresh process repairs the tracker. |

[Standard intake](../REUSABLE.md) builds on this local controller and coordinates hosted runs.

## Use the controller

Use Python 3.11 or newer. The core needs only the standard library. Run this example once in a scratch checkout.

```python
from autonomous import TaskStore

task = TaskStore(".", "example/project", 42)
state = task.create(requirements="Export CSV", criteria=["Round-trip a Unicode row"],
                    branch="task/42", next_action="Plan the writer")
state = task.apply(state["revision"], "plan", title="CSV writer", criterion=1,
                   next_action="Implement the writer")
state = task.apply(state["revision"], "begin", milestone=1, next_action="Write the code")
assert task.load()["status"] == "IMPLEMENTING"
```

All writes require a next action. Reopen the same store and load the current revision before continuing. On Conflict, reload and reassess the intended change. Never blindly retry a side effect.

| Action | Additional fields | Rule |
| --- | --- | --- |
| attach_pr | pr | Set a positive PR number once |
| plan | title, criterion | Add a milestone during planning. Criteria and milestones start at 1 |
| begin | milestone | All criteria need coverage. Only one milestone can be active |
| implement, test, verify | evidence | Record each stage in order with nonempty evidence |
| fail | evidence | Retain failed checks and return the active milestone to implementation |
| ask, answer | reason for ask, comment and decision for answer | Suspend and restore the previous phase. Each positive comment ID is accepted once |
| block, exhaust, resume | reason | Record an interruption or its resolution |
| review | none | Require every milestone verified |
| cancel | reason | Close the task. Review and cancellation are terminal |

## Persistence and trust

Each repository and issue gets a folder under
`.autonomous/tasks/owner-<owner>/repo-<repo>/issue-<number>/`.
Commit state.json and progress.md together. The OS lock file is ignored.
State version 1 stores the original creation event, ordered UTC events, their SHA-256 checksum and a materialized snapshot. Every load replays the events and compares the snapshot. Invalid checkpoints require investigation and restoration from a trusted revision.

JSON replacement is the commit point. If a write reports an error, reload before deciding whether it took effect. Markdown is derived and repaired on load. The OS lock serializes writes in a shared local checkout only. Independent clones require branch-level concurrency and conditional pushes.

The checksum detects accidental edits. It does not authenticate a writer. Use trusted local storage and a trusted caller. The caller must validate actors, authorization, spending limits and evidence provenance. A nonempty evidence string alone cannot prove a test ran. Never use issue or checkpoint text as shell commands. The existing recovery workflow remains independent.

## Reproduce checks

Run `python -m unittest tests.test_controller tests.test_recovery` for 12 new tests and 17 prior recovery tests. With PyYAML installed, run `python -m unittest tests.test_spike` for eight additional workflow validation cases. Run the latter only on trusted workflow code. No hosted inference or deployment is required.
