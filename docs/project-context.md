# Project context

[Design guide and feature specs](README.md) · [User guide](../README.md) · [Development journal](development-journal.md)

Autonomous Engineering (AE) lets a repository owner turn an issue into a verified draft PR, supervise it from a phone and resume after a runner shuts down. The [original request](https://github.com/bmantoni/thematic-evolution-ai-video-generator/issues/24) assumed the developer's computer might be offline. That constraint explains why the durable record lives in GitHub.

## How the pieces fit

The **adopting repository** owns the issue, source, project rules, credentials, approved checks and operations. It installs [two pinned caller workflows](../REUSABLE.md) for intake and review. A project can add [operations](../OPERATIONS.md) for work such as building a release package or deploying a service.

**AE** supplies the reusable workflows and trusted controller. It checks who requested the work, which revision they approved and what the project permits. **Agents** run independently to plan, implement and review. A separate verifier checks the change before a trusted job can publish it to the draft.

## Follow one task

| Owner's question | Where to look |
| --- | --- |
| What did I ask for? | The issue and the [proposal](../PLANNING.md) on the draft |
| What did I approve? | The [owner decision and handoff](handoffs.md#owner-decisions) for that proposal |
| What can the next worker change? | [Edit policy](permissions.md) and the [remaining allowance](budgets.md) |
| What actually passed? | [Verification receipts](verification.md) and the [task report](supervision.md) |
| Who decides when to finish? | The owner considers [independent review](review.md), any required operation evidence and the final diff |

A branch preserves work between runners. The PR keeps questions and decisions beside the diff. The parent issue connects several tasks to the product goal. Each serves a different audience, and a successful task can leave the larger goal unfinished.

## Current integration and earlier trials

[Roadmap #65](https://github.com/bmantoni/autonomous-engineering/issues/65) tracks the reusable integration. [Roadmap #9](https://github.com/bmantoni/autonomous-engineering/issues/9) covers the earlier fixed-policy experiments. For historical behavior, see the [trial guides](../README.md#review-the-execution-trials), [checkpoint CLI trial](trials/CLI-TRIAL.md) and [execution adapters](../EXECUTION.md). Use the feature specs for the current hosted path.
