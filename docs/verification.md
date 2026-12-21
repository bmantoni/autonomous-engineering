# Independent verification and publication

[Design guide](README.md) · [Edit policy](permissions.md) · [Agent handoffs](handoffs.md)

A worker can propose a test that passes for the wrong reason. Put the checks that decide publication under project control on main. A worker's own test results and an independent code review answer different questions.

## Configure the project

Commit `.engineering/verification.json` as a regular file on main. Start with the [protected-path example](../README.md#choose-which-files-ae-can-change) for a new flexible plan. For an exact-file plan, this example checks the implementation independently of the proposed test file.

```json
{
  "editable": ["main.py", "tests/test_value.py"],
  "checks": [
    {
      "name": "value",
      "python": "from main import value\nprint(value())",
      "stdout": "2\n"
    }
  ]
}
```

- **Scope.** Choose one shared policy with `protected` or `editable`. Use up to 100 paths and keep the file within 32,000 bytes. For different exact-file policies per step, use a top-level `milestones` array of up to 16 complete policies in plan order. A missing entry stops the step before reservation. Review repairs require a shared policy.
- **Checks.** Define one to four uniquely named checks. Each must exit successfully and match nonempty expected stdout exactly, including the trailing newline for `print`. The output limit is 4,096 bytes. Test the actual requirement, including a case that would fail on the original code.
- **Scripts.** Instead of inline `python`, a check can name a trusted script such as `"script": "verify.py"` under `.engineering/` on main. The controller supplies `PROTECTED` or `EDITABLE` according to the policy. The resulting Python must fit 8,192 bytes. Keep test discovery independent of the edit list.

## Upgrades and dependencies

### When main advances

A running worker verifies the approved draft with the policy pinned at the start of its run. When main advances, AE compares that revision with live main at claim and publication, including a final check before updating the draft. A later run can reuse the receipt under the same rules. The receipt keeps the actual revision used for verification.

- A forward change outside `.engineering/` or an update to the adoption record `.engineering/ae.json` can proceed. The running workflow keeps its original version. This checks the draft only. It does not test the combined result with newer work on main.
- The verification configuration must match after JSON parsing. Shared policies can add entries to `accept_history`. Other files under `.engineering/` must retain their modes and contents because checks can depend on scripts, helpers or fixtures. A changed policy, removed history entry, incomplete tree or divergent branch stops automatic continuation.
- For an intentional migration to different checks, review historical evidence before explicitly listing trusted older main SHAs in `accept_history`. This permits replay of those receipts. It cannot authorize in-flight publication under different checks. Restart from the recorded checkpoint under the new policy.

Draft identity, owner authorization, scope, budget, review and operation revision checks still apply. See [policy comparison tests](../tests/test_policy_revision.py).

### Dependencies

The optional `wheels` list takes binary dependencies pinned as `package==1.2.3 --hash=sha256:FULL_DIGEST` for Linux amd64 CPython 3.12. Include all dependencies.

## Offline test diagnostics

In `.engineering/verification.json`, use optional `test_context` (one line, up to 600 characters) to tell workers which dependencies, fixtures and limits are available. One check may select `"profile": "extended"` for 240 seconds, two CPUs, 2 GiB of memory, 512 MiB of temporary storage and 128 processes. The default is 60 seconds, one CPU, 256 MiB, 96 MiB of temporary storage and 32 processes. Both use a read-only project with networking disabled.

On failure a test runner can print lines such as `AE_TEST failure tests.test_example.Case.test_roundtrip` to stdout and exit nonzero. Use a public dotted identifier. Supported categories are `failure`, `error`, `skip`, `missing`, `empty`, `timeout`, `import` and `unexpected_success`. AE validates up to five identifiers per check and shows them in the receipt and draft discussion. Keep paths, assertion values, logs and private data out of identifiers. Worker retries receive the previous failed checks for their milestone as advisory context.

Trusted test runners may extend a diagnostic with a recognized exception type and optional test line, for example `AE_TEST error tests.test_job.Case.test_run PermissionError L42`. See `diagnostic_lines` in [the verifier](../autonomous/independent.py) for allowed values. Keep exception messages, local paths, test data and tracebacks out of diagnostics.

## How AE verifies its own changes

AE's [project policy](../.engineering/verification.json) uses [protected paths](permissions.md#protected-paths). The installer and examples determine what other projects install. The shared allowance, path rules, staged checker, independent checks and verified publisher determine what a worker can spend, edit and publish. Those components and archived executable fixtures require a separate contributor PR. Built-in exclusions also cover workflows, task records, policy and agent instructions. Ordinary features, documentation and tests can evolve within the approved outcome.

The first check compiles Python source. The [regression check](../.engineering/verify.py) discovers tests in the candidate, including newly added cases. It rejects failures, unexpected skips and empty discovery. Only test identifiers and categories belong in diagnostics. PyYAML is pinned for the Linux verifier. Tests requiring Git, historical commits or another Docker daemon run in the [full checkout suite](../tests/README.md). Windows rehearsal also omits one symlink privilege case that remains required on Linux.

When changing this policy, test an allowed feature path and a protected path. Rehearse on a tracked snapshot without Git metadata. A successful local test run alone cannot establish that AE can prepare the snapshot or install its dependencies in the hosted image.

## What makes the result trustworthy?

1. **Claim.** The [policy loader](../autonomous/verified_publication.py) checks the live main revision and the authorized step before paid work. The candidate cannot select its own policy.
2. **Reconstruct.** The [verifier](../autonomous/independent.py) checks the task SHA and Git blobs, rebuilds the candidate from the original answer and compares it with the handoff. It uses a disposable copy of tracked regular files, including binary assets, without Git metadata or untracked files. Links, submodules, transformed bytes and detected credentials stop verification. Detection is heuristic. Keep the entire tracked tree safe for candidate code to read.
3. **Isolate.** Run trusted checks in fresh offline, non-root containers with a read-only project. Keep raw output and tracebacks out of receipts. Only bounded, validated diagnostics from failures can reach the next attempt.
4. **Publish.** A separate writer without a project checkout receives the report through the trusted job dependency. It rechecks approval, reservation, policy and draft, reconstructs edits from GitHub blobs and compares the digests. The job dependency establishes who supplied the report. The digests identify what was checked.

## Outcomes and recovery

| Outcome | Durable result |
| --- | --- |
| Checks pass and authority still matches | One fast-forward commit contains accepted files, task checkpoint, progress and a receipt under `verification/` |
| Checks fail, time out or report a worker blocker | A blocked checkpoint and receipt preserve evidence without the candidate changes |
| Head moves, authority changes or required evidence is missing | Publication stops. Inspect the draft and ledger before attempting recovery |

An interrupted response can hide a successful commit. Compare the live branch with the run before retrying. A [failed milestone handoff](handoffs.md#recover-a-failed-step) retains the original failure and exposes only accepted files to later workers.

[Independent verifier tests](../tests/test_independent.py) · [Publication workflow](../.github/workflows/reusable-implementation.yml)
