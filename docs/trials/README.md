# Earlier hosted trials

[Current integration](../../REUSABLE.md) · [Feature specs](../README.md) · [Local test instructions](../../tests/README.md)

These guides explain earlier experiments in the AE repository. They preserve the original constraints, fixture references and recovery procedures. Their issue status, permissions and spending approvals describe those trials. For a new installation, follow the current integration guide.

| Trial | What it exercised | Workflow | Local coverage |
| --- | --- | --- | --- |
| [Hosted feasibility](TRACKER.md) | Passing output between isolated jobs | [Spike](../../.github/workflows/spike.yml) | [Checkpoint cases](../../tests/test_spike.py) |
| [Recovery](RECOVERY.md) | Continuing after an owner reply | [Recovery](../../.github/workflows/recovery.yml) | [Recovery tests](../../tests/test_recovery.py) |
| [Intake](INTAKE.md) | Creating a task draft and reconciling interrupted writes | [Intake](../../.github/workflows/intake.yml) | [Intake tests](../../tests/test_intake.py) |
| [Worker](WORKER.md) | Collecting and verifying a single proposed file | [Worker](../../.github/workflows/worker.yml) | [Worker tests](../../tests/test_worker.py) |
| [Continuation](CONTINUATION.md) | Passing accepted work to a second worker | [Continuation](../../.github/workflows/continuation.yml) | [Continuation tests](../../tests/test_continuation.py) |
| [Steering](STEERING.md) | Applying an owner reply under a limited grant | [Steering](../../.github/workflows/steering.yml) | [Steering tests](../../tests/test_steering.py) |
| [Checkpoint CLI](CLI-TRIAL.md) | Building read-only inspection commands across workers | [CLI trial](../../.github/workflows/cli-trial.yml) | [CLI trial tests](../../tests/test_cli_trial.py) |

The [local controller reference](../controller.md) describes the underlying task API. The [development journal](../development-journal.md) records what changed after these experiments. No live dispatch is needed to run the local simulations.
