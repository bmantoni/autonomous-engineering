# Project context

Start with the [design guide and feature specs](README.md) for the current contracts and rationale. This implementation map covers both the [original trials](https://github.com/bmantoni/autonomous-engineering/issues/9) and the [reusable integration](https://github.com/bmantoni/autonomous-engineering/issues/65). The [user guide](../README.md) covers operation, [AGENTS.md](../AGENTS.md) covers collaboration and the [journal](development-journal.md) records evidence.

## Why GitHub holds the state

[Originating issue #24](https://github.com/bmantoni/thematic-evolution-ai-video-generator/issues/24) asked for engineering work that an owner could supervise from a phone while the development machine was offline. A branch survives runner shutdown, a draft PR gives the owner a discussion surface and a Markdown report lets them inspect progress without a local tool. The framework lives separately so the controller has no dependency on project infrastructure.

## Follow a task through the system

1. **Intake.** `autonomous/intake.py` checks the repository, owner, issue and trigger. It snapshots the requirements and checklist, creates a task ref through the GitHub API, opens a draft and attaches the PR number in a second checkpoint. A repeat reconciles existing artifacts. Changed requirements or conflicting history require human review.
2. **State.** `TaskStore` keeps `state.json` and derived `progress.md` under `.autonomous/tasks/owner-<owner>/repo-<repo>/issue-<n>/`. Load validates the version, task identity, event checksum and replayed snapshot. A valid history can rebuild a missing or stale report. Investigate invalid JSON or replay mismatches before proceeding. Never edit the report to advance a task.
3. **Execution.** The worker trial in `autonomous/worker.py` accepts a structured report and candidate source. Trusted checks constrain the path and syntax, then exercise behavior in a resource-limited offline container. A separate job with GitHub write access publishes accepted code and evidence. A failed candidate must stay out of the task branch.
4. **Continuation.** `autonomous/continuation.py` selects the next step of a fixed two-step plan. Each invocation starts from a checked branch head. A persisted claim precedes model work. Verified work is skipped and an uncertain claim stops execution. The second check exercises both helpers together.
5. **Steering.** `autonomous/steering.py` checks the live PR comment, identity, freshness and checkpoint before accepting input. `autonomous/budget.py` tracks grants and reservations. A bounded classifier interprets the reply. Trusted code selects among fixed outcomes and renders the review file. The worker, continuation and steering trials use separate issues. An arbitrary intake does not flow through all three.

## Standard installation and upgrades

[Issue #66](https://github.com/bmantoni/autonomous-engineering/issues/66) introduces [autonomous.adopt](../autonomous/adopt.py). It reads the two example blobs from the trusted local AE Git history. The target's .engineering/ae.json records the adopted revision and normalized file hashes. Its source revision identifies the example pair, while the SHA in each uses directive identifies the reusable controller component. Unrelated framework commits do not require an adopter PR.

Both prior callers must match the recorded version before an upgrade. Unknown files block adoption at managed paths. The installer writes the record last and attempts to restore prior content after a write failure. This is a working-tree operation on a trusted checkout with one writer. Review the diff in a single project PR. The CLI has no GitHub permissions and never reads the adopting repository's secrets or budget. Only the two workflow files and the generated record are managed.

[Issue #65](https://github.com/bmantoni/autonomous-engineering/issues/65) tracks the broader lifecycle. The standard review caller can continue through approved edit milestones using project-specific checks. The owner can discuss plans and guide execution directly on the draft. External actions and merge approval remain separate.

## Cross-repository intake

[The caller](../examples/engineering.yml) pins a reusable workflow that checks out the caller as data and runs a separately pinned controller. The token belongs to the caller. Repository identity, issue number and progress links follow that caller. Owner label events, manual dispatch and isolated smoke pushes share the same intake logic. See [permissions and recovery](../REUSABLE.md).

## Repository-aware planning

Increment 2 (#67) gives Codex the issue and criteria plus a read-only project rooted at the verified caller SHA. The [workspace builder](../autonomous/planning_context.py) copies eligible Git blobs without ranking them. No history, project Codex settings or untracked files are included. Codex decides which code, tests, documentation and scoped AGENTS guidance matter. The publisher independently looks up cited paths in the intake tree and verifies blob identity and eligibility. New model answers must declare scope, evidence, questions and capabilities. The controller verifies those fields independently, checks serialized size before the first planning event and renders the details into the milestone titles. Plan review reconstructs the same titles and checks the live issue, proposal head and signed ancestry. Legacy plans remain reviewable.

The two example callers pin matching planning and review workflow revisions. Their controller checkouts also match. Upgrade the pair together after reviewing the [data boundary](../PLANNING.md#repository-aware-planning). A proposed scope alone grants no access. The worker checks signed approval and the project policy on every milestone.

## Project-owned operations

[Increment 7](https://github.com/bmantoni/autonomous-engineering/issues/72) adds an optional [workflow contract](../OPERATIONS.md) outside the managed callers. [The controller](../autonomous/operations.py) reads a reviewed task and operation policy at the owner-dispatched main SHA. It validates the owner, live issue, checkpoint and typed parameters, then hashes the order including policy limits and expiry. A manual preview prints the digest. A second matching owner dispatch can claim the operation.

The [catalog reader](../autonomous/operation_catalog.py) validates project declarations before planning and replanning reservations. Both prompts receive the pinned catalog and can inspect its source. The publisher rechecks references against Git blobs and includes the name in the checkpoint. At a pending external milestone, dispatch checks the exact operation and matching gate. A completed review-ready task can also support a separately authorized project operation. Earlier proposals remain readable. An unnamed pending operation requires a new plan to use this workflow.

The local gate has a zero provider ceiling and no project environment. A separate job builds one output, uploads it for the current run and hands it to the verifier on a fresh runner. The writer requires the independently computed SHA-256 to agree with the verifier's report. The protected service job accepts only spend and deployment gates. Both execution paths confirm the selected runner type against the live order. The template trusts reviewed project scripts and does not isolate the runner from the network.

A create-only Git ref per issue and operation serializes competing requests. The claim commit carries the order and run in the task directory on that ref. It leaves the worker checkpoint and standard handoff history untouched. A lost acknowledgment leaves a durable barrier to repeat execution. The project job confirms eligibility after queueing. Only its adapter step receives provider access. A separate verifier inspects the actual output and a writer binds its evidence to the original signed claim with a non-forced ref update. Interrupted finalization can leave an unresolved claim. There is no automatic retry or transition of the implementation plan.

## Planning after intake

The [optional planner](../PLANNING.md) reserves one attempt with a signed branch commit. Its model job receives contents read permission for checkout without persisted credentials. The Codex step uses the read-only profile and drops sudo. A separate publisher checks the exact claim and live issue before recording the proposal through existing plan and ask events. The planner stops until an owner decides.

### Owner replies on standard task drafts

[Increment 6](https://github.com/bmantoni/autonomous-engineering/issues/71) connects [owner comments](../autonomous/collaboration.py) to the standard review caller. The trusted controller checks the event against the live PR, issue, current checkpoint, owner identity and unchanged comment. Replies must be new top-level comments of at most 1,000 characters. Only personally owned repositories on main are supported. For label intake both the issue author and labeling actor must be the owner. Manual intake also checks authorship. The live issue author check runs again during planning, review and worker validation. No collaborator role grants permission. An unrelated PR is ignored. The controller scans at most 1,000 thread comments and refuses ambiguous history.

The plan publisher marks its question with the proposal SHA. An ordinary approval must be the sole owner response to the current bot prompt. The controller recognizes complete phrases and numbered prefixes, then binds the decision to the exact owner text and proposal. The worker checks that decision again before reserving budget and before updating the draft branch. A newer owner reply invalidates a pending worker decision. Edited replies cannot supply authority.

The bot asks up to three open questions at once. The model maps free-form replies to pending question IDs. The controller records the original text, comment ID and digest for accepted answers. Other questions remain open. Answers never approve work. A later edit to a recorded answer stops the conversation for inspection. Keep confidential data out of every reply.

An ambiguous reply may use one steering slot with no checkout. The classifier can also identify unconditional approval or resume intent. The controller rechecks the reservation, event, owner, current prompt, issue and draft before recording intent. An interpreted approval must match the entire proposal or a recognized explicit prefix and cannot cross a separate gate. Resume retains the approved boundary. Only controller outputs can schedule workers. Model interpretation can still mistake the meaning of a reply. Before approval, a requested change or any planning answer can reserve a separate replanning slot. The [proposal writer](../autonomous/reproposal.py) validates the revised milestones and file citations, records a new proposal and asks for fresh approval. Neither model job can dispatch workers. If the run fails after reservation, inspect the task, replies and ledger before taking further action.

Once approved, the controller preserves accepted files and records pauses and replies alongside verification receipts. A change to approved scope blocks work for a fresh plan. Automatic replanning currently covers only unapproved proposals. A clear resume can continue within the original approval. It cannot cross a separate gate, reinstate a cancelled task or replace an uncertain paid attempt. A pause can prevent publication but cannot refund an in-flight call.

### Automatic milestone continuation

[Increment 5](https://github.com/bmantoni/autonomous-engineering/issues/70) treats a new owner approval as authority to commit verified changes to the draft through the approved milestone. Existing review checkpoints retain their original meaning. The new controller marks fresh approvals with `automatic`. Only those approvals are eligible for this route.

The [review workflow](../.github/workflows/reusable-plan-review.yml) schedules a [GitHub Actions matrix of reusable workflows](https://docs.github.com/en/actions/how-tos/reuse-automations/reuse-workflows#using-a-matrix-strategy-with-a-reusable-workflow) with one slot per remaining approved milestone, one active worker and fail-fast enabled. Each invocation uses the controller pinned by the same workflow release. A slot limits the number of attempts. The [controller](../autonomous/progression.py) reads the live draft head to choose work independently of matrix ordering.

1. Replay signed parents to the original owner review. Check the issue, label, PR, comment, proposal, recorded reservations, verification receipts and latest accepted bytes for each changed path. If two milestones edit one file, the newer accepted digest describes the current bytes.
2. Select the first unfinished milestone. Dependencies must point backward and be verified. Work stays in plan order even when multiple steps are independent. Require ordinary review approval, edit and test capabilities, an allowed file set and project checks. No automatic external operations.
3. Reserve one execution slot against that exact head. Pass the agent the current checkout, earlier accepted paths, check names and receipt digests, plus remaining approved titles. Recheck the trigger and verified prefix before publication. A successful checkpoint supplies the base of the next worker.
4. Stop when the approved prefix ends, the draft is ready, authorization disappears, a job fails or the budget runs out. Removing the label stops future authorization checks. Cancel the Actions run to stop queued work. Already reserved calls remain consumed.

For recovery, inspect the task branch and ledger first. A clear owner reply such as “Yes, continue” starts a fresh run without extending approval. The optional `/resume-plan CURRENT_DRAFT_SHA` form must match the live head. The original approval must still be valid. An accepted commit survives a lost response. An unacknowledged paid attempt without a verified result blocks another debit. A failed verification requires investigation. A change of main revision after a verified milestone also stops this version. Do not reset the branch or reuse an old review-only approval.

### Multi-file implementation worker

[Increment 3](https://github.com/bmantoni/autonomous-engineering/issues/68) adds an opt-in [reusable workflow](../.github/workflows/reusable-implementation.yml). The existing fixed-policy trials continue separately. The standard review workflow uses this worker with independent verification enabled.

For a standalone preview, run a reviewed caller on main from an owner workflow dispatch with `mode` set to `execute`. Supply string inputs `issue`, `pr`, `proposal` (approved proposal SHA), `head` (signed review checkpoint SHA) and `check` (`none` or `python-unittest`). Pin the workflow by full commit SHA. Use the planning environment and shared allowance. Pass only the named model secret. The caller must permit contents write for the reservation job, plus issue and PR read access.

1. **Claim.** The [controller](../autonomous/implementation.py) replays the signed decision and checks the draft, live issue and unedited owner approval. The standalone route accepts only the first approved edit milestone. Tests additionally require the test capability. The controller checks up to six exact targets against the Git tree, including existing file hashes and parent types. It reserves once in the shared ledger and checks the draft again. An interruption consumes the slot. Inspect the ledger before considering recovery. Reruns cannot launch another worker.
2. **Propose.** The eight-minute model job has contents read permission without persisted checkout credentials. It prepares the [same filtered text workspace](../PLANNING.md#repository-aware-planning) at the task head. Codex inspects files, consults scoped guidance and returns at most 24 ordered replacements in 48,000 UTF-8 bytes. The controller requires each anchor to match exactly once. An empty anchor creates a new file. No file deletion, rename, executable edit, hidden target or workflow change is supported.
3. **Check.** A separate job rebuilds the project at the same head, validates edits and computes a unified diff. Edited files are limited to 128 KiB each and the diff to 64,000 bytes. For Python checks, the runner pulls the pinned image and runs unittest discovery under `tests/` without installing project dependencies. The non-root container has no network, a read-only project and filesystem, one CPU, 256 MiB, 32 processes and a 60-second timeout. Only exit status is retained. An empty or wholly skipped suite fails.
4. **Return.** The caller receives a single JSON `handoff` with the request digest, reservation and ledger identifiers, paths, diff, summary, check outcomes and blockers. Treat all content as untrusted. Invalid edits or missing job output stop delivery. A failing check can return a blocked diff. The default path stops here. Later milestones require #70.

### Independent verification and publication

[Increment 4](https://github.com/bmantoni/autonomous-engineering/issues/69) extends the same reusable workflow. The automatic review route enables publication within the approved prefix. For standalone previews publication defaults to false. To publish manually, a caller must expose a boolean `publish` on its owner dispatch and pass it through as the reusable workflow input. Both must be true. Both routes require edit and test capabilities. It makes no additional model call. The worker's optional check and the required independent checks serve different purposes.

Before dispatch, review `.engineering/verification.json` on the adopting repository's main branch. This example permits two paths and checks a function independently of the proposed test file.

```json
{
  "editable": ["main.py", "tests/test_value.py"],
  "checks": [
    {
      "name": "value",
      "python": "from main import value\\nprint(value())",
      "stdout": "2\\n"
    }
  ]
}
```

By default this policy applies at every approved step. For different checks at different stages, wrap complete policy objects in a top-level `milestones` array in plan order. Entry one governs milestone one. A missing entry stops before the corresponding reservation. Keep the full file within 32,000 bytes.

- **Policy.** The claim job reads the regular policy blob at the dispatch SHA before reserving a slot. Under editable, every target must occur in both the approved plan and the policy. Under protected, fresh plans allow discovery within project boundaries. Both modes accept up to 100 path entries and one to four checks. Hidden paths, including the policy and GitHub workflows, cannot be edit targets. Exclude other automation and trusted checks from edits. Rejecting a policy before reservation consumes no slot.
- **Reconstruction.** A [separate verifier](../autonomous/independent.py) checks the task SHA and hashes each tracked file against its Git blob. It copies regular files, including binary assets, into a fresh directory without Git metadata or untracked files. Links, submodules, transformed checkout bytes and detected credentials stop the run. The full tracked tree must be suitable for untrusted code to read. Credential detection is heuristic. The verifier reconstructs the edits from the original answer, compares the handoff and applies them only to this disposable copy.
- **Isolation.** Each trusted Python check runs in a new offline, non-root container with a read-only mount, the pinned worker image and the same CPU, memory and time limits. The host requires exit zero and an exact match to nonempty expected stdout of at most 4,096 bytes. Include the trailing newline for `print`. The job records check names and result categories. Raw output, tracebacks, model commentary and secrets stay out of receipts. Use behavior checks specific to the requirement. A passing example alone cannot establish general correctness.
- **Publication.** Only the verifier job supplies the report through GitHub job dependencies. The [writer](../autonomous/verified_publication.py) runs on a separate runner without a project checkout. It replays approval, authenticates the reservation, reloads the pinned policy and reconstructs the edits from GitHub blobs. It compares the request, policy, handoff and file digests with the verifier report. Digests bind the inputs. The trusted job dependency establishes report origin.
- **Recovery.** A successful non-forced task ref update publishes a single commit containing the verified files, checkpoint, progress and `verification/<milestone>-<run>.json` under the task directory for the receipt. Only success returns the new `head`. A failed check, timeout or worker blocker records a blocked checkpoint and receipt without candidate files. Missing or invalid job outputs, stale approval and a moved head stop publication. Inspect the branch and ledger after interruption. Duplicate delivery against a changed head is rejected. No retry, merge or deployment follows.

### Cross-issue reservations

Use one caller repository variable, `AUTONOMY_BUDGET`. The [shared ledger](../BUDGET.md)
serializes planning, steering, replanning and implementation on a single branch
across issues and expiries. Label and manual planning use the same reservation.
The first write imports signed prior ledgers. The task checkpoint reports usage
at the time of its update. A lost response never frees a committed slot.

## Review before execution

The optional [review caller](../examples/plan-review.yml) loads the pinned controller only.
It checks a new owner comment against the live GitHub API, verifies four signed commits
back to a base on main and compares the proposal and report with replayed task state.
A full commit SHA binds the decision to the proposal, including verification and risk.
A fast-forward commit records the comment ID, proposal SHA and approved prefix or requested
changes. The checkpoint stays in WAITING_FOR_INPUT. Generic answers cannot release it.
Future execution must revalidate the live decision, enforce an independent file and capability
policy and reserve execution capacity. A model's review category cannot confer authority.

## Execution reservations

The [shared ledger](../BUDGET.md) keeps all expiries on a single branch.
One atomic update records both the allowance debit and the issue and milestone pair.
Changing the expiry can replenish capacity without allowing a duplicate attempt.
The scoped worker authenticates the first review and checks policy before building
a bounded request. Its adapter receives only a prompt. The trusted controller
retains the request for candidate validation.

## Independent verification

A trusted harness checks the exact candidate in a network-disabled container.
The verifier authenticates the result using a per-attempt key outside the container.
The separate publisher verifies that result against the original request and
revalidates the live decision, ledger and task head. The verification receipt and
any accepted file share one Git commit. A failed check produces evidence only.
The writer includes the checkpoint and derived progress report in the same commit.
Hosted job separation and key delivery still need integration.

## Controlled continuation

The [handoff controller](../autonomous/handoffs.py) walks signed publication
parents back to the reviewed proposal, checks the receipt digests and ledger
entries, and verifies previously accepted file contents against the current tree.
It checks live authorization before selecting the next dependency-ready milestone.
Each run consumes its own slot. A pending claim cannot be retried automatically.
The reviewed task stops at the owner boundary, on a failed check or when all
milestones have passed. A missing policy or a budget exception stops scheduling
without rewriting the last successful checkpoint. The offline adapters exercise
this path. Live scheduling belongs to the caller integration.

## Owner replies during execution

The scoped reply adapter uses the same signed branch history as continuation.
Each question identifies the exact paused head. Steering commits bind the event
digest and parent alongside verification commits. Recovery replays both kinds
of event back to the original plan review. It checks a resume against the live
thread before execution. The approved prefix, task policy and budget survive a
pause unchanged. A revision request blocks further work pending separate review.

Explicit phrases are processed locally. Interpretation and replanning each reserve
one shared slot for the question before inference. A proposed revision remains
blocked for fresh review.
Only the deterministic path can resume work. The earlier #14 documentation
trial remains separate. See the [operator guide](../EXECUTION.md#owner-steering)
for recovery and the remaining hosted integration.

## Recovery and trust boundaries

- A local writer lock and expected revision guard a single store. Across runners, use per-issue Actions concurrency, head checks and fast-forward updates. A checksum detects corruption but cannot establish who wrote the data.
- Start recovery from the branch and compare the latest event with the run and PR. A missing comment can coexist with a successful commit. Reconcile before repeating a side effect. Never rewind history to reuse an authorization.
- Treat a reservation as consumed even if the outcome is unclear. Invocation counts measure authorization use. Check the provider separately for charges. Cancel an active Actions run before requesting a queued stop.
- Keep secrets and publication permissions away from candidate code. Treat model classifications as proposals within a closed schema. Verify acceptance criteria independently. `READY_FOR_REVIEW` does not change GitHub draft status or authorize a merge.

## Validation and next work

From a trusted checkout with Python 3.11+ and PyYAML installed, run the following commands. Docker-dependent checks need a working Docker installation. The spike test executes embedded workflow Python with simulated outputs.

```sh
python -m unittest test_steering test_controller test_continuation test_worker test_intake test_recovery
python test_spike.py
```

At this snapshot, #10 and #11 are closed. #12 through #14 remain open despite successful bounded trials. Compare each requirement with the [journal](development-journal.md) before closing any issue.

The [checkpoint CLI](https://github.com/bmantoni/autonomous-engineering/issues/15) passed its [two-worker trial](../CLI-TRIAL.md) on draft #33. All three commands use read-only checkpoint replay. Strict validation also checks the derived report. [Repository adoption](https://github.com/bmantoni/autonomous-engineering/issues/16) and [the infrastructure trial](https://github.com/bmantoni/autonomous-engineering/issues/17) remain separate. Deployment and provider spending require their own authorization.

## Hosted dispatch boundary

Project-specific paths, guidance, checks, fixtures and build instructions live in
the caller repository. The reusable workflows pin framework code and read the
caller policy at the dispatch SHA on main. Only the offline check jobs execute
project verification code. Each claim replays signed history and validates the
owner approval before reserving one slot. Within one Actions run the ledger
requires consecutive stages with the same issue, draft, proposal, approval
comment and approved limit. It rejects repeated milestones across runs.

The writer accepts the dedicated verifier job output bound to the check, request
and candidate. It independently checks the ledger, task and snapshot. Library
adapters using HMAC keep their existing contract. See the
[deployment contract](../EXECUTION.md#hosted-deployment).

## Hosted owner consultation

The reusable consultation checks the signed receipt chain and the caller's
pinned draft before writing a planning question. Each owner reply must match
the live event, PR, bot prompt and current checkpoint. The first writer reserves
a shared steering slot before passing a bounded packet to an isolated model job.
The second writer checks the signed ledger entry, live comments and task head
again before saving only enumerated results and comment references. The existing
approval stays unchanged. A second incomplete reply ends automatic interpretation.
Failed or competing runs require inspection.

### Planning reply corrections

For a discarded first revision reply, an owner can review .engineering/answer-correction.json on main (head, run, comment and ordered answers), then dispatch restore alone. The receiver checks the draft, question, reply digest and reservation. It appends a correction without reopening interpretation or scheduling work.

## Steering credential and answer recovery

Both standard callers name the model secret. The review workflow checks its availability in a job without repository permissions before exposing a budget to the router. Direct controls remain available if the key is absent. The interpreter rechecks availability. An owner dispatch can retry interpretation once using the original reply, signed draft, question, comment digest and ledger. A new steering reservation binds the follow-up and the same reply. It appends an answer event with the same comment ID while keeping one processed ID. It cannot schedule workers. Both planning prompts explain controller-verified intake and conditional implementation support.

## Long owner replies

Standard review uses a shared 10,000-character bound for routing, answer replay and recovery. The model receives the complete current reply. Transport limits apply to UTF-8 bytes and older optional context drops first. The controller checks space for both copies of an answer before reserving. The aggregate checkpoint limit remains 200,000 bytes. A fresh owner dispatch may recover an unprocessed reply to the current signed question after a pre-reservation failure. The ledger must show no earlier steering reservation for that comment. A saved clarification uses the separate existing reservation check.

## Planning conversations

A partial answer before approval can immediately trigger a new proposal. The controller rechecks the latest owner reply, prior answer digests, repository and draft, then validates the committed replanning reservation before publication. Reconsideration dispatch takes a signed paused draft and recorded answers directly into this same path. Retry remains interpretation only. Questions are scoped to the first unfinished milestone. The controller renders a bounded advisory briefing in the PR comment separately from the validated milestone list. Advisory text supplies no capabilities, operation grants or approvals.

### Recovery after independent verification

The owner command names the signed failed tip. Replay moves its unsuccessful handoff into failure history, retains the receipt and keeps only successful files in worker context. The ledger links each new debit to the previous run at that same stage. Duplicate retries, missing receipts and changed approvals fail closed. The project explicitly lists compatible past main revisions. Verification builds any pinned binary dependencies without repository context, then runs offline with a read-only source mount and bounded temporary storage. Worker replies are advisory and never override verification.

### Offline verification policy

The optional extended profile applies to one independent check. Earlier worker-side checks retain their original limits. The trusted publisher revalidates diagnostic categories and bounded identifiers, and rejects diagnostics attached to a passing result. Raw program output is discarded. The next owner-directed attempt gets the signed failed checks from the same stage and the current project test context. Neither grants capabilities.

### Operation questions

The trusted notification job checks the signed publication and inspects the next unfinished milestone. The owner can also refresh the question for an exact draft SHA through the review caller. Recovery rechecks signed receipts, verified files, approval, issue and draft. A matching catalog entry supplies the operation description and limits. A scope acknowledgment produces only a PR comment. It never extends the approved milestone range or dispatches work.

### Independent review and pre-merge evidence

The shared draft authenticator replays signed accepted and failed handoffs, verifies prior file identities and checks the active owner grant. The live main ref pins project policy. The common ancestor determines the cumulative patch. Treating the PR base field as current policy can silently use an older revision.

An owner dispatch can reserve one review slot per issue, PR, head and main pair. Review is advisory. Local operations have a separate preview and digest protocol with an explicit main allowlist. The runner exports tracked regular files and overlays the trusted adapter directory. Candidate output is untrusted and checked independently on main. Each candidate receipt is scoped to both revisions. It leaves the approved prefix unchanged.

### Review corrections

The owner selects one unedited Actions review on the current draft. Its text is advisory. The controller derives editable paths from the authenticated completed prefix, checks current project policy and revalidates the owner comment and findings at publication. The ledger binds the execution to the reviewed head and source comment. A correction uses the last approved stage for receipt naming and records separate evidence without consuming a milestone. Recovery checks the newest accepted bytes first, including corrections. Independent review and candidate operations replay this history.

### Bounded correction passes

An explicit owner request selects the starting head and review. Each independent review consumes the published SHA from a successful verification. Only the trusted publisher can return a follow-up comment ID, based on validated severity, tree and approved paths. The next worker rechecks the comment, owner event, signed receipts, main revision, loop marker and scope. Two statically linked passes share one workflow run. Ordered budget rows and distinct receipt paths preserve both passes on replay and leave historical receipts readable.

### Failed correction recovery

The original review refers to the last verified code. A failed repair adds only a receipt and checkpoint metadata. The owner pins this new failed head. AE replays the signed history and checks the original unedited review against the parent of the first consecutive failure for that review. It keeps failed evidence in history and counts only successful repairs as accepted. Ordinary review and operations remain closed while blocked. A recovery uses a fresh run with one verified correction and one independent review, then returns control to the owner.

Interrupted recovery is distinct from a failed verification. A fresh owner comment must identify the failed run and unchanged draft. The ledger binds the next attempt to its immediately preceding reservation. A successful or running workflow cannot authorize another claim. Only the trusted claim job needs Actions read access.

### Owner-assisted convergence

The reviewer receives the preceding review ID, ordered findings and verified changed paths. Each prior index must occur exactly once across resolved and still-open items. The model judges semantic correspondence. The controller checks coverage, scope, severity, progress, available allowance and pass limits. A manual return or recovery stops after one review. Owner risk acceptance binds the current unedited review, draft and main on the PR. It changes no deployment grant or test result.

A handoff is an immutable direct child selected by the owner. Trusted code compares both complete file trees and reconstructs bounded text edits from verified blobs. The publisher repeats the comparison before recording a verified correction. The task branch receives a controller commit and signed evidence, never the imported commit itself. Manual ledger rows consume zero model calls and still prevent duplicate claims. Upgrade all ledger readers together.

## Initial planning recovery

Only a fresh owner comment on the exact blocked draft can recover an initial proposal. The controller authenticates the failed publication, reservation and intake commits, checks the ledger and validates the supplied JSON against the original source revision. Recovery appends resume, plan and ask events in one publication. Review replay expects the extra signed checkpoint and matching failed run. No ticket or execution schedule is emitted.

The planner targets 100 characters for titles, 300 for verification and 200 for risks. Hard limits allow 20 percent extra for these descriptions. The controller preserves the full text and rejects longer descriptions with field-specific diagnostics. Scope, evidence, approval, payload and safety checks still apply.

## Plan presentation

Initial and revised plans share the same owner-facing guidance. The controller lists the validated milestone titles in order. It shows one short outcome and recommendation and folds extra advice into a disclosure. Long advice stays intact. The controller chooses the question or approval boundary independently of the advice.

The progress report separates short titles from execution details without changing the event log or proposal. Readers compare the entire report against the current or previous rendering so signed drafts can continue through review after an upgrade. The next checkpoint writes the compact layout.

## Protected paths and approval

The owner can replace an exact editable list with a shared protected list. Entries add exclusions to the built-in rules. During initial planning and replanning, only the controller can bind a digest of the exclusion list to a reviewable implementation step. The approval prompt discloses flexible file selection. A change to the list requires a fresh proposal for flexible execution. Tasks without that binding remain limited to named targets, even after a repository changes modes.

At preflight, the controller retrieves the current policy from main before reserving budget. The worker receives suggested targets and the project exclusions. Independent verification reconstructs edits from the pinned tree. Publication reloads the policy and checks the Git paths, modes and source blobs of every actual change against the approved head. The handoff, verified paths and reconstructed diff must agree. Correction and local handoff paths include earlier verified discoveries. Separate operation and merge approvals still apply.

For script checks, protected mode supplies PROTECTED. Move any test selection based on EDITABLE to an independently reviewed test configuration before switching. Reviewers should check whether changes support the approved outcome. A path predicate cannot enforce semantic intent.

## Owner fixes during execution

A failed implementation step can accept a direct child of the failed head before review begins. The controller validates the handoff before resuming, binds the owner command to the signed dialogue, and checks the fix again at claim and publication. The ledger records both the failed run and manual commit. Only this step skips the model. Subsequent verified steps continue within the original approval. Manual imports remain restricted to the named milestone targets, including on flexible projects.
