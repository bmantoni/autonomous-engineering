# Project-owned operations

[Increment 7](https://github.com/bmantoni/autonomous-engineering/issues/72) adds an optional project workflow for external work. A reviewed revision on main contains the operation policy, workflow, and task checkpoint. The project owns the provider, credentials, resource enforcement and independent verification. AE coordinates authorization and records a separate receipt under the task directory on an operation branch.

An owner previews the exact request and explicitly approves its digest by manual dispatch. A new durable ref claims the operation before the project receives a work order. If confirmation is lost, stop and inspect the ref and provider. No automatic retry, merge or charge against AUTONOMY_BUDGET follows.

## Agent-assisted setup

Start with [the standard installation](REUSABLE.md). If all checks run locally without external access, use [verification policy](docs/project-context.md#independent-verification-and-publication) and omit the operation catalog. For external work, give your coding agent the following request with both checkouts available.

> Read the project's AGENTS.md and AE's OPERATIONS.md. Inspect existing workflows, scripts, tests and verification policy. Identify which checks need outside resources. Propose a table with each operation's purpose, typed inputs, approval gate, resource ceilings, independent evidence and failure handling. Ask me for missing spending limits and approval decisions. Never request secret values.
>
> On a project branch, reuse existing project functions where possible. Prepare the optional workflow, catalog and two adapters described below. Leave the standard AE callers untouched. Add offline tests using a fake provider for successful verification, invalid inputs, duplicate delivery, timeouts, partial failures and mismatched evidence. Run the read-only setup check and show me the diff, results, required environment settings and any unverified assumptions. Stop before enabling secrets, dispatching jobs, merging or spending money.

From the trusted AE checkout, run this command with the adopting checkout as the argument.

```sh
python -B -m autonomous.operation_catalog ../my-project
```

The command validates the catalog and checks that all three project files exist. It never imports the adapters, reads credentials or contacts GitHub. Review the workflow pin, environment restrictions, adapter tests, remote cost controls and verification logic separately. After owner review and merge, start with the preview step below.

## Install in the adopting repository

Keep the two standard callers unchanged. Review [the optional example](examples/project-operation.yml) and copy it to `.github/workflows/project-operation.yml`. Its exact path is checked. The project maintains this workflow and updates its AE pin explicitly. Use a protected main-only `project-operation` environment with a least-privilege `PROVIDER_TOKEN`. Protect main and the operation refs against deletion, force pushes and unauthorized changes. Retain the controller commits when merging AE upgrades.

Add `.engineering/operations.json` on main. For example, a project could allow a small export with a 25-cent ceiling.

```json
{
  "export": {
    "purpose": "Export a bounded set of records and verify the size and format.",
    "approval": "spend",
    "inputs": {
      "count": {"min": 1, "max": 5},
      "format": ["csv", "json"],
      "fast": "boolean"
    },
    "limits": {"seconds": 120, "units": 1, "max_cost_cents": 25},
    "checks": ["size", "format"]
  }
}
```

The catalog is optional. Keep it under 32,000 bytes with 1–32 named operations. Use lowercase names starting with a letter, followed by letters, digits or hyphens, up to 40 characters. Describe when to use each operation in a single-line `purpose` of up to 240 characters. Set `approval` to `spend` or `deployment`. Both require a separate manual owner dispatch. List 1–16 distinct check names. The planner reads this contract when proposing or revising work.

Every named input is required. Values can be bounded nonnegative integers, exact choices or booleans. Use immutable public IDs or content hashes for inputs like assets. Keep secrets, URLs with tokens, raw commands and sensitive data out of the policy, inputs and receipts. AE accepts up to 16 inputs, 16 checks, 3,600 seconds, 1,024 units and 1,000,000 cents. Choose much smaller project limits where appropriate.

Supply two reviewed project scripts. Both read the JSON environment variable `WORK` containing `order`, `approval`, `run`, `claim` and `path`.

1. `.engineering/execute.py` receives the provider token. Select a fixed adapter by `order.operation`. Use `order.inputs` with `order.revision` and the exact `order.limits`. Refuse to submit if the approval expired or the remote job cannot stay within the time, unit and cost ceilings. Use the approval digest as the provider idempotency key. Submit once, wait for completion and store output under that key and run ID. Exit nonzero on failure or uncertainty. The local timeout cannot stop independent remote work. Configure provider-side limits before enabling the adapter.
2. `.engineering/verify.py` runs on a fresh runner without the execution credential. Locate the actual result independently by approval and run, check its provenance and every declared condition, and hash the verified bytes. Give this job separate read-only access if needed. Append a single line to `GITHUB_OUTPUT` with `evidence=` followed by compact JSON containing `approval` (digest), `run` (integer), `sha256` (64 lowercase hex digits) and `checks` (exact map of check names to booleans). Only all-true checks qualify. The project verifier is trusted to perform real checks. AE validates the report and binding.

## Preview and authorize

1. Review and merge the task checkpoint onto main with explicit merge approval. Keep the original owner-authored issue unchanged, open and labeled `autonomous`. The task must be ready for review or waiting at the next deployment or spend milestone after verified prerequisites. A draft alone cannot supply executable project code.
2. As owner, dispatch **Project operation** on main. Enter the issue number, operation (for example `export`), parameters (for example `{"count":2,"format":"csv","fast":false}`), a Unix expiry within 24 hours and `preview`. Inspect the order printed by the claim job. Preview makes no claim and releases no provider credential.
3. To authorize that one request, dispatch again with the same inputs and replace `preview` with its 64-character approval digest. Any revision, task, operation, input, limit, check or expiry change requires a new preview. The digest identifies the order. GitHub authenticates the owner. Replies and plan approval cannot substitute for this dispatch.
4. Follow the receipt link in the run summary. AE creates `operations/issue-N/NAME` from the reviewed revision with a task-side `operations/NAME.json` receipt. The task snapshot and main stay unchanged. A confirmed claim allows the project job to start after another eligibility check. The record job can finish after approval expiry.

## Recovery

| Receipt | Meaning | Action |
| --- | --- | --- |
| DISPATCHED | A claim exists. The provider may have done nothing, some work or all of it. | Inspect the run, provider and outputs by digest. |
| FAILED | Execution, verification or evidence validation failed. | Reconcile partial effects and costs before considering any new work. |
| VERIFIED | The independent report matched the order and passed. | Inspect the evidence and result before deciding what to do next. |

One claim is allowed per issue and operation name, even after a new approval, revision or failed run. Keep the ref. Never delete it to retry. If the runner lost a response, check for the ref even when the summary link is missing. A fresh attempt requires separate owner review and a new task after reconciliation. No automatic continuation, merge or rollback occurs. This protects against duplicate dispatch while the claim exists. Provider idempotency and retention of the ref remain essential.
