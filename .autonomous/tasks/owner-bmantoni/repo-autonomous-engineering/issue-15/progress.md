# bmantoni/autonomous-engineering #15

**READY_FOR_REVIEW** · Revision 20 · 2026-12-14T09:46:46.397335+00:00

Branch task/issue-15 · PR 33

Latest activity — review

Next — Owner review of CLI and checks

## Original request

6/8 · Proving task: implement a checkpoint inspection CLI autonomously  Parent #9. Depends on #14.  Use the framework to build the first real deliverable in this repository.  ## Acceptance criteria - [ ] Implement python -m autonomous status, validate and history with --issue selection and JSON output. - [ ] Report milestone progress and detect inconsistent checkpoints with meaningful exit codes. Include tests and documentation. - [ ] Show at least two independently tested milestones, a PR decision, fresh continuation and draft PR evidence. Leave merge to the owner.

## Acceptance criteria

1. Implement python -m autonomous status, validate and history with --issue selection and JSON output.
2. Report milestone progress and detect inconsistent checkpoints with meaningful exit codes. Include tests and documentation.
3. Show at least two independently tested milestones, a PR decision, fresh continuation and draft PR evidence. Leave merge to the owner.

## Milestones

| # | Work | Criterion | Status | Evidence |
| --- | --- | --- | --- | --- |
| 1 | Build status and history views | 1 | VERIFIED | implement — autonomous/views.py SHA256 367fd1a0c6fd982e74b50fa11a78ff90657636f210a08e469b41d4ede15ff9e9 · test — Isolated checks passed. https://github.com/bmantoni/autonomous-engineering/actions/runs/49257258896 · verify — Matched independent expectations for criterion 1. https://github.com/bmantoni/autonomous-engineering/actions/runs/49257258896 |
| 2 | Evaluate checkpoint validity and report progress | 2 | VERIFIED | implement — autonomous/validation.py SHA256 6b628ba69d6b231966ff245d28ca36368743f2256633eb41989d5d54f97f860d · test — Isolated checks passed. https://github.com/bmantoni/autonomous-engineering/actions/runs/49257258896 · verify — Matched independent expectations for criterion 2. https://github.com/bmantoni/autonomous-engineering/actions/runs/49257258896 |
| 3 | Verify fresh continuation and owner decision | 3 | VERIFIED | implement — https://github.com/bmantoni/autonomous-engineering/pull/33#issuecomment-7694058149 · test — Fresh job composed both modules and exercised strict CLI behavior. https://github.com/bmantoni/autonomous-engineering/actions/runs/49257258896 · verify — Both independent checks passed on draft #33. https://github.com/bmantoni/autonomous-engineering/actions/runs/49257258896 |

## Decisions

- Comment 7694058149 · Should validate fail on missing or stale progress.md when state.json is valid? — Use strict
