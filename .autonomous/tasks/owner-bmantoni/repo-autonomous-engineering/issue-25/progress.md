# bmantoni/autonomous-engineering #25

**PLANNING** · Revision 1 · 2026-12-14T01:16:04.276095+00:00

Branch task/issue-25 · PR pending

Latest activity — create

Next — Open a draft PR and attach its number.

## Original request

Continuation trial · Build a milestone progress summary in two verified steps  Trial for #13. Implement two deterministic Python helpers for progress reports. Add one plain function per file, without imports, annotations or side effects. Use statuses as a list of uppercase strings from the controller. Unknown statuses count toward the total only.  ## Acceptance criteria - [ ] Add autonomous/counts.py with milestone_counts(statuses) returning the tuple (verified, total). Only exact VERIFIED counts as verified. An empty list returns (0, 0). - [ ] Add autonomous/progress.py with progress_label(verified, total) returning "2/3 verified (66%)" for 2 of 3, using integer floor percentages. For zero total return "0/0 verified (0%)". Inputs are valid counts. Demonstrate both helpers together.

## Acceptance criteria

1. Add autonomous/counts.py with milestone_counts(statuses) returning the tuple (verified, total). Only exact VERIFIED counts as verified. An empty list returns (0, 0).
2. Add autonomous/progress.py with progress_label(verified, total) returning "2/3 verified (66%)" for 2 of 3, using integer floor percentages. For zero total return "0/0 verified (0%)". Inputs are valid counts. Demonstrate both helpers together.

## Milestones

| # | Work | Criterion | Status | Evidence |
| --- | --- | --- | --- | --- |

## Decisions
