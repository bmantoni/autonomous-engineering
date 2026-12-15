# Hosted plan proposals

Use the [example caller](examples/engineering.yml) in a personally owned public repository on main. [Intake](REUSABLE.md) still works without a key. The optional job proposes work and stops at owner review. It cannot implement, deploy, merge or interpret replies.

## Setup and approval

- Create the **engineering-planner** environment in the calling repository, restrict deployment branches to main and store a spending-limited **OPENAI_API_KEY** there. Never put keys in issues or variables. The caller explicitly names only OPENAI_API_KEY. The credential check and model job request this environment. Keep the key environment-scoped.
- Alongside the existing checkout pin, allow `openai/codex-action@7c536bb5d85a1862fb9196883f1e73ac7f857114` and its dependency `actions/setup-node@53b83947a5a98c8d113130e565377fae1a50d02f`.
- Before planning, dispatch on main with an issue number and the credential-only checkbox selected. This skips intake, reservation, model and publication even if approval is also selected. It checks presence, not provider validity. After a blocked reservation, use a fresh intake and preserve the old branch.
- For manual approval, dispatch **Engineering intake** on main with the issue number and the one-call checkbox selected. Otherwise leave it unchecked. Use a fresh issue and the same main revision as intake.
- For label-driven approval, create the issue first. After authorizing one call, set the caller repository Actions variable `PLAN_GRANT` to `ISSUE_NUMBER:UNIX_EXPIRY_SECONDS`, then apply `autonomous` as the owner. Allow between ten minutes and 24 hours remaining at reservation. Delete the variable after the run. No matching variable means label intake skips planning. An expired matching variable fails closed.
- Use an external key limit. One action invocation can include multiple model requests. Time and invocation bounds do not cap dollars.

## Standing approval for multiple issues

Leave both variables unset for intake only. To opt in, remove any `PLAN_GRANT` and create a repository Actions variable named `PLAN_BUDGET` in the caller. Its value is `CALLS:UNIX_EXPIRY_SECONDS`. For example, this command prints a proposed three-call allowance expiring in 24 hours. Running it does not activate spending.

```sh
python -c "import time; print(f'3:{int(time.time())+86400}')"
```

Setting the variable authorizes automatic planning on each fresh issue you label `autonomous` until the pool runs out or expires. Review the issue contents first. No manual dispatch or browser agent is needed per issue. The planner checks the owner, original label event, current label, unchanged issue text and linked draft. It stops at plan review. It cannot fund implementation, deployment or GPU usage.

- Choose 1–100 invocations, with 10 minutes to 30 days remaining at reservation. The model job rechecks that its eight-minute timeout fits. No automatic renewal. Invalid or conflicting grants, stale inputs and exhaustion prevent the model job. Intake can still create a draft.
- Every expiry identifies a separate allowance. Changing expiry creates a **new authorization**. Reusing an expiry resumes its existing count and the original limit must match. Explicit manual paid dispatch is a separate one-call authorization outside this pool. Credential-only checks never draw from it.
- Inspect `.autonomous/planning-budget.json` on the caller branch `planning-budget/EXPIRY` for issue numbers and Actions run IDs. Keep this branch separate from main. Do not merge, delete, rewind or edit it. This assumes trusted repository administrators and workflow writers. Protect the branch from deletion and force pushes.
- A failed or interrupted call still consumes its reservation. Competing updates fail closed. If another issue wins the race, inspect the ledger and the task before reapplying a label. Never assume a failed run was free.
- Remove the variable to disable new standing grants. Cancel queued and running workflows separately because they may already have read the variable. Inspect provider usage before issuing any replacement budget.

## What crosses the boundary

The controller checks the issue, live label when applicable, linked draft and signed two-commit intake against the caller SHA. It sends the issue title, body and criteria, up to 120 visible root names and up to 12,000 README characters as untrusted JSON. The overall input limit is 48,000 ASCII characters. Review that material before approving. No task branch checkout, previous plan or PR thread is supplied to the model.

Before calling Codex, a fast-forward reservation commit records the run. A separate read-only job without repository permissions receives the snapshot. The publisher accepts at most 16 ordered milestones with unique titles, one criterion each, distinct earlier dependencies, verification, risk and a review category. Every criterion must be covered. These checks enforce structure. The owner must evaluate feasibility, accuracy and safety.

Read `proposal.json` and `progress.md` on the task branch. Both are committed with the waiting checkpoint. Record feedback on the draft. No reply launches execution in this version. A rejected result blocks the task. An interrupted reservation, changed request, expired grant or moved branch may require manual investigation. Inspect the head and usage before taking any further action. Never rewind the branch to retry.

## Comparison protocol

Use the preserved visualizer request with equivalent acceptance criteria on a fresh issue. Keep the baseline branch and conversation out of the prompt. Freeze the generated proposal before comparing it to the six-milestone baseline. Assess coverage, ordering, independently measurable checks, risk and approval boundaries, and likely handoff costs. Do not infer execution speed or cost from a proposal. A plan alone cannot verify a GPU render.
