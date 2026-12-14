# Adopt engineering intake

Copy [examples/engineering.yml](examples/engineering.yml) to `.github/workflows/engineering.yml` in a personally owned GitHub.com repository with main as its default branch. Review the pinned workflow before merging the caller. No package install or external credentials are needed.

1. Allow the pinned checkout action and reusable workflow in the caller's Actions policy. For automatic draft creation the caller must allow GitHub Actions to create pull requests. GitHub groups this setting with PR approval. The workflow never approves or merges.
2. Use an open, unlocked issue with [an unchecked acceptance checklist](INTAKE.md). Once the caller is on main, the owner creates the `autonomous` label if needed and applies it to an existing issue. The workflow checks the event number and fetches the issue to confirm the label is still present. For manual recovery select **Engineering intake** and enter the decimal issue number. Manual dispatch does not require the label. Both the original and triggering actor must be the owner. Organization ownership is unsupported.
3. Inspect the run summary and `task/issue-N`. Expect a draft targeting main, revision 2 with its PR number, and one progress comment. The reusable job returns `pr` and `tracker`. Repeating the dispatch reconciles the same issue without creating another task. Keep the issue body unchanged during recovery.

## Trust and permissions

The caller grants `issues: read` for issue metadata, `contents: write` for Git objects and task refs, and `pull-requests: write` for the draft and conversation. Other permissions are disabled. The controller receives the caller's automatic token. Do not inherit secrets or supply API keys. A pinned checkout reads the caller SHA into a separate directory. Python runs in isolated mode from a second checkout of the public controller at `239b16c`. No caller scripts or issue text are executed. The workflow stops at intake. It does not plan, invoke a model, deploy or merge.

The example exposes owner label events and manual dispatch. A separate smoke caller can opt into owner pushes on `intake-smoke/N` with the matching decimal input. This allows testing before installing a default-branch workflow. Never pass an arbitrary event payload as code. The workflow serializes operations per issue.

## Recovery and upgrades

If draft creation returns 403, verify the task branch contains only the two expected checkpoint files at revision 1. Review the caller policy before retrying. Alternatively, a maintainer can open a draft from that branch to main. Include the following exact marker and tracker URL in its body, replacing OWNER and REPO with lowercase names and N with the issue number.

```markdown
<!-- autonomous:OWNER/REPO:N -->

Tracks #N. [Progress and evidence](https://github.com/OWNER/REPO/blob/task/issue-N/.autonomous/tasks/owner-OWNER/repo-REPO/issue-N/progress.md)
```

Dispatch again. Changed requirements, a conflicting PR or divergent history require review. Never reset the branch. For a missing comment, repeat intake while the PR remains a draft. The workflow checks up to 1,000 comments before refusing an ambiguous retry.

Pin the workflow using the full commit SHA. For an upgrade, review the workflow diff, checkout pins, embedded controller revision and permission changes. Change the caller pin in a PR and repeat a disposable intake twice. Revert the caller pin to roll back future calls. Keep existing task history intact.

## Integration evidence

The [visualizer smoke issue](https://github.com/bmantoni/thematic-evolution-ai-video-generator/issues/25) used the earlier manual-only caller. [Initial intake](https://github.com/bmantoni/thematic-evolution-ai-video-generator/actions/runs/49260806539) created revision 1 but Actions received 403 opening the PR. Codex opened the draft through the connector. [Recovery](https://github.com/bmantoni/thematic-evolution-ai-video-generator/actions/runs/49260950121) attached [draft #26](https://github.com/bmantoni/thematic-evolution-ai-video-generator/pull/26) and posted [the progress comment](https://github.com/bmantoni/thematic-evolution-ai-video-generator/pull/26#issuecomment-7694818731). [Repeat intake](https://github.com/bmantoni/thematic-evolution-ai-video-generator/actions/runs/49261087289) kept head `4bd3e1c` and the same comment. [A later manual dispatch](https://github.com/bmantoni/thematic-evolution-ai-video-generator/actions/runs/49265019293) verified automatic draft creation after the permission change.

Run `python -m unittest test_reusable test_intake` with PyYAML installed on a trusted checkout. The tests execute the workflow's Python against simulated GitHub endpoints.
