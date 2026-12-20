# Checkpoint CLI trial

> **Retired experiment.** Dispatch instructions and approvals below are historical. See the [trial archive](README.md) for source and tests or [install current AE](../../REUSABLE.md).

[Issue #15](https://github.com/bmantoni/autonomous-engineering/issues/15) uses [draft #33](https://github.com/bmantoni/autonomous-engineering/pull/33). The owner [selected strict validation](https://github.com/bmantoni/autonomous-engineering/pull/33#issuecomment-7694058149). Local Codex recorded that reply at revision 7 and prepared the command entry point and acceptance tests. The workflow rechecks the live comment. It does not interpret new replies or authorize spending from comments.

## Verified outcome

[Run 49257258896](https://github.com/bmantoni/autonomous-engineering/actions/runs/49257258896) passed both worker checks and [published the outcome](https://github.com/bmantoni/autonomous-engineering/pull/33#issuecomment-7694329879). The starting head has been consumed. Do not rewind the branch to repeat the trial.

## Original procedure

1. On main, the owner dispatches **Build checkpoint CLI** with approval unchecked. Confirm the original draft head `e59ad40`, owner decision and isolated positive and negative controls pass. This preflight uses no model calls.
2. With separate spending approval, dispatch once with approval checked. The run repeats preflight and permits at most two worker invocations under the external key limit. Reruns cannot claim work.
3. The first worker proposes `autonomous/views.py` for status and history. Its verifier runs the inspection and view tests in an offline container. The second starts from the published first result, proposes `autonomous/validation.py` and runs the combined suite, including stale reports and inconsistent snapshots. Each verifier takes its tests and CLI scaffold from the pinned draft commit. The worker cannot change them.
4. Review the draft's tracker, evidence links and code. The third recorded milestone collects the decision and fresh continuation evidence without another worker. Merge requires explicit owner approval.

Cancel the Actions run to stop. A failed check blocks publication of the candidate. An interruption can leave a claim active. Inspect the run, latest task commit and provider usage before any recovery. This workflow requires the original starting head and offers no paid retry.

## Local checks

Use a trusted checkout containing the pinned task history (fetch `task/issue-15` if needed). Run `python -m unittest tests.test_cli_trial tests.test_continuation tests.test_worker tests.test_controller`. Local CLI trial checks use fixed fixtures. On Linux with Docker set `TEST_CONTAINER=1` to exercise the isolated path. Never run unreviewed proposals through the local fixture runner.
