# Cross-run recovery trial · #5

> **Retired experiment.** Dispatch instructions and approvals below are historical. See the [trial archive](README.md) for source and tests or [install current AE](../../REUSABLE.md).

[Fixture PR #6](https://github.com/bmantoni/autonomous-engineering/pull/6) stays open.
[Task state](https://github.com/bmantoni/autonomous-engineering/blob/task/5-recovery/TASK.md)
lives on its branch. The integration PR contains trusted workflow code only.

## Automatic continuation

[The automatic trial](https://github.com/bmantoni/autonomous-engineering/actions/runs/49182231043) verified 75,744 after one owner reply. A repeat needs fresh authorization.

The [manual trial](https://github.com/bmantoni/autonomous-engineering/actions/runs/49181373259)
verified the owner's square request. From VERIFIED, run Cross-run recovery
on main with **arm** and explicitly authorize one invocation. This posts a
new question. Wait for the run to complete, then answer on PR #6.
Any eligible new owner comment on that PR can use this approval, including
an ambiguous answer. Use **disarm** before replying to cancel an unused grant.

The controller accepts the first eligible reply it processes within 24 hours.
It checks the signed checkpoint, fetches the live comment and commits the
claim before launching Codex in the same workflow. No manual dispatch is
needed after the reply. The grant is spent even on failure or ambiguity.
After expiration or a clarification, a new answer needs manual interpretation.
Do not rewind the fixture branch or replay old approvals.

## Manual trial

1. After review and merge, dispatch **Cross-run recovery** on main with **start**.
   Leave billing approval off. Confirm the bot asks about 37,872 and commits
   WAITING_FOR_INPUT. Wait for the run to exit before replying.
2. Use **inspect** in a new run to confirm the previous run ID and state.
3. Reply once on PR #6 as bmantoni. Use a public, non-sensitive answer.
   The created-comment event records the first eligible reply ID and body hash.
   Inspect the resulting PENDING_APPROVAL checkpoint and its corresponding comment.
4. Only with explicit spending approval, dispatch **interpret** with that exact
   decimal comment ID and the approval box checked. One invocation is allowed.
   The controller rereads the comment, verifies the hash, and commits the
   claim before inference. A fresh read-only Codex job sees only the question
   and public reply. A separate job validates the choice and calculates the result.
5. Compare the result with the owner's intended meaning. An unclear answer
   should produce a new question. Each additional interpretation requires
   fresh approval. Record run links and compare the checkpoint history.

## Limits

Only this fixture, branch and owner are supported. No deployment or general command execution is
supported. A correct arithmetic result does not establish semantic accuracy.
Only the first reply while waiting is considered. Later comments are ignored
until clarification. Edits, deleted replies, cancellation, a failed write or
a failed model call can require manual reconciliation. Inspect the branch,
PR and run logs before recovery. Never clear processed IDs to retry a charge.
Posting a comment and committing a file are separate GitHub operations.

Run `python -m unittest tests.test_recovery` with Python 3.11+ on trusted code.
Local tests simulate the GitHub API and model responses.
