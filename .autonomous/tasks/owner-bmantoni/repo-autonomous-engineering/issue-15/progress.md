# bmantoni/autonomous-engineering #15

**PLANNING** · Revision 7 · 2026-12-14T09:37:31.959531+00:00

Branch task/issue-15 · PR 33

Latest activity — answer

Next — Build status and history views. Validate both JSON and progress.md.

## Original request

6/8 · Proving task: implement a checkpoint inspection CLI autonomously  Parent #9. Depends on #14.  Use the framework to build the first real deliverable in this repository.  ## Acceptance criteria - [ ] Implement python -m autonomous status, validate and history with --issue selection and JSON output. - [ ] Report milestone progress and detect inconsistent checkpoints with meaningful exit codes. Include tests and documentation. - [ ] Show at least two independently tested milestones, a PR decision, fresh continuation and draft PR evidence. Leave merge to the owner.

## Acceptance criteria

1. Implement python -m autonomous status, validate and history with --issue selection and JSON output.
2. Report milestone progress and detect inconsistent checkpoints with meaningful exit codes. Include tests and documentation.
3. Show at least two independently tested milestones, a PR decision, fresh continuation and draft PR evidence. Leave merge to the owner.

## Milestones

| # | Work | Criterion | Status | Evidence |
| --- | --- | --- | --- | --- |
| 1 | Build status and history views | 1 | PLANNED |  |
| 2 | Evaluate checkpoint validity and report progress | 2 | PLANNED |  |
| 3 | Verify fresh continuation and owner decision | 3 | PLANNED |  |

## Decisions

- Comment 7694058149 · Should validate fail on missing or stale progress.md when state.json is valid? — Use strict
