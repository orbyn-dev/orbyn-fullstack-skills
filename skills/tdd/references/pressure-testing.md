# Code-level adversarial pressure testing

Use this reference when attacking parsers, codecs, rule engines, financial or date math,
state machines, or API handlers with edge and hostile inputs. Keep every run hermetic
and local inside a disposable directory or container, with explicit caps on wall time,
memory, and disk output. Never aim fuzzers, mutation runners, or hostile payloads at
live services, real user data, or third-party hosts.

Define the contract or oracle before generating inputs. A failing generated case is only
a candidate until you trace it to a documented requirement or independent expectation.
Confirm real defects as minimal permanent regression cases at the owning boundary
([SKILL.md](../SKILL.md)).

## Structured input design

Structured input tables find rule, boundary, and option-interaction bugs using only the
project's existing test runner.

- **3-value boundary-value analysis:** For every ordered domain `[min, max]`, test six
  points around both ends: `min - 1`, `min`, `min + 1`, `max - 1`, `max`, and `max + 1`.
  Two-value checks miss operator swaps such as coding `limit <= 50` as `limit == 50` or
  `limit < 50`.
- **Decision tables:** When behavior depends on interacting conditions (pricing tiers,
  approval policies, role gates), lay out each condition combination and expected outcome
  in one table. Blank or contradictory columns expose spec gaps to clarify rather than
  guessing silently.
- **Pairwise combinatorics (PICT-style):** When independent parameters multiply (format,
  locale, currency, transport), cover every pair of valid settings instead of the full
  Cartesian product. Isolate each invalid value so it pairs only with valid settings;
  combining two invalid inputs lets the first guard hide a broken second guard. Add
  domain constraints to exclude impossible pairs, and supply boundary values explicitly
  because combinatorial generators do not invent them.

```text
# Synthetic PICT model: ~ marks an invalid value isolated against valid peers
Format:   csv, json, parquet
Region:   us, eu, jp
PageSize: 1, 2, 100, ~0, ~101
IF [Format] = "parquet" THEN [PageSize] <> 1;
```

## Property-based testing

Use a shrinking property runner—`proptest` (Rust), `fast-check` (JS/TS), or `Hypothesis`
(Python)—to check universal contracts over hundreds of generated cases and shrink any
failure to a minimal input.

| Invariant pattern | What to assert | Typical fit |
| --- | --- | --- |
| Round-trip | `decode(encode(x)) == x` (or canonical form) | Serializers, codecs, parsers, URL builders |
| Idempotence | `normalize(normalize(x)) == normalize(x)` | Formatters, deduplicators, upsert handlers |
| Oracle / reference model | Optimized path matches a simple, obviously right implementation | Custom algorithms, indexes, numeric math |
| Stateful command sequences | Random API sequences keep the real object synced with a plain map/list model | Caches, queues, stores, lifecycle state machines |

**Avoid tautologies:** Never derive the expected answer by copying production formulas
into the test or sharing helper logic with the code under test; a tautological check
stays green even when the logic is wrong. Set explicit case caps and deadlines in CI
(for example `PROPTEST_CASES`, `numRuns`, or `@settings(max_examples=200)`), avoid heavy
generator filters that discard most samples, and pin every discovered counterexample as
a permanent deterministic test (`@example(...)`, a saved `proptest-regressions` seed, or
an explicit table row) instead of hoping random runs hit it again.

## Metamorphic and differential testing

When computing an exact expected answer is impractical—search ranking, scoring, query
planners, numerical approximations, or engine rewrites—check relations across multiple
executions instead of single-input assertions.

- **Metamorphic relations:** Transform an input predictably and verify the corresponding
  output relationship. Useful relations include permutation invariance (reordering an
  unordered collection yields the same result), monotonicity (tightening a filter returns
  a subset; raising a cap never lowers a count), scaling laws, and irrelevance (adding an
  unrecognized metadata field leaves output unchanged).
- **Differential testing:** Feed identical generated inputs to two independent
  implementations—such as a legacy engine and its replacement
  ([rewrite parity](../../figure-it-out/references/rewrite-parity.md)) or a custom parser
  and a trusted standard-library parser—and investigate every divergence.

**State the evidence limit:** Satisfying metamorphic relations or matching another engine
never proves complete correctness; two implementations can share the same misreading of
the spec. Record which relations or engines ran and report only that no divergence
appeared under those checks.

## Time-boxed fuzzing and mutation testing

### Time-boxed fuzzing

Point coverage-guided fuzzers at untrusted-byte entry points—parsers, decoders, archive
readers, protocol handlers, and `unsafe` blocks—to uncover panics, hangs, and memory
safety bugs. Use property tests rather than fuzzers for wrong-answer business logic.

| Runtime | Tool | Bounded local invocation (verify flags for installed version) |
| --- | --- | --- |
| Rust | `cargo-fuzz` | `cargo fuzz run <target> -- -max_total_time=60 -rss_limit_mb=2048` |
| C / C++ / native | `AFL++` | `afl-fuzz -V 60 -i seeds -o out -- ./target @@` (inside a container) |
| Python | `Atheris` | `python3 fuzz_target.py -max_total_time=60 -rss_limit_mb=2048` |
| Go | `go test -fuzz` | `go test -fuzz=^FuzzTarget$ -fuzztime=60s -parallel=2` |

- Always bound wall time (typically 30–120 seconds locally), CPU cores, RSS memory, and
  artifact output size. Enable sanitizers (such as ASan/UBSan) where supported, and never
  weaken host security settings on a personal or shared machine.
- Never catch and swallow unexpected exceptions inside a fuzz harness, and never wire a
  harness to live filesystems, databases, or network sockets.
- Minimize every crash or timeout seed, commit the triggering bytes as a permanent
  deterministic regression test in the normal suite, and log the reproduction command and
  tool version.

### Mutation testing

After tests pass, run scoped mutation checks—`cargo-mutants` (Rust), `Stryker`
(JS/TS/.NET), `mutmut` (Python), or `PIT` (JVM)—strictly on changed or high-stakes logic
to reveal weak assertions and untested branches. Keep runs cheap by targeting modified
files or diff hunks; never gate a whole repository on full mutation runs.

Triage every surviving mutant before changing code:

1. **Weak assertion:** Add or tighten a behavioral test that fails when the mutant runs.
2. **Equivalent mutant:** The edit cannot alter observable behavior (for example flipping
   `count >= 0` to `count > 0` after an earlier check guarantees `count >= 1`); note it
   and move on.
3. **Dead or unreachable branch:** Delete the unused code instead of fabricating a test.
4. **Uncovered branch:** Add an edge test when the branch guards meaningful risk.

Do not chase a 100% mutation score by locking down private helpers or blanket-ignoring
survivors. Mutation scores measure whether existing tests notice edits; they do not prove
the code matches the specification.

## Adversarial input matrix

Use this matrix both as an error-guessing checklist for targeted cases and as seed data
for property tests and fuzzers.

| Category | Inputs and conditions to exercise | Failure modes caught |
| --- | --- | --- |
| 1. Empty, null & missing | `null`, `undefined`, empty string/list/map, whitespace-only, omitted required keys, single-item collections | Unchecked dereferences, wrong fallback defaults, off-by-one loops |
| 2. Integer bounds & overflow | `0`, `-1`, signed/unsigned `MIN` and `MAX`, `abs(MIN)`, `MIN / -1`, wrap vs. panic across build modes | Silent wraparound, arithmetic panics, cast truncation |
| 3. Floating-point edge values | `-0.0`, `NaN`, `+Inf`, `-Inf`, subnormals, loss of significance, decimal rounding drift | Broken `==` checks, NaN poison in sorts/totals, currency drift |
| 4. Unicode & text handling | Combining marks vs. precomposed (`e`+`\u0301` vs. `\u00e9`), RTL override (`\u202e`), zero-width chars, Turkish `i`/`I` case folds, lone surrogates, truncated UTF-8 | Wrong length/slice limits, normalization mismatches, display spoofing |
| 5. Timezones, DST & calendar dates | Named IANA zones, spring-forward gaps, fall-back ambiguous hours, Feb 29 leap years, month-end rollovers, monotonic vs. wall-clock jumps | Shifted schedules, invalid local times, flaky date math |
| 6. Path traversal & control chars | `../`, mixed `/` and `\`, absolute paths, NUL bytes (`\0`), CR/LF injection, ANSI escapes, trailing dots/spaces | Directory escape, header/log injection, OS filename errors |
| 7. Encoding mismatches | UTF-8 BOM, Latin-1 or UTF-16 fed to UTF-8 decoders, double-encoded URL/JSON escapes, mismatched charset headers | Garbled text, downstream validation bypass, silent corruption |
| 8. Duplicate, out-of-order & concurrent writes | Duplicate keys or IDs, retried requests, stale sequence numbers, parallel updates to shared state, cancel mid-flight | Lost updates, double-apply bugs, data races, deadlocks |
| 9. Oversized payloads & resource limits | Huge strings/arrays, deeply nested JSON/XML, zip/entity expansion bombs, exhausted file descriptors, full temp disk | Quadratic blowups, stack overflow, OOM crashes, leaked handles |
| 10. Partial & truncated reads | EOF mid-header or mid-frame, chunked short reads, trailing garbage after valid payload, zero-byte bodies | Parser hangs, unvalidated partial state, short-buffer panics |
| 11. Dependency timeouts & partial failures | Slow or stalled upstream, connection reset mid-response, HTTP 429/503, commit succeeds after client timeout | Hanging workers, missing rollback/cleanup, broken retry idempotency |
| 12. Permission & role boundaries | Anonymous caller, wrong tenant/object ID, downgraded/expired token, read-only role attempting write, revoked scope | Cross-tenant leaks, privilege escalation, stale auth cache |

Record which categories apply to the component under test and why any row was skipped.
Once defects are fixed, keep only the minimal regression cases that protect distinct
failure modes.
