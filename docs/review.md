# Review convergence

[Design guide](README.md) · [Owner commands](../README.md#choosing-how-to-finish-a-review) · [Budget](budgets.md)

The goal is an informed decision about a specific change. A fresh reviewer can find something new on every pass. Repeating until no one has a suggestion can spend the entire allowance on polish and obscure the original risk.

## Decide what deserves a finding

Start with the assigned outcome. Trace a realistic user path against the acceptance criteria for completed work and check integration with the current base. For each finding, name a supported scenario, the failure and its impact. An unverified assumption can be a useful check in the summary. A review with no findings is a valid result.

For security issues, establish who controls the input, what access they already have and what extra harm the change enables. A trusted single-user tool still needs to reject malformed data and prevent accidental overwrites. A shared service can require stronger isolation. Do not invent a deployment model or let a document override explicit requirements.

Reserve blocker for an unusable core path or imminent serious harm, major for material failures in supported use and minor for smaller actionable defects. Reassess earlier findings against evidence. Explain whether each closed concern was fixed or proved inapplicable. The controller still requires every prior finding to be accounted for.

## Choose a path after review

| Situation | Owner choice | Outcome |
| --- | --- | --- |
| Serious finding in approved scope | Request a correction loop | At most two correction and review pairs |
| One straightforward fix | Request a single correction | Verify the change and stop without another review |
| Repeated finding, disputed tradeoff or easier local fix | Take over locally, alone or with Codex | Import one commit, verify and request one fresh review on success |
| Remaining findings are acceptable | Acknowledge the latest matching review | Record the decision for this draft and main revision |
| Fix requires a protected change | Handle it in a separately reviewed PR | Reassess the draft against the updated main |

## When automation stops

A loop starts from an existing review. Only an eligible blocker or major finding on an in-scope draft file can start correction. Minor items can accompany the work. A pass needs room for a worker and a fresh reviewer. The maximum is **four additional model invocations** across two passes.

The reviewer accounts for each previous finding and checks the cumulative change. A second pass requires a resolved or downgraded serious finding, a remaining eligible serious finding and sufficient budget. Stop on lack of progress, failed checks, changed authority or revisions, newer owner input or insufficient allowance. A failed call does not silently restart. Explicit recovery gets one correction and one review before returning control.

## Return a local fix

1. Use the review's fetch and branch commands to start from the exact reviewed draft. Keep the signed task branch untouched.
2. Make the approved changes locally. Inspect the staged diff, run project tests and use the optional [staged check](../check_staged.py) when available.
3. Push one direct child commit on a separate branch in the same repository. Reply on the draft with `/handoff-review DRAFT_SHA FIX_SHA`.
4. AE reconstructs the edits, independently verifies them and publishes passing changes. The import costs zero model slots. A follow-up review uses one available slot and stops for the owner, even if it finds more work.

For a failed implementation step before review, use [milestone handoff](../README.md#hand-off-a-failed-implementation-milestone). It can continue later approved steps.

**Acceptance is revision-specific.** `/proceed-review DRAFT_SHA MAIN_SHA` acknowledges all remaining findings on the matching review. It cannot clear failed verification, grant an operation or merge. A changed revision needs a new assessment.

## Which revision was reviewed?

Use live main for current project policy and the common ancestor for the cumulative diff. The PR's recorded base can be older than live main. A standalone review reservation is tied to the issue, PR, draft head and main revision.

The controller checks the selected unedited review and the owner's request again at publication. Corrections keep separate evidence under the last approved stage without advancing the milestone count. A failed repair changes the checkpoint while leaving the last verified source intact. [Recovery](../README.md#recovering-a-failed-correction) authenticates the original review against the code before the failed attempts.

For a local handoff, the publisher compares both file trees and reconstructs the patch from verified blobs. The task receives a controller commit containing verified edits and evidence. The owner's source commit stays on the handoff branch.

[Review tests](../tests/test_candidate_review.py) · [Manual import tests](../tests/test_manual_review.py)
