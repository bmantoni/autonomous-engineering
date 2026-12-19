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

## Choosing an approval category

| `approval` | Use it for | `max_cost_cents` | Workflow access |
| --- | --- | --- | --- |
| `local` | Build, package or generate a report on the runner | Exactly `0` | No provider token or deployment environment |
| `spend` | A separately budgeted service job | Positive ceiling | Protected project environment and provider token |
| `deployment` | Change a running environment or publish a release | Positive ceiling | Protected project environment and provider token |

All three require an owner preview and manual approval. A local package is a file for review. Publishing it to a registry is a separate decision. The zero ceiling authorizes no provider spending. Normal GitHub runner and artifact storage charges may still apply. The runner has network access, so review the build scripts and dependencies. The catalog cannot prevent arbitrary project code from contacting a service.

## Try a local package

The [working example](examples/local-package) builds a ZIP with the reviewed README and source revision. It needs Python 3.11 or newer, a `README.md` on main and no provider account. Here, local means on the GitHub Actions runner. It does not start a process on the owner's laptop.

1. On a project branch, copy [the workflow](examples/project-operation.yml) to `.github/workflows/project-operation.yml`. Copy [operations.json](examples/local-package/operations.json), [execute.py](examples/local-package/execute.py) and [verify.py](examples/local-package/verify.py) into `.engineering/`. If files already exist, integrate the example by operation name and preserve existing handlers.
2. Allow the pinned checkout, upload-artifact and download-artifact actions in your repository. Skip the provider environment and token for local-only projects. Run the [setup check](#agent-assisted-setup) and review the diff before merging.
3. Follow [preview and authorization](#preview-and-authorize) with operation `package-docs` and parameters `{}`. The task must be ready for review or waiting at this exact local milestone. The owner reviews the zero ceiling, time limit and checks before approving.
4. On success, download the workflow artifact named `operation-RUN_ID`. Its `result.bin` is a ZIP in this example. Compare the SHA-256 of that file to the verified receipt. The template requests seven days of artifact retention. Treat artifacts as visible to repository readers and omit confidential output.

To use your own build, write a single ordinary file to the path in `AE_RESULT`. Bundle multiple outputs in an archive. The independent job downloads the artifact from the same run, hashes it and gives its own copy to the verifier through `AE_RESULT`. The verifier must inspect the contents and report that file's SHA-256. An absent file, failed check or hash mismatch prevents a verified receipt. A report file also works for a build that has no release artifact.

## What registration enables today

The owner reviews the proposed operation in the plan. The owner previews and approves the exact request on main. The task checkpoint must be merged first unless an isolated local candidate check is explicitly enabled. A plan approval or PR reply cannot start it. AE records one attempt per issue and operation name for main and one per revision pair for candidates, so use ordinary CI for repeated checks during development.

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

Keep the two standard callers unchanged. Review [the optional example](examples/project-operation.yml) and copy it to `.github/workflows/project-operation.yml`. Its exact path is checked. The project maintains this workflow and updates its AE pin explicitly. For `spend` and `deployment` only, use a protected main-only `project-operation` environment with a least-privilege `PROVIDER_TOKEN`. Protect main and the operation refs against deletion, force pushes and unauthorized changes. Retain the controller commits when merging AE upgrades.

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

The catalog is optional. Keep it under 32,000 bytes with 1–32 named operations. Use lowercase names starting with a letter, followed by letters, digits or hyphens, up to 40 characters. Describe when to use each operation in a single-line `purpose` of up to 240 characters. Choose `local`, `spend` or `deployment` using the [approval table](#choosing-an-approval-category). List 1–16 distinct check names. The planner reads this contract when proposing or revising work.

Every named input is required. Values can be bounded nonnegative integers, exact choices or booleans. Use immutable public IDs or content hashes for inputs like assets. Keep secrets, URLs with tokens, raw commands and sensitive data out of the policy, inputs and receipts. AE accepts up to 16 inputs, 16 checks, 3,600 seconds, 1,024 units and 1,000,000 cents. Choose much smaller project limits where appropriate.

Supply two reviewed project scripts. Both read the JSON environment variable `WORK` containing `order`, `approval`, `run`, `claim` and `path`.

1. `.engineering/execute.py` runs the approved task and receives any required service credential. Select a fixed adapter by `order.operation`. Use `order.inputs` with `order.revision` and the exact `order.limits`. Refuse to start if the approval expired or the job cannot stay within the time, unit and cost ceilings. Run once and wait for completion. For local operations write to `AE_RESULT`. For service jobs store the output under the approval digest and run ID. Exit nonzero on failure or uncertainty. For remote jobs, use the digest as the service idempotency key and enforce limits at the service. A runner timeout cannot stop independent remote work.
2. `.engineering/verify.py` runs on a fresh runner without the execution credential. Read `AE_RESULT` for a local job or find the service result by approval and run, check its provenance and every declared condition, and hash the verified bytes. Give this job separate read-only access if needed. Append a single line to `GITHUB_OUTPUT` with `evidence=` followed by compact JSON containing `approval` (digest), `run` (integer), `sha256` (64 lowercase hex digits) and `checks` (exact map of check names to booleans). Only all-true checks qualify. The project verifier is trusted to perform real checks. AE validates the report and binding.

## Checking a pinned draft

Use this optional path for local checks of public data with zero provider cost. Provider and deployment gates stay on main. Standard adoption manages the two engineering callers. The project owns its operation workflow and must opt in independently.

1. On trusted main, list the allowed catalog names in `.engineering/candidate-operations.json`, for example `["package-check"]`. Supply a reviewed `.engineering/execute.py` that writes a single JSON object of at most 4096 bytes to AE_RESULT. Include the candidate SHA in the report. Verify the report and candidate binding independently from main. Declare hash-pinned wheels in the main verification policy if necessary.
2. In the main-only owner-dispatched project workflow, add an optional string input `candidate_sha`. Pin all controller checkouts to the installed AE revision. Claim, execution and record need issue and pull-request read access. Keep only claim and record capable of repository writes.
3. For a candidate order, check out main at the approved revision into `project`, AE into `controller` and the exact order candidate SHA into `candidate-source`. Disable credential persistence. In the local job run `python -B -m autonomous.candidate` from controller with WORK, OPERATION_MODE=local, read-only GH_TOKEN and a fresh AE_RESULT file path. Skip the normal host execution steps. Never run candidate scripts on the host. The sandbox uses the main adapter, draft source, no network, no secrets and a temporary filesystem. Treat the resulting JSON as untrusted. Use a separate runner with main-only verification and the existing artifact digest protocol.
4. Preview as below with the full draft SHA. AE checks the original owner approval, signed receipts, exact draft head, prerequisites, current main revision and matching operation declaration. Approve the digest only after inspecting both SHAs, inputs, limits and checks. A moved draft or main requires a new preview. A successful receipt stays on a candidate-specific branch and never updates the PR or promotes a release.

## Preview and authorize

1. For main execution, review and merge the task checkpoint onto main with explicit merge approval. For a candidate, follow the isolated procedure above. Keep the original owner-authored issue unchanged, open and labeled `autonomous`. The task must be ready for review or waiting at the next named project operation milestone after verified prerequisites. Only the isolated local path accepts candidate code.
2. As owner, dispatch **Project operation** on main. Enter the issue number, operation (for example `export`), parameters (for example `{"count":2,"format":"csv","fast":false}`), a Unix expiry within 24 hours and `preview`. Inspect the order printed by the claim job. Preview makes no claim and releases no provider credential.
3. To authorize that one request, dispatch again with the same inputs and replace `preview` with its 64-character approval digest. Any revision, task, operation, input, limit, check or expiry change requires a new preview. The digest identifies the order. GitHub authenticates the owner. Replies and plan approval cannot substitute for this dispatch.
4. Follow the receipt link in the run summary. AE creates `operations/issue-N/NAME` from the reviewed revision with a task-side `operations/NAME.json` receipt. The task snapshot and main stay unchanged. A confirmed claim allows the project job to start after another eligibility check. Candidate verification must finish before expiry.

## Recovery

| Receipt | Meaning | Action |
| --- | --- | --- |
| DISPATCHED | A claim exists. The task may have started or even finished. | Inspect the run, outputs and any remote activity by digest. |
| FAILED | Execution, verification or evidence validation failed. | Reconcile partial effects and costs before considering any new work. |
| VERIFIED | The independent report matched the order and passed. | Inspect the evidence and result before deciding what to do next. |

One claim is allowed per issue and operation name, even after a new approval, revision or failed run. Keep the ref. Never delete it to retry. If the runner lost a response, check for the ref even when the summary link is missing. A fresh attempt requires separate owner review and a new task after reconciliation. No automatic continuation, merge or rollback occurs. This protects against duplicate dispatch while the claim exists. Keep the ref and ensure that duplicate requests cannot repeat side effects.

### Reviewing the next operation on the draft

When an approved sequence ends immediately before a registered operation, AE asks for scope approval on the task PR. The question comes from the matching draft and main catalog entries. Review the proposed limits before replying. The PR discussion is a record of intent only. Use the separate preview and dispatch process above for execution. A changed declaration needs review before AE can ask again.
