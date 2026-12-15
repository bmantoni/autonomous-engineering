# Execution reservations

This increment supplies a Python reservation function for the trusted controller.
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
