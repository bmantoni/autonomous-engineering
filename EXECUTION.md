# Execution reservations

The trusted controller shares one [AUTONOMY_BUDGET](BUDGET.md) across planning,
owner feedback, proposed revisions and execution. A plan review alone never
authorizes a model call. The hosted worker integration is still pending.

## Audit and recovery

In the caller repository, select branch `autonomy-budget/ledger` and open
`.autonomous/autonomy-budget.json`. The branch appears on the first reservation.
Count all purposes at the current expiry to calculate the remaining balance.
Each execution row identifies the issue and PR, approved proposal SHA, owner comment, scope, task head,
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

Run `python -B -m unittest tests.test_scoped_worker` from the repository root with PyYAML
installed. Tests use in-memory GitHub responses and an injected model stub. They
make no paid calls. Keep the repository variable unset for these checks.

1. Select a reviewed policy identifying the repository, issue, proposal, milestone,
   permitted files and optional JSON destination.
2. `scoped_worker.prepare` checks signed ancestry, replays both checkpoints, and
   checks the live approval, issue and draft. It accepts only milestone one.
   It reads regular files at the exact draft SHA, then reserves one execution slot.
   A revoked approval, changed head or expired deadline stops handoff. A successful
   debit stays consumed even when a later check fails.
3. `scoped_worker.run` passes one prompt to a trusted inference adapter. It checks
   expiry at startup and does not retry. Keep the original packet on the trusted side.
   The adapter must provide process isolation, deny tool access, keep publication
   credentials out of the model job and prevent reuse of a packet. An injected
   Python callback alone provides no sandbox.
4. `scoped_worker.candidate` accepts a short report and, only when specified, one new
   JSON object at an exact path. It returns an UNVERIFIED handoff bound to the
   request digest. Never run instructions from the report or accept it as test evidence.

Workers cannot publish changes or advance task state themselves.

## Independent verification

The [verifier](autonomous/verification.py) and [writer](autonomous/publication.py)
support the following library integration. The hosted adapter uses direct job outputs instead.

1. Select a trusted `Check` from a reviewed controller commit. Retain the original
   request outside the model job. Generate a fresh private 32-byte key for the
   attempt and deliver it only to the trusted verifier wrapper and writer. Never
   place it in job outputs, prompts, logs, task artifacts or the check container.
2. Run `verify` without a repository write token. The wrapper launches a read-only,
   unprivileged Docker container with network access disabled. Preload the digest
   in `autonomous.worker.IMAGE` on the runner. The check does not pull an image.
   Only selected file data and candidate fields go to standard input. The harness
   comes from the trusted controller. It must treat every input as data.
3. The wrapper compares a bounded JSON result to the expected facts and authenticates
   the outcome with HMAC-SHA256. The signature covers the check definition, original
   request and exact handoff through their digests. It authenticates the wrapper's
   decision. Job isolation and key distribution remain the caller's responsibility.
4. Run `publish` separately with write permission. It authenticates the result,
   rechecks the review, live issue and PR, selected inputs and execution receipt,
   then advances the task ref only by fast-forward. A stale or unauthenticated
   result must stop publication. If the response is lost, inspect the branch
   before considering any further action.

Look under the task directory at `verification/MILESTONE-RUN.json`. A passing
check records trusted facts and can add exactly the policy-selected JSON file.
A report-only check publishes facts alone. A failed check or runner error records
only a failure receipt. Raw model summaries and check logs stay out of the commit.
The writer commits the receipt, checkpoint, tracker and any accepted file together.
For milestone two and later, pass the trusted sequence of checks to the writer.

## Hosted deployment

Use a trusted owner-only workflow on main with `workflow_dispatch` and a `mode`
choice defaulting to `preflight`. Pin both reusable workflows by commit SHA.
Call `reusable-preflight.yml` first. Only for `execute`, chain one
`reusable-milestone.yml` job per approved stage with `needs`, one-based `stage`
and `parent` set to the reviewed commit for the first stage and the preceding
job's `head` output thereafter. Serialize by issue. Allow issues and pull requests
read access, contents read for preflight and contents write for execution.
Supply the named OPENAI_API_KEY secret and restrict engineering-planner to main.
Configure AUTONOMY_BUDGET at repository scope.

The caller owns these files at the exact main SHA of the dispatch.

- `.engineering/policy.json` contains repository, issue, pr, proposal SHA, review SHA,
  approval comment ID, inputs (text paths), optional metadata (blob paths) and stages.
  Use keys `proposal`, `review`, `comment` for the two SHAs and numeric ID.
  The ordered stages must match the entire approved prefix of 1 to 16 milestones.
- Each stage specifies a name and expected JSON object. Optional guidance describes
  project constraints. An optional output is a new JSON path and requires a fixture
  filename in the policy directory. Accepted files become later inputs.
- `.engineering/NAME.py` reads files and candidate as JSON on stdin and prints one
  JSON object. The framework compares that result to expected. Treat all input as data.
- `.engineering/Dockerfile` builds the offline Python check environment from the
  caller checkout. Limit the build context and review dependencies. Builds may need
  network access. Checks run without network, credentials or a writable root filesystem.

The claim and writer read policy files as data. Only the verifier and preflight run
the harness in Docker. The worker sees the approved milestone, issue, allowed snapshot
and project guidance. It never receives the fixture, harness or expected result from
the policy. Keep these files outside the allowed snapshot. The writer validates the
dedicated verifier job output against the exact request, candidate and check. Never
substitute a dispatch input or artifact for that direct output.

## Automatic continuation

The [handoff controller](autonomous/handoffs.py) uses the order in the reviewed
proposal. It never skips an earlier unverified milestone. Each dependency must
already be verified, and each milestone must fall within the approved prefix,
carry the review category and have a matching trusted check.

Use `advance` for a single fresh runner. It returns one reserved request or
`None` at a durable stop. Pass the original ordered checks to
`publication.publish(..., checks=checks)` after independent verification. Use
`drive` to coordinate repeated steps through trusted adapters. Its `next_run`
adapter must obtain a fresh owner-authorized run environment for each step.
The `execute` adapter coordinates the isolated jobs and returns the resulting
commit SHA only. The controller reloads the branch and authenticates that commit
before requesting another run. Never expose the writer or its credentials to
the worker. The test adapters are examples for offline use only.

| Observed result | Recovery |
| --- | --- |
| Passing receipt and another eligible milestone | Continue in a fresh run after checking the live approval and allowance. |
| Approved prefix complete | Wait for owner review. No further reservation is made. |
| Entire plan verified | Leave the draft ready for owner review. No automatic merge. |
| Failed check or runner error | Inspect the receipt on the blocked task. No automatic retry. |
| Expired or exhausted allowance | Preserve the last checkpoint. A new allowance can fund only an unreserved milestone. |
| Reservation without a committed result | Inspect the ledger and run. Treat the slot as consumed. |
| Lost response after publication | Read the latest branch head and recover from that commit. Verified work is skipped. |
| Missing check, changed approval, unverifiable history or exception | Stop and reconcile the discrepancy before scheduling work. |

Run `python -B -m unittest tests.test_handoffs` to exercise chained verification,
interrupted runs and scope boundaries without external services. The hosted workflow instead uses fresh jobs in a single dispatch.

## Owner steering

The [reply adapter](autonomous/owner_replies.py) is a controller library. A hosted
caller still needs to connect the question and comment events. The existing plan
review workflow continues to accept only its explicit review commands.

At a boundary with approved work remaining, trusted code can call `ask` to pause
the task and post a question on the draft. The checkpoint lands first. If posting
fails, inspect the current branch and PR before asking a fresh question. Do not
use this mechanism to interrupt a running worker. Cancel active jobs separately
and reconcile any outstanding reservation.

The owner answers the latest bot question with one new top-level PR comment.
The adapter checks the exact question and commit, comment author and identity,
open labeled issue, draft head and original approval. It accepts only an unedited
comment handled within 15 minutes on the original event attempt.

| Example reply | Effect |
| --- | --- |
| Please continue with the approved work. | Return to the existing milestone sequence. The controller checks policy and budget again. |
| Let's pause for now. | Remain paused and ask a fresh question. |
| Please revise the batch schedule. | Block and reference the revision request by comment ID. A revised plan needs separate review. |
| Stop this task. | Cancel the task. No further worker can be selected. |
| Yes, and deploy it too. | Stay paused and ask for clarification. |

The free parser matches complete phrases. An ambiguous reply cannot authorize
work. Multiple owner replies to the same question block processing. Ask a fresh
question to resolve the conflict. An edited or superseded resume stops recovery
before a subsequent worker can start. A lost response after publication requires
inspection of the current branch. Never restore an older checkpoint to retry.

### Automatic interpretation and revision proposals

A trusted caller can supply isolated classifier and replanning adapters. A clear
reply is processed locally. An unclear reply can consume one shared slot to extract
a revision request, pause or ask for clarification. Only the deterministic path
can release the current pause. Interpretation cannot confer approval.

With a replanner installed, a revision request can consume one additional slot.
The planner receives the original plan, criteria, verified prefix length, owner
reply and any extracted guidance. The controller validates the revised proposal,
preserves the verified prefix and records it separately for review. The active
plan stays unchanged and blocked. Adopting a revision requires a fresh review
path. The scoped adapters do not automatically promote a proposed revision.

The ledger binds each purpose to the question and reply. If the allowance is
missing or exhausted, the adapter stops before the next model call. Inspect
the draft and ledger after an interruption. Never retry a paid attempt automatically.


## Multi-file worker preview

The [standard handoff](docs/handoffs.md) uses the [reusable implementation workflow](.github/workflows/reusable-implementation.yml) with independent verification enabled. The standalone preview below is a separate integration option for the first approved edit step.

For a standalone preview, run a reviewed caller on main from an owner workflow dispatch with `mode` set to `execute`. Supply string inputs `issue`, `pr`, `proposal` (approved proposal SHA), `head` (signed review checkpoint SHA) and `check` (`none` or `python-unittest`). Pin the workflow by full commit SHA. Use the planning environment and shared allowance. Pass only the named model secret. The caller must permit contents write for the reservation job, plus issue and PR read access.

The worker receives a [filtered workspace](PLANNING.md#repository-aware-planning) at the task head without persisted checkout credentials. It can propose up to 24 ordered replacements in 48,000 UTF-8 bytes. The edited files are limited to 128 KiB each and the unified diff to 64,000 bytes. Deletions, renames and executable changes are unsupported.

A separate job reconstructs the candidate. The optional Python check runs unittest discovery under `tests/` in the pinned offline image without installing project dependencies. An empty or wholly skipped suite fails. The JSON `handoff` contains the request digest, reservation and ledger identifiers, paths, diff, summary, checks and blockers. A failing check can return a blocked diff. Treat all output as untrusted.

Standalone publication defaults to off. To enable it, the owner dispatch must expose a boolean `publish` and pass it through to the reusable workflow. Both values must be true. Publication requires edit and test capabilities and [independent verification](docs/verification.md).
