# bmantoni/autonomous-engineering #22

**READY_FOR_REVIEW** · Revision 8 · 2026-12-14T01:06:21.000903+00:00

Branch task/issue-22 · PR 24

Latest activity — review

Next — Owner review required. No automatic merge.

## Original request

Worker trial · Format elapsed seconds for engineering reports  Trial for #12. Implement format_elapsed(seconds) in autonomous/elapsed.py with no imports or side effects. Use integer arithmetic for unbounded hours. Reject booleans and non-integers with TypeError and negative integers with ValueError. Leave all other files unchanged. Use the trusted elapsed-time checks provided by the controller.  ## Acceptance criteria - [ ] Format nonnegative integer seconds as H:MM:SS and reject invalid inputs as specified, passing all independent elapsed-time checks.

## Acceptance criteria

1. Format nonnegative integer seconds as H:MM:SS and reject invalid inputs as specified, passing all independent elapsed-time checks.

## Milestones

| # | Work | Criterion | Status | Evidence |
| --- | --- | --- | --- | --- |
| 1 | Format elapsed seconds | 1 | VERIFIED | implement — autonomous/elapsed.py SHA256 e96b66ed787c36f5483ba0a6acecea4167863b28d7dac5005fb3b1d398ea3fb2 · test — 20 cases passed. https://github.com/bmantoni/autonomous-engineering/actions/runs/49189286561 · verify — Controller matched all expected results. https://github.com/bmantoni/autonomous-engineering/actions/runs/49189286561 |

## Decisions
