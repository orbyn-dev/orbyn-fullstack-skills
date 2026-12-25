# Audit an existing test suite

Use when asked to review, prune or speed up tests that already exist, or when a suite
grew through generated tests. For the next regression, use the method in
[SKILL.md](../SKILL.md). Audit first and change nothing: the output is a list, and
deleting or rewriting is a separate step the person approves. Respect test exclusions
and run only the project's own test command.

## Baseline flakes and protect proven catchers

Measure the suite before touching it, and lock in the tests that actually catch breaks:

- **Baseline first:** Record total local test time, CI required-check wall time, and flaky
  failure rate. Run the full suite repeatedly (e.g., 10× where runtime permits, or
  record the smaller repeatable count when full runs are expensive) to surface
  intermittent flakes before pruning.
- **Protect proven catchers:** Mine the last 30 days of real PR CI failures and local
  development failures to find tests that caught real regressions or mistakes. Mark
  those as protected **good tests** before sorting the rest into `keep`, `trim`, or
  `delete` (using bounded read-only scouts or workers within harness limits).

## Ask what mistake each test would catch

For every test or group, name the wrong behavior that would make it fail. If there is
none, it is a candidate. Use the [two edits](test-strategy.md#judge-a-test-by-two-edits):
break the behavior and see whether it fails, change the internals and see whether it
survives.

## Six weak patterns

| Pattern | The tell | Fix |
| --- | --- | --- |
| Tautological | The expected value comes from the same helper, constant or path the code under test uses, exercises mock fixtures only against mock helpers without importing production code, mirrors source via `include_str!` / docstrings, or pins prompt-prose substrings | Take it from the requirement or a worked example (for agent prompts, test tool schemas/effects or evaluate whole agent outcomes); delete if nothing independent exists |
| Empty setup | A boundary test where nothing exists to cross the boundary, such as an empty list for "only my data" | Create an allowed item and a forbidden one; assert both outcomes |
| Fake unlike the real thing | The mock or fake behaves differently from the real dependency, such as an HTTP error status that makes a fake reject when the real client resolves | Make it return what the real one returns, or check it once against the real one |
| Structure-sensitive | Asserts class names, call order, private calls or internal counts, so a same-behavior refactor breaks it | Assert the behavior the requirement states, or delete |
| Raw stylesheet / source regex | Uses `readFileSync` / `include_str!` to match `.css` or source files by regex for layout, responsive reflow, or motion behavior | Keep only token/contrast guardrails; move layout, viewport, and motion assertions to rendered component or browser tests before deleting |
| Broad error | Any error satisfies it, including a setup failure | Name the type, code or message that is the contract, and confirm setup reaches the behavior |

Also flag these junk-test tells:

- **Repeats the type checker:** asserts properties the compiler or static type system already guarantees.
- **Tests the framework, not our code:** verifies third-party library or framework defaults without exercising project logic.
- **Guards a deleted feature:** asserts that an already-removed feature or dead flag stays absent after the migration is complete.

Tighten before deleting: a weak test over a real risk is worth more fixed than removed.

## Move behaviour to the edge, then cut

Once the person approves the audit list, work through it. Most generated suites are
unit tests of helpers. For each group, name the behaviour it
protects and check whether a [golden case](golden-cases.md) at the program's edge covers
it. If coverage is incomplete, extend the closest case or add one for an
independent failure. Verify it catches the break before removing redundant tests.
Keep a unit test only when it meets the three conditions in [SKILL.md](../SKILL.md#choose-the-test-black-box-first). Never leave a behaviour
uncovered between steps. Preserve all required checks.

- Where the runner compiles and links each top-level integration file separately
  (such as Cargo `tests/*.rs` → `tests/<domain>/main.rs`), merge small per-feature
  integration files into cohesive domain binaries while keeping test count identical.
- Deduplicate repeated test-server or client setup into one shared fixture helper per
  layer, and collapse N× repeated transport/adapter error suites (timeout, size cap,
  auth, redirect) into one parameterized contract matrix.
- **Ban mock soup with a lint ratchet + shared harnesses:** When tests duplicate
  hand-rolled setup/mock preambles across suites, extract a shared test harness
  and add a lint rule with a shrinking legacy allowlist that forbids new
  mock-sprawl (`vi.mock`/monkeypatch soup) while burning down legacy files one
  suite at a time.
- **Story testing over fragmented mocked units:** Replace dozens of tiny mock-heavy
  unit tests with one readable multi-step story test driving real wired services
  with a thin fake only at the outer boundary (transport, process, clock, or
  external API), then delete the legacy mock-soup tests that the story now covers.
- **Scheduled low-signal test sweeps:** Run a lightweight periodic (e.g. monthly)
  sweep to delete low-signal tests that duplicate story or edge coverage, assert
  implementation trivia, or outlived the migration they guarded.

## Keep by risk, not by count

Before judging tests, list the risks this suite must guard, using the project's own:
access across tenants or users, permissions, secrets in logs, money, external input,
recovery after a crash without repeating an effect. Preserve coverage for each
listed risk and recent regression found in Git. Consolidate only when the retained
case demonstrably catches each break. Justify deletions per group. Merge files
only where layer and fixtures match.

## Backfill tests from fix history

Old fixes show where the code broke before. Find them in Git history (`git log
--grep`, linked issues, reverts). To keep one as an eval case,
[harvest.py](../../orbyn-skill-creator/scripts/harvest.py) packages a known fix
commit that changed tests.

- Group fixes by independent failure. Reuse or extend edge cases before adding
  missing coverage. Check each regression against its broken parent and fix
  where practical, and record unavailable baselines.
- When the bug was one case of a rule, consider one property covering the rule.
- When the fixed code was replaced, test the behaviour on the replacement if it
  still applies. Skip only fixes whose behaviour no longer exists, and log why.

## Record what you give up

Keep a short ledger: group removed, why, the risk it touched, what still covers it and
what is now untested. Behavior outside the risk list that loses its test is a decision
to state, not a hidden loss. Measure before you cut: which tests take the time, and
which overlap. When claiming speed, deliver before/after test count, flake rate, required-check CI
wall time, and runner minutes, and credit the whole cleanup (deleting, merging,
rebalancing), not deletion alone. If deleting low-value tests did not measurably drop
CI wall time, diagnose what holds the critical path (slow straggler, setup overhead,
or serial step) and fix or report that bottleneck too.

## Worked example (synthetic)

A `listNotes('alice')` test starts with an empty store and expects `[]`. Returning every
note would pass it. Rewrite: create one note for Alice and one for Bob, and assert the
result is exactly Alice's. Ledger line: "notes isolation, rewritten, covers cross-user
access, still untested: ordering."

Before deleting a suspected tautology, break the behavior and verify the
suspect case still passes. For duplicates, verify the retained case fails on
each relevant break. Keep protected tests and preserve every listed risk.
