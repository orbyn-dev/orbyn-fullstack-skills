# Optional task record

Routine work needs no separate log when the diff, PR and CI already explain the
result. The template supplies methods, helpers and synthetic examples; actual
task records belong to the consuming project and stay outside public skill sync.

The agent chooses the smallest useful record automatically when a long task,
consequential decision, owner transfer or context-loss risk needs continuation.
Do not make the human invoke logging, fill out a form or maintain another tracker.
Reuse the existing owning task document and project-approved artifact location.
Do not create a logging directory merely because these skills were installed.

## Task brief

Derive this from ordinary language. A one-line request can be its own brief.
For larger work, carry these facts into the existing plan or assignment.

- **Outcome** — what changes for whom, the requested artifact and delivery state.
- **Scope** — target, exclusions, constraints, permitted actions and decisions reserved for the user.
- **Proof** — observable acceptance criteria, required checks and evidence to return.
  For a numeric goal, fix the baseline, workload, units and quality floors before comparing.
  When using a [goal scorecard](../../orbyn-plan/references/goal-scorecard.md), link its current revision and affected rows. Carry forward measurement limits and guardrail results.
- **Execution** — any quality preference, autonomy and deadline. State what stops the
  assignment and what to return if it cannot succeed.

Choose implementation details inside those bounds. When challenged, check the premise.
Explain the evidence for a sound decision, investigate uncertainty or identify and
correct the specific mistake. A question about a choice alone does not change scope.
On long tasks, share concise progress at meaningful milestones or when risks change,
respecting the user's and host's update cadence.

### Quality and time

**Quick** takes the shortest reliable path. **Standard** balances investigation and
verification for the task's risk. **Thorough** examines alternatives, edge cases
and wider regressions. Default to standard. A quality preference changes optional
work only. It never selects a model, increases spending or waives required checks.

Apply [autonomy](../playbooks/autonomous-run.md) separately and only within granted
authority. Preserve an explicit deadline across workers and handoffs. Resolve
relative time once against the start and record the time zone. Reserve time for
verification and [checkpointing](execution-economy.md#pace-the-run). Finish early
when done. Never infer a deadline from “quick” or promise unattended execution
without host support.

### When a constraint binds

Try legitimate alternatives within scope and the [loop guard](lead-contract.md#loop-guard).
Keep the workload, tests, safety and maintainability intact. Never shrink a sample,
hide a failure or loosen a target to turn a miss into a pass.

- **Complete** requires evidence for the requested endpoint and every required criterion.
- **Partial** names verified progress, remaining criteria and the next action, such
  as when the time budget expires. Use `in_progress` in a structured handoff.
- **Blocked** identifies the incompatible constraints or unavailable dependency,
  attempts, observed result against the target and smallest decision or input needed.
  Include any useful verified progress.

A supported blocked report closes that worker's attempt. The lead checks the
evidence, pursues available alternatives and continues unaffected work before
escalating a genuine blocker. A partial result alone is no reason to stop early.

### Example requests

- “Quickly explain why the export is empty. Point to the failing condition. Read only.”
- “Fix duplicate receipts. Replaying the same event must produce one receipt.
  Preserve the public API and show the regression test.”
- “Investigate thoroughly. Reduce p95 from 400 ms to 200 ms on the same fixture.
  Keep response accuracy unchanged and report any measured shortfall.”
- “Work autonomously until 07:00 Melbourne time tomorrow on the listed fixes.
  Keep changes local. Preserve verified fixes as priorities change and report
  remaining work at the cutoff.”

## Checkpoint

A compact checkpoint usually needs only:

- Goal and exclusions.
- Current candidate and relevant dirty work.
- Last verified result, with evidence and any failed or unrun checks.
- Next unfinished action and owner.

Use the sections below only when they resolve a real review need. Select the
[versioned continuation record](handoffs.md) and its offline checker when another
tool or owner needs structured validation. JSON is optional, not a requirement
for every substantive task. Keep raw transcripts and debug output in an ignored,
project-owned location or approved CI artifacts; publish only deliberately
reviewed summaries. Follow the consumer's retention and contribution policy.

For example, a one-line typo correction needs its diff and normal delivery result,
not a new checkpoint file. A migration handed to another owner needs the current
candidate, last checked batch and next safe action in the existing task document;
choose JSON only if a recipient or helper needs to validate it.

## One task identity through closeout

For tracked work that may change hands, use the [linked issue handoff](issue-handoff.md)
on pickup, at checkpoints and before releasing ownership. Keep the planning branch,
issue summary and actual delivery state aligned within publication scope.

Keep the existing task/issue identity and add its PR alias when published; an
issue is not required for routine work. Reconcile independent source, verified
commit, pushed ref/head, PR and resource states using the [closeout method](../../orbyn-worktree/references/task-closeout.md#one-identity-independently-verified-states).
Private resource/recovery pointers stay in the approved local record, not a public
PR body. A meaningful terminal handoff also names what remains, why and its review
trigger; no second tracker or change to the optional JSON schema is required.

## Change map

| User trigger and result | Current owner/source | Contract to change | Affected callers |
| ----------------------- | -------------------- | ------------------ | ---------------- |
|                         |                      |                    |                  |

## Failure and recovery

| Failure or concurrent event | State retained | Recovery owner/action | Unresolved dependency |
| --------------------------- | -------------- | --------------------- | --------------------- |
|                             |                |                       |                       |

## Verification record

At a delivery transition, reconcile this existing record using
[publication guidance](contribution-publication.md#reconcile-the-existing-delivery-record).
Preserve historical results and replace stale current-state instructions; do not
create a second log simply because a PR was opened.


- Candidate checkout and revision (or exact dirty diff):
- Input/fixture and allowed scope:
- Observation and supporting command/artifact:
- Failed attempts and remaining unverified behavior:
- Actual delivery state:

## Continue the task

- Last completed unit and evidence:
- Next unfinished action:
- Decisions still needed:
- Owned files, running resources and other writers:
- Constraints/exclusions that still apply:

A planned check has no observed result. A source trace does not establish a live
provider, rendered UI or deployed state. Preserve earlier failed observations
when explaining a correction. Use a short paragraph instead of this template for
a small task with no meaningful handoff.

For retained previews or running resources, add only the useful path/URL, current
state, process/session ownership and cleanup/restart condition from
[artifact lifecycle](artifact-lifecycle.md). Preserve an existing record instead
of requiring another resource manifest for every task.

For multi-cause work, use [cause-to-work-item reconciliation](../../how/references/pipeline-diagnosis.md#cause-to-work-item-reconciliation): stable scoped identity, current remote readback, partial-write recovery and foreign claims. Routed remains unresolved; no automatic tracker writes or repeated routine approval stages.

For a durable prototype review, link the target-owned source/settings/review package,
actual submitted/saved revision and proposed design-document diff under the
[UI handoff](../../orbyn-ui-design/references/review-packages.md). Retain unresolved
questions, actual acceptance and changed-surface regression evidence separately;
no second feedback tracker or inferred approval from submission is required.
