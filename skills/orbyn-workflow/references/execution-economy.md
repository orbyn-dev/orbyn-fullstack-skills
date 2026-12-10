# Execution economy

Use these rules on a long task or an autonomous window. They keep effort proportional
to the work; they never lower a required gate, a human approval or the evidence bar.

## Verify once at the head

Check the finished artifact against the task's completion criteria at the head that
will be delivered. A check that already passed at that head is evidence; do not run
it again. Re-run when the head, the environment or a result changes, or when the
earlier evidence does not cover the current case.

## Review at boundaries

Review finished work where a decision is made: before the PR, after a fix round and
before merge. Do not review every tool call or work-in-progress save. The independent
review, the [approval policy](approval-policy.md) and human-only paths are unchanged;
the final [diff review](../../interrogate/references/diff-review.md) still covers every
file in the diff.

## Report decisions, not reasoning

State the decision and the evidence behind it; omit the chain of thought, tool
narration and alternatives that were dropped. Keep any decision record the workflow
requires. The [short-by-default rules](../../unslop/references/short-by-default.md)
and [delivery](lead-contract.md#deliver) own the reporting shape and evidence list.

## Start from the goal

Work from the goal, the reasons behind it and the completion criteria. Treat a
playbook as the default order, not a fixed script: skip or merge a step when no
dependency or gate requires it. Keep the order where a later artifact, approval or
effect depends on an earlier step.

## Budget the context

Estimate the token budget before a long task. Before the limit, update the
[task record](task-record.md) so another context can continue, and continue through a
[permitted handoff](lead-contract.md#delegate-on-any-host) rather than truncating the
deliverable or dropping a required check.

## Pace the run

Use the run's wall-clock budget to size the work. Near the limit, stop starting new
slices, finish or checkpoint the current one and report what remains. Completion is
the requested endpoint, not the last tool call.

## Source

Operating rules supplied as a screenshot on 2026-12-10; no author or licence stated.
Reviewed for ideas only, with no text imported.
