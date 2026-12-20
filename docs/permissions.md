# Edit scope and publication

[Design guide](README.md) · [Configure file policy](../README.md#choose-which-files-ae-can-change) · [Handoffs](handoffs.md)

A plan describes the outcome the owner wants. Requiring a complete file inventory before implementation makes ordinary discoveries expensive. Give the worker flexibility within the outcome, then check the actual change where it crosses a trust boundary.

## Protected paths

**Preferred for new flexible plans.** In `.engineering/verification.json`, the project can declare exclusions such as `"protected": ["scripts/release", "tests/trusted"]`. Entries name files or directories. They add to AE's built-in restrictions, which cover hidden paths, workflow and policy files, agent instructions, credential names and common deployment or infrastructure paths. See the [exact rules](../autonomous/path_policy.py).

| Proposed change | Expected behavior in protected mode |
| --- | --- |
| Fix a related helper the planner missed | Allow discovery within the approved task and verify the actual edit |
| Add a relevant test outside the suggested files | Permit it if policy allows and independently run the trusted checks |
| Change the trusted test harness or a workflow | Reject the protected edit and surface the dependency |
| Change an ordinary file for an unrelated feature | Outside the approved goal even if the path is eligible. Review the diff for scope drift. |

The controller binds the exclusion policy to the proposal, checks it before reserving work and rechecks the actual paths, modes and source blobs before publication. A changed exclusion list requires a fresh proposal for flexible work. A path check alone cannot judge intent.

**Compatibility.** Exact editable lists remain available for projects needing narrow access. Choose one policy mode. Existing approvals retain their original boundaries. Review test selection separately when migrating so removing a file inventory cannot silently remove test coverage.

## Publication and merge

1. **Plan approval** permits verified changes through the approved milestone on the task draft. Models cannot publish their own edits.
2. **Publication** is performed by trusted code against the checked draft. A failed candidate stays out of the branch. Preserve the verification evidence so the owner can recover.
3. **Project operations** require separate explicit authorization. An owner can approve a registered pre-merge operation against an exact candidate. Its evidence belongs to that revision.
4. **Merge** belongs to the owner. AE never merges into main. Passing checks, accepting findings and approving an operation leave the PR open. Configure repository protections separately to enforce who can merge outside AE.

**Regression checks.** Accept a newly discovered helper, reject a protected sibling change in the same patch and block a stale approval after a policy change. Demonstrate that successful publication leaves main unchanged.

[Policy tests](../test_path_policy.py) · [Operation approval](../OPERATIONS.md) · [Review decisions](review.md)
