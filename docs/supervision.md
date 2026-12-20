# Keeping the owner oriented

[Design guide](README.md) · [Original tracker trial](trials/TRACKER.md) · [Project overview](project-context.md)

The owner should be able to return after a week and answer four questions. What has been verified? What remains? What is blocked? What happens next, and does it need my approval?

## What the completion comment means

At the end of an approved group, the controller links the draft diff and the latest verified run. It reports the completed count, names the checks from the signed receipt and shows the budget at that checkpoint. A partial approval stops at the next milestone. A pending question or registered operation keeps its own decision prompt.

When the whole plan passes, the final implementation agent can recommend one concrete check or decision that falls outside hosted verification. This uses its existing call. The controller quotes the suggestion separately from verified results. It falls back to the plan's risk when advice is absent or unsuitable, including older receipts and manual handoffs. Advice carries no execution authority.

Compare the draft with the issue criteria. Check any environment-specific behavior before merging. The comment gives the exact inputs for an optional independent review, or suggests manual review when the budget is empty. No review, deployment, merge or spending starts from the notice.

## Where to look

| Question | Record | Maintained by |
| --- | --- | --- |
| How close are we to the product goal? | Parent issue with ordered milestones, current step and links to work | Owner or supervising engineer |
| What is this worker authorized to do? | Task issue, proposal and owner decisions on the draft | Controller records the approved task |
| What happened at the last checkpoint? | Draft PR, generated `progress.md`, verification receipts and review comments | AE |
| Can another worker safely resume? | Validated task history in `state.json`, current revisions and reservations | Controller |
| How many calls remain? | Shared ledger for the current expiry | Controller. A progress report shows the balance at its checkpoint. |

## Keep the two plans connected

A product milestone can require several AE tasks. Each task can have its own numbered plan. The parent issue preserves the product sequence across PRs. AE updates individual task records at checkpoints. Cross-task roadmap updates are a supervision practice today.

For example, a draft can report **4 of 4 verified** while the parent is only **8 of 16 complete**. Link the verified PR beside step 8, describe what remains untested and name step 9. Avoid copying every worker event into the parent.

### A useful parent issue update

> **8 of 16 complete.** Step 8 merged after independent verification and review. The new capability is available in source. Live validation is pending.
>
> **Next** · Step 9 will test private file transfer with simulated storage. No live transfer has been authorized.
>
> **Decision needed** · None until the proposed plan is ready for review.

## Checkpoint expectations

- At each transition, keep the task outcome, evidence, outstanding question and next action discoverable. Put the short recommendation first and keep technical details available on demand.
- When a task stops, distinguish a failed check, an uncertain paid attempt, an exhausted budget and a pending owner decision. Link the relevant run and offer a safe recovery path.
- When work merges or an operation finishes, update the parent issue with its evidence and remaining acceptance criteria. Separate verified source, deployed behavior and owner acceptance.
- Keep secrets and private inputs out of public reports. Link only evidence appropriate to the audience.

**Recovery check.** Start from a fresh checkout and reconstruct the task from validated history. A stale progress report can be regenerated. Editing Markdown cannot authorize work, change a reservation or turn a failed check into a pass.

## A stopped worker owes the owner a next step

A person following the draft should be able to tell what stopped, what survived, what a retry costs and how to continue. Treat any need for an operator to reconstruct routine progress from logs as a supervision gap.

After a reserved implementation worker stops without a receipt, the controller checks the signed ledger, approved milestone, draft head and prior receipts. It records an incomplete check with **no candidate files** and posts the recovery choices on the PR. An interrupted run cannot establish a test result. The reservation stays consumed. The notice quotes no raw worker response or runner logs.

If GitHub cancels the reporting job or the comment fails, the owner can [recover the notice](../REUSABLE.md#recover-a-stopped-worker) without a model call. A changed draft, missing approval or untrusted history requires investigation. A failure before a reservation has no attempt to import. Review corrections use their own recovery flow.

## How a checkpoint survives a runner

[TaskStore](../autonomous/store.py) keeps the event history and snapshot in `state.json` under `.autonomous/tasks/owner-<owner>/repo-<repo>/issue-<n>/`. It validates identity, version, checksum and the replayed snapshot. The generated `progress.md` shows milestone titles first and keeps verification details available for inspection.

A checksum detects corruption. Hosted readers also authenticate signed history and compare live references. Local writers use a lock and expected revision. Across runners, concurrency controls, head checks and fast-forward updates guard publication. A missing PR notification can coexist with a committed checkpoint. Check the branch before repeating a side effect.

`READY_FOR_REVIEW` describes task state. It neither changes GitHub's draft flag nor authorizes a merge.

[Inspect a local task](../README.md#inspect-a-local-task) · [Controller tests](../tests/test_controller.py) · [Recovery tests](../tests/test_recovery.py)
