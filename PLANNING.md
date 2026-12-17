# Hosted plan proposals

Use the [example caller](examples/engineering.yml) in a personally owned public repository on main. [Intake](REUSABLE.md) still works without a key. The optional job proposes work and stops at owner review. It cannot implement, deploy, merge or interpret replies.

## Setup and approval

- Create the **engineering-planner** environment in the calling repository, restrict deployment branches to main and store a spending-limited **OPENAI_API_KEY** there. Never put keys in issues or variables. The caller explicitly names only OPENAI_API_KEY. The credential check and model job request this environment. Keep the key environment-scoped.
- Alongside the existing checkout pin, allow `openai/codex-action@7c536bb5d85a1862fb9196883f1e73ac7f857114` and its dependency `actions/setup-node@53b83947a5a98c8d113130e565377fae1a50d02f`.
- Before planning, dispatch on main with an issue number and the credential-only checkbox selected. This skips intake, reservation, model and publication even if approval is also selected. It checks presence, not provider validity. After a blocked reservation, use a fresh intake and preserve the old branch.
- Set the shared [AUTONOMY_BUDGET](BUDGET.md) at repository scope before requesting a paid plan. Keep the external key limit. A single invocation can include multiple provider requests.

## Standing approval for multiple issues

With the variable configured, label a fresh issue `autonomous` as repository owner or select the plan checkbox in a manual dispatch on main. Both routes require the same available slot. Without the variable, the caller runs intake only. The controller checks the owner, original label event for label intake, unchanged issue text and linked draft. It rechecks that the model timeout fits before starting. Failed or interrupted attempts retain their reservations.

Read the [migration and recovery instructions](BUDGET.md#migration) before switching an existing caller. The planner reports remaining calls by purpose on the tracker and draft PR. No proposal automatically authorizes execution.

## What crosses the boundary

The controller checks the issue, live label when applicable, linked draft and signed two-commit intake against the caller SHA. Upgrade both examples together using the [adoption guide](REUSABLE.md). Codex can read eligible files across the project and send their contents to the model. Confirm that the repository is suitable for that use before enabling paid planning. No task branch checkout, previous plan or PR thread is supplied to the model.

Before calling Codex, a fast-forward reservation commit records the run. A separate job with only contents read permission checks out the caller revision without persisting credentials. The publisher accepts at most 16 ordered milestones with unique titles, one criterion each, distinct earlier dependencies, verification, risk and a review category. Every criterion must be covered. These checks enforce structure. The owner must evaluate feasibility, accuracy and safety.

Read `proposal.json` and `progress.md` on the task branch. Both are committed with the waiting checkpoint. Record feedback on the draft. A [clear owner approval](README.md#record-a-plan-decision) authorizes automatic verified draft commits within the requested prefix and shared allowance. A rejected result blocks the task. An interrupted reservation, changed request, expired grant or moved branch may require manual investigation. Inspect the head and usage before taking any further action. Never rewind the branch to retry.

## Repository-aware planning

The controller passes the request, criteria, repository and exact intake SHA in at most 48,000 serialized ASCII characters. The [workspace builder](autonomous/planning_context.py) verifies the checkout HEAD and exports committed text files into a fresh project directory. The workflow discards both raw runner checkouts before starting Codex. The new Git root has no history or index. Codex uses filesystem search and bounded reads to follow references across code, documentation and tests. The job has eight minutes including preparation. One budget unit covers the invocation, which may involve several model requests.

The [Codex Action](https://developers.openai.com/codex/github-action/) runs with `drop-sudo` and `:read-only`. The prompt limits work to inspection and planning. No project commands or tests are requested. The sandbox restricts writes and network use. A read-only shell can still read local files. Keep unrelated secrets off the runner.

Codex starts at the project root. Its [instruction discovery](https://developers.openai.com/codex/guides/agents-md/) stops at the working directory, so the prompt explicitly asks it to inspect guidance down to each proposed path. A nonempty `AGENTS.override.md` takes precedence over `AGENTS.md` in the same directory. Deeper guidance applies within its subtree. For example, a project rule requiring compatibility tests should shape the verification plan. Conflicts should become owner questions. The model can miss rules. Enforce mandatory gates in the controller. No instruction file can grant permissions or budget.

Eligible files are regular, nonempty UTF-8 blobs up to 2 MiB with simple relative paths up to 160 characters. Hidden paths are excluded except under `.github/` and `.engineering/`. Links, submodules, NUL-containing files and likely credentials are omitted. Unsafe or unsupported AGENTS files stop preparation so guardrails are not silently dropped. Preparation failures retain the reservation. Credential checks are heuristic and can miss secrets or hide benign code. Use only projects and issues cleared for model access.

### Discovering project operations

Initial and revised plans receive an `operations` object from the pinned project revision. An absent catalog gives an empty object. The controller checks [.engineering/operations.json](OPERATIONS.md) before reserving the planning or replanning slot. A malformed declaration blocks that step. A steering call already used to interpret feedback remains charged. Keep the combined request within the planning size limits.

The planner uses each purpose, input schema, resource ceilings and independent checks to decide whether an operation fits the task. It should explain the proposed inputs, evidence and response to failure. Missing capabilities or conflicting limits call for an owner question. A separate milestone cites the catalog and names the operation. The controller checks its gate against the same pinned declaration. The owner still reviews whether the operation makes sense. Only a [separate manual dispatch](OPERATIONS.md#preview-and-authorize) can authorize external work. The plan supplies no executable inputs or credentials.

### Reviewing a milestone

| Field | Publisher check |
| --- | --- |
| operation | Empty for ordinary work. A named project operation requires the catalog citation, empty file scope and exactly its declared approval gate as the sole capability. |
| scope | Up to six proposed relative paths, required for edits. Workflow paths require deployment or clarification review. |
| evidence | One to four distinct eligible paths from the pinned tree when evidence is available. |
| questions | One to three owner questions for a clarification milestone. Empty for other categories. |
| capabilities | One or more of inspect, edit, test, local, spend, deployment and destructive. Use local only for a named, separately approved runner task with zero provider spending. Keep routine checks under test. |

Without evidence, only inspection and clarification with empty scope are accepted. The publisher independently fetches the intake tree and verifies each cited blob by path, size, Git hash and content filters. An incomplete tree blocks validation. The owner must check whether the evidence supports the conclusions and project guidance was followed. The plan records scope and capabilities for discussion. Neither grants permission to change files, spend money or invoke an operation.

The owner reviews the exact proposal commit. Validation replays signed task history back to the intake base, checks the live issue and PR, and compares the stored proposal with the checkpoint. A later main commit does not refresh an existing plan. Recheck freshness before implementation. Earlier six-field plans remain readable. Newly published plans require the expanded fields. A malformed response consumes its reserved attempt and blocks publication without a paid retry.

## Comparison protocol

Use the original project request with equivalent acceptance criteria on a fresh issue. Keep the baseline branch and conversation out of the prompt. Freeze the generated proposal before comparing it to the six-milestone baseline. Assess coverage, ordering, independently measurable checks, risk and approval boundaries, and likely handoff costs. Do not infer execution speed or cost from a proposal. A plan alone cannot verify a remote operation.
