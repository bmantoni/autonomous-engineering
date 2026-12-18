# One allowance for autonomous engineering

Set **AUTONOMY_BUDGET** under the caller repository's **Settings → Secrets and variables → Actions → Variables → Repository variables**. Use `CALLS:UNIX_EXPIRY_SECONDS`. An environment variable is unavailable when the caller selects jobs. The value is an invocation allowance and contains no credentials.

Choose 1–100 calls and a ten-digit UTC Unix timestamp. At reservation the expiry must be 10 minutes to 30 days away. For example, this prints a proposed 30-call allowance for seven days without enabling it.

```sh
python -c "import time; print(f'30:{int(time.time())+7*86400}')"
```

| Activity | Slots reserved |
| --- | --- |
| Intake, credential preflight, explicit plan decision, deterministic reply, tests, progress update | 0 |
| Initial proposal, whether requested by label or manual dispatch | 1 |
| Interpretation of an ambiguous owner reply | 1 |
| Preparation of a revised proposal | 1 |
| Implementation worker | 1 per milestone |

The standard review workflow can reserve slots automatically in response to an owner comment. A complex reply that needs interpretation and a revised plan uses two slots. A clear revision request skips interpretation. Answers use the interpreter regardless of formatting. Even a partial answer can trigger one pre-approval replan. The owner can also select reconsider to spend one replanning slot directly on previously recorded answers. An owner-dispatched interpretation retry reserves one new steering slot and cannot trigger replanning or execution. If the first call consumes the last slot, the recorded revision request remains blocked. A revised proposal cannot alter the verified prefix or replace the approved plan. Review it before selecting any new work.

The standard review workflow starts eligible workers after plan approval. An explicit shortcut approving through milestone 3 costs no interpretation slot and can reserve up to three execution slots. A model-interpreted approval or resume costs one additional steering slot. If interpretation uses the last slot, renew the budget and resume the recorded approval. Each fresh worker reserves separately. Resuming a completed prefix skips its accepted milestones. A reservation with no accepted result prevents an automatic retry. The variable never authorizes deployment, model transfer, provider resources or merging. A single invocation can include multiple provider requests. Keep an external spending limit.

## Migration

1. Finish or cancel outstanding jobs using the old workflows. Upgrade both the [planning caller](examples/engineering.yml) and [review caller](examples/plan-review.yml) together. Preserve the exact commits referenced by the workflow pins.
2. Retire `PLAN_BUDGET`, `PLAN_GRANT`, `EXECUTION_BUDGET` and `STEERING_GRANT`. The upgraded controller ignores them. Do not run old writers after cutover. Keep the old ledger branches and task history.
3. Set the one repository variable when ready. An unset value leaves free intake and preflight available. The first successful reservation imports signed planning and execution ledger rows and writes them alongside the new reservation. Before that write, inspect the previous ledgers directly.
4. Reuse an old expiry to count its recorded reservations against the new total. For example, with one previous planning reservation, a total of 30 leaves 29 before the first new debit. A fresh expiry starts a fresh count. Prior issues, milestones and questions remain protected against duplicate reservations. Historical trials outside the old ledgers remain in their original task histories.

## Audit and revocation

Read `.autonomous/autonomy-budget.json` on branch `autonomy-budget/ledger` in the caller repository. Count reservations for the configured expiry by purpose. The tracker and planner comment report a snapshot. Other tasks may spend additional slots afterward. Each new record identifies the issue, task head, purpose, run and expiry. Execution records also identify the approved milestone. Reply records bind the question and comment. The first new reservation locks the limit for that expiry.

Changing the expiry authorizes a new allowance. Switching back to a previous expiry restores only its unused balance. There is no automatic renewal. Delete the variable to stop future reservations. Cancel queued and active runs separately because they may already have received the old value.

Protect the ledger from deletion and force pushes. Never merge it into main. A missing branch looks like first use. A signed create or fast-forward update must succeed before a paid call can start. A conflicting write or an uncertain response stops that attempt. A committed reservation stays consumed even if the worker fails. Inspect the branch, task head and Actions run before recovery. Never rewind the ledger or automatically retry a paid attempt.
