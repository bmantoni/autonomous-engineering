# Milestone continuation · #13

> **Retired experiment.** Dispatch instructions and approvals below are historical. See the [trial archive](README.md) for source and tests or [install current AE](../../REUSABLE.md).

[Workflow PR #27](https://github.com/bmantoni/autonomous-engineering/pull/27) · [Issue #25](https://github.com/bmantoni/autonomous-engineering/issues/25) · [Task PR #26](https://github.com/bmantoni/autonomous-engineering/pull/26)

| Gate | Status |
| --- | --- |
| Two criteria and pinned intake | Read-only preflight matched 1487a87 |
| Plan, recovery and stopping rules | Local tests passed |
| Two fresh engineering invocations | [Hosted run passed](https://github.com/bmantoni/autonomous-engineering/actions/runs/49193787792) |
| Independent composition check and final evidence | Six hosted composition cases passed at revision 15 |

## Trial

The controller maps the two acceptance criteria to a reviewed plan. First
it counts verified milestones. Then it formats a progress label and checks
composition with the first helper. The policy allows one new file per step.
It does not infer an arbitrary plan or permit arbitrary changes.

On main, dispatch **Two-milestone continuation** without approval for read-only
preflight and isolated fixture tests. Only with a separate spending grant,
select approval for at most two paid invocations under the configured key limit.
The second worker starts automatically after the first successful result.
The workflow uses the intake concurrency group and a separate time limit
for each job. Reruns never launch a model. No change is merged automatically.

## Checkpoints and recovery

The controller reads branch files as data on a trusted checkout. It checks
the issue, draft PR, intake history, changed paths and hashes of prior
verified files. Each claim commits the active milestone and run number
before inference. The controller only publishes from that claim. Each
successful result commits code, its digest, verification and the next action.
Fresh jobs read the branch again without worker session history.

A newly approved dispatch after interruption between milestones skips
verified work. A claim left active by cancellation cannot be retried
automatically. Check logs and actual usage before manual reconciliation.
Cancel the GitHub run to stop scheduling. An interrupted job can leave
the last durable claim on the branch. A blocked, suspended, exhausted,
canceled or completed task cannot claim new work. Never rewind the branch.

A failed worker or independent check records BLOCKED without adding its
candidate. The final task PR comment includes the per-criterion outcome,
review limitations and run evidence. If final posting fails, inspect the
committed progress.md and job summary before taking further action.

## Tests

Run `python -m unittest tests.test_continuation tests.test_worker tests.test_controller tests.test_intake tests.test_recovery`.
Set TEST_CONTAINER=1 on a Docker-capable Linux runner for the two isolated
fixture tests. With PyYAML installed on trusted code, run `python -m unittest tests.test_spike`.
Coverage includes a new-process restart, a simulated Git tree round trip,
modified prior code, interrupted claims, both failure positions and terminal
states. The second validator checks six counts, seven explicit percentage
cases and six composed results. Broader budgets and steering follow in #14.
