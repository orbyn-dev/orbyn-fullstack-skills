# Ambition sweep

For a leap, not a tidy-up: "make it 100x faster", "delete half the code", "turn
every old bug into a test", "prove the hidden rules". Do not shrink them to a
safe-sounding subset.

Use it when the user wants a big result and tests can run after every change.
Skip it when there is no runnable suite yet (build one first with
[tdd](../../tdd/SKILL.md)) or the task is a one-line fix.

## Who does what

The agent runs the steps in order and shows numbers. The user picks the repo and
stops anything that cannot be undone. Under the parent [workflow](../SKILL.md),
the lead owns the order and the scorecard; a child completes its slice directly.

## Order, and why

The safety net comes first. Deleting and speeding up are only safe when a failure
shows up at once.

1. **Safety net.**
   - Turn past fixes into tests: find fix commits in Git history, then
     [backfill tests from fix history](../../tdd/references/suite-audit.md#backfill-tests-from-fix-history).
   - List the implicit invariants: rules the code relies on but nothing states.
     Prove or break each one per [formal verification](../../tdd/references/formal-verification.md).
     Every counterexample becomes a test.
2. **Delete in small batches.**
   - Rank by size times how rarely the code is used. Start from the
     [structure audit](../../architect/references/folder-refactor.md#find-what-to-fix-first)
     for sizes and hotspots.
   - Usage evidence comes from the compiler or a dead-export tool, coverage, and
     runtime logs or telemetry. Text search is not evidence.
   - Follow [delete dead code](../../language-best-practices/references/code-quality.md#delete-dead-code).
     Run the full suite after each batch. One revertable commit per batch.
     Keep public APIs.
3. **Speed.** Measure the 3 slowest real workflows, not microbenchmarks. Fix the
   biggest cost first per [performance](perf-issue.md#where-big-wins-live), watch
   [memory](perf-issue.md#memory), and add a [budget test](perf-issue.md#budget-tests)
   for each win. Measure again.
4. **Scorecard.** Tests added. Invariants proved or broken. Lines deleted.
   Before and after timings. What was not reached, and why.

On a large change, track every batch or file to its end state with
[figure-it-out](../../figure-it-out/SKILL.md).

## Working rule

Keep the user's ambition. When a target cannot be met, report the measured limit
instead of delivering a smaller goal in silence. Example: "the database round trip
is 80% of p99; 100x needs a cache or a schema change." Never claim a multiplier you
did not measure; [explain the number](../references/principles/explain-the-number.md)
behind every figure.

## Read-only codebase slop audit

When asked for a full-repo slop audit, inspect every source and test file in
scope in full (**no sampling**, respecting harness child limits and host RAM and
CPU) against a concrete LLM-slop catalog:

- tests that cannot fail,
- pass-through no-op wrappers,
- comments that restate the adjacent code,
- unneeded "legacy" shims,
- defensive handlers for impossible states,
- triplicated logic.

1. **Defender ("prove it's needed") pass:** hand every flagged candidate to a
   second read-only reviewer whose job is to prove the code *is* needed—checking
   config files, entry points, build and release scripts, dynamic loading or
   reflection, and external consumers, forks or installers rather than static
   imports alone.
2. **Deduplicated report first (zero edits):** merge overlapping findings so
   every removable line is counted **once**, make **no code edits** during the
   audit phase, and deliver a report grouped by slop category with exact file
   locations, deduplicated removable line counts, risk tier per group and any
   **real bugs** uncovered along the way for owner sign-off before cleanup PRs
   begin.

## Boundaries

The usual authority rules hold. Deleting public API, dropping data or any step
that cannot be undone waits for the user. A batch that breaks a test is reverted,
not patched around. Never weaken a test to get green.
