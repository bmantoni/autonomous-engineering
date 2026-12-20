# Autonomous Engineering

[Design principles and feature specs](docs/README.md) · [Implementation map](docs/project-context.md) · [Development journal](docs/development-journal.md)

Track an engineering issue across processes, give reviewers a readable progress report and resume from the last verified checkpoint. The Python controller works locally with any GitHub repository identifier. The [reusable intake workflow](REUSABLE.md) opens a tracked draft in a second repository. Hosted coding remains limited to reviewed task policies.

## From issue to review

[Roadmap #65](https://github.com/bmantoni/autonomous-engineering/issues/65) describes the target lifecycle. The [standard integration](REUSABLE.md) supports intake, optional budgeted planning and owner review. Approving the plan authorizes verified commits to the draft PR within the approved milestones, project policy and shared budget. The owner can approve, pause, resume or request changes in ordinary PR comments. Project operations and merges still require separate approval. Existing execution trials need separate configuration.

```mermaid
flowchart TD
    A[Create GitHub issue] --> B[Apply autonomous label]
    B --> C[AE investigates repository]
    C --> D[AE creates draft PR and milestone plan]
    D --> E{Owner approves plan?}
    E -->|Revise| C
    E -->|Approve| F[Implementation worker]
    F --> G[Independent verification]
    G -->|Changes needed and authorized| F
    G -->|Passed| H[Commit and checkpoint]
    H --> I{Next action}
    I -->|More work| F
    I -->|Question| J[Owner responds on PR]
    J --> F
    I -->|Project operation| K[Owner authorizes a project operation]
    K --> L[Execute and verify]
    L --> I
    I -->|Complete| M[Final review and owner-approved merge]
    G -->|Blocked or budget exhausted| N[Pause for owner review]
```

## Who does what

The table describes the target lifecycle above. Project guidance in `AGENTS.md` helps both agents make decisions. A mandatory restriction needs an independent check in the controller or the execution environment.

| Responsibility | Codex Planning Agent | Codex Implementation Agent | AE Controller | Guardrails |
| --- | --- | --- | --- | --- |
| Investigate the issue | Trace requirements through code, tests and docs | Recheck assumptions against current files | Pin the issue and repository revision | Read-only planning, filtered inputs |
| Apply project guidance | Identify applicable root and nested rules | Follow conventions for affected files | Enforce configured policy | Instructions cannot grant permissions |
| Define milestones | Propose dependencies, scope, risks and checks | Flag missing prerequisites | Validate coverage, citations and ordering | Owner reviews the exact plan revision |
| Start work | Identify required capabilities | Take one approved milestone | Verify approval and reserve budget | Stop on stale state or an uncertain attempt |
| Change code | Identify likely files | Propose source and test changes | Check paths and change limits | Isolated workspace without publishing credentials |
| Verify behavior | Specify measurable outcomes | Run bounded checks and report failures | Independently verify the candidate | Agent reports alone cannot establish success |
| Handle uncertainty | Raise design questions | Report blockers and partial work | Pause and authenticate owner replies | No implicit expansion of scope or budget |
| Hand off progress | Explain dependencies | Return a diff and check results | Record verified progress for the next worker | Reject stale or conflicting checkpoints |
| Deploy or merge | Identify project operations | Describe any required follow-up | Check publication and operation approvals | Explicit owner authorization |

### From approval to verified commits

After [plan approval](#record-a-plan-decision), each eligible milestone gets a fresh implementation agent. It reads the current draft files, accepted evidence and remaining scope, then proposes exact edits. A separate verifier runs project checks. The controller commits passing changes and progress to the draft before the next agent starts.

Set up [project verification](docs/project-context.md#independent-verification-and-publication) and the [shared budget](BUDGET.md) before approving. The current worker handles ordinary edit-and-test milestones in plan order. It stops at the approved boundary, a blocker, a missing prerequisite or a separate approval gate. Completing the plan leaves the draft for owner review.

### When should I register a project operation?

**Register a task when you want AE to propose it, wait for your separate approval and record a verified result.** The deciding factor is the outcome you want AE to manage. The work can run on a build runner or use a separate service.

- **Build and test every PR** — keep your existing CI. Use [project verification](docs/project-context.md#independent-verification-and-publication) for checks AE must pass before committing changes.
- **Deploy a specific revision** — register the deployment if you want AE to coordinate that decision. If your existing workflow already deploys on merge and you want to keep that behavior, leave it alone.
- **Package a release** — a throwaway test build can stay in CI. Producing a retained release archive for approval and verification can be an operation, even when all the work happens on one runner.

For a [runner-only build or release package](OPERATIONS.md#try-a-local-package), choose `local` with a zero provider spending ceiling. The owner approves the task and a separate job verifies the artifact. No deployment access or provider credential is needed. Normal GitHub usage charges may apply.

Registration is optional. AE reads the operations you declare in `.engineering/operations.json`. It cannot register an existing GitHub Actions workflow by filename alone. See [how to reuse existing automation](OPERATIONS.md#reusing-an-existing-workflow) and [agent-assisted setup](OPERATIONS.md#agent-assisted-setup).

## Install in another repository

From a reviewed AE checkout, run the following against a topic branch in your project. See [installation, upgrade and rollback](REUSABLE.md) for permissions and compatibility.

```sh
python -B -m autonomous.adopt install ../project
python -B -m autonomous.adopt check ../project
```

Review the two workflows and `.engineering/ae.json` together in the project's PR. To adopt a later reviewed version, run `python -B -m autonomous.adopt upgrade ../project` from that AE checkout. Local edits to managed files block upgrades.

## Try a task locally

From the root of a trusted checkout, run this example with Python 3.11 or newer. It uses the standard library, makes no network requests and removes its scratch files when it exits.

```python
from tempfile import TemporaryDirectory
from autonomous import TaskStore

with TemporaryDirectory() as root:
    task = TaskStore(root, "example/project", 42)
    state = task.create(
        requirements="Export CSV",
        criteria=["Round-trip a Unicode row"],
        branch="task/issue-42",
        next_action="Plan the writer",
    )
    state = task.apply(state["revision"], "plan", title="CSV writer",
                       criterion=1, next_action="Implement the writer")
    task.apply(state["revision"], "begin", milestone=1,
               next_action="Write the code")
    resumed = TaskStore(root, "example/project", 42)
    assert resumed.load()["status"] == "IMPLEMENTING"
    print(resumed.tracker.read_text(encoding="utf-8"))
```

The report should show the active milestone and next action. The branch name is recorded as metadata. This example creates no Git branch and runs no coding agent.

For your project, use a persistent working directory, your repository name and the issue number. Call `create` once. On subsequent runs, call `load()` and use the returned revision for the next transition. If another writer wins, reload and reassess before repeating any work. See the [controller guide](CONTROLLER.md) for verification, suspension and recovery.

## Inspect a local task

From the checkout root, use the issue number on the current task branch.

```sh
python -m autonomous status --issue 15
python -m autonomous history --issue 15 --json
python -m autonomous validate --issue 15 --json
```

All commands support `--json` and `--repository OWNER/REPO`. Specify the repository when an issue number occurs in multiple stores. Status shows the revision, verified and total milestones and next action. History lists revisions, timestamps and actions in order. Both use the replayed checkpoint even when the Markdown report is stale.

Validation additionally compares `progress.md` with the reconstructed report, allowing platform line endings. No command repairs files. Exit codes are 0 for success, 1 for inconsistent data or ambiguous selection, 2 for argument errors and 3 for missing or unreadable checkpoints. With `--json`, result and checkpoint error objects go to stdout. Argument errors use stderr. Run `python -m unittest test_cli test_inspection` to check the interface.

## Start a hosted task in the trial repository

1. Give an open, unlocked issue a clear description and a checklist like this one.

   ```markdown
   ## Acceptance criteria
   - [ ] Export a row containing Unicode characters.
   - [ ] Read it back without losing characters.
   ```

2. The repository owner applies the `autonomous` label or dispatches **Engineering issue intake** on main with the issue number. Check [intake permissions and setup](INTAKE.md) first.
3. Open the resulting draft PR on `task/issue-N` and follow its progress link. Intake stops at `PLANNING`. It uses GitHub Actions and makes no paid model calls.

A new issue needs its own reviewed plan, permitted files, independent checks and spending authorization before hosted execution. For intake in a second repository, install the [pinned caller](examples/engineering.yml) using the [adoption guide](REUSABLE.md).

## Request a milestone plan

The [optional hosted planner](PLANNING.md) proposes ordered milestones for a fresh intake. Codex explores a read-only checkout of the intake revision and consults project `AGENTS.md` guidance, including rules scoped to proposed changes. Each milestone lists proposed paths, evidence, checks, owner questions and capabilities. The publisher validates the proposal and pauses for owner review. A label alone carries no spending authority.

Before upgrading, review [what the planner receives](PLANNING.md#repository-aware-planning) and update the intake and review callers together. The agent chooses which eligible files to read and can send their contents to the model. Use only repositories cleared for that access.

For automatic proposals across issues, the owner can opt into a [shared autonomy budget](BUDGET.md). Once configured, applying the label triggers planning through GitHub Actions. Every plan still stops for review.

## Record a plan decision

The standard installer includes the [review caller](examples/plan-review.yml) as
`.github/workflows/plan-review.yml` on the caller's default branch `main`. Allow the pinned
reusable workflow and checkout action. The controller repository must be readable with
the caller token. This version supports personal repositories owned by the reviewer.

**Owner-only access on public repositories.** The repository owner must open the issue, apply the `autonomous` label for automatic intake and post the replies that steer the task. Labeling a visitor's issue does not enroll it. To act on a public report, open your own issue with the requirements you reviewed. The standard workflows support personally owned repositories. Collaborators have no delegated authority.

Before the first reply, run **Review engineering plans** on main with **check** selected.
This checks whether the protected environment supplies the key without reserving a call.
Answer in your own words, in any order. Each standard review comment can contain up to 10,000 characters including whitespace. If it is longer, AE asks for a shorter new comment without reserving a slot. One comment can address several questions.
The model identifies which questions you answered using one budget slot, even for a list.
For recovery after a failed interpretation, see [retry an owner reply](REUSABLE.md#retry-an-owner-reply).

Read the proposal and reply with a new top-level comment on the draft PR. The owner can use ordinary language. AE checks the live comment within 15 minutes and ignores edited replies for authorization.

| Example owner reply | What AE does |
| --- | --- |
| “Looks good, go ahead!” | Approves the whole current plan if every milestone has the ordinary review gate. |
| “Let's do the first three milestones.” | Approves milestones 1–3, subject to the same gate. |
| “Actually, let's pause here.” | Pauses work. A running paid attempt may already have consumed a slot. |
| “Yes, continue.” | Resumes eligible work within the existing approval. |
| “1. Use CSV.” | Uses the interpreter to identify the answered question. Other questions stay open. |
| “I like it, but let's keep the resolution configurable.” | Requests a revision. A new proposal requires a fresh decision. |
| “Stop.” | Cancels the task. |

The planner revisits the proposal as you answer. It explains what changed, recommends a course of action and identifies what someone needs to provide later. It asks about the next milestone only. You can request advice before approval, for example “What limits would you suggest based on the measurements?” Review a revised proposal before approving any work.

### Choose which files AE can change

For a new project, review a single shared .engineering/verification.json policy on main. For example, this small Python project keeps its release scripts, infrastructure and trusted test harness off limits.

~~~json
{
  "protected": ["scripts/release", "ops", "tests/trusted"],
  "checks": [{"name":"smoke","python":"import app\nprint(app.health())","stdout":"ok\n"}]
}
~~~

Use your own independent checks. Each entry is a repository-relative file or directory, matched case-insensitively including descendants. Omit trailing slashes. Wildcards are unsupported. An empty array still applies the [built-in exclusions](autonomous/path_policy.py), including hidden paths, agent instructions, common credential names and common infrastructure files. Add your own sensitive paths, CI entry points and trusted scripts. These rules limit writes. They do not hide content from the worker.

The owner approves the milestone outcome. Listed files are estimates. The worker can propose other ordinary text files needed for that step. Actual files appear in the verification receipt and draft diff. Tests cannot determine whether every change serves the goal. Review the diff before merging.

For strict file boundaries keep the existing editable list instead. Never combine the two modes. Before switching, separate test selection from edit permissions. A trusted script receives PROTECTED in the new mode and EDITABLE in the old mode. Existing approvals keep their original file limits. Use a new plan for broader access.

**Approval can start paid work immediately.** Approving through 3 can spend up to three execution slots. The issue must stay open, unchanged and labeled `autonomous`. Each automatic milestone needs edit and test capabilities and must fit `.engineering/verification.json`. No reply authorizes a deployment or merge.

Clear controls take no interpretation slot. An ambiguous reply can spend one [shared slot](BUDGET.md) for interpretation. Before approval, requesting a change or answering even one planning question can spend one more slot on a revised proposal. Once approved, a scope change blocks further work and leaves verified commits intact. For example, “I think we're good to start, although I'm a little concerned about performance” can be interpreted as approval. Interpretation can misread intent. The controller checks the owner, original issue, label, exact proposal, milestone boundary and available budget. Each worker reserves its own slot. A resume keeps the original boundary. Project operations and merges require separate explicit authorization.

### Optional precise commands

Use the proposal commit for approval or revision and the current draft head for recovery. Replace SHA with the full commit ID.

```text
/approve-plan SHA through 3
/revise-plan SHA Clarify how the offline preview will be checked.
/resume-plan SHA
```

If a run stops, inspect the draft and [ledger](BUDGET.md#audit-and-revocation) before continuing. A paid attempt without a verified checkpoint stays reserved. Old review-only approvals stay paused after an upgrade. See [owner replies](docs/project-context.md#owner-replies-on-standard-task-drafts) and [continuation and recovery](docs/project-context.md#automatic-milestone-continuation).

The [execution guide](EXECUTION.md) describes how workers reserve slots from
the same allowance as planning, steering and replanning. The [scoped worker](EXECUTION.md#scoped-worker)
can be exercised locally with a simulated adapter. The standard review workflow invokes the multi-file worker automatically.
Run `python -B -m unittest test_verification` to exercise the [independent
verifier and task writer](EXECUTION.md#independent-verification). Docker and the
preloaded pinned image are required for the isolated integration test.

Run `python -B -m unittest test_handoffs` to simulate [automatic milestone
continuation](EXECUTION.md#automatic-continuation). A second worker reads the file
accepted from the first. The controller stops at the end of the approved scope.
This test uses in-memory GitHub and worker adapters. Hosted scheduling is opt-in.

Run `python -B -m unittest test_owner_replies` for [owner steering at milestone
boundaries](EXECUTION.md#owner-steering). A fresh reply can pause or stop work,
request a revision or resume an existing approval. These tests simulate GitHub
comments and model interpretation. For decisions after the approved prefix, use the separate consultation workflow below.

## Review the execution trials

- [Worker](WORKER.md) covers one proposed code change, isolated checks and publication.
- [Continuation](CONTINUATION.md) covers two milestones and interruption recovery.
- [Steering](STEERING.md) covers owner replies, expiration and invocation limits.

For paid trials, restrict the `codex-spike` environment to main, store `OPENAI_API_KEY` there and confirm an external spend limit. Workflow timeouts and invocation counts cannot guarantee a dollar ceiling. A review-ready checkpoint still requires human review and explicit merge approval.

For implementation details, see [project context](docs/project-context.md). The [development journal](docs/development-journal.md) links the live results, including the original [hosted experiment](TRACKER.md) and [cross-run recovery](RECOVERY.md).

## Hosted milestone execution

A project can pin the [read-only preflight](.github/workflows/reusable-preflight.yml) and
[one-milestone workflow](.github/workflows/reusable-milestone.yml) in its own manual
workflow. The project owns the reviewed policy, build instructions and checks under
`.engineering/`. The framework handles approval replay, shared budget reservations,
job isolation and verified publication. See the [deployment contract](EXECUTION.md#hosted-deployment).

Preflight checks key availability and capacity, then tests the project fixtures without
requesting inference or writing a reservation. Execute mode requires explicit spending
authorization. A partial dispatch stops for investigation. Do not retry it automatically.

## Owner questions after approved work

Pin [the consultation workflow](.github/workflows/reusable-consultation.yml) in a caller
with a manual boolean input named `enable` and an `issue_comment.created` trigger.
Filter to the owner and the intended draft. Serialize with the task's other writers.
Use the same engineering-planner secret and AUTONOMY_BUDGET as planning.
Grant contents and pull requests write access and issues read access to the caller.

Supply `.engineering/steering.json` on main alongside the existing policy. Set `head`
to the reviewed checkpoint SHA, `intro` to the planning context and `questions`
to one to eight distinct yes/no questions. The next milestone must require clarification.
After explicit approval, dispatch once on main with enable checked. The bot posts a
question on the draft. A new top-level owner comment of up to 1,000 characters can
use one paid slot, with one more reply allowed for clarification within 24 hours.
Wait for the bot before following up. Never post credentials.

Simple pause, stop and revision requests are handled without inference. A model
can record yes, no or unclear per question, pause or flag a revision. All outcomes
leave execution closed. Inspect the tracker and ledger after failures. There are
no automatic paid retries. Run `python -m unittest test_consultation` for offline tests.

### Planning reply corrections

Planning replies can request changes and answer individual questions together. A revision request keeps execution blocked.

### Resume a verified draft after a failed attempt

Read the bot's comment and the signed receipt. The comment separates the worker's explanation from each independent check. A worker should choose reversible implementation details and document assumptions. Escalate missing permissions, concrete prerequisites and material decisions.

After addressing the cause, the owner can post `/resume-plan FULL_FAILED_DRAFT_SHA` on the open task PR. This spends a fresh budget slot for the failed milestone and continues through the existing approval boundary. Successful milestones stay accepted. A missing receipt, revoked approval or exhausted budget prevents recovery. No automatic retry follows a failure.

For an upgrade during execution, list the exact trusted older main SHAs in `accept_history` in the project's verification policy. Review the historical checks before doing so. New work always uses current policy. The optional `wheels` list takes binary dependencies pinned as `package==1.2.3 --hash=sha256:FULL_DIGEST` for Linux amd64 CPython 3.12. Include all dependencies. A check can use `script` instead of inline `python` to load a reviewed Python filename from main's `.engineering/` directory. It receives `EDITABLE`, the current policy paths. Use it to run tests added on the task branch.

### Offline test diagnostics

In `.engineering/verification.json`, use optional `test_context` (one line, up to 600 characters) to tell workers which dependencies, fixtures and limits are available. One check may select `"profile": "extended"` for 240 seconds, two CPUs, 2 GiB of memory, 512 MiB of temporary storage and 128 processes. The default is 60 seconds, one CPU, 256 MiB, 96 MiB of temporary storage and 32 processes. Both use a read-only project with networking disabled.

On failure a test runner can print lines such as `AE_TEST failure tests.test_example.Case.test_roundtrip` to stdout and exit nonzero. Use a public dotted identifier. Supported categories are `failure`, `error`, `skip`, `missing`, `empty`, `timeout`, `import` and `unexpected_success`. AE validates up to five identifiers per check and shows them in the receipt and draft discussion. Keep paths, assertion values, logs and private data out of identifiers. Worker retries receive the previous failed checks for their milestone as advisory context.

### When the next milestone needs a project operation

After the last approved edit passes, AE checks the next planned milestone against both the draft and current project catalogs. For a matching operation it asks the owner about that operation’s scope, inputs, checks and limits on the draft PR. An explicit reply such as `Approve milestone 3` records scope agreement in the discussion. The task stays paused. An enabled local operation can run on a pinned draft after an exact owner dispatch. Provider operations still require the reviewed checkpoint on main.

If an older installation left a generic completion message, the owner can post `/next-step FULL_DRAFT_SHA` to request the current question without spending a call or changing the draft.

### Independent review before merging

When an approved group of milestones is verified, the owner can run **Review engineering plans** on main, select **code-review**, enter the open draft PR number and full draft SHA, and leave the comment field blank. This spends one shared budget slot. There is no automatic paid retry for the same PR, draft and main revision.

A fresh read-only Codex agent reviews the cumulative diff, fork point, current main and draft alongside the issue, acceptance criteria, saved answers, plan and verified handoffs. It looks for cross-file problems including packaging, workflow pins, integration and missing tests. Review is limited to eligible text files. A separate publisher rechecks the pinned revisions before posting advisory findings on the PR. This does not count as a GitHub approval, test pass or merge.

For pre-merge operations see [checking a pinned draft](OPERATIONS.md#checking-a-pinned-draft).

### Correcting independent review findings

After reviewing the bot's findings, the owner can comment `/fix-review FULL_DRAFT_SHA REVIEW_COMMENT_ID` on the same draft. The ID is the number after `#issuecomment-` in the review link. This requests one worker for all findings and consumes one execution slot. Only the completed, approved edit and test milestones contribute files. The current shared verification policy must allow them all. Projects with separate policies per milestone cannot use a combined correction.

AE publishes edits only after verification passes. The original milestones stay complete. A failed check records a receipt and blocks the task for manual investigation. There is no automatic retry. Request a fresh independent review on the new SHA before authorizing a separate project operation.

### Choosing how to finish a review

An independent review lists findings in priority order. On follow-up, the reviewer accounts for every previous item by number, checks changed files, and checks the cumulative integration for regressions. Read the evidence before accepting a resolution. Minor findings alone never restart the loop.

| Owner choice on the draft | What happens |
| --- | --- |
| `/review-options DRAFT_SHA` | Get local commands for an existing review, including one posted before this upgrade. No model call. |
| `/handoff-review DRAFT_SHA FIX_SHA` | Import one commit, independently verify it, publish passing edits, then use one available review call. Always stop for owner judgment. |
| `/proceed-review DRAFT_SHA MAIN_SHA` | Acknowledge **all** remaining findings from the latest matching review and show the next owner decision. No model call. |

Use the full commit IDs in a new owner comment. The plain wording `Proceed despite findings on DRAFT_SHA MAIN_SHA` also works. You can choose this even for a recurring major finding you deliberately leave unresolved. The decision stays visible on the PR. It applies only to that reviewed pair. It cannot clear a failed verification, approve an operation or merge. If main has changed, refresh the independent review before acknowledging risk.

For a manual pass, use the exact fetch and branch commands in the review. Give Codex the findings and approved paths, or edit them yourself. Keep protected changes on a separate PR against main. Stage only the intended changes and inspect the diff. With a trusted sibling checkout of this AE version and Docker running Linux containers, run `python -B ../autonomous-engineering/check_staged.py DRAFT_SHA MAIN_SHA` from the project root. This checks the Git index against the trusted main policy. Image setup may download pinned dependencies. Checks run offline. Without Docker, run the project's local tests and rely on hosted verification before publication.

Push a single direct child commit to a new branch in the same repository. Only regular text additions and edits in the approved prefix are supported, within the usual proposal limits. Never push directly to the signed draft. Use the printed fix SHA for the handoff reply. The controller records the import in the shared ledger with zero implementation calls. One review slot must be available. A failed check stops publication of edits and the review. Inspect the receipt before requesting recovery.

### Automatic correction and independent review

On an open verified draft, the repository owner can comment `/review-loop FULL_DRAFT_SHA REVIEW_COMMENT_ID` to start from an existing independent review. Select the exact review on that draft, including when main has advanced. Only a blocker or major finding on a draft file within the approved scope qualifies. A worker may address accompanying minor findings within that scope. Use `/fix-review` for a single correction without follow-up review.

Each pass uses one worker slot and one fresh read-only reviewer slot if verification succeeds. The worker must have room for both in the shared budget. Each call is charged separately, so concurrent work can still exhaust the budget. The controller publishes only verified changes. It repeats once only if a prior serious in-scope finding was resolved or downgraded, another eligible serious finding remains and two calls were still available at review reservation. The maximum is four calls. Check the final review for minor and out-of-scope findings even when the loop stops early.

A newer owner comment, changed approval, moved head or main, failed verification or exhausted budget stops further work. The loop does not retry failed calls, advance milestones, approve operations or merge. Review existing operation evidence against the exact commit and request fresh evidence for a changed draft.

### Recovering a failed correction

After a correction fails verification, inspect its receipt and address the cause. On the open draft, the owner can post `/resume-review FULL_FAILED_DRAFT_SHA`. AE verifies the failed checkpoint and the original review, then assigns the findings to one fresh worker. Rejected edits are absent. The worker receives prior failed checks. A passing correction gets one independent review and stops, even if findings remain. Allow two shared budget slots. A failed attempt requires a new owner request.

Offline checks run without network access as an unprivileged user with read-only source. Temporary space is writable and mounted `noexec`. Mock external process calls in tests and check their arguments and outputs. Do not launch temporary executables.

Trusted test runners may extend a diagnostic with a recognized exception type and optional test line, for example `AE_TEST error tests.test_job.Case.test_run PermissionError L42`. See `diagnostic_lines` in `autonomous/independent.py` for allowed values. Keep exception messages, local paths, test data and tracebacks out of diagnostics.

If a recovery reserves a slot and the workflow fails before publishing a receipt, the draft SHA stays unchanged. After resolving the cause, the owner can post `/resume-review FULL_FAILED_DRAFT_SHA after RUN_ID`. Use the numeric ID from the failed Actions URL. The trusted claim job uses `actions: read` to confirm the named run failed. The ledger must match the latest interrupted attempt for this draft and review. The old reservation stays counted. The new request needs room for a worker and reviewer.

## Recover a blocked initial proposal

Inspect the failed publication step and budget ledger. If the original JSON is available and safe to publish, the repository owner can post this comment on the same draft. Replace both identifiers and the placeholder.

```text
/recover-proposal FULL_BLOCKED_HEAD_SHA ORIGINAL_RUN_ID
~~~json
PASTE_JSON_OBJECT_HERE
~~~
```

The reply is public on public repositories. Never paste logs, secrets or private inputs. AE checks the signed history, original reservation, current issue and cited files. The owner supplies the JSON, so compare it with the original. AE cannot certify that it was copied verbatim. Recovery spends no new model calls and stops for owner review. If validation fails, the blocked draft stays unchanged.

## Reviewing a plan

The draft opens with the proposed outcome, numbered steps and a recommendation when useful. Answer the current question in your own words. If the plan is ready, you can approve it or select just the first few steps. Approval can spend budget and publish verified edits to the draft.

Open **More context** for supporting advice. In the progress report, expand a milestone for its checks, risks, files and permissions. The full proposal remains available for inspection.

## Hand off a failed implementation milestone

Start a local branch at the failed draft head. Commit one fix within that milestone's approved paths and push the branch to the same repository. Keep the signed draft untouched. The owner can comment on the draft with `/handoff-milestone FAILED_HEAD_SHA FIX_COMMIT_SHA` using both full commit IDs.

AE checks the direct parent and exact changed files, reconstructs the edits and runs independent verification. The import consumes no model call. If it passes, subsequent approved milestones can use the original budget. A failed check stops the chain. Use `/resume-plan FAILED_HEAD_SHA` instead to request a paid reimplementation.
