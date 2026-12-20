# Designing Autonomous Engineering

Give agents room to solve an approved problem. Put the strongest controls where a mistake would spend money, expose data, change shared infrastructure or ship code. Keep the owner informed enough to intervene without asking them to direct every edit.

A planner may miss a helper that needs changing. Let the implementer find it, check the actual diff and run independent tests. If that helper controls deployment credentials, stop and ask for a separately reviewed change. The difference is the consequence of the edit.

New to AE? Start with the [project overview](project-context.md) to see how the pieces fit.

## Seven design decisions

| Feature | Why we chose it | Specification |
| --- | --- | --- |
| 1. One repository allowance | Bound paid work across concurrent issues without asking about every call. | [Invocation budget](budgets.md#repository-allowance) |
| 2. Provider spending controls | Call counts cannot predict token usage, compute time or storage charges. | [Provider limits](budgets.md#provider-controls) |
| 3. Independent agents | A fresh worker should be able to challenge assumptions and resume from evidence. | [Agent handoffs](handoffs.md) and [verification](verification.md) |
| 4. Bounded review | Stop when another pass is unlikely to justify its cost. Give the owner a practical way to finish. | [Review convergence](review.md) |
| 5. Owner-controlled merge | Let useful work accumulate on a draft while the owner retains the decision to ship. | [Publication and merge](permissions.md#publication-and-merge) |
| 6. Protected paths | Let agents discover ordinary dependencies while keeping control files outside their authority. | [File policy](permissions.md#protected-paths) |
| 7. Visible progress | The owner should be able to leave, return and understand the next decision. | [Supervision](supervision.md) |

The specifications describe the standard hosted path. Each distinguishes controller behavior from project setup and development practice. Older trials and existing approvals can have narrower limits.

## How to decide whether to add a restriction

1. **Name the failure.** Describe what could happen, who is affected and whether a draft or a test can contain it.
2. **Choose the smallest effective control.** Prefer checking the result when a mistake is cheap to reverse. Check authority before spending, accessing private resources or publishing.
3. **Keep judgment with the right participant.** Agents interpret intent and choose techniques. Trusted code checks identity, scope, revisions and limits. The owner decides material tradeoffs, operations and merge.
4. **Design the way out.** Show the evidence, the reason for stopping and the least expensive safe next step. Preserve verified work.
5. **Test both sides.** Demonstrate that the unsafe case stops and a useful neighboring case still works. If a project needs a special rule, put it in project policy or a registered operation.

## Where to go next

- **Installing or operating AE** · [User guide](../README.md), [adoption](../REUSABLE.md) and [project operations](../OPERATIONS.md)
- **Changing AE** · [Contributor instructions](../AGENTS.md) and [development journal](development-journal.md)
- **Tracking delivery** · [Roadmap #65](https://github.com/bmantoni/autonomous-engineering/issues/65) and [adoption trial #73](https://github.com/bmantoni/autonomous-engineering/issues/73)
- **Working locally** · [Controller API](controller.md), [test suite](../tests/README.md) and [earlier hosted trials](trials/README.md)
