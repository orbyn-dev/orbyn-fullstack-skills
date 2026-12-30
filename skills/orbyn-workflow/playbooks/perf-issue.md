# Performance

## Choose the owner

Keep ordinary fixes with the assigned builder when the cause is known and
existing checks cover the risk. A label change on a busy page alone needs
no benchmark. For a reported slowdown, first check existing observations
against the affected revision and workload. Bring in performance expertise
when the bottleneck is uncertain, a budget is at risk or competing changes
need measurement. Use existing roles as needed, without a standing team.

- **Investigator** works read-only. Identify the costly phase and recommend
  the smallest check that could change the decision. Return missing inputs
  if the symptom cannot be reproduced or the comparison is unreliable.
- **Engineer** owns the supported change as the sole writer for that slice.
  Keep measurement conditions stable and preserve a reversible baseline.
- **Verifier** checks the exact candidate against the baseline using the
  same workload, success measure and quality limits. A changed candidate
  needs fresh evidence. If the writer is the only person available, label
  self-checks accurately and leave required separate verification pending.

Stop tuning at the agreed limit or when the evidence settles the choice.
If the gain is negligible, uncertain or breaks a guardrail, report the
result and return the decision to the owner. Keep the baseline as the
recommendation until the trade-off is resolved.

For example, a batch export appears faster at 8 seconds versus 12, but
the candidate emits 980 of 1,000 required rows. Reject the comparison.
The builder investigates the dropped rows before anyone repeats the timing.

## Compare equivalent work

The lead pins the workload and baseline, owns the interpretation and uses the
parent [workflow](../SKILL.md) for substantial diagnosis and implementation.
Write the throughput checkpoint, delegate bounded investigation of expensive
phases, then assign the supported optimization to an Engineer with owned files.
Children investigate or implement their own assigned slice directly.

Review the diff and perform authorized measurement of equivalent completed work.
Retain output quality, authority and coverage. Label cold/warm runs and unmeasured
costs. Smaller output alone does not prove lower tokens or faster execution.
Missing baseline or runtime access remains an evidence gap, not an assumed gain.

Before measuring, and before trusting, reporting or acting on a number, follow
[explain the number](../references/principles/explain-the-number.md): name the
limiter, check the arithmetic against it and rule out a wrong measurement.
Vet the baseline with it before this playbook plans from it.

Before a comparative claim, inspect what the harness actually times and counts.
Confirm the intended work completes inside that interval, validate its result and
count errors, rejected requests, retries and timeouts. Match relevant builds,
versions, data, concurrency and configuration across candidates; label deliberate
differences. Profile separately to identify the limiting resource without mixing
instrumentation overhead into the reported timing.

Repeat and alternate comparable runs when the claim needs it. Report units, the
chosen statistic, run count and variation; one observed run is a preliminary
measurement, and a difference within noise is inconclusive. Relate a helper's
speedup to its share of the user-visible path rather than claiming the whole flow
improved by that percentage. Preserve the harness, revision and raw outcomes so
another agent can assess the same claim. For load generation, fault injection,
safety ceilings, and workload models, read [load and resilience](../references/load-and-resilience.md),
gate active load plans with [check_ceilings.py](../scripts/check_ceilings.py),
and judge multi-run sample distributions with [bench_compare.py](../scripts/bench_compare.py).

## Interaction under load

Replay the same update stream, input cadence, viewport and starting position on
each build. Separate idle, updates to an inactive view, and active typing or
scrolling. At n and 10n records keep visible work fixed. Compare input delay,
frame gaps and work per update. Vary nesting depth separately at fixed row count
to isolate layout cost from list growth.

For example, trace a price change in a hidden watchlist through subscribers,
renders and browser layout. Which visible rows actually need that change? Change
a visible price too and verify the new value appears. Quiet traces can also mean
a disconnected feed. Bound unrelated work as history grows instead of freezing
an exact framework render count.

Confirm the benchmark drives the shipped client and consumes its current response.
Label a legacy client as a separate comparison. Introduce a known extra full-list
scan in a disposable control. If the metric cannot detect it, narrow the claim
or repair the benchmark before judging that optimization.

## Sustained optimization

Use this loop only for requested sustained optimization, not every known defect.
Before expensive runs, state the decision-changing result, measured noise floor,
correctness/quality floors, workload, resource/time budget and stopping predicate.
Contrast known slower/faster, empty and erroneous work to establish harness
sensitivity. Freeze harness, input and baseline identities before candidate trials;
a harness change is a new experiment, not an implementation speedup.

Profile the limiter, then choose one falsifiable hypothesis. Prefer removing,
reusing, reducing or deferring unnecessary work before concurrency or micro-tuning.
Measure equivalent completed work and errors through the frozen interval, alternate
comparable trials and preserve every reject. Keep a candidate only when correctness
and decision thresholds pass; revert only its owned unsuccessful diff, preserving
unrelated work. Checkpoint accepted units only within delivery authority.

For an adoption comparison, tune each viable option to production-appropriate
settings or explain an untuned limiter. An as-shipped benchmark is legitimate
when labeled, but cannot silently become a universal winner. Check physical and
end-to-end plausibility: a phase consuming 10% of elapsed time cannot by elimination
alone save 50% of the same total. Do not invent hardware bandwidth. A zero-work
or error-fast path is not a gain. On plateau, use evidence to rank a different
mechanism or stop at the declared budget with an inconclusive/blocked result;
no arbitrary minimum iteration count, relaxed target or unlimited hillclimb.

For code that runs every frame or tick, read [real-time loops](../references/real-time-loops.md). For ordinary UI or RN motion, read the [motion performance method](../../orbyn-ui-design/references/animation-performance.md). Compare the same completed interaction under the same workload, preserving input/layout and runtime identity; screenshots alone cannot establish speed.

## Where big wins live

Use for production runtime speed, not build time or the dev loop. A 10-100x gain
comes from removing a complexity class, removing round trips or stacking several
wins. One micro-optimization usually gives 1.1-2x. Profile first, then check these
in order; each line says what to look for, how to confirm it and what size of win
the evidence supports. Sizes are reported cases, not targets.

1. **Hidden quadratic loops.** Nested scans, `find` or `includes` inside a loop,
   repeated sorting. Confirm by timing at n and 10n: about 100x time for 10x input
   is quadratic. An interval tree replacing nested scans gave about 10x at 100 slots
   and up to 50x on thousands of ranges
   ([company blog](https://cal.com/blog/finding-and-fixing-on2-performance-bottlenecks-lessons-from-cal-com-s-algorithm-optimizations)).
   Such bugs can sit dormant until data grows. Strength: one measured case.
2. **Database round trips.** Count queries per request. The usual fixes are N+1
   removal and batched writes: many rows per statement, driver batching or
   pipelining. One transaction around single-row writes saves commit cost but still
   pays a round trip per row. One report cut 300 to 8 queries per page and p99 from
   4.2 s to 0.89 s; another saw 14-35x rows per second from batching. Strength: snippet-level reports, verify on your data.
3. **CPU work on an async executor.** Heavy compute on the event loop or async
   runtime starves unrelated requests. Confirm with p99 under concurrency, not a
   single call. One service moved flag evaluation to a thread pool with a size
   threshold (small batches stay sequential) and cut mean p99 from about 460 ms to
   94 ms. Strength: one measured case.
4. **Hot loop in native code.** Moving an interpreted hot loop to Rust or C gave
   about 21x on one microbenchmark in a release build and about 1x in a debug build.
   Always measure the release build. Strength: one microbenchmark.
5. **Data layout.** Contiguous access beat strided access 5-7x on a synthetic loop.
   No production case found; confirm with a cache-miss counter before restructuring.
6. **Allocation and copies.** Arenas, borrowing, borrowed deserialization and small
   vectors. No measured case found: require your own benchmark and an allocation
   count before and after.

For a web page (LCP, INP, CLS, long tasks, image and script priority), profile in the
browser first, then take the fix from the `performance` guides in
[orbyn-modern-web](../../orbyn-modern-web/SKILL.md).

Stacking wins is normal: a search tool beat grep 2-10x on alternations by combining
literal extraction, SIMD and a parallel walk. A vendor's "Nx faster" is a lead to
verify on your workload, never a target.

## Cost and waste sweeps

When sweeping a codebase to cut cloud or provider spend alongside latency, inspect
provider bills or usage metrics where accessible (ask the owner early if
unavailable) alongside source for repeated database trips, over-fetching queries,
missing caches, oversized payloads, noisy high-volume logs and unnecessary
background jobs. Stay within harness child limits and watch host RAM and CPU.

- **Adversarial disprove-first filter:** before writing any code, send every
  proposed win to a separate read-only reviewer whose job is to prove the idea
  wrong, unsafe or negligible; build **only survivors**.
- **One small PR per surviving win:** deliver each survivor in its own small PR
  targeting the default branch, with before/after measurements and required CI
  green. Keep a hard human-review fence on anything touching **billing, auth,
  data migrations or data deletion**—never fast-track or merge those without
  explicit owner review, and never merge any PR without explicit owner
  authorization.
- **Fresh-perspective stopping loop:** when one pass exhausts obvious wins, ask
  a fresh read-only investigator one focused angle (for example, another class
  of database trips, noisy logs or payload waste). Stop automatically when
  **two consecutive rounds** find nothing worth shipping.

## Memory

Measure memory per operation, not once per process.

- Record peak resident set size and allocation count and bytes per request or
  operation. Rust: a counting allocator or dhat. Python: an allocation-event
  profiler for counts and bytes, `tracemalloc` for what stays live. Browser and
  Node: heap snapshots, reading retained size rather than shallow size.
- Find leaks by repeating one action many times and diffing snapshots taken at the
  same point. Growth that tracks the repeat count names the leaking type. Check
  unbounded caches, listeners and closures kept alive, and tasks never awaited.
- Virtualize long lists so the DOM holds only visible rows.
- Stream large inputs and results instead of loading them whole. Peak memory
  should not scale with input size.
- Report units, the workload and what was excluded, as in the measurement receipt.

## Budget tests

Reuse existing evidence. Use a temporary probe for diagnosis and add a durable
check only when a distinct regression risk remains uncovered.

- Prefer bounds on meaningful work such as queries per request or allocations
  per operation. Reserve exact counts for contractual limits.
- Compare work at n and 10n to investigate growth. Choose sizes above the noise
  floor and check intermediate sizes before inferring a trend. This experiment
  need not become a timing assertion.
- Keep wall-clock thresholds out of CI. If one is needed, run it on a pinned runner
  with repeats and a wide margin, and label it advisory.
- Confirm a retained check detects the old behavior on a disposable baseline.

## Slow screen over a local or HTTP/1.1 service

Use when a screen feels slow but the service answers fast, or many calls take
seconds together. Measure the running system before reading code or building a mock.

1. **Time each call directly** from outside the app (for example `curl`), two
   rounds (cold, then warm), and read the service's own request trace (name,
   duration, end time).
2. **Compare server time with arrival time.** A call that takes 1-2 ms in the
   handler but arrives 0.3-2.4 s after its siblings is queueing before the handler.
   Use the client's request timing (DevTools *Queueing*/*Stalled*) or the server's
   accept time to tell client queueing from a full server worker pool.
3. **Count connections.** A browser or webview holds about 6 HTTP/1.1 connections
   per host and port, often shared across all the app's windows, and browsers need
   TLS for HTTP/2. List the server's established sockets, one side only (for
   example `lsof -a -p <server pid> -iTCP:<port> -sTCP:ESTABLISHED`), and name what
   holds each: event streams, slow reads, polls. Events carried over a WebSocket or
   the host's IPC do not use these connections.
4. **Fix both sides.** Server: [cache slow reads](../../orbyn-backend-design/references/slow-read-caching.md).
   Client: [lane the slow reads](../../orbyn-ui-design/references/async-state.md#keep-slow-reads-from-starving-the-screen).
   Each owner lists its traps.
5. **Re-measure the shipped build** from the app's own trace, the same way as
   steps 1-2. Cold first reads stay slow; keep them off the interactive path
   rather than claiming they got faster.

Two traps cross both sides: a poll queued behind slow reads shows state that is no
longer true, and capping slow reads can slow another screen that needs them, so
re-measure every screen that uses a laned call. Give an independent reviewer the
diff with the owners' check lists.

Example receipt (warm repeat visit, same machine, baseline build vs candidate
build; one run each, so preliminary): list read 1.8 s to 1 ms; settings read
0.44 s to 2 ms; spread of sibling arrival times 0.3-2.4 s to 6-160 ms. Cold reads
(3-7 s) unchanged, moved off the interactive path.

## Ticks that carry nothing

A timer that refetches every few seconds costs the same whether or not anything
changed, when the answer is written into state as fresh objects: every subscriber
below it sees new data. Ask what the tick did before optimizing the view. An
unchanged payload should cause no state write, no object identity change and no DOM
mutation. Fix the write rather than the render: compare the payload, keep the
objects that did not change, replace only the entries that did, and reserve
`loading` for a first read rather than every refresh.

Measure the tick, not the screen. Hold one poll interval unchanged and record script
time per tick at two or three data sizes, then count mutations inside the affected
subtree over a window where nothing should change. Zero is the target for an
unchanged tick. A nonzero count is either the poll or another clock, so name which:
an elapsed-time readout changing once a second looks exactly like a poll that
rebuilds rows, and optimizing the wrong one shows no gain.

Use an existing check or temporary probe to compare unchanged and changed
payloads. Change one field and confirm the view shows it. A cache that never
updates can look efficient on unchanged data alone.

## Build budgets are constraints, not latency results

Use for a changed startup/build/deployment boundary with an actual workload or
service constraint. Derive the budget from the consuming project's delivery,
parse/initialization or diagnostic needs; record its owner/source, artifact types,
units, compression basis, per-file versus aggregate scope and what blocks delivery.
Reuse its bundler/build check. The project sets its own number; do not import another product's byte limits or add
a plugin/benchmark framework solely to match this example. For the CI gate, see
[size budget](../../orbyn-ci-design/references/release-verification.md#fail-the-build-on-a-size-budget).

Synthetic lazy export viewer: an existing build gate limits the emitted entry's
static JS/CSS dependency closure to a project-agreed budget `B`. Count each asset
once; state whether dynamic viewer assets are excluded until used. A separate gate
requires maps for the chunks the diagnostic contract covers, with a map-size bound
`M`. Not every product requires maps, and private maps need not be publicly served.
Use the target's existing access/upload policy; no upload or credential access is
implied by a local build check.

| Selected control | What it should establish |
| --- | --- |
| Legal closure just under/at the declared inclusive `B` | Correct inclusion, byte units and comparator, not an indiscriminate build failure |
| One byte over `B`, including a shared static import | Gate fails with the owned asset/reason; renaming or splitting chunks cannot hide the same startup closure |
| Missing required map or one byte over `M` | Diagnostic-artifact gate fails; a deliberately exempt non-code asset remains legitimate |
| Deferred viewer opened by the user | Required work and errors are observed through readiness; a shell becoming visible is not the viewer finishing |

These are proposed fixture controls, not executed build or speed measurements.
For a file-oriented constraint use file controls instead; do not silently substitute
startup-closure size for a provider's per-artifact limit. Code splitting/lazy import
presence or smaller bytes alone do not establish fewer fetched bytes, lower memory
or faster startup. Measure those outcomes separately with actual network/runtime
and cold/warm identity. Retain an environment-skipped profile as skipped.

## Example measurement receipt

Keep the record in the existing task output, with raw outcomes rather than a new
mandatory tracker. For a local grouping microbenchmark, record:

- Exact baseline/candidate, build and harness/input hashes; runtime/browser,
  device/CPU and any emulation/throttle; cache/worker state and configuration.
- Interval: for example, transformation invocation through completed result;
  explicitly excluded network, worker/IPC, DOM/layout and presentation costs.
- Correctness witness: equivalent expected groups/values and error behavior,
  not only a checksum/count that could match incorrect output.
- Warmups/samples and chosen distribution/statistic with units, run order,
  failures/timeouts, raw output location and observed resource measures.
- Decision and limits: planned/not run remains unverified; a local phase change
  is not an end-to-end speedup or representative low-end device result.

Match the receipt to the claim. A draw call plus next frame is a paint opportunity,
not proof pixels were presented; one module request is a request-count observation,
not proof of compilation reuse. A finite no-repaint observation has that window,
not an indefinite guarantee. Identify the actual candidate/server when a harness
reuses one. Use the existing comparison loop above for equal completed work,
negative controls, alternating runs and uncertainty; no fixed sample count or
entire-app benchmark follows from this example.
