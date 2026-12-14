# bmantoni/autonomous-engineering #25

**IMPLEMENTING** · Revision 7 · 2026-12-14T01:45:45.150782+00:00

Branch task/issue-25 · PR 26

Latest activity — resume

Next — Run 49193787792 claimed milestone 1. Inspect before retrying.

## Original request

Continuation trial · Build a milestone progress summary in two verified steps  Trial for #13. Implement two deterministic Python helpers for progress reports. Add one plain function per file, without imports, annotations or side effects. Use statuses as a list of uppercase strings from the controller. Unknown statuses count toward the total only.  ## Acceptance criteria - [ ] Add autonomous/counts.py with milestone_counts(statuses) returning the tuple (verified, total). Only exact VERIFIED counts as verified. An empty list returns (0, 0). - [ ] Add autonomous/progress.py with progress_label(verified, total) returning "2/3 verified (66%)" for 2 of 3, using integer floor percentages. For zero total return "0/0 verified (0%)". Inputs are valid counts. Demonstrate both helpers together.

## Acceptance criteria

1. Add autonomous/counts.py with milestone_counts(statuses) returning the tuple (verified, total). Only exact VERIFIED counts as verified. An empty list returns (0, 0).
2. Add autonomous/progress.py with progress_label(verified, total) returning "2/3 verified (66%)" for 2 of 3, using integer floor percentages. For zero total return "0/0 verified (0%)". Inputs are valid counts. Demonstrate both helpers together.

## Milestones

| # | Work | Criterion | Status | Evidence |
| --- | --- | --- | --- | --- |
| 1 | milestone_counts | 1 | PLANNED |  |
| 2 | progress_label | 2 | PLANNED |  |

## Decisions
