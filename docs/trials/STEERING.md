# Owner steering and budget controls · #14

> **Retired experiment.** Dispatch instructions and approvals below are historical. See the [trial archive](README.md) for source and tests or [install current AE](../../REUSABLE.md).

[Implementation #31](https://github.com/bmantoni/autonomous-engineering/pull/31) · [Issue #29](https://github.com/bmantoni/autonomous-engineering/issues/29) · [Draft #30](https://github.com/bmantoni/autonomous-engineering/pull/30)

## Scope

The opt-in budget reducer is shared task infrastructure. The live adapter
is deliberately limited to a single trusted intake and a documentation
milestone. It asks for Markdown or JSON and allows an independent preference
about the issue link. The classifier never chooses a path, command, amount,
credential, permission or deployment. Only a fixed template may be published
in the task directory. Destructive actions, deployments and additional
external charges have no execution path here. They need separate explicit
approval and a separately reviewed implementation.

## Run

Use Task steering on main as the repository owner. Inspect is the default
and runs tests without inference. Start requires the approval checkbox and
the original intake commit. One grant allows three reservations over 24 hours,
with five minutes reserved for each job. Each new eligible owner comment
while waiting can reserve one invocation. Wait for the posted question and
the completed start run before replying, then wait for the bot between replies.
Use new top-level PR comments. Do not post credentials. Edits are ignored.

The workflow serializes runs with intake. GitHub may replace queued events,
so rapid comments can be missed. A question is posted separately from the
checkpoint update. If posting or saving fails, inspect both before taking
action. The first valid format completes the trial. A link preference alone
is recorded and leaves the format question open. Ambiguity consumes a call.
Exhaustion stops the task. Expiry is checked at reservation, at model job
startup and at publication. There is no timer updating an idle tracker.

## Recovery

For an immediate stop cancel the running Actions job first. Dispatch cancel
to mark the task canceled. The manual operation shares the task queue and
does not preempt a running job. After a canceled run with an outstanding
reservation, interrupt closes that claim as blocked. Neither path refunds
or retries it. No automatic renewal, merge, rollback or privileged action
is supported. A lost final comment can be reconciled from the branch.

The controller assumes trusted repository administrators and protected
workflow code. Never rewind a task branch to restore an old grant. It checks
the signed bot head, exact issue and PR, event actor and author, creation
and update timestamps, live comment digest, run identity and expected head.
A keyword filter reduces obvious abuse but cannot detect every injection.
A closed output schema and fixed controller actions bound the consequences.
The key's spend cap is external. Counts track reservations, not invoices.

## Evidence

Run python -m unittest tests.test_steering tests.test_controller on a trusted checkout.
Local tests cover the pause, clarification, feedback, format, stop, failure,
cancellation, injection, replay and budget paths. The [hosted trial](https://github.com/bmantoni/autonomous-engineering/actions/runs/49250429506) resolved both preferences in one reply. Separate clarification replies were tested locally.
