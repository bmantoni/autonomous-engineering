# Testing AE

Run from the repository root in a trusted checkout with Python 3.11 or newer, Git and PyYAML. The suite runs local fixtures, including code extracted from workflow files. No API key or paid dispatch is needed.

```sh
python -B -m unittest discover
python -B -m unittest tests.test_controller
python -B -m tests.check_collection
```

The first command discovers the full suite. The second shows how to select a module. The last is a separate integration check that clones local Git history into a temporary directory and exercises the archived worker's file collector. The [worker](fixtures/workflows/worker.yml) and [spike](fixtures/workflows/spike.yml) fixtures preserve the original validation code outside GitHub Actions. Treat both files as trusted executable test inputs.

- The [hosted verification subset](../docs/verification.md#how-ae-verifies-its-own-changes) runs without Git history or a Docker daemon inside its container.
- Use a full checkout with the pinned trial commits available. If Git cannot resolve a fixture, see the [trial guides](../docs/trials/README.md) for the relevant task branch.
- Container checks need Docker and the pinned Linux images. Some checks skip when Docker or symlink privileges are unavailable. Inspect the reasons with `python -B -m unittest discover -v`.
- Put AE test modules here and import shared fixtures through `tests`. Keep project examples and reusable workflow code in their own locations.

The [CLI trial](../autonomous/cli_trial.py) reads its original tests from a fixed Git commit. Paths and module names inside that isolated checkout follow the historical layout. Current-checkout workflow tests use the package names above.
