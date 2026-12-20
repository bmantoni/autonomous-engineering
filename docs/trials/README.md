# Earlier hosted trials

[Current integration](../../REUSABLE.md) · [Feature specs](../README.md) · [Local test instructions](../../tests/README.md)

These guides explain earlier experiments in the AE repository. The seven trial entry points and their [shared milestone workflow](https://github.com/bmantoni/autonomous-engineering/blob/380d445b2d5e3fce213ac98b6b1595369ce754a0/.github/workflows/milestone.yml) have been retired. The links below open a snapshot from before retirement. They preserve the original constraints, fixture references and recovery procedures. Their issue status, permissions and spending approvals describe those trials. For a new installation, follow the current integration guide.

| Trial | What it exercised | Workflow source | Local coverage |
| --- | --- | --- | --- |
| [Hosted feasibility](TRACKER.md) | Passing output between isolated jobs | [Spike](https://github.com/bmantoni/autonomous-engineering/blob/380d445b2d5e3fce213ac98b6b1595369ce754a0/.github/workflows/spike.yml) | [Checkpoint cases](../../tests/test_spike.py) |
| [Recovery](RECOVERY.md) | Continuing after an owner reply | [Recovery](https://github.com/bmantoni/autonomous-engineering/blob/380d445b2d5e3fce213ac98b6b1595369ce754a0/.github/workflows/recovery.yml) | [Recovery tests](../../tests/test_recovery.py) |
| [Intake](INTAKE.md) | Creating a task draft and reconciling interrupted writes | [Intake](https://github.com/bmantoni/autonomous-engineering/blob/380d445b2d5e3fce213ac98b6b1595369ce754a0/.github/workflows/intake.yml) | [Intake tests](../../tests/test_intake.py) |
| [Worker](WORKER.md) | Collecting and verifying a single proposed file | [Worker](https://github.com/bmantoni/autonomous-engineering/blob/380d445b2d5e3fce213ac98b6b1595369ce754a0/.github/workflows/worker.yml) | [Worker tests](../../tests/test_worker.py) |
| [Continuation](CONTINUATION.md) | Passing accepted work to a second worker | [Continuation](https://github.com/bmantoni/autonomous-engineering/blob/380d445b2d5e3fce213ac98b6b1595369ce754a0/.github/workflows/continuation.yml) | [Continuation tests](../../tests/test_continuation.py) |
| [Steering](STEERING.md) | Applying an owner reply under a limited grant | [Steering](https://github.com/bmantoni/autonomous-engineering/blob/380d445b2d5e3fce213ac98b6b1595369ce754a0/.github/workflows/steering.yml) | [Steering tests](../../tests/test_steering.py) |
| [Checkpoint CLI](CLI-TRIAL.md) | Building read-only inspection commands across workers | [CLI trial](https://github.com/bmantoni/autonomous-engineering/blob/380d445b2d5e3fce213ac98b6b1595369ce754a0/.github/workflows/cli-trial.yml) | [CLI trial tests](../../tests/test_cli_trial.py) |

The [local controller reference](../controller.md) describes the underlying task API. The [development journal](../development-journal.md) records what changed after these experiments. No live dispatch is needed to run the local simulations.
