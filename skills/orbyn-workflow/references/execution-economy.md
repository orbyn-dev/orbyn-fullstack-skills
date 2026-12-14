# Execution economy

Use these rules on a long task or an autonomous window. They keep effort proportional
to the work; they never lower a required gate, a human approval or the evidence bar.

## Verify once at the head

Check the finished artifact against the task's completion criteria at the head that
will be delivered. Inspect the command, selected cases and result before reusing
a worker's evidence. A handoff alone does not justify repeating an expensive run.
Repeat when required (including independent verification), when the candidate,
inputs, environment or result changes, or when evidence is missing or incomplete.
During iteration, run affected checks and reserve broad optional runs for integration.

### Isolated-snapshot 2-tier verification

When verifying a busy worktree locally or offloading heavy builds/tests to a remote
build box while editing continues, snapshot the tree into a clean temp directory
(`mktemp -d` with a cleanup `trap`) before running checks so live edits never corrupt
an in-flight build. Split runs into a **fast per-slice loop** (format + lint +
targeted tests) and a **full milestone gate** (full workspace `--no-fail-fast` +
doc/integration tests).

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

Use the [task brief](task-record.md#task-brief) to size optional work. Skip or
combine playbook steps when no dependency, approval or required check needs them.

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
