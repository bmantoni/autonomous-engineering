# Development journal

## December 21, 2026 · A verified plan can still leave the user waiting

The owner wanted to choose a storyboard and images on a laptop and retrieve a finished video. [The trial](https://github.com/bmantoni/autonomous-engineering/issues/73) demonstrated planning, fresh workers, independent verification, guided retries and owner supervision. [Five verified milestones](https://github.com/bmantoni/thematic-evolution-ai-video-generator/pull/104) later, the application still had no command to perform that task.

We helped create the gap. We authorized offline implementation, accepted a plan built around components and deferred the connections between them. The tests supplied storage and a worker in one process. The real workflow had neither. A green result answered the test question accurately but left the product question unresolved. Each additional handoff also made it easier to forget why a decision mattered. On one retry a worker fixed a test fixture, only for another worker to repeat the mistake.

For the next project, ask what the user can do after the first milestone. Start with one small real input through the actual entry point. Implement the production connection where permitted, replace the costly dependency in tests, and identify the exact protected change or live approval still needed. Keep the owner in control of spending and merging. Prioritize risks that could actually lose work, disclose private data or incur cost. Defer speculative hardening until the ordinary path works.

Give each worker the end goal, the current gap and relevant prior decisions. Check the result from the user's perspective. State what works, how to try it, what is simulated and what still blocks use. Milestone counts alone cannot convey this.

We are ending this trial and finishing the product directly in Codex. [#118](https://github.com/bmantoni/autonomous-engineering/issues/118) carries the lessons into a fresh use case. It stays independent of the original application's design.

## December 21, 2026 · Carry the lesson beyond the retry

[One guided retry](https://github.com/bmantoni/thematic-evolution-ai-video-generator/actions/runs/50782251527) fixed a test fixture. A later milestone repeated the same mistake because only the immediate retry received the owner’s advice. The verified code alone did not explain why the owner had chosen that pattern.

For [#116](https://github.com/bmantoni/autonomous-engineering/issues/116), the controller reuses recorded advice from the same approved task and the implementation agent judges relevance. This avoids a project-specific rule or an extra model call. Local replay covers a guided retry, a fresh worker and a second retry with different advice. Hosted behavior requires adoption.

## December 21, 2026 · Explain rejected edits at the point of recovery

[An implementation attempt](https://github.com/bmantoni/thematic-evolution-ai-video-generator/actions/runs/50779315175) stopped on a synthetic credential. The owner saw only a generic warning. A guidance-only comment then went unanswered and the [complete retry](https://github.com/bmantoni/thematic-evolution-ai-video-generator/actions/runs/50780585814) conflicted with the same guidance.

[Issue #114](https://github.com/bmantoni/autonomous-engineering/issues/114) keeps detection strict and sends a fixed reason through GitHub step metadata. The owner can copy a complete retry or fix the proposal locally. An earlier copy of the same guidance adds no authority. Only a fresh retry on the current failed draft can resume work. Hosted confirmation awaits adoption.

## December 21, 2026 · Preserve verified drafts when main advances

[An adoption upgrade](https://github.com/bmantoni/thematic-evolution-ai-video-generator/pull/101) moved main while the final worker on [a draft](https://github.com/bmantoni/thematic-evolution-ai-video-generator/pull/100) was still running. Comparing commit IDs alone stopped publication. The owner returned the documentation through a zero-call milestone handoff.

[AE #112](https://github.com/bmantoni/autonomous-engineering/issues/112) separates the revision that produced evidence from the rules that make that evidence usable. Compare the policy and supporting files on forward changes, preserve the run revision in the receipt and keep migrations explicit when checks differ. The offline comparison accepted the actual upgrade commit pair. This does not establish merge compatibility or authorize operations.

## December 21, 2026 · Preserve working behavior and owner advice

In [the adopter trial](https://github.com/bmantoni/thematic-evolution-ai-video-generator/pull/100), a request to extend existing limits sounded like a new implementation. The owner had to ask what already existed and request another plan. The approval digest also survived handoff while the accompanying advice did not.

[AE #110](https://github.com/bmantoni/autonomous-engineering/issues/110) makes both planning prompts trace the existing implementation and explain the gap. Use the original authenticated comment so each worker gets the same preference without asking a planner to restate it. Interpretation can still cost one slot. Scope and spending remain controller decisions. The ongoing adopter task already had approval, so live evaluation belongs to a later task.

## December 20, 2026 · Make review optional in practice

[AE #108](https://github.com/bmantoni/autonomous-engineering/issues/108) followed a trial where each correction revealed another [predicted failure](https://github.com/bmantoni/thematic-evolution-ai-video-generator/pull/93#issuecomment-7894692660). A missing property was real. The predicted failure did not reproduce in either installed shell. We had also written a broader requirement than the owner needed. Each local handoff incurred a review call, even when the owner could verify the fix directly.

[PR #109](https://github.com/bmantoni/autonomous-engineering/pull/109) changes issue drafting, initial planning and replanning together. Ask what can fail in the actual setting. Review related issues together, separate optional checks from corrections and limit each requested loop to one pair. Owners can now return a local fix for verification alone. We retain independent verification and keep serious evidence visible. Future trials should measure unnecessary follow-ups and missed defects alongside cost.

## December 20, 2026 · Review the workflow the owner will use

[A review](https://github.com/bmantoni/thematic-evolution-ai-video-generator/pull/93#issuecomment-7893999776) emphasized two concurrent directory substitution scenarios. Both assumed a malicious process could modify a private working directory. Meanwhile a real run failed on a valid input and the documented example could not complete. Asking for every plausible hardening measure made the more consequential defects harder to see.

Start with the owner's acceptance criteria and ordinary use. Require evidence of a relevant trust boundary or regression before treating a concern as a defect. Keep unresolved material risks visible. Reconsidering a finding can mean explaining why the operating assumptions rule it out. The controller still checks the full prior list.

## December 20, 2026 · What should the owner do after the last worker?

[All five steps passed](https://github.com/bmantoni/thematic-evolution-ai-video-generator/pull/93#issuecomment-7893820800), yet the notice asked about a new plan. The meaningful next steps were source review and a real platform check. Both found problems that the hosted tests missed. The reviewer found two filesystem race risks. The native check rejected valid input and exposed errors in the documented test setup.

Use the worker's existing context to suggest one remaining check, and the controller's receipt to say exactly what passed. Keep the two visibly separate. A suggestion cannot prove the check ran or grant the next action. An approved prefix should instead identify what is waiting. The approach adds no inference call and preserves the existing operation prompts.

## December 20, 2026 · A successful recovery can still miss the notice

The [first dispatch](https://github.com/bmantoni/thematic-evolution-ai-video-generator/actions/runs/50672044365) recorded the interruption but returned success without posting. A [second dispatch](https://github.com/bmantoni/thematic-evolution-ai-video-generator/actions/runs/50672215743) restored the notice without another reservation. A test returning the previous PR head immediately after the branch update reproduced the symptom. The live response was not logged, so this is a likely explanation. Carry the confirmed commit into notification and verify the live branch still points there.

## December 20, 2026 · A rejected handoff left the owner guessing

[The fourth worker](https://github.com/bmantoni/thematic-evolution-ai-video-generator/actions/runs/50659875244) used its reservation. The scanner read a call returning a cleanup confirmation as a credential literal. The handoff stopped before verification, so the notifier had no receipt and the owner saw no next step. We reproduced the match and distinguished unquoted calls from literal values.

An owner should be able to supervise from GitHub alone. Reconcile the signed reservation against the live task, preserve verified work and report the failed phase without echoing candidate code. Separate recording failure from spending again. Simulated runs covered a late recovery, a duplicate notification and a fresh owner retry with guidance. Hosted cancellation can still interrupt the reporter itself, so owners also need a free way to restore a missing notice.

## December 20, 2026 · Checking the count in an owner approval

In a [live review](https://github.com/bmantoni/thematic-evolution-ai-video-generator/actions/runs/50658549582), the owner approved all five milestones and confirmed a recommended approach. AE asked for approval again. Replaying the text with a correct model decision still failed. The controller treated any number outside a prefix such as “first two” as a competing limit. The [shorter reply](https://github.com/bmantoni/thematic-evolution-ai-video-generator/actions/runs/50659875244) started execution on the same plan.

The proposal itself gives us the number to check. A plain counted approval can take the same path as “I approve the plan”. When a reply adds context, validate the model's proposed boundary against the stated total and the proposal. Keep other numbers visible so a second limit cannot silently disappear. The regression tests use simulated interpretations. The original run used the previous controller.

## December 17, 2026 · Building a package without deploying it

A build can produce a release candidate that deserves owner approval even when it uses no paid service. We added a local operation category with zero provider spend. The build and verifier run separately. A retained package is an output for review. Publishing it remains a separate decision.

In a disposable project the example built a ZIP from the reviewed README and revision. The verifier read a copy in a separate directory, checked both entries and reported the archive hash. An altered source file failed verification. The example passed the setup check without a provider account. The full local suite passed 282 tests with six skips plus eight separate spike cases. Hosted artifact transfer and retention remain untested. GitHub runner and storage usage can still carry charges.

## December 17, 2026 · Discovering project operations

The owner asked how AE could plan verification for a project without learning its domain. We put the operation's purpose, input contract, limits, gate and checks together in the adopting project. Both planners receive the declarations. The publisher checks references against the pinned revision. Naming an operation in a plan leaves execution behind the separate owner dispatch.

A sample catalog passed the read-only setup command with adapters deliberately written to fail if executed. Simulated planning and revision received the project declarations. Malformed policies stopped before the planning reservation. Unknown names, mismatched gates and missing citations failed validation. The full suite passed 277 tests with six skips and eight additional spike cases. These tests exercise the contract. Model selection quality and hosted delivery remain open.

## December 17, 2026 · Losing a response after dispatch

[Increment 7](https://github.com/bmantoni/autonomous-engineering/issues/72) separates the approval to build a feature from permission to use paid infrastructure. The project knows what a unit costs and how to verify the result. AE can bind the owner's decision to those limits and a particular reviewed revision without receiving a provider credential.

A simulated GitHub write succeeded just before its response disappeared. The runner received no work order. A later dispatch saw the existing claim and stopped. Two competing requests also yielded one work order. This trades automatic recovery for a chance to reconcile provider activity before paying twice. The same claim remains when verification fails after successful execution.

All 12 new checks passed offline. The local suite passed 272 tests with six skips and eight additional spike cases passed. We exercised the command interface with simulated GitHub responses. Hosted delivery, provider ceilings and real output verification require project integration and a separately authorized trial.

## December 15, 2026 · Planning beyond a single issue

[One hosted proposal](https://github.com/bmantoni/thematic-evolution-ai-video-generator/pull/40) decomposed five acceptance criteria into 15 milestones. The six-step interactive baseline grouped several checks together. The proposal made output provenance and dependency integrity explicit. We still needed a manual approval dispatch after label intake.

To remove that per-issue step, we added an optional allowance across owner-labeled issues. Per-issue locks cannot prevent two unrelated issues from using the last available slot. Simulated races for the initial branch and final slot each produced one successful reservation. A lost acknowledgment preserved the reservation. Live pool behavior and spending remain unverified.

## December 14, 2026 · Separating planning from execution

We preserved the [interactive six-milestone baseline](https://github.com/bmantoni/thematic-evolution-ai-video-generator/pull/34) before testing hosted decomposition. A fresh intake will exclude that branch from the planner input. The baseline verified offline processing only. Local planning tests cover validation and interruption. A live comparison remains pending.

These entries preserve the observations behind engineering decisions for future contributors and the separate blogging project. Dates use New York time. Each result applies to the linked trial.

## December 13, 2026

### A clean runner can continue from a verified value

The [first attempt](https://github.com/bmantoni/autonomous-engineering/actions/runs/49179484081) failed before inference because the pinned action already supplied a Git flag. After removing the duplicate, [two clean runners](https://github.com/bmantoni/autonomous-engineering/actions/runs/49179642988) generated and executed Python. The first doubled 18,936 to 37,872. The second squared that verified value to obtain 1,434,288,384. Independent assertions checked both results.

Only the number crossed the job boundary. Both optional network probes failed, so this established same-run handoff without establishing general network access or recovery after a run ended.

### The owner can walk away mid-conversation

A [start run](https://github.com/bmantoni/autonomous-engineering/actions/runs/49181003264) asked whether to double or square 37,872 on [PR #6](https://github.com/bmantoni/autonomous-engineering/pull/6). A [separate run](https://github.com/bmantoni/autonomous-engineering/actions/runs/49181056272) recovered the waiting state. Even an interruption between capturing the owner's reply and manually authorizing interpretation left enough information to [finish the square request](https://github.com/bmantoni/autonomous-engineering/actions/runs/49181373259).

With a [one-use grant](https://github.com/bmantoni/autonomous-engineering/actions/runs/49181761846), the owner's [“Double it”](https://github.com/bmantoni/autonomous-engineering/pull/6#issuecomment-7683078267) triggered [automatic continuation](https://github.com/bmantoni/autonomous-engineering/actions/runs/49182231043) to 75,744. The model interpreted the words and trusted code did the arithmetic. This early fixture used its own signed checkpoint.

### 1 · A readable tracker can be disposable

[PR #18](https://github.com/bmantoni/autonomous-engineering/pull/18) generalized the recovery idea. Local tests interrupted Markdown replacement, reopened the store from a fresh process and recovered the report from validated history. A competing writer lost the race without blocking an unrelated task. This gave reviewers a convenient view while leaving one authoritative record. Hosted coordination still needed separate tests.

### 2 · A GitHub permission failure became a recovery test

On [issue #20](https://github.com/bmantoni/autonomous-engineering/issues/20), GitHub accepted the initial branch commit but returned 403 when Actions tried to open a PR. After the owner enabled PR creation, [the retry](https://github.com/bmantoni/autonomous-engineering/actions/runs/49186312046/attempts/2) reused the branch and opened [draft #21](https://github.com/bmantoni/autonomous-engineering/pull/21). [Repeating the label](https://github.com/bmantoni/autonomous-engineering/actions/runs/49187275106) left one PR, three criteria and the same revision 2 head, `8cfe9a3`.

The useful recovery boundary was each externally visible write. Intake could reconcile a partially completed operation without spending a model call.

### 3 · Who decides whether generated code works?

After [hosted controls](https://github.com/bmantoni/autonomous-engineering/actions/runs/49189229907), [one invocation](https://github.com/bmantoni/autonomous-engineering/actions/runs/49189286561) proposed `autonomous/elapsed.py`. Twenty independent cases covered inputs including booleans, negative numbers and durations beyond 24 hours. The publisher committed the accepted result at `481f53d` on [draft #24](https://github.com/bmantoni/autonomous-engineering/pull/24).

The model could propose one file. Independent tests defined success and a separate job held publication rights. The checkpoint reached review readiness while the PR remained a draft. This policy covered one helper.

### 4 · A second milestone has to work with the first

The [initial run](https://github.com/bmantoni/autonomous-engineering/actions/runs/49193412599) failed during proxy startup. The model step was skipped. [PR #28](https://github.com/bmantoni/autonomous-engineering/pull/28) explicitly passed the named secret, added a presence check and confined recovery to the known interrupted head. That evidence justified a narrow recovery path without introducing automatic paid retries.

[Two fresh invocations](https://github.com/bmantoni/autonomous-engineering/actions/runs/49193787792) produced `counts.py` and `progress.py`. Six counting cases, seven percentage cases and six composition cases checked results such as `2/3 verified (66%)`. [Revision 15](https://github.com/bmantoni/autonomous-engineering/pull/26#issuecomment-7684903283) recorded the outcome. The composition cases tested the interface between independently generated changes. The plan itself was predefined.

## December 14, 2026

### 5 · One reply can settle two decisions

[The steering trial](https://github.com/bmantoni/autonomous-engineering/actions/runs/49249727819) allowed up to three interpretation calls over 24 hours. The owner [answered both preferences together](https://github.com/bmantoni/autonomous-engineering/pull/30#issuecomment-7693204725) with “Use markdown and include the issue link.” [One interpretation](https://github.com/bmantoni/autonomous-engineering/actions/runs/49250429506) supplied both choices. A fixed template produced [the review document](https://github.com/bmantoni/autonomous-engineering/blob/26075cbaad47b45640f54c90e43425d80ce07fa8/.autonomous/tasks/owner-bmantoni/repo-autonomous-engineering/issue-29/review.md) and the task stopped.

The grant was a ceiling. Once both decisions were known, there was no reason to ask again or use the remaining calls. Local tests exercised clarification. A live partial answer followed by a separate reply remains a useful experiment for the next integrated task.

### 6 · Reading the checkpoint can hide the defect being investigated

The ordinary store load repairs Markdown. Calling it from a validator would erase the stale report before comparing it. [Draft #33](https://github.com/bmantoni/autonomous-engineering/pull/33) adds a read-only inspection path. Local tests verified that stale, missing and invalid UTF-8 reports stay untouched. The [owner chose strict validation](https://github.com/bmantoni/autonomous-engineering/pull/33#issuecomment-7694058149), recorded by local Codex at revision 7. Status and history can still use valid JSON. After [preflight](https://github.com/bmantoni/autonomous-engineering/actions/runs/49257036740), [two hosted workers](https://github.com/bmantoni/autonomous-engineering/actions/runs/49257258896) implemented the views and strict validation against pinned tests. The second worker resumed from `fd20265` and passed the combined suite.

The CLI then inspected its own [checkpoint](https://github.com/bmantoni/autonomous-engineering/blob/f67cef7/.autonomous/tasks/owner-bmantoni/repo-autonomous-engineering/issue-15/progress.md). Revision 20 reported three verified milestones. Two involved generated code and the third recorded the decision and continuation evidence. Local Codex prepared the command entry point and tests and recorded the owner's reply. The hosted workflow verified that reply and executed the fixed plan.

#### Why one issue used two workers

**We’re using the framework to build itself.** We needed a way to inspect the checkpoints that let workers resume. We gave that work to the framework while we were still developing it. The first real task the finished CLI inspected was the task that built it.

**We’re building from individual workers up to overall planning.** We started by asking whether one worker could make a change that independent tests could verify. Then we tested whether a fresh worker could continue from that result. For issue #15, we supplied the milestone plan. A future planner will need to break down an arbitrary issue and revise the remaining work as evidence and owner decisions come in.

**We designed for milestone handoffs from the start.** Even the first arithmetic experiment passed a verified result to a clean runner. On issue #15, the first worker built status and history. The controller tested and committed that work. The second worker picked up the code, checkpoint and recorded owner decision, then built strict validation. Each worker had an engineering assignment. The owner’s reply shaped the work without requiring a worker dedicated to answering comments.

### 7 · A second repository has its own permission boundary

The [adopter trial](../REUSABLE.md#integration-evidence) exercised the same pinned controller under a different repository token. Both checkouts and the first checkpoint succeeded. Draft creation returned 403. After Codex opened the draft via the connector, the workflow attached the PR, updated the tracker and posted its progress link. A repeat left the head and comment unchanged. This demonstrated recovery without expanding permissions. A fully automatic first run still depends on the caller allowing Actions to open PRs.

### 8 · Reviewing a plan without starting a worker

The adopter's [planning trial](https://github.com/bmantoni/thematic-evolution-ai-video-generator/pull/43) showed where authorization lives. An environment variable was unavailable when GitHub evaluated the calling job. Moving the allowance to repository scope let the next label event reuse intake and reserve one slot before inference. Closing the draft left the reservation intact.

The real [deployment proposal](https://github.com/bmantoni/thematic-evolution-ai-video-generator/pull/40) made scope concrete. Its first three milestones cover local preparation. The fourth asks the owner about remote limits. We replayed revision 18 offline and compared all 15 milestones with the saved proposal. The review parser accepted scopes ending at one, two or three and rejected every longer scope. We left the live draft untouched. An approved plan still needs an independent execution policy and budget.

### 9 · An execution allowance can expire while a task remains open

A worker may lose its response after GitHub accepts the reservation. We simulated that interruption, then tried a second run for the same milestone. The ledger rejected it. Renewing the allowance also preserved the earlier claim. Keeping all execution reservations on one branch lets Git arbitrate competing writes across renewals. The tests exercised the controller locally without invoking a paid worker.

### 10 · The first task handoff after owner review

The [live owner decision](https://github.com/bmantoni/thematic-evolution-ai-video-generator/pull/40#issuecomment-7731398097) advanced the checkpoint to revision 19. It recorded approval through milestone three and left the task paused.

We exercised the worker against that exact Git snapshot offline. The controller assembled six text files and seed image metadata into a 47,168-byte serialized request with a simulated receipt. The fixture supplied GitHub identity and signature responses, the ledger and model output. The handoff remained UNVERIFIED. Separate tests revoked the comment and expired the deadline after reservation. Both stopped before inference and preserved the debit. The real draft and execution allowance were untouched.

### 11 · A worker report and a verification result have different jobs

In the offline fixture, a worker claimed success for a three-frame candidate. The trusted check expected four. The simulated writer kept the failure receipt and omitted the file. Substituting a different candidate after a passing check invalidated the evidence. Moving the task head before publication also stopped the ref update.

At adopter revision 19 the static inventory matched the input blob, processing code and output settings. Replacing the output setting in memory broke the match. We ran the trusted harness locally without importing project code. Docker was unavailable, so container isolation remains unverified on a real runner. The production entry point returned CHECK_ERROR in its absence. No project code or paid worker ran.

### 12 · Recovering a chain after a lost response

Two simulated workers ran in sequence. The first proposed a frame list. Independent checks verified it, and the writer committed the file, receipt, checkpoint and tracker together. The second worker read that file from the new commit. The controller stopped before a deployment milestone outside the approved scope.

The interruption tests exposed two different recovery decisions. When GitHub accepted publication but the runner lost the response, a fresh run skipped the verified step. When only the reservation survived, the controller stopped and preserved the consumed slot. Renewing the allowance could fund the next unclaimed step without erasing the earlier claim.

Offline replay of the adopter's revision 19 selected the static inventory check. GitHub responses, reservations and inference were simulated. No hosted chain has run yet.

### 13 · Owner feedback between verified milestones

The simulated PR paused before worker one and again after its verified handoff. A fresh owner reply resumed the approved sequence without changing its scope. The second worker read the first result, and the controller stopped before deployment. Removing the execution allowance still prevented a worker from starting after a clear resume.

Two competing replies initially exposed a recovery bug. The controller correctly refused to choose between them but also rejected a fresh question. The adapter now allows a new checkpoint and question while paused. An edited resume blocks continuation, and a lost interpretation response leaves its separate claim intact. Even a classifier returning a resume decision cannot release a worker. All comments and paid interpretation were simulated. The adopter still needs a hosted caller.

### 14 · One allowance across the task lifecycle

The owner wanted to manage the work through normal GitHub conversation. A separate grant for each ambiguous reply would have required knowing the reply ID or question before configuring a grant. The controller now reserves a shared slot only when an adapter needs inference. In the two-slot simulation, interpretation extracted a requirement to preserve FPS, then replanning used the remaining slot to propose a revision. With only one slot, the request stayed blocked without a replanning call.

The offline migration used the adopter's existing issue 42 reservation. Reusing its expiry retained one consumed slot. Competing planning and execution writers could not both take the last slot. No live variable or ledger changed during this test.

## 2026-12-15 · One dispatch, three workers

A run ID alone cannot distinguish several fresh jobs inside one owner dispatch. The local simulation used the approved revision 19, a simulated GitHub API, fixture answers and real offline checks. It recorded three separate debits and recovered revision 22 waiting for input before milestone four. The new tests reject gaps, mixed attempts and duplicate stages. Hosted Docker and live worker evidence remain outstanding.

### Keep project policy in the caller

Review of #59 exposed a test-specific assumption in the budget ledger and a worker
prompt that supplied the answer. The reusable adapter now reads a reviewed caller
policy. A second, synthetic repository exercised the same loader and preflight.
A replay with different valid worker parameters reached the same approval boundary.
This distinguishes deterministic acceptance checks from prescribing a fixture.

## 2026-12-15 · Planning after the last approved milestone

A resume command was ineligible after all approved work had passed. We added
a separate planning conversation for a clarification milestone. A replay of
revision 22 matched the tracker and three receipt digests. Simulated replies
preserved partial answers and stopped at the original execution boundary.
The live owner conversation remains a separate validation step.

### Publishing a question after a ref update

The first hosted dispatch committed the planning question at revision 23, then
the PR view failed the live head check. Wait only while the branch holds the new
commit and the PR still reports its parent. Revalidate the live draft before
posting. A manual dispatch can recover an unposted initial question with the
same signed configuration and deadline. A matching bot question, prior steering
reservation on that head or expired window prevents recovery.

The recovery run reached the comment API but GitHub returned 403 on the draft
with issues write and pull requests read. Match the working plan publisher
by granting pull requests write and reducing issues to read. The model job
keeps an empty permission set.

### Planning reply corrections

Issue #60 exposed a writer bug in the live trial. The interpreter returned four answers with a revision request. The writer discarded them. Keep intent separate from answers and preserve the original event when correcting history.

## Adopting the same workflows twice

The adopter already had the two upstream callers. Running the new installation check against its checkout proposed only .engineering/ae.json. The workflows on disk used Windows line endings, so the comparison normalizes CRLF before hashing. The installer leaves matching files alone.

A disposable Git repository installed the examples at 64fda88, upgraded to fb7552e, matched both files on the adopter's merged main branch, then rolled back to 64fda88. These are three local operations. No hosted workflows or paid planning jobs ran. Updating an adopter remains a reviewed PR. This tests the adoption boundary before we give the planner more repository context in #67.

## Finding the right excerpts for planning

An offline rehearsal of [adopter issue #69](https://github.com/bmantoni/thematic-evolution-ai-video-generator/issues/69) at adopter commit 735e721 exposed a ranking problem. Repeating the word tests in path names favored the test suite over the implementation. The first selection missed the main implementation completely. Reserving slots by file kind and using the most frequently mentioned filename from root guidance brought the entry point into the selection without adding a project-specific path to AE.

The resulting snapshot covered seven criteria and 12 excerpts in 39,818 ASCII characters. It included the entry point, release registry, client, worker, scheduling code, tests and project guidance. This experiment tested selection and payload limits only. No label was applied, no planning call was made and the quality of an actual model-generated plan remains unmeasured.

## Letting the planner investigate the project

The renderer miss exposed a more general problem with the first #67 design. A file ranking rule had to predict which references an engineer would follow before anyone read the code. We retired the selector. Codex now chooses its own search path from a read-only project. The controller owns the revision, spending reservation, file safety checks, evidence validation and review gate. Project instructions can shape a milestone without granting permission to execute it.

Starting at the project root gives Codex root guidance. Nested guidance needs an explicit search when a plan reaches into a subdirectory. We also found that filtering all hidden paths removed the adopter's engineering policy. The workspace now includes eligible .engineering and .github files and excludes project Codex configuration.

The offline rehearsal at 735e721 prepared 75 files for the seven criteria in issue #69. We independently verified four sample citations covering AGENTS.md, policy, implementation and scheduling tests. That establishes what the agent could inspect. Whether it follows the right references and applies the guardrails remains a live evaluation question.

## Separating implementation from publication

[Increment 3](https://github.com/bmantoni/autonomous-engineering/issues/68) raised a practical question. How can an implementation agent work across files without giving its shell permission to change everything it can inspect? We gave it the same read-only project view as the planner and asked for ordered, exact replacements. The controller reconstructs a candidate from the reviewed blobs on a separate runner. An ambiguous match stops the change. This lets the agent propose source and tests together and keeps write authority out of the model job.

A local fixture carried a signed-review simulation through budget reservation and a two-file diff. Git accepted the diff against the clean base. The test harness passed the change, failed the original code and rejected an empty suite. We also simulated a timeout and a lost response after reservation. A second run could not take another slot. Even a passing worker check leaves the proposal unverified because the agent can write the tests it runs.

The full local suite passed 213 tests with five skips, plus eight spike cases. Docker and symlink checks were unavailable. No hosted workflow, paid model call or live project change was attempted. The next increment needs to independently verify the candidate before publishing it.

## Independent verification before a task commit

[Increment 4](https://github.com/bmantoni/autonomous-engineering/issues/69) separates the worker's feedback loop from the decision to publish. An agent can change the code and its tests together. An owner-defined check from the dispatch revision gives the verifier an independent expectation. A fresh job reconstructs the reviewed files, applies the same edits and compares bounded output outside the container. The writer reconstructs the proposed files once more and compares digests before moving the task ref.

The offline simulation published both a source file and its test together on success. On a mismatch it kept the check name and failure category, marked the task blocked and withheld both files. Duplicate delivery, a stale ref immediately before the update and revoked approval all stopped publication. A worker blocker also prevented release even when the independent check passed.

An offline rehearsal against adopter commit 735e721 identified two Python method calls and a dummy test credential that tripped the full-tree scan. Narrow exceptions for committed references and dummy values allowed all 90 tracked files to be reconstructed. New edits still receive the stricter filter. The exercise tested tree reconstruction only. It did not run a adopter check or modify that repository.

The local suite passed 225 tests with six skips, plus eight spike cases. Fixed local programs exercised output comparison. Docker and OS symlink coverage remain outstanding. No live Actions job or paid call ran.

## Approval and continuation across fresh workers

[Increment 5](https://github.com/bmantoni/autonomous-engineering/issues/70) moves verified draft commits under the owner's plan approval. The standard review workflow creates a bounded serial matrix from the remaining approved prefix. Projects no longer need a separate job for each stage. Each fresh controller replays the branch history, checks prior receipts and resolves the latest accepted version of every changed file. It chooses the first eligible milestone independently of GitHub's matrix scheduling order.

Two simulated interruptions made the recovery rule concrete. When GitHub accepted the first commit and its acknowledgement was lost, a fresh run recovered that commit and started milestone two. When only the budget reservation survived, the next run refused a second debit. A signed receipt proves progress. A reservation alone means the attempt may already have cost money.

Two workers updated the same file in sequence and reached final review with two execution reservations. Tests also covered changed evidence, a missing prerequisite, revoked authorization, exhausted budget and failed verification. The local suite passed 235 tests with six Docker or symlink skips, plus eight separate spike cases. A disposable project upgraded and rolled back the standard pair from ad08f33. All worker jobs pinned the tested controller. This exercised workflow files and simulated GitHub state locally. No hosted run or paid invocation occurred.

## Owner replies as part of the checkpoint history

[Increment 6](https://github.com/bmantoni/autonomous-engineering/issues/71) started with the owner's question about typing a Git SHA to approve work. A bot prompt can identify the proposal revision. An unambiguous reply to that prompt can therefore carry the same approval as the precise command. The controller records the original reply digest and rechecks the live owner comment and draft before publication. A newer owner reply can interrupt an earlier worker even while the reply handler is still running.

The owner pointed out that AE already has an approved issue, a label and a budget. We let the model recognize approval and resume intent in ordinary language. The controller checks who spoke, which proposal they saw and how much work is eligible. Misinterpreting the owner's intent remains possible. Answer text and comment references survive across runs. A new proposal always needs a new decision. Once work is approved, a scope change blocks the task and preserves prior commits.

The offline simulation approved a plan in plain language, finished one milestone, paused on a later comment and continued with a fresh worker. Separate cases preserved partial answers, withheld authority from injected instructions and blocked a second debit after duplicate delivery. A complex reply used a steering slot and a replanning slot. With only one slot, the revision request remained recorded and blocked.

On a public repository the issue author and the person applying the label can be different people. We found that the original intake checked only the latter. The standard workflows now require the owner to open the issue, trigger intake and post actionable replies. A simulated visitor reply left the ledger untouched. Simulated approval, one worker, a pause, a nuanced resume and a second worker used four slots in total.

The local suite passed 260 tests with six Docker or symlink skips, plus eight separate spike cases. A disposable project upgraded and rolled back both standard callers from 394233d. The pinned controller and workflow versions matched. No hosted jobs or paid model calls ran. Live comment delivery, model interpretation quality and hosted job permissions remain to be tested.

## 2026-12-18 | First adoption trial with live steering

A label triggered a complete plan. The agent asked the owner to confirm the trigger and who implements approved changes. The read-only checkout lacked controller context. Both planning passes now describe verified intake and the division of responsibility, while prerequisite checks still require repository evidence.

A numbered reply reserved a slot before interpretation discovered a missing credential. Planning had passed its own check. We aligned named secret forwarding and added a dedicated steering check before reservation. The first recovery prototype parsed a numbered list. That overfit one conversation. We removed the shortcut and now send prose and lists through the same interpreter. Replay tests cover partial answers in a different order and reject stale consent. The original reservation stays in the ledger. Hosted verification is pending.

## 2026-12-18 | A detailed design reply exceeded the review limit

A 2,264-character reply failed before inference. The generic error grouped excessive length with duplicate comments and the old recovery path required a reservation that never existed. Review now explains the 10,000-character limit on the draft without copying user text. Offline tests preserved the real comment through simulated inference and exercised Unicode at the boundary. The owner can dispatch a single interpretation for the unchanged reply without reposting it or authorizing execution.

## 2026-12-18 | Revisiting the plan after an answer

Our first real dialogue exposed a limitation of a fixed queue. The owner asked for estimates and the next prompt asked the owner to provide them. We now let the planner use prior answers and repository evidence to recommend defaults, identify missing material and distinguish current decisions from later checkpoints. A planning-only dispatch also handles answers already recovered from an interrupted review. Tests cover partial replies, deferral, changes to the conversation, duplicate dispatch and fresh approval.

### 2026-12-18 · Separate a worker decision from test results

The second worker deferred a routine design choice even though every configured check passed. A single failure message hid that distinction. We now record the explanation alongside the independent results and preserve the signed failed attempt during owner-directed recovery. We also found that a passing suite can miss generated tests when discovery and editable filenames diverge. Project checks can now discover tests from the approved paths and use pinned dependencies.

### 2026-12-18 · Test environment parity

A conditional integration test exposed a gap between local tooling and the independent verifier. A nonzero exit alone could not distinguish an unavailable prerequisite from an assertion failure. The project now owns its test dependencies and environment description. AE enforces a bounded resource profile and reports test identifiers without copying exception text into the draft discussion.

### 2026-12-18 · Ask about the decision that comes next

After the first five milestones passed, the bot asked for a new plan even though the reviewed plan already identified an operation. The notification now presents that decision and its limits directly. We kept scope agreement in the PR separate from the exact execution approval so the reviewer can discuss the operation before merging any code.

### 2026-12-19 · Integration review before merge

A passing milestone suite missed a renderer import absent from its deployment image and a project operation pinned to a controller that could not replay the current history. The independent reviewer now sees the whole change and the current integration environment. The pre-merge runner keeps candidate code offline and separates the main-owned adapter, verification and receipt. Local fixtures exercised stale revisions and duplicate authorization. Hosted review and candidate execution still require separate owner dispatches.

### 2026-12-19 · Closing the review loop

The first live review found three integration and validation gaps after automated checks passed. The controller could retry a failed milestone but could not correct verified work. We added a single owner-requested correction across approved files, with separate evidence to keep the next operation pending. Local tests cover publication, failure, replay and rejected review sources. Live correction remains to be tested.

### 2026-12-19 · Automatic correction trial

The first independently verified repair passed all checks, yet a fresh review identified additional edge cases. We added a two-pass limit and an in-scope severity threshold to avoid unbounded paid iterations. Offline fixtures exercised two corrections and reviews under one run, earlier stops, changed authorization and replay. Live outcomes belong in the trial record.

### 2026-12-19 · Recovery after a failed second pass

The worker proposed launching an executable under temporary storage. The offline verifier prohibits that. The old receipt identified the new test but did not establish the exception. We kept the restriction, explained it to workers and added optional exception categories and test line numbers. A local replay of the failed draft recovered the original review and preserved the completed milestone boundary.

The recovery trial reached the model provider and stopped on a quota error before any edits. The shared ledger correctly counted the reservation, leaving the draft unchanged. An explicit owner request naming the failed run can now distinguish an interrupted recovery from an accidental duplicate.

### December 19, 2026 - Knowing when to stop reviewing

The trial revealed that starting each review from scratch can turn cleanup into an open-ended task. Each follow-up now accounts for previous findings and explicitly identifies new ones. If the serious issues persist without progress, ownership returns to the maintainer. An owner can decide to carry known risk forward without declaring it resolved.

A local trial reconstructed 15 edits in seven files from a separate fix commit against the real draft. Simulated publication and replay covered an altered import, a protected edit, repeated findings and a fresh owner decision. Hosted adoption, Docker execution and live review are still pending.

### 2026-12-19 · Three owner handoffs and a verified operation before merge

In [the adoption trial](https://github.com/bmantoni/autonomous-engineering/issues/73), the owner used Codex locally to prepare three separate child commits. Each time, AE reconstructed the changes from the selected commit, verified them on Linux, and published a signed correction to the existing draft. The implementation action was skipped on all three runs. Each successful handoff used one independent review call. The budget window changed between the first and second handoffs, leaving 48 of 50 calls in the new window after the third.

| Handoff | Independent review outcome |
| --- | --- |
| [First](https://github.com/bmantoni/thematic-evolution-ai-video-generator/actions/runs/50487655496) | Four of five findings resolved. A boundary case remained and the correction introduced a compatibility regression. |
| [Second](https://github.com/bmantoni/thematic-evolution-ai-video-generator/actions/runs/50490708129) | Both prior findings resolved. One new minor finding. |
| [Third](https://github.com/bmantoni/thematic-evolution-ai-video-generator/actions/runs/50491840087) | [The reviewer](https://github.com/bmantoni/thematic-evolution-ai-video-generator/pull/72#issuecomment-7867821931) confirmed the fix and reported no further findings through milestone 5. |

The distinction between a recurring issue and a regression mattered. Following earlier findings alone would have missed the regression. The cumulative integration check caught it. Each pass stopped for an owner decision. No override was needed.

For milestone 6 the [preview](https://github.com/bmantoni/thematic-evolution-ai-video-generator/actions/runs/50492661739) bound draft f031a4a and main 0fe3d6e to a single local operation with no private inputs, a 120-second limit and zero provider cost. The [approved run](https://github.com/bmantoni/thematic-evolution-ai-video-generator/actions/runs/50492812987) ran the draft in an offline container. A separate job verified the report. The controller recorded VERIFIED on the operation branch while the draft remained open. This demonstrated pre-merge operation execution and artifact verification. Provider deployment and private workloads remain separate decisions.

## 2026-12-19 · Recovering a plan after validation fails

A planner produced four milestones, but one verification description used 303 characters against a 300-character limit. The public failure concealed the cause. Replaying the response locally isolated the field. A small tolerance now keeps all 303 characters. The controller reports excessive lengths without echoing rejected text.

Recovery retains the failed checkpoint and original reservation. The owner's supplied proposal still faces the normal evidence and authorization checks. Offline tests exercise stale heads, wrong runs, unsupported citations and subsequent review replay.

## 2026-12-19 · Separating plan review from execution details

A four-step proposal produced fourteen briefing entries. The progress table repeated the checks, risks, files and permissions inside every title. We moved that detail behind disclosures and gave both planning prompts the same guidance on everyday language and decisions.

Replaying the existing draft locally reproduced the previous report exactly and preserved all four verification descriptions in the compact layout. The preview uses hand-written summaries to exercise presentation without another model call. A future fresh plan will show how well the revised prompt works.

## 2026-12-20 - Adopting AE in its own repository

Using the framework checkout as both installer and target would bypass a real installation constraint. A separate local source clone at 380d445 prepared the same two callers and version record that another project receives. The first check identified a fresh install, the next verified the installed files and an immediate upgrade made no changes. Removing the older intake listener avoids duplicate handling of the same label. Hosted delivery and project-specific verification remain separate checks.

## 2026-12-20 · Letting a worker discover files

An integration trial exposed two separate sources of friction. Predicting every file during planning constrained workers, while one project also used its writable list to select tests. Broadening edit access without reviewing the test harness could change test coverage.

Protected mode lets the controller enforce exclusions and verify the files actually changed. A simulated worker edited a fixture and added a test outside the suggested paths, then the next worker recovered the verified result. Separate tests rejected a changed exclusion list before budget reservation and preserved older approvals. Existing projects opt in through a reviewed policy change.

## 2026-12-20 · Handing back a failed step

A local fix passed offline tests while the draft remained blocked. A normal retry would discard that work. The existing review handoff could import a fix only after all milestones finished. We extended that mechanism to one failed milestone, retaining the original approval and preserving the failed verification receipt. A simulation rejected an extra file and exercised manual import followed by normal execution.

## 2026-12-20 · Where to give the agent room

The [adoption trial](https://github.com/bmantoni/autonomous-engineering/issues/73) exposed a supervision gap. The latest draft had verified all four steps, yet the overall project had finished only eight of sixteen. Each report was accurate. A returning owner still had to reconstruct the plan across issues. We restored a single parent roadmap and linked the individual tasks. Keeping that roadmap current across tasks remains a human responsibility.

An [independent review](https://github.com/bmantoni/thematic-evolution-ai-video-generator/pull/88#issuecomment-7885481155) also found a case the passing tests missed. Two stored records could agree after an entire record was substituted. We required an independent identifier, added regression coverage and included a portability fix in the same local handoff. [Verification and follow-up review](https://github.com/bmantoni/thematic-evolution-ai-video-generator/actions/runs/50616943861) passed. The initial and follow-up reviews used two model slots in total. Importing the local correction used none. The owner then authorized the merge.

The lesson for future changes is to put each control where it can answer a specific question. A path rule constrains edits. Tests check known behavior. An independent reviewer can question an assumption shared by the implementation and its tests. A bounded handoff lets the owner resolve the issue without paying for repeated attempts. We captured these decisions in the [design guide](README.md) so future contributors can evaluate new restrictions against real failures.


## 2026-12-20 - Retiring the first hosted experiments

The first worker and steering trials used fixed task branches and owner prompts. Two obsolete comment listeners still created skipped runs on unrelated conversations. We retired seven workflow definitions after checking callers and closed trial PRs. The collector and checkpoint tests read two of those definitions as code, so we kept their exact versions as [test fixtures](../tests/README.md). The [trial archive](trials/README.md) links to the remaining source at a fixed revision. Retiring an entry point can preserve its regression coverage without keeping its live trigger.


## 2026-12-20 - Running our own checks as an adopter

[Two hosted intake runs](https://github.com/bmantoni/autonomous-engineering/issues/101) produced one draft, one progress comment and the same checkpoint. Both skipped planning. Preparing for implementation exposed three problems that passing local tests did not reveal.

The verifier scans every tracked blob. It read a following YAML field as a credential value in seven workflow declarations, and two tests contained synthetic assignments. We kept the detector intact, used equivalent inline declarations and built the test inputs at runtime. The parsed workflow documents matched their originals.

The local staged checker assumed every script used an editable list. It now supplies the same policy variable as hosted verification. The offline runner also lacks Git history and nested Docker. We isolated those host-dependent tests by exact ID so new portable tests remain discoverable. A Windows rehearsal passed both checks. A live Linux run is still needed to verify the container build and resource limits.
