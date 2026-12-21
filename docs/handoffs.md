# Independent agents and explicit handoffs

[Design guide](README.md) · [Review convergence](review.md) · [Progress records](supervision.md)

A second agent should be able to take over without the first agent's chat history. A reviewer should be able to disagree with the implementer. Use a fresh run for each role and pass the smallest durable record that explains what was authorized, what changed and how to check it.

## Plan for actual use

Start with who will use the change, where they will use it and the result they can observe. For each safeguard, explain a realistic failure and its consequence. A personal tool might need to prevent accidental overwrites. A public service may also need to isolate users. Preserve explicit requirements and existing guardrails. Keep optional hardening out of the acceptance criteria. Cover the ordinary path and related edge cases together in the smallest useful milestone. Apply the same standard when revising a plan.

On both initial planning and revision, trace the entry point through implementation, configuration and tests. Check for other names and distinguish deployed behavior from simulations. Cite the relevant source in milestone evidence and put the reuse point in verification so it reaches the implementer. When reuse matters, explain the existing behavior and the gap in one sentence. Explain why a replacement is needed if extension would fail.

## What crosses each boundary

| Participant | Reads | Hands forward |
| --- | --- | --- |
| Planning agent | Issue, owner answers, repository instructions and a read-only checkout | Proposed milestones, dependencies, suggested scope, risks, verification and questions |
| Controller and owner | Validated proposal and current draft | Authenticated decision covering a specific set of milestones and policy |
| Implementation agent | Approved step, checked source revision and verified prior results | Candidate edits, summary and blockers |
| Independent verifier | Reconstructed edits and trusted project checks | Pass or failure evidence tied to the candidate |
| Trusted publisher | Verified result, current draft, approval and policy | Accepted changes and a checkpoint, or failure evidence without failed edits |
| Review agent | Cumulative draft against main, approved scope and prior findings when available | Prioritized findings and the disposition of earlier findings |

The verifier runs configured checks. The reviewer evaluates behavior, integration and omissions that passing tests may miss. A review is a distinct requested step or part of an authorized correction flow. Completing implementation alone does not establish that review took place.

## What the controller must establish

- Validate the initiating identity and the current issue or PR event. Public comments and repository text can supply context. They cannot grant permissions.
- Allow a model to interpret ordinary owner language. Check the resulting decision against the actual proposal, current revision, policy and budget before acting.
- Keep publication credentials away from model workers. Reconstruct and verify proposed edits independently. Recheck the destination before writing.
- Continue through approved steps using fresh workers. Stop at an approval boundary, conflicting state, failed verification or unresolved claim. A worker's statement of success cannot advance the checkpoint.

## Owner decisions

The standard hosted path supports personally owned repositories on main. [Intake](../autonomous/intake.py) checks issue authorship and who applied the label. Manual intake also checks authorship. A collaborator role alone does not authorize a run.

The [reply controller](../autonomous/collaboration.py) matches a new top-level owner comment to the live issue, PR, current bot question and signed checkpoint. Standard replies can contain up to 10,000 characters. A later edit cannot grant authority. A newer reply can invalidate a pending decision.

| Owner input | Effect on the task |
| --- | --- |
| Answer one of several questions | Record the comment ID and digest against the answered questions. Unanswered questions can remain open. A revised proposal needs fresh approval. |
| Approve a plan or a prefix | Bind the decision to the exact proposal and milestone boundary. An interpreted decision still goes through the controller. |
| Pause or resume | Preserve verified files and the approved boundary. A pause can prevent publication while a reserved call remains consumed. |
| Change approved scope | Stop for a new plan. Automatic replanning applies to unapproved proposals. |

For approval with implementation advice, the interpreter sees milestone titles and checks. A clear grant can carry an in-scope preference. A changed deliverable calls for revision. A condition on starting calls for clarification. For interpreted approvals the worker and optional reviewer receive the exact owner comment in `owner_approval` after checking its author, PR, edit status and signed digest. It is untrusted context. It cannot change the approved prefix, paths, permissions or budget. Plain approval needs no extra context.

For a five-milestone plan, “I approve all five milestones” and “Approve all 5 milestones” need no interpretation call. If you add context, AE can ask the model to interpret your intent. The controller checks that the stated total and proposed approval both cover the current plan. A conflicting count or another milestone limit requires clarification. A counted approval cannot extend an earlier grant or bypass a separate operation gate.

For a lost reply, distinguish [retrying interpretation](../REUSABLE.md#retry-an-owner-reply) from [reconsidering recorded answers](../REUSABLE.md#reconsider-recorded-answers). A proposal briefing offers advice. Only the validated decision can schedule work.

## Automatic milestone continuation

The [review workflow](../.github/workflows/reusable-plan-review.yml) schedules one active worker at a time. Matrix slots bound attempts. The [controller](../autonomous/progression.py) selects work from the live draft, independently of matrix ordering. Older review-only approvals do not become execution grants on upgrade.

1. Replay signed history to the approved proposal. Match receipts and reservations. When several steps edit the same file, check its latest accepted bytes.
2. Select the first unfinished approved step in plan order. Confirm its dependencies passed and its capabilities and project policy permit edits and tests.
3. Reserve against the exact head. Pass prior evidence, check names and approved context to the [implementation worker](../autonomous/implementation.py). It returns bounded text replacements and blockers. The controller checks that each replacement matches exactly once. A new file uses an empty anchor. See the [candidate limits](../EXECUTION.md#multi-file-worker-preview).
4. Use the [verified publication](verification.md) as the next worker's base. Stop at a failed check, uncertain claim, changed authority, exhausted allowance or separate operation gate.

## Carry advice between implementation milestones

If an owner asks a retry to reuse a shared fixture, a later worker testing the same behavior should know about it. A worker writing unrelated documentation can ignore it.

The controller reads guided retries from the approved draft’s verified history. The immediate retry receives the current instruction in `retry_guidance`. Later implementation workers receive distinct earlier notes in `prior_guidance`, newest first, with the original milestone and comment ID. Only complete notes that fit after required inputs are included. A blank retry, standalone suggestion or rejected proposal contributes no new guidance.

The agent checks which advice applies to the current work and prefers newer relevant instructions. The approved outcome and project rules still govern. No guidance can expand scope, authorize a new operation or reserve another call. Manual imports and review corrections use their existing handoffs. This works with earlier signed checkpoints and requires no separate interpretation call.

## Recover a failed step

If a proposal fails the credential scan, scope check, edit matching or size limits, the PR comment names the check and offers a guided retry. Copy the entire block into one new comment. A credential warning can come from a test fixture. Use mocked access and keep credentials out of comments.

Guidance alone reserves no call. A new `Try again` command can include the same guidance unchanged after a blank line. When instructions conflict, AE pauses and asks for a single fresh decision. Existing approval and budget limits still apply.

Recovery reads only recognized step names and conclusions from the failed check job. Each marker maps to fixed public advice. This keeps matched values, proposed source, paths and logs out of the message. Older runs or missing or ambiguous markers retain the general handoff warning.

A [local milestone fix](../README.md#hand-off-a-failed-implementation-milestone) must be a direct child of the failed draft. Manual milestone imports stay within the named targets even on flexible projects. The controller verifies the fix at claim and publication, links the failed run and manual commit, and retains the failed receipt. Only the imported step skips generation. Later approved steps may continue automatically.

A [review handoff](review.md#return-a-local-fix) instead addresses a completed draft and returns control after review. For a paid retry, inspect the [failed draft and ledger](../BUDGET.md#audit-and-revocation) first. Never rewind the branch to reuse an authorization.

## A handoff worth testing

Start a second worker with an empty conversation after a verified first step. It should recover the accepted change and work on the next approved milestone. Repeat with a failed candidate. The next worker must see the failure without inheriting its unverified code. Move the draft between verification and publication and confirm that the stale result cannot land.

[Planning tests](../tests/test_planner.py) · [Independent checks](../tests/test_independent.py) · [Continuation tests](../tests/test_progression.py) · [Project overview](project-context.md)
