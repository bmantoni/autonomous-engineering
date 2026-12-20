# Engineering worker · #12

> **Retired experiment.** Dispatch instructions and approvals below are historical. See the [trial archive](README.md) for source and tests or [install current AE](../../REUSABLE.md).

[Implementation PR #23](https://github.com/bmantoni/autonomous-engineering/pull/23) · [Issue #22](https://github.com/bmantoni/autonomous-engineering/issues/22) · [Generated draft #24](https://github.com/bmantoni/autonomous-engineering/pull/24)

This is a single-milestone trial. Its reviewed policy permits one new file,
`autonomous/elapsed.py`, on the exact intake revision of task/issue-22.
A new task needs a separately reviewed policy and independent checks.
No automatic approval, merge, paid retry or deployment is included.

| Gate | Evidence |
| --- | --- |
| Issue, draft, head and checkpoint | Live read-only preflight passed for b15c005 |
| Change collection | Tested on a disposable checkout of b15c005 with tracked, untracked and ignored extra changes |
| Report, path, signatures and behavior | Local tests accepted the known good fixture and rejected negative controls |
| Controller commits | Simulated success published code and evidence. Failure published only a blocked checkpoint |
| Docker and hosted execution | [Hosted checks passed](https://github.com/bmantoni/autonomous-engineering/actions/runs/49189286561) for issue #22 |

## Operator guide

From main, use **Engineering worker trial**. Leave the box unchecked to run
preflight and positive and negative Docker controls without inference.
Only after explicit task-specific authorization, check the box for one paid
Codex invocation under the existing API key limit. Each dispatch is separate.
Do not dispatch twice. All jobs share the intake concurrency group for #22.
A rerun attempt cannot invoke the model. The 12-minute worker timeout limits
runtime. It does not cap API cost.

The pinned task checkout has no persisted Git credentials. The Codex Action
uses the codex-spike environment key. The worker has no repository write
permission. Treat the collected file and self-report as untrusted data.
Only the allowed UTF-8 source is transported, never a worker-supplied patch,
command, commit or destination. A fresh runner validates the report and
source, then invokes a disposable Python container without mounted files,
network, credentials or root privileges. The controller compares results
against 20 fixed cases outside the container. The official Python 3.12 slim
image is pinned to its Linux amd64 manifest digest in autonomous/worker.py.

A separate job on the workflow revision rechecks the PR and head. It
publishes through the Git data API without running candidate code. Only
a successful worker and independent check can reach READY_FOR_REVIEW.
Failure records BLOCKED without the candidate. A cancellation, stale head
or publication failure may leave the previous checkpoint. Inspect the
run and branch before any further authorization. Never reset the head to
repeat a paid run. The sample is small and still requires human code review.

## Reproduce

Run `python -m unittest tests.test_worker tests.test_intake tests.test_recovery tests.test_controller`.
Set TEST_CONTAINER=1 with Docker available for the isolated checks.
With PyYAML installed on a trusted checkout, run `python -m unittest tests.test_spike` and
`python -m tests.check_collection`. Fetch task/issue-22 before the latter if the
pinned commit is missing. The collector test executes trusted workflow code
inside a disposable local clone.
