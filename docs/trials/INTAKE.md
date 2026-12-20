# Issue intake · #11

> **Historical intake trial.** AE now uses the [standard caller](../../REUSABLE.md). Use the [current intake check](../../README.md#try-intake-without-a-model-call) instead of the trial dispatch instructions.

[Requirements](https://github.com/bmantoni/autonomous-engineering/issues/11) · [Roadmap](https://github.com/bmantoni/autonomous-engineering/issues/9)

| Milestone | Status |
| --- | --- |
| Authorize issue and parse acceptance criteria | Tested locally with issue #11 text |
| Publish initial checkpoint and open draft PR | Tested against simulated GitHub endpoints |
| Resume interrupted intake without duplicates | Tested after three lost API responses |

[The hosted trial](../development-journal.md) recovered from a PR creation permission failure and reused the same draft on repeat intake.

## Start a task

In bmantoni/autonomous-engineering, the repository owner can apply the
`autonomous` label to an open, unlocked issue or select **Engineering issue
intake** on main and dispatch it with the decimal issue number. Create the
label first if needed. The controller checks the live label on labeled events.
Use an issue body with a section like this:

```markdown
## Acceptance criteria
- [ ] The export preserves Unicode characters.
- [ ] The CLI reports invalid input with a nonzero exit code.
```

Use one unchecked bullet per criterion. The original issue title and entire
body are preserved in JSON. Only unchecked bullets under that heading become
criteria. Do not put credentials in issues. The workflow reads issue data
as text and executes code from the trusted workflow revision only.

GitHub Actions needs permission to write contents and create pull requests.
Repository or organization policy may block automated PR creation.
If blocked, review the policy before retrying. No personal token is required
by this implementation. A label authorizes intake only. The workflow stops
after linking the draft PR and writing its number to the task checkpoint.

## Verify and recover

1. Use a fresh sample issue. Check the workflow summary for a draft PR
   and progress link. Confirm branch `task/issue-<number>` has a creation
   checkpoint and a second commit attaching the PR. Expect PLANNING, revision 2.
2. Dispatch the same issue again. Confirm the branch SHA and PR number stay
   unchanged. Dispatch a different issue to check isolation.
3. If interrupted, dispatch the same issue again. A per-issue Actions
   concurrency group serializes intake. Ref creation cannot overwrite an
   existing branch. Updates are fast-forward only. The controller reads
   checkpoint files through the API and never executes task branch code.
4. A conflicting branch, changed requirements, missing linked PR or closed
   PR requires manual reconciliation. Do not force-push or delete task history.

Run `python -m unittest tests.test_intake tests.test_controller tests.test_recovery` with Python
3.11+. The intake tests simulate lost acknowledgments after branch creation,
PR creation and final ref update. Each recovery leaves one branch and PR.
The hosted trial exercised permissions and label delivery. Concurrent hosted scheduling remains unverified. Future workers must share the same concurrency group.
