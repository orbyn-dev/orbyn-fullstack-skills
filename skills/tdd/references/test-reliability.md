# Reliable time, isolation and runner evidence

Use this method when a test's timing, readiness, cleanup, module identity or runner
coverage could hide the behavior being checked. Keep the project's actual test
framework and installed API versions; no Bun/Effect/Playwright mandate follows.

## Define the observation before running

Name the production module/candidate, actual effect and assertion, environment,
clock owner, isolated state and selected runner leg. First make a discriminating
bad control fail for the intended contract, then verify the legitimate case.
A failed setup, zero selected cases, a copied story or a skipped shard cannot
establish a production regression. Preserve first attempts as well as retries.

## Own time and asynchronous work

Record the actual tool-launched executable, not just the parent's PATH. A login
shell can choose a different interpreter. Do not compare timestamps from clocks
without a verified shared domain: older macOS Python monotonic clocks can have
per-process origins. For dependency order prefer a source-bound causal witness,
such as a cooperating locked journal ordinal plus actual tool completion events.
Wall-clock time can jump; diagnostic timestamps alone do not prove causality.

Pass the owning virtual clock and cancellation signal into the code doing the
work, including callbacks, workers and child processes where supported. Register
the waiter before advancing the clock. A frame budget controls rendering steps,
not wall timers, network readiness or the implementation's other clock. State
which live I/O remains uncontrolled; do not label that mixed boundary fully virtual.

Poll with an elapsed deadline and the complete semantic predicate. Include the
last observed state on failure. A timeout rejects an observation; it may leave
the body running. Cancel, await/join termination and close owned connections
before removing fixture files. Keep an uncooperative worker's resource and blocker
visible rather than delete its state while it can still write.

Pin the time zone where an assertion depends on it. A developer machine and CI
often differ (CI commonly runs in UTC), so a test of a local date or zone offset
can pass locally and fail there. In JavaScript, `-new Date().getTimezoneOffset()`
is `-0` in UTC and JSON writes `0`, which a strict deep-equality check rejects.
Derive the expected value the way the code does, and run the test under `TZ=UTC`
and one zone with a non-zero offset before calling it green.

Example: a delayed writer should check the injected abort signal before commit.
The timeout test aborts and joins it, then removes the directory and checks no late
file appears. The negative control omits signal propagation and must demonstrate
its late write. A longer sleep that occasionally masks it is not the correction.

### Ban slow and flaky test patterns via lint

Enforce deterministic, fast test suites with lint rules in test files that reject
real-time sleeps/waits (`setTimeout`, `sleep`, `delay`), polling loops (`while` or
`setInterval` wait loops), raw wall-clock reads (`Date.now()`, `new Date()`,
`performance.now()` without an injected virtual clock), frame waits
(`requestAnimationFrame` or arbitrary frame/timeout waits), and unreasoned `.skip`
or arbitrary per-test timeout bumps (`test.setTimeout` without a measured justification
or `-- reason`). Turning flake prevention into a millisecond static check catches
timing assumptions at edit time instead of relying on slow CI retries.

- **Quarantine tracking for skipped tests:** every `.skip` or quarantined test
  must carry a tracking issue and reason on the line above (for example,
  `// quarantine: #1234 <why>`), enforced by lint — never silent permanent skips.

## Isolate each attempt

Create mutable seed/builders per attempt and register mocks/routes before
navigation or action. Join previous work before the next attempt. Identify module
registries, import caches, process globals, mock lifetime and build output paths;
a separate test file or port alone does not isolate these. Do not reuse a cache
or output whose identity omits changed helpers, candidate or dependencies.
Never construct bare shared paths under the OS temp directory (`env::temp_dir()` or
`/tmp/<fixed>`); allocate a per-test RAII or scope-cleaned temp directory
(`TempDir`, `mkdtempSync` in `finally`) and join child work before teardown removes
it.

- **Disposable test resources:** acquire mounted UI, spies, timers, and temp
  fixtures with scoped disposal (`using` / `await using` / context managers /
  `defer`) in reverse order so failed waits still tear down cleanly, avoiding
  `beforeEach`/`afterEach` module-level mutable state.

A test that launches a copy of an installed app must not share its identity. A
single-instance lock, socket or registration keyed on the app identifier can hand
every launch to the installed app, so the copy exits 0 at once and every case
passes. Give test builds a throwaway identifier, and check the process you started
actually ran.

A cold dependency optimizer may reload a browser and erase in-memory seeds. Test
cold/warm paths and establish fixtures at the actual lifecycle boundary. Confirm
stories import the production module rather than a copied stand-in. Distinguish
an intentional source snapshot from the module the consuming application runs.

Test code that reads a process environment variable (a debug-only override, for
example) by passing the already-read value to an internal constructor or function
that takes it as a parameter. Where tests run as threads of one process, setting the
variable inside a test races with the tests running beside it.

When a change gates a debug-only hook behind an environment variable, give every
test that calls the hook the gate in the same change: set it in the test run's
environment before any test starts, or pass the already-read value as above. Search
the test code for the hook's name to find every caller, since a caller left out fails
only when its test runs. Keep the hook's name searchable, and list its callers in the
change description so a later rename or removal finds them.

## Run lifecycle cases in sequence

Window, process and device lifecycles can break between cases rather than inside
one. Run the same cases in a loop, then in reversed pairs (A then B, B then A), both
in automated suites and in a manual check of a native path. For example, a late
teardown event from one case, keyed on a handle or address the system reuses, can
close or hang the next case's window; a single case never shows it.

For a manual check of an app that launches a helper program, where no UI driver
exists, a stand-in can replace the helper: move the real one aside and put a small
script under its name. Keep the script outside version control, restore the real
helper even when the run fails, and record the command that reruns the check. This
is a manual check, not a committed test.

## Wait for meaning and drive the right input

Visibility, quiet frames and an HTTP response are partial signals. Establish
connection/event delivery, seeded content, final mount/focus, loaded font and
portal/transition geometry needed by the next action. Use native keyboard/pointer
input where the contract requires it; record terminal keyboard protocol, focus,
click history and platform. Synthetic DOM events are a different evidence surface.

Use strict mocked API routes: unexpected calls fail with the request identity;
mocked server events must actually connect before assertions. Service-worker
interception is not a deployed backend run. A race reachable by an ordinary user
needs a product guard where appropriate, not only a test sleep or retry. Respect
project rules against restarting an existing server or changing shared build state.

Terminal and long-running-process tests add three traps:

- **One session per test.** A shell or process thread reused across tests carries
  state; the second test's ready-wait can fail on what the first left behind.
- **Wait on a unique token, not a long line.** A terminal wraps long lines, so a
  wait on a full line can miss text that is present. Wait for a short unique marker
  that the typed command cannot echo, for example one the program builds at run
  time (`printf 'READY-%s\n' 42` prints `READY-42`, which the echoed input does not
  contain), or match output with the echo and wraps removed.
- **State a fixture's limits.** If a test double answers only some argument shapes,
  assert those shapes only, and say in the test header what it cannot cover.

## Prove the affected runner leg ran

Read the real task/project/test-file/shard matching and discover the intended case.
Retain exact command, source, selected counts, skip/fail/error status and relevant
artifacts for each attempt. Check changed helpers are registered as cache inputs.
An aggregate green CI result does not prove an omitted leg ran. A forced single
worker can hide concurrency; an accidental project/shard filter can silently omit
cases. State both changes rather than call them equivalent coverage.

Evidence is per commit. Run every changed or added test, and the suites it directly
affects, at the exact final commit before the PR, even when the tests were written
where they could not be run.

Test Windows path/signal/PTY contracts on their actual surface or report them open;
do not replace a semantic assertion with a timing-based platform skip. Preserve
first-failure traces, screenshots and timeout bodies when a retry passes.

When the local machine differs from CI (OS, runner image, container), rerun the
changed suite on one like CI before the PR. Before committing, search added test files
for debug output and the test framework's focus markers (for example `console.log`,
`.only` or `fit(` in JavaScript runners): a focus marker silently skips the rest of
the suite.

## Locate the first missed outcome

Keep the original failure, last successful action and first unmet expectation.
Separate collection or setup errors, stale selectors, fixture mismatches,
shared state and resource contention from a reproduced product defect. Leave
the cause open when evidence cannot distinguish them.

For example, a dialog width check times out before the dialog opens. Confirm
the fixture exposes the action and try the supported entry point. A renamed
control may need a selector repair. A missing action for an eligible user may
itself be the defect. In both cases the width is still unmeasured.

If a case passes alone, replay the preceding case followed by the failure on
the same candidate and seed, with fresh output per attempt. Narrow the sequence
until the leaked state or user transition is clear. Compare with a clean run.
Reset test-owned state at its source, or keep the shortest user-reachable
sequence that exposes the defect. Rerun the original order before closing it.

## Judge a failure seen under load

One loaded whole-suite run is weak evidence. Record the machine's load, rerun the
failing test alone, then its module. A failure that reproduces alone is real. One
that appears only under load is either a timing assumption in the test or a real
race; decide which first. Fix a test's timing assumption with a wait for the condition
rather than a fixed delay; raise a deadline only for an operation that is
legitimately slow, with its measured time; a race users can reach needs a product guard. Run large
suites in parts, each with a hard timeout. A run stopped by its timeout (for
example exit 124 from GNU `timeout`) is incomplete, not failed: report how many
tests ran and name the test that hung, since a hang can be the bug.

Split a part that hits its timeout into smaller parts and rerun them, until each part
finishes or one test is named as the hang; do not report the run on a timeout alone.
Keep a table per part: tests listed, passed, failed and seconds. Timing under load is
a property of the host, so before fixing a test reported as slow, run it alone with
per-test timing and count the processes it starts. Report the runner's own test time
beside wall time, so rebuild and queue time are not counted as test time.

If a test's time when run alone is close to its default timeout, extra load pushes it
over and the failure looks like a product bug. Time it alone with a much larger
timeout, then set an explicit per-test timeout with headroom over that measured time,
and cite the measurement beside it.

Shards or parallel workers on one machine are themselves load. To tell a regression
from load noise after a merge, run each failing test alone, twice, at the merge and
at the merge's first parent. Failing alone at the merge and passing alone at the parent
points to a regression from that merge; passing alone at the merge points to load.
Both are leads, not proof: a nondeterministic test can pass twice by chance, so keep
the failure's record, and decide whether it holds a timing assumption or a race, as
above, before leaving it unchanged. When the merge added the test, the parent has
nothing to run; report the comparison as unavailable rather than counting an empty
selection as a pass, and judge the test on the merge alone.

## Measure completed work

Predeclare correctness, work/error counts, input/harness identity and noise/budget.
Use diverse inputs independent of the known timing vector. Empty/error paths and
a hardcoded timing-vector return must fail the correctness gate even if fast.
Count process launches/operations when that is the cost contract; wall-time noise
alone is not a stable bound. Keep code correctness, fixture validity, browser
surface and observed agent use separate. A controlled test is not production proof.

For agent/UI event streams, select relevant controls from the [streaming interaction method](../../orbyn-ai-application/references/streaming-interactions.md#worked-example-and-verification). Exercise the actual selected decoder/reducer/effect boundary and healthy recovery; a handwritten fixture is not SDK, transport or durable-service conformance.
