# Independent agents and explicit handoffs

[Design guide](README.md) · [Review convergence](review.md) · [Progress records](supervision.md)

A second agent should be able to take over without the first agent's chat history. A reviewer should be able to disagree with the implementer. Use a fresh run for each role and pass the smallest durable record that explains what was authorized, what changed and how to check it.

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

## A handoff worth testing

Start a second worker with an empty conversation after a verified first step. It should recover the accepted change and work on the next approved milestone. Repeat with a failed candidate. The next worker must see the failure without inheriting its unverified code. Move the draft between verification and publication and confirm that the stale result cannot land.

[Planning tests](../test_planner.py) · [Independent checks](../test_independent.py) · [Continuation tests](../test_progression.py) · [Implementation map](project-context.md)
