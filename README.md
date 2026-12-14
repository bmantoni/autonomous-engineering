# autonomous-engineering
GitHub-native autonomous engineering with observable progress and natural-language human oversight

## Phase 1 experiment

See [progress](TRACKER.md). With Python 3.11+ and PyYAML installed, run
`python test_spike.py` on a trusted checkout. This executes Python extracted
from the workflow with simulated results. It does not invoke Codex.

After review and merge, restrict the codex-spike GitHub environment to main
and configure OPENAI_API_KEY there. Confirm an external usage limit before
dispatch. The workflow limits time, not dollars. Never supply Modal credentials.
Only bmantoni can initiate the experiment on main. Select Hosted Codex feasibility
under Actions and explicitly authorize the two calls. Cancel from the run page.
No automatic retries. Reruns skip the jobs, so inspect both job summaries.

The first runner doubles a random integer. Only a verified number passes
through a GitHub job output to a clean runner for squaring. Neither runner
checks out project code. Record the run link, elapsed times, tool steps,
network probe outcome and both verified values in the tracker. Review logs
for permission errors and secret handling before claiming success.

This tests fresh processes within one run. Recovery across separate runs
from branch and PR state, comment authorization and remote deployment
remain separate gates. See the [action manifest](https://github.com/openai/codex-action/blob/7c536bb5d85a1862fb9196883f1e73ac7f857114/action.yml).

See [cross-run recovery](RECOVERY.md) for the next experiment.

See the [generic task controller](CONTROLLER.md) for the offline Python API, checkpoint format and validation tests.

See [issue intake](INTAKE.md) for owner-authorized task branches and draft PRs.

See the [engineering worker trial](WORKER.md) for independent checks and controlled publication.

See [milestone continuation](CONTINUATION.md) for the two-step trial and recovery rules.

See [task steering](STEERING.md) for owner replies, task-wide spending limits and safe interruption.
