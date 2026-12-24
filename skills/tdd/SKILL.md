---
name: tdd
description: "Design black-box tests at the program's edge by default, rare unit tests, failing-before regressions and verification of critical properties; use for test design, TDD, pruning suites, model checking and verification drift, with explicit evidence limits."
---

# TDD

Follow the consuming project's instructions and requested scope; use the
[portable defaults](../orbyn-workflow/references/project-policy.md) only where guidance is missing.

Respect tests excluded by the current user, session or consumer policy; this skill
grants no production or live-provider authority.

## Choose the test: black box first

Follow the repository's required checks and layer policy, including a configured
`verification.test_layer`. Never weaken a required check to reduce test count.

1. **Search before writing.** Name the observable failure and its owner. Inspect
   existing cases, fixtures and assertions across layers. Reuse a case that catches
   it, strengthen the closest one if incomplete, or add one only for a distinct
   uncovered failure. Choose the cheapest public boundary that sees the real effect
   (CLI, endpoint, job, screen or library API). Compare output, errors or persistent
   effects with an independent expectation. See [golden cases](references/golden-cases.md).
2. **A unit test only when all three hold:**
   - a silent break would be costly: money, deleting or moving files, secrets,
     permission checks, stored-data formats;
   - the behaviour cannot be reached or checked cheaply from the edge;
   - the logic has many edge cases (parsing, rounding, date math), where a table of
     inputs is clearer than many whole-program runs.

   Otherwise write no unit test.
3. **Never** test private helpers or internal call order, and never mock our own
   code. Fake only systems outside ours, such as a payment provider.

For agent outcomes use an [answer key](../orbyn-workflow/references/answer-key.md)
or eval. For prose, cosmetic edits or unchanged behavior, existing checks, a
visual comparison or a temporary probe may suffice. Record what ran, what it
showed and why zero new cases suffice. Disclose gaps and temporary evidence
separately from durable coverage. See [case counts](references/test-strategy.md#cover-each-behavior-once).

## Method

1. **Freeze the observed defect,** expected invariant and the smallest observable contract at a practical authorized test boundary. Use the [reproduction contract](../how/references/reproduction.md) for baseline, fixture and runner discovery.
2. **Select the regression** using the rules above. Exercise production behavior.
   Check that the case catches a real break and survives an internal refactor
   ([two edits](references/test-strategy.md#judge-a-test-by-two-edits)).
3. **Run it against the unchanged candidate first.** Confirm the intended test actually ran; zero selected tests, an unrelated setup error or a skipped mode is not regression proof. Check that it fails for the reported contract violation, not a missing dependency or broken fixture. Retain failing attempts. Report which red you saw: an assertion failing on the violation is the strongest; a compile error because the new field or route does not exist yet shows the test needs the change, not that its assertion catches the defect; a test that also passes against a no-op is a pin, not red evidence. A test that expects a 404 passes when the route itself is missing, so assert that the handler answered.
4. **Make the smallest coherent correction.** Rerun the same case, affected
   controls and relevant adjacent cases. Keep protected tests intact.
5. **Extend only for independent failures.** Check whether another mode can
   break while the first stays green. Separate sandbox and production queries
   can omit a field independently, so exercise both with a shared table.
   Two callers of the same corrected query need no duplicate field check.
   Preserve distinct high-stakes risks such as access bypass or lost money.
6. **Refactor after green.** Keep assertions stable across internal changes.

For a stale write, extend the existing API case to check both rejection and
unchanged persisted data. A response alone misses a write before the error.
Keep a current-version control to catch blanket rejection. A UI case earns
its place only for a separate interaction failure.

For any dedupe, retry, or rejection guard, pair the blocked or coalesced case
with a near-identical allowed control carrying the same payload (for instance,
a lost-reply retry saves one row while two intentional sends with identical text
save two) so a content-hash or blanket-drop shortcut fails immediately.

Decide separately which tests to keep and which checks to run on this change.
A shared date formatter may need one regression case. Run the existing report
and calendar checks that consume it. Inspect the affected narrow layout for
clipping. Add a browser case only if it protects a distinct interaction.

## When the ideal test is out of reach

- Baseline execution unavailable: record that limit. A passing new test without a demonstrated baseline failure is weaker regression evidence, so state that distinction and do not call it failing-before evidence.
- The practical test requires unrelated harness churn or unrealistic mocks: explain the limitation and use the closest authorized executable check: a targeted script, a reproduction command, browser automation, a snapshot comparison, a log assertion or a focused integration check. Keep it on the bug, without broad fixture churn.
- No production databases or unapproved live-provider calls. Production databases and paid providers require their own applicable authority. Read [development](../orbyn-workflow/references/project-policy.md#development-resources) for guarded database and package prerequisites.

## Read when needed

- A repair that retains a previously ignored value: the [propagated-value method](references/propagated-values.md).
- A critical invariant, event-order race, explicit formal verification request or stale verification model: [property verification](references/formal-verification.md) and its [drift review](references/verification-drift.md). Choose tools from the property and real code, agree the intent both ways, list what the proof trusts, plant a failing control per clause, and distinguish model results from implementation evidence. Skip the formal model for ordinary small UI edits.
- Code with no tests that is about to be rewritten or ported: record the original's behaviour as its characterization suite ([rewrite parity](../figure-it-out/references/rewrite-parity.md)).
- A request to review, prune or speed up an existing suite, or one grown by generated tests: [suite audit](references/suite-audit.md). It classifies weak tests, moves behaviour to black-box cases before deleting unit tests, keeps those tied to a named risk and records what is given up.
- Requested test design: [test strategy](references/test-strategy.md) to select the real boundary, fixtures, failure controls and execution scope. A plan can be the requested output; this skill does not turn every test request into mandatory production edits.
- Model-powered application quality: pair deterministic permission/state tests with [task evaluations](../orbyn-ai-application/references/evaluations.md). A correct schema or one expected answer is not a reliability estimate; preserve held-out cases, repeated-trial failures and critical slices. Ordinary deterministic changes do not require live model calls.
- Clocks, async cleanup, readiness, module identity or runner legs that can hide the assertion: [test reliability](references/test-reliability.md). Preserve actual production/fixture boundaries and first-attempt evidence.
- Adversarial edge-case design, property-based or metamorphic checks, bounded fuzzing, or scoped mutation testing on critical logic: [pressure testing](references/pressure-testing.md).
- Actual Expo/RN requested-screen, binary/device and native evidence: [mobile verification](references/mobile-verification.md). Deterministic fixtures and screenshots do not close missing platforms or paid-service cells.
