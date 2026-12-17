# When to register a project operation

A **project operation** is a named task that AE can propose in a plan, pause for the owner's approval and track through independent verification. Examples include deploying a release, producing a signed package or running a costly integration test. Where the work runs is secondary.

**Would you want AE to ask “Should I run this for this exact revision with these inputs?” and then show evidence of the result?** If so, register the task. If your existing automation already runs at the right time and you only need its usual results, keep it as it is. Projects can use AE without registering any operations.

| What you want | Where it belongs |
| --- | --- |
| Compile and run tests on every pull request | Existing CI |
| Require a supported offline check before AE commits a change | [Project verification policy](docs/project-context.md#independent-verification-and-publication) |
| Build a temporary package to check that it compiles | CI or a supported verification check |
| Produce and retain a release archive for a specific revision, then independently check its contents and checksum | A project operation if you want AE to coordinate the release |
| Keep automatic deployment on merge | Existing deployment workflow |
| Choose when to deploy a reviewed revision and record which version actually went live | A project operation |

## Reusing an existing workflow

Suppose `build-and-deploy.yml` builds every PR and deploys on merge. Decide which part you want AE to coordinate.

1. Keep the routine build and test steps in CI. If deployment should require a separate decision, register a name such as `deploy-staging`. If packaging and deployment need different decisions, give them separate operations.
2. Describe each operation in `.engineering/operations.json`. The planner reads its purpose, inputs, limits and checks. **Adding a workflow filename alone does not connect it to AE.** The project supplies the code that runs the task and verifies the result.
3. Reuse the scripts behind your workflow from `.engineering/execute.py`, or adapt the example workflow to call your existing automation. Preserve the approved revision, limits and duplicate protection. If you start another workflow, wait for its result and verify the actual output. A successful dispatch only confirms submission.
4. Decide which trigger owns deployment. If AE approval should be mandatory, remove or gate the old automatic deployment path before enabling the new one. Registering an operation leaves existing triggers unchanged. Otherwise merging the task could deploy it before approval or deploy it twice.

For a **local packaging job**, the build runner can create the archive without calling a hosting service. Save it somewhere the separate verification job can read it, such as a workflow artifact. Have the verifier retrieve that exact archive, inspect its contents and compute its checksum. The example uses GitHub-hosted runners. Registration alone cannot run commands on a developer's laptop.

## What registration enables today

The owner reviews the proposed operation in the plan. To run it, the owner first merges the task record and reviewed project files onto `main`, then previews and approves the exact request in GitHub Actions. A plan approval or PR reply cannot start it. AE records one attempt per issue and operation name, so use ordinary CI for repeated checks during development.

The current [workflow template](examples/project-operation.yml) assumes a service credential and supports only `deployment` and `spend` approval gates with positive resource and cost ceilings. For a release treated as a deployment, a credential-free runner can omit the `PROVIDER_TOKEN` mapping and its nonempty check. The ceiling is a maximum and does not imply a charge. A strict zero-cost policy or a distinct packaging gate is not currently supported. Keep such jobs in existing automation when neither gate fits.

## Agent-assisted setup

Start with [the standard installation](REUSABLE.md). Once you have identified a task that needs separate approval, give your coding agent the following request with both checkouts available.

> Read the project's AGENTS.md and AE's OPERATIONS.md. Inspect existing workflows, scripts, tests and verification policy. Separate routine CI, required AE checks and operations that need individual approval. Identify scripts we can reuse and existing triggers that might duplicate work. Propose a table with each operation's purpose, typed inputs, approval gate, resource ceilings, independent evidence and failure handling. Ask me for missing spending limits and approval decisions. Never request secret values.
>
> On a project branch, reuse existing project functions where possible. Prepare the optional workflow, catalog and two adapters described below. Leave the standard AE callers untouched. Add offline tests using a local fixture or simulated service for successful verification, invalid inputs, duplicate delivery, timeouts, partial failures and mismatched evidence. Run the read-only setup check and show me the diff, results, required environment settings and any unverified assumptions. Stop before enabling secrets, dispatching jobs, merging or spending money.

From the trusted AE checkout, run this command with the adopting checkout as the argument.

```sh
python -B -m autonomous.operation_catalog ../my-project
```

The command validates the catalog and checks that all three project files exist. It never imports the adapters, reads credentials or contacts GitHub. Review the workflow pin, environment restrictions, adapter tests, remote cost controls and verification logic separately. After owner review and merge, start with the preview step below.

## Install in the adopting repository

Keep the two standard callers unchanged. Review [the optional example](examples/project-operation.yml) and copy it to `.github/workflows/project-operation.yml`. Its exact path is checked. The project maintains this workflow and updates its AE pin explicitly. Use a protected main-only `project-operation` environment. If the task calls a service, give it a least-privilege `PROVIDER_TOKEN`. Protect main and the operation refs against deletion, force pushes and unauthorized changes. Retain the controller commits when merging AE upgrades.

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

1. `.engineering/execute.py` runs the approved task and receives any required service credential. Select a fixed adapter by `order.operation`. Use `order.inputs` with `order.revision` and the exact `order.limits`. Refuse to start if the approval expired or the job cannot stay within the time, unit and cost ceilings. Run once, wait for completion and store the output under the approval digest and run ID. Exit nonzero on failure or uncertainty. For remote jobs, use the digest as the service idempotency key and enforce limits at the service. A runner timeout cannot stop independent remote work.
2. `.engineering/verify.py` runs on a fresh runner without the execution credential. Locate the actual result independently by approval and run, check its provenance and every declared condition, and hash the verified bytes. Give this job separate read-only access if needed. Append a single line to `GITHUB_OUTPUT` with `evidence=` followed by compact JSON containing `approval` (digest), `run` (integer), `sha256` (64 lowercase hex digits) and `checks` (exact map of check names to booleans). Only all-true checks qualify. The project verifier is trusted to perform real checks. AE validates the report and binding.

## Preview and authorize

1. Review and merge the task checkpoint onto main with explicit merge approval. Keep the original owner-authored issue unchanged, open and labeled `autonomous`. The task must be ready for review or waiting at the next deployment or spend milestone after verified prerequisites. A draft alone cannot supply executable project code.
2. As owner, dispatch **Project operation** on main. Enter the issue number, operation (for example `export`), parameters (for example `{"count":2,"format":"csv","fast":false}`), a Unix expiry within 24 hours and `preview`. Inspect the order printed by the claim job. Preview makes no claim and releases no provider credential.
3. To authorize that one request, dispatch again with the same inputs and replace `preview` with its 64-character approval digest. Any revision, task, operation, input, limit, check or expiry change requires a new preview. The digest identifies the order. GitHub authenticates the owner. Replies and plan approval cannot substitute for this dispatch.
4. Follow the receipt link in the run summary. AE creates `operations/issue-N/NAME` from the reviewed revision with a task-side `operations/NAME.json` receipt. The task snapshot and main stay unchanged. A confirmed claim allows the project job to start after another eligibility check. The record job can finish after approval expiry.

## Recovery

| Receipt | Meaning | Action |
| --- | --- | --- |
| DISPATCHED | A claim exists. The task may have started or even finished. | Inspect the run, outputs and any remote activity by digest. |
| FAILED | Execution, verification or evidence validation failed. | Reconcile partial effects and costs before considering any new work. |
| VERIFIED | The independent report matched the order and passed. | Inspect the evidence and result before deciding what to do next. |

One claim is allowed per issue and operation name, even after a new approval, revision or failed run. Keep the ref. Never delete it to retry. If the runner lost a response, check for the ref even when the summary link is missing. A fresh attempt requires separate owner review and a new task after reconciliation. No automatic continuation, merge or rollback occurs. This protects against duplicate dispatch while the claim exists. Keep the ref and ensure that duplicate requests cannot repeat side effects.
