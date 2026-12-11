# Availability and resources

Use during an explicitly requested local source audit ([audit protocol](../protocol.md)). Each class lists where it lives in code, what proves it at `path:line`, the traps that make a candidate false, and the fix at the owning boundary ([remediation patterns](../../../orbyn-security-remediation/references/finding-patterns.md)).

## Superlinear parsing and amplification

- **Where it lives:** regular-expression matching on user strings, recursive JSON/XML/YAML/AST decoders, decompression and archive extractors, and hash-table insertion fed by caller keys.
- **Proof:** a small accepted input at `path:line` triggers catastrophic regex backtracking, stack/heap explosion via deep nesting, exponential decompression expansion (zip/gzip/font/image bombs) checked only on compressed upload size rather than decoded bytes, or $O(n^2)$ hash-bucket collisions without an item or depth cap.
- **False-positive traps:**
  - The regex runs under a linear-time engine (RE2/Rust `regex`) or on bounded, server-generated text.
  - Decompression wraps the reader in a strict `LimitReader` or byte counter enforced across every nested archive layer.
  - A gateway or parser config caps body bytes and nesting depth before the handler runs (verify exact config).
- **Fix:** enforce tight byte, depth, item-count, and output-expansion limits at every decoding stage and replace backtracking regexes with linear engines or bounded inputs.

## Query and GraphQL fan-out

- **Where it lives:** search/filter endpoints, ORM `include`/`expand` parameters, batch endpoints, and GraphQL schema execution before resolver dispatch.
- **Proof:** at `path:line`, a caller supplies nested fields, repeated aliases, fragment spreads, large page sizes, or multi-item batch arrays that fan out into unbounded SQL joins, table scans, or N+1 downstream RPCs before any complexity or cost budget runs.
- **False-positive traps:**
  - A query-complexity analyzer resolves aliases, fragments, and list-size arguments upfront and rejects over-budget queries pre-execution.
  - A pre-execution expanded-cost analyzer budgets aliases, fragments, and list multipliers (depth caps alone do not bound wide alias or batch fan-out).
  - The endpoint is restricted to trusted internal operators and bounded by hard database statement timeouts.
- **Fix:** calculate expanded query cost (counting aliases, fragments, list multipliers, and batch elements) before running resolvers, cap pagination/expansion globally, and enforce query timeouts.

## Unbounded buffering and handle leaks

- **Where it lives:** `readAll`/chunk accumulators, multipart parsers, metrics/logging decorators, cache writers, file/socket/cursor wrappers, and detached background tasks (`go func`, `asyncio.create_task`).
- **Proof:** at `path:line`, bodies or out-of-order frames accumulate in memory without per-stream and global caps, caller strings become Prometheus metric labels or unique cache keys causing unbounded cardinality, error/cancel branches leak open descriptors or temp files, or work continues running in a detached task after the client disconnects or times out.
- **False-positive traps:**
  - The request context or `AbortSignal` propagates cleanly into DB drivers, HTTP clients, and worker pools, aborting work on disconnect.
  - Metric label values come from a closed enum or bounded bucket rather than raw URLs or tenant input.
  - A `defer`/`finally`/`using` block unconditionally closes the handle and removes temp artifacts on every exit path.
- **Fix:** stream with bounded buffers, reject high-cardinality label inputs, tie handle cleanup to deterministic scope guards, and propagate cancellation deadlines to every downstream call.

## Pre-authentication work and frame abuse

- **Where it lives:** login/webhook/token handlers running crypto or heavy parsing before auth, and HTTP/2, QUIC, or binary framing loops handling stream resets, continuations, or header-table updates.
- **Proof:** unauthenticated callers at `path:line` trigger expensive KDF/asymmetric verification, signature checks, decompression, or DNS/HTTP lookups before cheap size and rate gates, or send cheap control frames (rapid stream open/reset, `CONTINUATION` floods, dynamic table thrashing) that force disproportionate per-connection CPU or memory work.
- **False-positive traps:**
  - An edge proxy or TLS terminator absorbs malformed framing and enforces connection-level frame budgets before traffic reaches the app.
  - Pre-auth validation checks cheap structural lengths and signatures/MACs first before heavier KDF or DB work.
  - The protocol library pins strict `maxConcurrentStreams`, `maxHeaderListSize`, and reset-rate limits at the tested version.
- **Fix:** gate unauthenticated paths with cheap size, schema, and rate limits before costly work, and configure strict per-connection limits on concurrent streams, headers, and frame resets.

## Quotas, pool starvation, and load-shedding bypass

- **Where it lives:** rate limiters, quota counters, shared worker/DB connection pools, priority queues, and admission-control or brownout middleware.
- **Proof:** at `path:line`, quota keys rely on spoofable headers, unnormalized identifiers, or racy read-then-increment checks that let one tenant exhaust another's budget or reset limits; shared worker/DB pools allow low-priority jobs to starve critical traffic; or load shedding is bypassed via alternate routes, cache-busting query params, or caller-supplied priority tiers.
- **False-positive traps:**
  - Rate/quota updates execute atomically (Redis Lua/atomic SQL) keyed on the canonical authenticated principal.
  - Separate connection pools or concurrency semaphores isolate tenant/background workloads from interactive requests.
  - Admission checks run at the single final sink using authenticated entitlement tiers, not request parameters.
- **Fix:** enforce atomic quotas keyed on canonical identity, isolate shared pools with per-tenant concurrency limits and deadlines, and run load shedding at the final shared sink.

## Reachable panics, deadlocks, and livelocks

- **Where it lives:** `unwrap`/slice-indexing/type assertions on untrusted input, mutex/lock acquisitions, distributed lease loops, and condition-variable wait paths.
- **Proof:** caller-controlled input at `path:line` triggers an unhandled panic, abort, or division-by-zero that crashes a shared worker/process; locks or leases are acquired out of global order without timeouts causing deadlock; or retry/condvar loops omit backoff or fail to recheck predicates after wakeup, creating livelock.
- **False-positive traps:**
  - Panic recovery middleware catches handler panics per request without tearing down the process or leaking corrupted state.
  - Lock acquisition uses a single canonical ordering or `try_lock` with bounded deadline and full rollback.
  - The supervisor restarts isolated per-request sandboxes without affecting sibling tenants (though input-triggered crash bugs still warrant fixing).
- **Fix:** validate untrusted inputs before indexing or assertions, enforce global lock ordering with deadlines, recheck predicates in condvar loops, and add jittered backoff to contested retries.

## Retry storms, poison records, and crash loops

- **Where it lives:** HTTP/RPC client retry policies, queue consumers, workflow orchestrators, startup recovery loops, and Kubernetes/supervisor liveness probes.
- **Proof:** at `path:line`, stacked retry layers (client × service × queue × workflow) multiply attempts without a shared deadline or jitter, one malformed poison message continuously fails and stalls a shared queue partition head-of-line, or aggressive liveness probes/restart policies crash-loop workers during normal warmup or over a persisted failing job.
- **False-positive traps:**
  - Retries carry a single end-to-end deadline, exponential backoff with jitter, and circuit breakers that trip before downstream saturation.
  - Failed queue records move to a dead-letter queue after a small fixed attempt count so partitions keep advancing.
  - Startup/readiness probes use separate grace periods (`startupProbe`) before liveness checks engage.
- **Fix:** cap total retries with one shared deadline and jittered backoff, quarantine poison messages to a dead-letter queue, and bound supervisor restarts with startup grace periods.

## Inference spend and sandbox teardown

- **Where it lives:** LLM/embedding/agent endpoints, metered API billing hooks, and sandboxed code-execution runners (`exec`, cgroups, containers, temp workspaces).
- **Proof:** at `path:line`, callers trigger unbounded token generation, long conversation histories, tool-call loops, arbitrary model loads, or GPU/paid-API spend without atomic pre-reservation and hard per-principal/global budgets; or sandbox exits (timeout, cancel, crash) fail to kill the entire process group/cgroup, close descriptors, revoke temporary credentials, or wipe scratch before worker reuse.
- **False-positive traps:**
  - Token, step, batch, and cost caps are atomically reserved before invocation, released on failure, and enforced across child/tool calls.
  - Each run executes inside an isolated cgroup/container destroyed and waited on (`waitpid`) unconditionally before slot reuse.
  - Paid/GPU features require explicit entitlement and billing quota enforced at an upstream proxy you verified.
- **Fix:** reserve metered budgets atomically before work with hard token/step/cost ceilings, and tear down the full process group, cgroup, credentials, handles, and scratch on every exit path.

## Source

Independently authored for read-only source review; reviewed for ideas from [cloudflare/security-audit-skill](https://github.com/cloudflare/security-audit-skill) (MIT).
