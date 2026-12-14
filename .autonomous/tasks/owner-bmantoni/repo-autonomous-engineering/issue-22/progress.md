# bmantoni/autonomous-engineering #22

**PLANNING** · Revision 2 · 2026-12-14T00:52:56.654500+00:00

Branch task/issue-22 · PR 24

Latest activity — attach_pr

Next — Plan milestones against the criteria.

## Original request

Worker trial · Format elapsed seconds for engineering reports  Trial for #12. Implement format_elapsed(seconds) in autonomous/elapsed.py with no imports or side effects. Use integer arithmetic for unbounded hours. Reject booleans and non-integers with TypeError and negative integers with ValueError. Leave all other files unchanged. Use the trusted elapsed-time checks provided by the controller.  ## Acceptance criteria - [ ] Format nonnegative integer seconds as H:MM:SS and reject invalid inputs as specified, passing all independent elapsed-time checks.

## Acceptance criteria

1. Format nonnegative integer seconds as H:MM:SS and reject invalid inputs as specified, passing all independent elapsed-time checks.

## Milestones

| # | Work | Criterion | Status | Evidence |
| --- | --- | --- | --- | --- |

## Decisions
