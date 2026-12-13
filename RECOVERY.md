# Cross-run recovery trial · #5

[Fixture PR #6](https://github.com/bmantoni/autonomous-engineering/pull/6) stays open.
[Task state](https://github.com/bmantoni/autonomous-engineering/blob/task/5-recovery/TASK.md)
lives on its branch. The integration PR contains trusted workflow code only.

## Operator steps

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

Only this fixture, branch and owner are supported. Manual approval separates
billing from comment capture. No deployment or general command execution is
supported. A correct arithmetic result does not establish semantic accuracy.
Only the first reply while waiting is considered. Later comments are ignored
until clarification. Edits, deleted replies, cancellation, a failed write or
a failed model call can require manual reconciliation. Inspect the branch,
PR and run logs before recovery. Never clear processed IDs to retry a charge.
Posting a comment and committing a file are separate GitHub operations.

Run `python -m unittest test_recovery` with Python 3.11+ on trusted code.
Ten local tests simulate the GitHub API and model responses. Hosted event
delivery, permissions and live interpretation remain unverified.
