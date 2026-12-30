# Select tests from the changed contract

Use for requested test design, a regression or a verification plan. Read current
source, fixtures, runners and user exclusions before selecting a boundary. A plan
or this skill does not grant execution authority. Use an existing practical
harness rather than installing a new framework by default.

## Put the observation at its owner

| Changed contract                          | Useful boundary                                                   | What it cannot establish alone              |
| ----------------------------------------- | ----------------------------------------------------------------- | ------------------------------------------- |
| Pure transformation or lifecycle decision | Public transformation or lifecycle API with valid and invalid inputs | Serialization, database or UI behavior      |
| External/persisted input                  | Real parser/schema and error result                               | Current authorization at an effect          |
| Transaction, lock or stale write          | Actual supported engine in disposable scope                       | Released writer state or production cutover |
| External protocol adapter                 | Controlled protocol endpoint and bounded failure trace            | Live provider acceptance or account access  |
| User recovery flow                        | Changed interaction and relevant renderer/platform                | Other clients or installed-native behavior  |
| Small document/skill edit                 | Links, metadata, source integrity and relevant helpers            | Live agent improvement or product runtime   |

Assert the invariant: rejected writes preserve stored data, cancellation releases
owned resources, or retries retain one logical operation identity. A helper-call
count or error-string snapshot can pass while the real contract still fails.
Keep ordinary legitimate controls so an overbroad rejection cannot look correct.

## Judge a test by two edits

A test is a claim about what the code does for its users: return values, errors, state they can read back, and effects on outside systems (a request sent, a row written). Private helpers, internal call order and which collaborator did the work are implementation. Imagine two edits:

- **Break the behavior** (wrong value, skipped effect, effect done twice). If the test still passes, it proves nothing. Usual causes: an assertion looser than the contract, an expected value computed by the code under test, a restated constant that never runs the code that reads it, data the test built itself.
- **Change the internals** with every observable result unchanged. If the test fails, it is pinned to the implementation and will need rewriting at each refactor while catching no bug.

Keep a test that fails on the first edit and survives the second; rewrite or delete the rest. Drive the real interface with a concrete input and take the expected value from the requirement. The contract decides, not the assertion's shape: "an empty cart never charges" is behavior when the payment client sees no call, paired with a case where the charge happens so the test shows it can see a call. The payload a mocked external service receives is behavior; a call to an internal helper is not. Assert the error type callers branch on, not wording nobody reads. A bare "throws" check also passes when setup breaks and throws a `TypeError` before the behavior runs, so name the type or code and confirm setup reaches the behavior. An invariant such as a key present in two tables is behavior too.

## Justify the added coverage

Before expanding a test suite, name the useful missing contract or requested
coverage and compare the existing tests at the appropriate owner. Correctness of
a new assertion and usefulness of adding it are separate questions. A mutation
check can establish sensitivity to a particular defect; it does not establish
maintainer demand, a real missing boundary or the value of a new harness.

Choose the smallest maintainable fixture for that gap. Reassess setup, platform
requirements and ongoing upkeep if the fixture becomes larger than the behavior
it protects. A supported reproduced bug, an uncovered relevant invariant or a
maintainer-requested regression can justify coverage without a new approval ritual.
If the premise is already covered or intentional, report that evidence; a no-change
result is valid. Contribution value and delivery boundaries remain with
[contribution intake](../../orbyn-workflow/playbooks/contribution-intake.md#establish-value-separately-from-correctness).

## Observe the claim, not the record of it

A status table, a checklist row or a doc that says a feature works is a claim. So
is the configuration table that feeds a feature: a later override can change what
the running program reports. Before you confirm a capability, run the real program
at its edge and assert the value it reports, by exact field name and value. A loose
text or pattern match can also match a fixture key or another field, so the check
passes while the program returns the raw fixture. Write the record from that
observation. Synthetic example: a table lists two approval modes for an engine,
but a per-engine flag disables approvals, and the running service offers one mode.

A success message, a 200 response or a "saved" line is the program's
acknowledgement, not the effect. After a write, read the result back by another
path: a restart or reload, a fresh session, an API read or the store itself.
Synthetic examples: a sign-up form shows "You're on the list" but only updates page
state, so after a reload the list is empty; a CLI prints "saved" and the file is
unchanged. A screenshot is evidence only with the steps that produced it, run through
the real interface at the current revision; a screenshot of a state the interface
cannot reach is not evidence that a user can reach it.

## Run what exists before writing more

Before you brief or write a new test, search the end-to-end and integration
suites for the feature and run what you find. A record can say a test is missing
when one already passes; then fixing the record is the whole deliverable, and a
new test would be a duplicate. Write only the remaining gap. Before listing a
behavior as not covered, or adding a new behavior switch to a fake, read what the
code does at that boundary instead of assuming when it refuses or how it counts; the
existing fake may already reach the case.

## Give the app one verify command

When agents change an app whose behavior they cannot observe from a terminal and no
existing runner covers it, add a small project-owned command that wraps the project's
existing test runner and cases where they exist, rather than a parallel harness.
Agents, people and CI run it the same way. Grow it from the checks the project needs:
start and stop the app, a `doctor` check of prerequisites (runtime, database, ports,
and a browser or device if the app needs one), drive the actions under test, inspect
state (storage and logs, plus console or network where relevant), and `prove`, which
runs deterministic assertions. A failure names what failed, the steps that led there
and the revision it ran on, so the agent has less to guess. Prefer it to a written
list of manual checks where the check can be automated: a command that runs reports
the same precise failure every time, and running it in CI catches the failure even
when an agent skipped it locally. Keep what cannot be automated as a short,
labelled manual step, and keep model-judged checks separate from deterministic ones
([task evaluations](../../orbyn-ai-application/references/evaluations.md)). Run it
against a throwaway local or test instance, never production data
([seed state](#seed-state-no-route-can-create)); `doctor` reports whether a secret is
set, not its value, and `inspect` redacts tokens and personal data. Name the command
in the project's `AGENTS.md`. Synthetic example: `verify prove waitlist`
joins with a test email, reloads, reads the store and fails with "email not
persisted after reload (rev 3f2c1a9)".

## Seed state no route can create

When a test needs state the product has no route to create, use the service's own
storage, not a hand-made response. Point the service at a throwaway data directory,
never a shared or personal store. Start the service, stop it, write the records
through its storage layer, keeping them valid under the schema's rules, then
restart it and read them back through real routes. To test a damaged store, damage
the data file in that throwaway directory from outside, and say so in the test's
header. Mark seeded state as seeded in the PR, so nobody
reads it as a product path that works.

When the state can only come from a host application (a desktop shell, an editor, a
device), drive the service through the same interface that host uses: start it in the
mode where it talks to the host, for example over a pipe or socket, and write the
host's messages to it in the documented format. Compute expected values from what
the test sent; use the service's status or counter output only to read results back
or to wait for processing, and compare it with the test's own count.

## Find gaps with a measured coverage run

When the task is to raise coverage, measure before assigning work. Run the
project's runner with its coverage provider. Install that provider without
editing the manifest or lockfile where the package manager allows it (for npm,
`npm install --no-save`), at the version that matches the runner. Rank files by
uncovered lines, give each test-only task one file group in its own worktree,
and require each new test to assert an observable outcome. A coverage percentage
says which lines ran, not that anything was checked.

## Keep fakes faithful

A fake or mock is a claim about how its dependency behaves, and the test is only as
good as that claim. Check it against the real dependency for the behavior the test
relies on. Typical mismatches: an HTTP client that resolves with an error status (only
a network failure rejects), a store fake that ignores filters, a storage fake that
never fails, a payment fake that always succeeds, a tool list that ignores which server
was asked. Make the fake return what the real dependency returns, or check it once
against the real one (a recorded response, a contract test or a disposable instance),
and say when the real one was not run.

Synthetic example: a fake engine's tool list pins the filter that picks the right
server's entry, and a wrong entry is refused. That proves our filter. It does not show
that the shipped engine honours the server-name field in the request, so name that as
untested rather than closed.

### Check benchmark fixtures against the caller

Reuse the existing suite and trace the fixture through the current production
entrypoint. If a flat list became a page, assert that a realistic continuation
returns the expected records in order. An empty fallback can make both versions
look fast. Confirm the check catches the known faulty version and accepts the
fix. If the old path also passes, repair the scenario or narrow the claim.

## Do not couple a test to shared fixtures

A test that depends on the order, count or neighbours of shared fixture data fails when
someone adds a fixture, while the feature still works. Synthetic example: a keyboard
test hardcodes that Arrow Down from row B lands on row C; a new fixture adds a row
between them and the test fails. Derive the expectation from the drawn order or the
fixture itself, or use data the test builds.

A fixture's default output must pass the consumer's own validation, or every test
that uses it starts from an invalid state. To vary a case, copy the fixture and edit
the copy, or set per-test state; do not change a shared, pinned fixture file. A
fixture's cost is mostly the processes it starts: count them, and share one fixture
only across cases that do not change shared state.

Before a test against a real service, read the route's limits (body size, item count,
rate). When a case needs a response larger than the service accepts as a request,
make the test double or the service's fixture return it, instead of sending an
oversized request the service rejects before the code under test runs.

## Cover each behavior once

Find the existing case at the owning boundary before writing. Search other layers
too. Reuse it if it catches the failure, or extend its fixture, table or assertions
if it misses part of the outcome. Add a case only when you can name a plausible
failure that leaves the others green. Apply that question to each table row,
alternate mode and extra layer. A required check always stays.

When several people or agents contribute, review their proposed cases together
by outcome before assigning tests and again when combining changes. Ask which
defect would escape if each new assertion or case were dropped. If two authors
name the same failure at the same boundary, choose one owner and reuse the
stronger fixture. Fold missing assertions into it. Keep distinct denial,
ordering and recovery risks even when they share setup. A short explanation in
the existing review is enough.

For example, two screens use the same uploader. Both authors propose testing
that retry sends one file. Cover that once at the upload boundary. If one
screen can show success for a cancelled transfer after a late reply, keep
that screen's recovery case too. A nearby edit to the account menu can be
reviewed separately.

Optional planning prompts for **new durable cases** follow. These are neither
minimums nor caps. Stop when the risks are covered, even at zero. Keep going
when a distinct risk remains.

| Change | Usual starting point |
| --- | --- |
| Docs, cosmetic edit or behavior-preserving refactor | 0 |
| Bug fix | 1 |
| Small feature | 1–3 |
| API change | 1–4 |
| Complex change | 3–8 |
| Critical behavior | Driven by risk, including denial, recovery and irreversible effects |

For example, a CSV export refactor moves quoting into a shared formatter. The
existing CLI fixture already checks embedded quotes and commas. Run it and the
required checks. A temporary before/after file comparison can settle a parity
question without adding a snapshot. If embedded newlines actually split a row,
extend that fixture and show the broken output before the fix. Skip helper-call
assertions and a second copy through the UI.

Write the test at the repository's preferred layer: `verification.test_layer` from
`harness.py resolve` (unit, integration or end_to_end), or the layer its instructions
name. Use another layer only when the preferred one cannot observe the behavior (for
example a pure calculation under an end-to-end preference), and say why in one line.
With no preference, choose the cheapest public boundary that observes the behavior under the
[black-box and unit test rules](../SKILL.md#choose-the-test-black-box-first).

A reviewer flags a test that duplicates existing coverage or that repeats a case at a
second layer, and asks for it to be merged or removed. Fewer tests that each catch a
real defect beat a larger suite that costs every later change. For multi-step
workflows, prefer one readable story test driving real wired services with a thin
fake only at the outer edge over fragmented unit mocks (see [suite audit](suite-audit.md#move-behaviour-to-the-edge-then-cut)).

### Select a primary check for each journey failure

For a journey that crosses layers, work backward from what the user could
lose. Name the earliest public observation that distinguishes a broken
outcome from success. Identify the existing check that owns that assertion.
At each remaining boundary, ask what could still go wrong if that check passed.

For example, after a retry, a booking must appear once and the user must be
able to open it. An existing service check reads back the single stored booking.
A browser case can follow the confirmation link and check the resulting
booking identity. If the link points to another booking, the service check
stays green. Repeating the storage count in every screen would add no such
signal.

Keep the selection separate from the implementation diff. Running both checks
may be appropriate even when neither needs editing. Use a temporary probe if
the only question is whether an existing assertion sees the failure.

## Choose data and failures deliberately

Use representative boundary values, malformed input and one relevant interrupted
path. For concurrency, control the actual conflicting boundary with barriers or
engine conditions where practical. Arbitrary sleeps make timing assumptions;
a mocked private helper can miss the real interleaving.

Keep fixtures isolated by test/worker and register cleanup as resources become
owned. Partial setup failure needs cleanup too. Prefer deterministic clocks,
identifiers and disposable storage when the contract allows them. Do not reset a
shared user's database or delete evidence to make reruns convenient.

A negative test pins the specific cause: the error code, message or phase, not
"some failure"; prefer a stable code over message text where one exists. A "nothing happened" test also proves the action finished without
error, or it passes when the check itself crashed. Read the real error texts from
the source rather than guessing them, and run the strict version once: a wrong
guess fails at once, which shows the test checks what it claims.

Properties and fuzzing suit a stated invariant over many inputs. Pair an invariant
with known examples or an independent oracle: an identity implementation can pass
a round-trip test while doing no useful encoding. Bound runs, retain seeds and
minimized failures, and distinguish exploration from a proof of all inputs.

## Regression and scope

For a reported defect, preserve a failing-before observation at the chosen
boundary, make the correction, then check the same invariant and directly related
controls. If baseline execution is unavailable, say so. Test design may end with
a reviewable plan when execution is excluded.

Do not add tests that duplicate an implementation just to increase counts. Do
not broaden every change to every platform/suite. Use the CI owner's impact
selection for required checks and retain real evidence limits.

- **Test Keep Bar:** Proof is not automatically a permanent test. Delete
  temporary proof tests before committing unless **both** hold: (1) the test
  catches a realistic regression that types, schemas, lint, and existing tests
  miss, **and** (2) normal users would hit it and warrant a hotfix, or it
  guards a high-consequence area (security/permissions/secrets, data
  loss/corruption, stuck/lost runs, protocol correctness, migrations,
  git/worktree safety, or a documented perf budget).
- **Ephemeral repros (`Tests kept: none`):** When a narrow bug fix does not
  justify maintaining a permanent CI test, verify it with an ephemeral
  reproduction (red on `main` → green with the fix, or a before/after capture)
  and record `Tests kept: none` honestly in the PR verification section rather
  than padding the suite with brittle low-value tests.
- **Before/after E2E scenario proof:** For high-value user-flow bug fixes, run
  one real end-to-end scenario against both `base` (`main`) and `head` (the PR
  branch) and record the structured `base: FAIL -> head: PASS` outcome as
  concrete proof that the real user path was broken and is now fixed.

For [bulk pipeline failures](../../orbyn-ci-design/references/bulk-failures.md),
select regressions at confirmed causes with representative failing and passing
controls across material environment/instance variants. Shared symptoms do not
justify a test per log line or prove one fix covers every failure. Retain actual
selected counts and all attempts; fail/pass recovery is not a demonstrated repair.
Run affected checks after a correction and hand the complete candidate back to
the project's required broader gates. Do not drop tests or weaken assertions to
turn a large inventory green. Source/configuration repair, report-parser checks,
generated capacity records and real application test runs are different evidence.

[The retry example](../examples/retry-test-plan.md) provides a Python/worker
verification plan without pretending the plan has executed.

Reviewed 24 October 2026 using [Python unittest](https://docs.python.org/3/library/unittest.html),
[pytest cleanup guidance](https://docs.pytest.org/en/stable/how-to/fixtures.html#safe-teardowns)
and [Go fuzzing](https://go.dev/doc/tutorial/fuzz) as concrete framework examples.
This method does not require any of those tools in another stack.

A useful contract test should survive a behavior-preserving internal decomposition
while detecting a relevant broken behavior. Check both thought experiments; helper
call choreography can be sensitive yet brittle. A public discriminator/contract
change can legitimately require updated expectations. For terminal interaction,
select relevant prompt, resize and signal cases from the
[CLI contract](../../architect/references/cli-contract.md).

Use [test reliability](test-reliability.md) for clock propagation, cancellation
before teardown, semantic readiness, cold caches and actual selected runner legs.

For changed shared UI primitives, use the UI owner's [supported rendering contract](../../orbyn-ui-design/references/design-rules.md#shared-control-behavior-across-supported-renderings).
A component test for disabled/loading name, dialog IDs or event suppression does
not qualify actual polymorphic navigation, visible focus, screen-reader output or
native behavior. Check the affected seam, not every unchanged consuming page.

For submitted prototype feedback, use the UI owner's [review handoff](../../orbyn-ui-design/references/review-packages.md#agent-reconciliation-after-submission)
to map each affected page/component/control risk to focused behavior, accessibility
relationships and relevant pixel checks. Test rejected stale targets/lost feedback
and legitimate current actions; do not update visual baselines merely to hide a
difference. Browser pixels, accessibility-tree assertions, actual behavior and native
qualification remain distinct. No new global runner or full-app sweep is required.
