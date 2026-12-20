# Adopt Autonomous Engineering

Only the repository owner can enroll work. The owner must author the issue, trigger intake and post steering replies. AE rejects third-party issues even on manual dispatch. Third-party comments cannot reserve calls. These checks govern AE jobs. GitHub still controls who may open issues, assign labels or comment.

Start with a personally owned GitHub.com repository whose default branch is `main`. Install both [Engineering intake](examples/engineering.yml) and [Review engineering plans](examples/plan-review.yml) from a trusted AE checkout. They support intake, optional planning and automatic verified draft commits after plan approval. Deployments remain separate.

## Set up with a coding agent

Give your agent a trusted AE checkout and your project checkout. Replace the paths in this request.

```text
Install Autonomous Engineering from ./autonomous-engineering into ./project.
Read the AE adoption guide (REUSABLE.md), the project's AGENTS.md and existing
workflows. Work on a clean project branch. Show the AE source commit.
Use autonomous.adopt check first. Stop on a conflict. For a clean change,
use install or upgrade as appropriate, then check again. Keep both callers
unmodified and preserve project policies. Flag duplicate triggers.
Show the diff, required GitHub settings, action pins and a no-model intake
test plan. Propose project-specific verification checks separately.
Do not read credentials, change settings, merge, dispatch or spend.
```

For a project that needs only a build or package, start with the [local ZIP example](OPERATIONS.md#try-a-local-package). It skips provider setup and uses two additional pinned GitHub artifact actions.

The [operation setup guide](OPERATIONS.md#agent-assisted-setup) includes a read-only check for the project-owned files. The standard installer manages only the two callers and installation record. Review the optional operation workflow pin when upgrading.

## Install on a review branch

Use Python 3.11+ and Git. If you need the framework, run `git clone https://github.com/bmantoni/autonomous-engineering.git` next to your project and enter `autonomous-engineering`. Review the AE checkout and its two examples before running code. Keep a full local history so the installer can verify earlier versions. Run these commands from the AE root, replacing `../project` with your local project checkout. Use a clean topic branch in that repository.

```sh
git -C ../project switch -c adopt-ae
git rev-parse HEAD
python -B -m autonomous.adopt check ../project
```

On a fresh project, expect exit 1 with **Would install**. Continue only for that result. For **Current**, skip installation. For **Would upgrade**, follow [upgrades](#recovery-and-upgrades). Resolve any conflict before writing.

```sh
python -B -m autonomous.adopt install ../project
python -B -m autonomous.adopt check ../project
git -C ../project add -- .engineering/ae.json .github/workflows/engineering.yml .github/workflows/plan-review.yml
git -C ../project diff --cached
```

Expect the second check to exit 0. Check for existing workflows that already process the same labels or PR replies. Review the diff, commit on the topic branch and open a PR in the adopting repository. The tool writes working-tree files only. It does not stage, commit, push, call GitHub, configure secrets or reserve paid work.

- **check** exits 0 for matching callers, 1 when a clean install or upgrade is available, and 2 for a conflict or error. It never writes. It compares local commits and cannot discover new remote releases.
- **install** adds missing callers and records existing matching examples without rewriting them. On a project with older copies, first use `install --revision FULL_SHA ../project` at their original AE revision. Review unexpected local differences manually. There is no force option.
- **upgrade** checks both installed files against the recorded AE revision before replacing either. An unchanged pair leaves the installation record alone. To roll back, revert the adoption PR or use `upgrade ../project --revision PREVIOUS_FULL_SHA` on a new branch. Use the 40-character lowercase commit ID from the prior record.

The project keeps its version selection in `.engineering/ae.json`. Schema 1 records the upstream source, AE revision and SHA-256 of each managed workflow with LF line endings. Commit this generated record alongside the pair. Keep project policy, secrets, allowances and custom jobs separate. Each example pins reusable components individually. Those component SHAs can differ from the installation revision.

Use `--revision` with any command to select the examples from a specific reviewed AE commit. Otherwise the source is local AE HEAD, regardless of uncommitted edits to the examples. The tool trusts the selected AE history. It checks pins and detects changes since adoption but cannot establish the authenticity of a commit. Use a trusted local checkout without concurrent writers. After an interruption inspect all three paths and restore the last reviewed set if necessary.

## Configure GitHub

1. Under **Settings > Actions > General**, allow the workflows and actions pinned by your installation. Check the three full `uses` references in the installed callers, the nested implementation and code review workflows at the review pin, and the pinned `actions/checkout` step. For paid work also allow [Codex and its setup dependency](PLANNING.md#setup-and-approval). Enable GitHub Actions to create pull requests. No model key or budget is needed for intake.
2. After merging the installation PR, [test intake without a model call](README.md#try-intake-without-a-model-call). A repeated dispatch should reuse the same draft and progress comment. Ordinary Actions usage may still incur charges.
3. Create the `autonomous` label if missing. Apply it only when ready for automatic intake. With a configured repository `AUTONOMY_BUDGET`, this can spend a planning slot. Review [planning](PLANNING.md) and [budget settings](BUDGET.md) before enabling it. Use the protected main-only `engineering-planner` environment and the documented named secret. Keep credentials out of the configuration file.
4. Before approving work, review [the verification policy](docs/verification.md) and commit `.engineering/verification.json` on main. Allow `bmantoni/autonomous-engineering/.github/workflows/reusable-implementation.yml` at the same revision as the review workflow. The installer leaves project policies untouched.
5. Follow [plan review](README.md#record-a-plan-decision). Leave a new owner comment on the task draft. Approval can immediately consume execution slots. Before approval, feedback can reserve interpretation and replanning slots. The existing project-specific [worker trials](EXECUTION.md) need their own configuration and authorization.

## How AE uses its own installer

AE is also an adopting project. Its [intake](.github/workflows/engineering.yml), [review](.github/workflows/plan-review.yml) and [record](.engineering/ae.json) follow the same contract as any installation. The older intake-only listener was removed to avoid two workflows handling the same label.

For upgrades use two separate checkouts. From a trusted AE source clone on the reviewed revision, run `python -B -m autonomous.adopt check ../ae-target` against the second checkout. If needed, upgrade on a branch there using the steps below. The installer rejects targeting its own directory. A framework PR can change the examples without changing the installed version. Review and adopt a released revision separately.

The managed installation alone supports intake. Paid planning requires project credentials and an allowance. AE maintains [its own verification policy](docs/verification.md#how-ae-verifies-its-own-changes) separately. Choose checks and protected paths for your project before approving implementation.

## Trust and permissions

The intake and planning jobs can read issues, write contents and update PRs. Review listens to new top-level owner comments on PRs and checks for a tracked task draft before processing a reply. It needs pull requests write access to post questions, plus contents write for checkpoints and issues read for the live issue. It can call the implementation workflow. Only trusted reservation and publication jobs in that workflow have contents write access. The model job uses the protected planning environment. Inspect the individual job permissions, reusable workflow pins, embedded controller checkouts and named secret handoff in each upgrade. Interpretation has no repository permissions. Replanning has read-only checkout access. Both use the protected `engineering-planner` environment. Never inherit all secrets. Keep local policies outside the managed pair. Check the GitHub allowlist before switching pins.

## Recovery and upgrades

If draft creation returns 403, verify the task branch contains only the two expected checkpoint files at revision 1. Review the caller policy before retrying. Alternatively, a maintainer can open a draft from that branch to main. Include the following exact marker and tracker URL in its body, replacing OWNER and REPO with lowercase names and N with the issue number.

```markdown
<!-- autonomous:OWNER/REPO:N -->

Tracks #N. [Progress and evidence](https://github.com/OWNER/REPO/blob/task/issue-N/.autonomous/tasks/owner-OWNER/repo-REPO/issue-N/progress.md)
```

Dispatch again. Changed requirements, a conflicting PR or divergent history require review. Never reset the branch. For a missing comment, repeat intake while the PR remains a draft. The workflow checks up to 1,000 comments before refusing an ambiguous retry.

For an upgrade, fetch and review the new AE revision in the framework checkout. On a fresh project branch, run check, upgrade and check again using the same target revision. Inspect both callers and the record in one PR. Repeat the free intake check after merge. Keep existing task history and the budget ledger intact.

## Integration evidence

The [adopter smoke issue](https://github.com/bmantoni/thematic-evolution-ai-video-generator/issues/25) used the earlier manual-only caller. [Initial intake](https://github.com/bmantoni/thematic-evolution-ai-video-generator/actions/runs/49260806539) created revision 1 but Actions received 403 opening the PR. Codex opened the draft through the connector. [Recovery](https://github.com/bmantoni/thematic-evolution-ai-video-generator/actions/runs/49260950121) attached [draft #26](https://github.com/bmantoni/thematic-evolution-ai-video-generator/pull/26) and posted [the progress comment](https://github.com/bmantoni/thematic-evolution-ai-video-generator/pull/26#issuecomment-7694818731). [Repeat intake](https://github.com/bmantoni/thematic-evolution-ai-video-generator/actions/runs/49261087289) kept head `4bd3e1c` and the same comment. [A later manual dispatch](https://github.com/bmantoni/thematic-evolution-ai-video-generator/actions/runs/49265019293) verified automatic draft creation after the permission change.

Run `python -m unittest tests.test_reusable tests.test_intake` with PyYAML installed on a trusted checkout. The tests execute the workflow's Python against simulated GitHub endpoints.

## Recover a stopped worker

Read the latest comment on the draft. Reply **Try again** as a new top-level owner comment to request one new attempt within the approved plan and budget. To guide the attempt, add a blank line and a paragraph beginning with `Guidance: `. Later approved milestones can continue after verification. For a local correction follow the [manual handoff](README.md#hand-off-a-failed-implementation-milestone).

If a reserved implementation worker stopped without a notice, open **Actions → Review engineering plans → Run workflow** on main. Select **recover**, enter the draft PR number and its current full head SHA, and leave the comment field empty. This records a missing failure or restores a missing notice. It never starts a model. After a workflow upgrade, review any older verification policy revisions before explicitly allowing their history in the project policy.

## Retry an owner reply

Run **Review engineering plans** on main with **check** selected to test secret availability without contacting the provider. If review rejected a reply before reservation or left a clarification after reserving a slot, inspect the ledger and draft. To retry once, select **retry** and supply the draft PR number, numeric owner comment ID and full current draft commit SHA.

Only the latest unchanged owner reply on a paused, unapproved proposal qualifies. The controller verifies signed history, the label, the live question and a maximum of 10,000 characters. For an unprocessed reply it verifies that no previous steering reservation exists for the comment. For a saved clarification it checks the original reservation and follow-up. It reserves one new slot and submits the original text to the usual interpreter. Any original reservation remains charged against the allowance. Only answers can be recorded. Send a fresh comment for a revision, approval or other action. No automatic paid retries.

## Reconsider recorded answers

Before approval, even a partial answer can use a steering slot and one replanning slot. The planner reads the checkout, original criteria, prior proposal, recorded answers and current feedback. Its PR comment explains recommendations, human handoffs and decisions for later. Only questions about the next milestone are active.

After recovering an answer or upgrading an older draft, run **Review engineering plans** on main and select **reconsider**. Supply the draft PR number, latest recorded owner answer comment ID and current full draft SHA. This spends one replanning slot without another interpretation. It requires an unchanged paused proposal with a current bot prompt. A new proposal always needs fresh approval. No worker or project operation runs from this dispatch.
