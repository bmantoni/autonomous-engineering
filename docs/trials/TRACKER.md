# Hosted Codex feasibility · #1

> **Retired experiment.** Dispatch instructions and approvals below are historical. See the [trial archive](README.md) for source and tests or [install current AE](../../REUSABLE.md).

Tracking [framework issue 1](https://github.com/bmantoni/autonomous-engineering/issues/1) for [originating issue 24](https://github.com/bmantoni/thematic-evolution-ai-video-generator/issues/24).

**Completed** · [Run 1](https://github.com/bmantoni/autonomous-engineering/actions/runs/49179484081) failed before model execution. The pinned action already supplies --skip-git-repo-check. Removed duplicate from both jobs and added regression checks. [The repeat run](https://github.com/bmantoni/autonomous-engineering/actions/runs/49179642988) verified both results.

| Milestone | State | Evidence |
| --- | --- | --- |
| Controller checks | Tested locally | Python 3.12, two correct results accepted and six malformed or wrong results rejected |
| First hosted task | Verified | 18,936 doubled to 37,872 |
| Fresh runner continuation | Verified | 37,872 squared to 1,434,288,384 |
| External deployment | Blocked | Separate approval and budget required |

We chose to use a synthetic task before any external work. No comments processed. No credentials required for local tests.

## Original trial procedure

On a trusted checkout with Python 3.11+ and PyYAML, run `python -m unittest tests.test_spike` for simulated checks. See the [pinned action manifest](https://github.com/openai/codex-action/blob/7c536bb5d85a1862fb9196883f1e73ac7f857114/action.yml).

For a new trial, follow the [environment and spending controls](../../README.md). Never supply provider credentials. Only bmantoni can dispatch **Hosted Codex feasibility** on main with explicit authorization for two calls. Cancel from the run page. Reruns skip the jobs. Inspect both summaries, timing, tool steps, permissions, network probes and secret handling. Neither runner checks out project code. See the [journal](../development-journal.md) for the limits of this result.
