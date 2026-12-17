# Project-owned operations

[Increment 7](https://github.com/bmantoni/autonomous-engineering/issues/72) adds an optional project workflow for external work. A reviewed revision on main contains the operation policy, workflow, and task checkpoint. The project owns the provider, credentials, resource enforcement and independent verification. AE coordinates authorization and records a separate receipt under the task directory on an operation branch.

An owner previews the exact request and explicitly approves its digest by manual dispatch. A new durable ref claims the operation before the project receives a work order. If confirmation is lost, stop and inspect the ref and provider. No automatic retry, merge or charge against AUTONOMY_BUDGET follows.
