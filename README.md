# Autonomous Engineering

Track an engineering issue across processes, give reviewers a readable progress report and resume from the last verified checkpoint. The Python controller works locally with any GitHub repository identifier. The [reusable intake workflow](REUSABLE.md) opens a tracked draft in a second repository. Hosted coding remains limited to reviewed task policies.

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

The [optional hosted planner](PLANNING.md) proposes ordered milestones for a fresh intake. The controller checks coverage and pauses for owner review. A label alone carries no spending authority.

For automatic proposals across issues, the owner can opt into a [shared autonomy budget](BUDGET.md). Once configured, applying the label triggers planning through GitHub Actions. Every plan still stops for review.

## Record a plan decision

After adopting the hosted planner, install the [review caller](examples/plan-review.yml) as
`.github/workflows/plan-review.yml` on the caller's default branch `main`. Allow the pinned
reusable workflow and checkout action. The controller repository must be readable with
the caller token. This version supports personal repositories owned by the reviewer.

Read the proposal on the open task draft. Copy its full 40-character commit SHA from
the proposal link and confirm it is still the head of the draft. Leave one new top-level
PR comment using one of these forms, replacing SHA with that commit.

```text
/approve-plan SHA through 3
/revise-plan SHA Clarify how the offline preview will be checked.
```

Approval covers milestones one through the specified number, inclusive. Each must have
the review category. Revision requests accept a single line up to 1,000 characters.
Keep the issue open, unchanged and labeled `autonomous`. The workflow checks the live
comment within 15 minutes. Edited comments and reruns are ineligible.

Read the Decisions section of the updated progress report. Both choices leave the task
paused. Neither starts a worker, spends a planning slot or revises the plan automatically.
One decision is recorded per fresh proposal. If a run fails, inspect the branch before
posting another comment. Never reset the branch to reuse an approval.

The [execution guide](EXECUTION.md) describes how workers reserve slots from
the same allowance as planning, steering and replanning. The [scoped worker](EXECUTION.md#scoped-worker)
can be exercised locally with a simulated adapter. Hosted workers are pending integration.
Run `python -B -m unittest test_verification` to exercise the [independent
verifier and task writer](EXECUTION.md#independent-verification). Docker and the
preloaded pinned image are required for the isolated integration test.

Run `python -B -m unittest test_handoffs` to simulate [automatic milestone
continuation](EXECUTION.md#automatic-continuation). A second worker reads the file
accepted from the first. The controller stops at the end of the approved scope.
This test uses in-memory GitHub and worker adapters. Hosted scheduling is pending.

Run `python -B -m unittest test_owner_replies` for [owner steering at milestone
boundaries](EXECUTION.md#owner-steering). A fresh reply can pause or stop work,
request a revision or resume an existing approval. These tests simulate GitHub
comments and model interpretation. The visualizer does not yet listen for these
replies.

## Review the execution trials

- [Worker](WORKER.md) covers one proposed code change, isolated checks and publication.
- [Continuation](CONTINUATION.md) covers two milestones and interruption recovery.
- [Steering](STEERING.md) covers owner replies, expiration and invocation limits.

For paid trials, restrict the `codex-spike` environment to main, store `OPENAI_API_KEY` there and confirm an external spend limit. Workflow timeouts and invocation counts cannot guarantee a dollar ceiling. A review-ready checkpoint still requires human review and explicit merge approval.

For implementation details, see [project context](docs/project-context.md). The [development journal](docs/development-journal.md) links the live results, including the original [hosted experiment](TRACKER.md) and [cross-run recovery](RECOVERY.md).

## Visualizer integration trial

[The example caller](examples/visualizer-local.yml) is specific to visualizer issue 39 and draft 40. It requires the reviewed approval, the autonomous label, the engineering-planner key and at least three available AUTONOMY_BUDGET slots. Run **Visualizer local milestones** on main as the repository owner. The default **preflight** reads the draft and ledger, checks key presence and runs three offline fixtures on a hosted runner. It makes no model request or repository write.

Only after separate spending approval, **execute** repeats preflight and can start up to three Codex workers. Each consumes one shared slot before inference. Review the verification receipts and progress on the draft. A failure or partial run needs investigation. This trial begins at revision 19 only and cannot resume by rerunning a job. No Modal integration is enabled.
