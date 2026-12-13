# Hosted Codex feasibility · #1

Tracking [framework issue 1](https://github.com/bmantoni/autonomous-engineering/issues/1) for [visualizer issue 24](https://github.com/bmantoni/thematic-evolution-ai-video-generator/issues/24).

**VERIFIED within one workflow** · [Run 2](https://github.com/bmantoni/autonomous-engineering/actions/runs/49179642988) passed on 203b0e1. Next, test recovery in a separate run from durable GitHub state.

| Milestone | State | Evidence |
| --- | --- | --- |
| Controller checks | Tested locally | Python 3.12, two correct results accepted and six malformed or wrong results rejected |
| First hosted task | Verified | [Start](https://github.com/bmantoni/autonomous-engineering/actions/runs/49179642988/job/151289198111) doubled 18,936 to 37,872 in about 34 s |
| Fresh runner continuation | Verified | [Resume](https://github.com/bmantoni/autonomous-engineering/actions/runs/49179642988/job/151289419979) squared 37,872 to 1,434,288,384 in about 35 s |
**VERIFIED within one workflow** · [Run 2](https://github.com/bmantoni/autonomous-engineering/actions/runs/49179642988) passed on 203b0e1. Next, test recovery in a separate run from durable GitHub state.

Decision: use a synthetic task before any rendering. No comments processed. No credentials required for local tests.

## Evidence and limits

[Run 1](https://github.com/bmantoni/autonomous-engineering/actions/runs/49179484081) stopped before inference because the Git check flag appeared twice. [PR 3](https://github.com/bmantoni/autonomous-engineering/pull/3) removed the duplicate and added regression checks.

The owner approved two invocations under the configured key limit. Both jobs ran Python and assertions, then independent workflow steps checked exact bytes. Times use first and last job log timestamps. The ten-minute timeout was never reached. Both outbound HEAD probes to example.com failed. Keep future network operations in separately authorized workflow steps pending further testing.

The environment secret supported authentication. No key value was needed locally. Billing totals and enforcement at the limit were not tested. The numeric job output lasted within this workflow only. No PR-comment continuation, deployment or GPU use occurred.
