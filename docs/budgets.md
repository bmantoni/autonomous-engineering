# Bounding paid work

[Design guide](README.md) · [Configuration and ledger recovery](../BUDGET.md)

Give the owner one way to bound how often AE can ask a model for work. Separately constrain what those requests and any downstream operations can cost. Either layer may stop a task.

## Repository allowance

**Enforced by AE.** The adopting repository sets the Actions repository variable `AUTONOMY_BUDGET` to `CALLS:UNIX_EXPIRY_SECONDS`. The allowance is shared across issues and covers planning, replanning, paid interpretation of replies, implementation and review. At reservation time the count must be 1–100 and the expiry must be 10 minutes to 30 days away.

- A slot represents one model invocation. A single agent run may make multiple underlying API requests. Slot counts cannot tell you the bill.
- Reserve before inference. The controller confirms a write to `.autonomous/autonomy-budget.json` on `autonomy-budget/ledger`. Concurrent jobs must account for reservations already made. A PR's Markdown shows a snapshot.
- Keep the expiry when raising the limit within a window. Changing the expiry creates a new accounting window. Treat that as a new spending decision.
- Stop on missing allowance, invalid history or uncertain execution. Investigate a possibly consumed reservation before recovery. A failed run does not automatically earn a refund.
- A manual code import records a claim without consuming a model slot. A subsequent independent model review consumes its own slot.

**Example.** With two slots left, the owner can request one automatic correction and a follow-up review. Each is reserved separately. If another issue takes the last slot, preserve the verified correction and report the outstanding review.

## Provider controls

**Configured by the owner.** Set appropriate account or project controls with OpenAI and each downstream service, including compute platforms. Check whether each control blocks usage or only sends an alert. Record the scope, reset period and owner responsible for monitoring it. Keep credentials in the relevant secret store.

**Enforced by the adopting project.** For a registered operation, define the permitted action and resource bounds. Check approval against the exact revision before starting work. Enforce runtime, resource and retry limits in the project workflow. Report actual usage when available and identify estimates explicitly. See [operation setup](../OPERATIONS.md).

A model allowance cannot stop a compute job already running. A provider spending limit cannot decide whether a particular issue is authorized. Even a local build with zero provider spend may use runner time and storage.

**Regression checks.** Race two issues for the last slot, reject an expired window and show that a manual import plus one review consumes one slot. Verify that a positive balance alone never starts an operation.

[Allowance implementation](../autonomous/autonomy_pool.py) · [Budget tests](../tests/test_autonomy_pool.py) · [Operation tests](../tests/test_operations.py)
