# Execution reservations

The trusted controller has a Python reservation function and a scoped worker interface.
No deployed workflow reads `EXECUTION_BUDGET` yet. Leave it unset until a reviewed
worker and verification policy are installed and the owner approves a trial.

## Setting a limit

The caller repository variable `EXECUTION_BUDGET` uses `calls:expiry`. Use an integer
from 1 to 100 and a ten-digit Unix timestamp in seconds. At reservation time the
deadline must be at least ten minutes and at most thirty days away. One slot covers
one worker invocation. Provider charges and remote infrastructure have separate limits.
`PLAN_BUDGET` cannot fund execution. A review command alone cannot fund it either.

Keep the same expiry to retain the same allowance. Changing the count at an existing
expiry fails. A fresh expiry starts a new allowance. Switching back to an existing,
unexpired value restores only its remaining capacity. Previous milestone reservations
continue to block duplicate attempts across all expiries.

## Audit and recovery

In the caller repository, select branch `execution-budget/ledger` and open
`.autonomous/execution-budget.json`. The branch appears on the first reservation.
Count the rows matching the current expiry and subtract from its limit. Each row
identifies the issue and PR, approved proposal SHA, owner comment, scope, task head,
milestone, run ID and attempt. Use the run ID under Actions to check actual job status.
A reservation can exist even if no model call started.

Remove the repository variable to disable future runs. Cancel queued and active runs
separately because they may already hold the old configuration. Check the task head,
ledger and provider usage before deciding what to do next. Never rerun an uncertain
attempt, delete the ledger, force-push or change the expiry to recover a slot.
A rejected ref update or lost response must stop the worker path. A committed
reservation stays consumed. Manual recovery of paid attempts is outside this increment.

## Integration contract

Before calling `autonomous.execution_pool.reserve`, trusted code must verify the live
owner approval and signed task history, confirm the worker policy and independent
checks, and pass the replayed checkpoint and its exact head. Never accept state or
environment values supplied by a model. The function accepts only the next ordered
milestone in the reviewed prefix. It rejects duplicate runs and duplicate issue and
milestone pairs. A worker must use a fresh Actions run for each milestone.

The ledger uses a create-only first ref and fast-forward updates thereafter. All
writers compete on one branch, including across renewals. Retain the returned ledger
commit in the task handoff. Recheck the task head, authorization and deadline before
model startup. Do not launch on exceptions or retry automatically. Only trusted
writers should be allowed to update the ledger. A missing branch looks like first
use. The implementation stops before the JSON file exceeds 900,000 bytes so a
maintainer can plan archival without discarding replay protection.

## Scoped worker

Run `python -B -m unittest test_scoped_worker` from the repository root with PyYAML
installed. Tests use in-memory GitHub responses and an injected model stub. They
make no paid calls. Keep the repository variable unset for these checks.

1. Trusted code selects a policy from a reviewed controller commit. The
   [visualizer example](examples/visualizer_policy.py) pins issue 39 and the proposal
   SHA. It specifies six readable text files and metadata for a seed image.
2. `scoped_worker.prepare` checks signed ancestry, replays both checkpoints, and
   checks the live approval, issue and draft. It accepts only milestone one.
   It reads regular files at the exact draft SHA, then reserves one execution slot.
   A revoked approval, changed head or expired deadline stops handoff. A successful
   debit stays consumed even when a later check fails.
3. `scoped_worker.run` passes one prompt to a trusted inference adapter. It checks
   expiry at startup and does not retry. Keep the original packet on the trusted side.
   The adapter must provide process isolation, deny tool access, keep publication
   credentials out of the model job and prevent reuse of a packet. An injected
   Python callback alone provides no sandbox. No hosted adapter is enabled here.
4. `scoped_worker.candidate` accepts a short report and, only when specified, one new
   JSON object at an exact path. It returns an UNVERIFIED handoff bound to the
   request digest. Never run instructions from the report or accept it as test evidence.

The example reserves the storyboard addition for milestone two. Independent checks
and continuation are required before later milestones can run. No worker in this
increment can publish a change, initiate a render or advance the task state.
