# Production service contracts

Use the consuming stack, transport and persistence owners. This local checklist
extends the effect contract; it does not mandate REST, a queue, a database or a
new service. Select only the concerns changed by the task.

## Bound the request and the work it can cause

Validate shape, size and semantic constraints before expensive effects. Bound
page size, batch count, response bytes, recursion and external concurrency where
the caller can influence them. Parse once at the trust boundary, and retain
current resource/tenant authority at the committed effect. A valid cursor or ID
is not an access token.

Enforce byte and row payload budgets in integration tests whose opt-in/config
objects are typed `Required<Contract>` (or an equivalent exhaustive struct
check), so any new field added to a wire or API contract must be budgeted and
tested. Keep bulky raw output (command logs, inline file diffs, full tool
bodies) off default snapshots and fetch it on demand.

For HTTP, give success and failures deliberate method/status/content semantics.
Do not turn a denied or stale write into a successful empty result. Keep public
errors stable enough for recovery without returning stack traces, SQL text or
credentials. Preserve API compatibility rather than standardizing every error
into a new envelope during an unrelated fix. When serving an SPA `200 OK` HTML
fallback alongside an API prefix, explicitly route unmatched bare prefixes,
trailing-slash prefixes (e.g., `/api/`), and nested subpaths to an API `404`,
because catch-all wildcards in routers such as Axum 0.8 (`matchit` 0.8 `{*rest}`)
require a non-empty segment and otherwise let `/api/` fall through to `index.html`.

To accept a client-submitted result such as a score, re-simulate it from the input log; see [deterministic core and replay](../../architect/references/deterministic-replay.md).

## Make repeated and concurrent calls explicit

Define an operation key, its principal/scope, payload-equivalence rule, retention
and response behavior before using it for a nontrivial external effect. Reuse
a key only for the same logical operation. Define pending/unknown completion and
how an existing receipt is reconciled; a timeout does not prove non-execution.

HTTP idempotency concerns intended effects, not identical responses or exactly-once
remote execution. A method name or a database transaction cannot establish the
behavior of an external provider. Retry only the classified failure under a
bounded attempt/deadline policy; honor relevant provider guidance when verified.
Cancellation stops only effects whose contract supports it.

For shared updates, make the freshness condition part of the actual write. Use
constraints, conditional updates or the engine's isolation/locking contract as
needed. Released consumers and multiple active writers need explicit compatibility.
When a worker rejects an assignment due to local capacity, schedule, or draining
state, publish or return its updated capacity ahead of or alongside the rejection
(paired with scheduler backoff) so stale scheduler views do not spin-loop
re-assigning the same task.

## Do not write back what a read cut

When a read shortens a body or caps a list (labels, assignees, members) and a later
write replaces the whole set, writing the shortened form back deletes data. Mark
the read as cut and refuse a whole-set write built from it. Better, make the write
conditional on the version the read saw (the freshness condition above), and refuse
when the stored item holds more than the read showed.

## Report partial failure inside a success

A list endpoint that returns 200 with a field such as `failed: [...]` for a
dependency that did not answer is a partial result. Clients render each such field
and show "empty" only when it is empty too. Otherwise a failing dependency looks
like no data. Test it with one run against the real service while the dependency
fails, not only with mocks.

## Declare what an answer served

When a client starts sending an optional request field, an older server may ignore
it and still answer successfully. Have the server state in its answer which optional
request fields it honoured, and have the client rely on a field's effect only when
the answer declares it. With an old server the client then treats the field as
unhonoured and falls back or refuses, instead of trusting a result the server
computed without it. This check comes after the answer, so it protects only what
the client does with the result. For a field that limits an effect on a write, such
as `dry_run=true`, an old server that ignores it has already written. During a
rolling deployment, support confirmed by one instance says nothing about the instance
that receives the write. Before sending such a field, make every instance that can
receive the write either support it or reject unknown fields before acting. Test
against a server that lacks the field, and with mixed old and new instances. For stored
formats, see [orbyn-data-migration](../../orbyn-data-migration/SKILL.md).

## Return a predictable collection

Choose a stable ordering and tie-breaker. Bind pagination to the query/filter
meaning and version; treat incoming cursors as untrusted data. Apply current
authorization on every page. State whether results are a snapshot or a changing
collection and what inserts/deletions can do between pages.

Do not materialize an unbounded dataset to apply a limit in the client. Select
indexes from the actual workload and representative plans. Database migrations
and writer cutover remain with their existing owner.

[The cursor example](../examples/cursor-page.md) makes the tie-breaker and scope
checks concrete. [Observability](observability.md) supplies useful diagnostics
without logging request payloads.

### Check what a page costs

For a slow collection, compare equivalent reads on representative data. For
example, capture a cold first page of repair tickets, a continuation deep in
history and a live refresh after one ticket changes. Record cache state, rows
examined and returned, bytes read where available, response bytes and elapsed
time per path. A small response can still require a full scan.

Compare plans for a busy queue and a rare filter. Check estimated versus actual
rows where authorized, repeated lookups, sorts and where the limit takes effect.
Label estimates when execution evidence is unavailable. A scan can be cheaper
when most rows match. Weigh any index benefit against storage and measured
insert or update cost before recommending it.

Compare ordered record identities and values across page boundaries, including
tied timestamps and a concurrent edit under the declared consistency policy.
Confirm the live result converges and inaccessible records stay excluded.
Dropping required data invalidates the comparison.

## Deliverable and evidence

Before coding or reviewing an endpoint design, run [operation_check.py](../scripts/operation_check.py) (`python3 scripts/operation_check.py <spec.json|spec.md> [--strict] [--json]`) on a JSON or Markdown operations table to catch missing idempotency, vague concurrency or object authz, mass assignment, retryable 4xx errors, missing outbox delivery and downstream retry budgets exceeding the deadline.

Return input/result/error contracts, bound values with their reason, retry and
concurrency behavior, affected callers and actual checks. Relevant cases include
a legitimate request, denied scope, malformed/oversized input, stale update and
an interrupted/repeated effect. Run only the cases required by the change and
authorized scope. A stub cannot qualify a live provider or production database.

Reviewed 24 October 2026 against [HTTP semantics](https://www.rfc-editor.org/rfc/rfc9110.html#section-9.2.2),
[OWASP REST guidance](https://cheatsheetseries.owasp.org/cheatsheets/REST_Security_Cheat_Sheet.html)
and [PostgreSQL plan guidance](https://www.postgresql.org/docs/18/using-explain.html).
The local procedure is original; use the actual target versions and existing policy.

## API/tool and rollout integration

For generated APIs or model-callable adapters, follow the existing AI owner's
[complete tool/API example](../../orbyn-ai-application/references/tool-effects.md#carry-a-toolapi-change-to-its-intended-consumers).
Keep domain authorization authoritative across HTTP/tool/client entrypoints and
record required consumers versus justified absence. For changed rollout availability,
use [flag lifecycle and entrypoint parity](../../orbyn-ci-design/references/rollout-recovery.md#feature-flags-across-entrypoints);
a visible off/on state is neither an access grant nor a server-side check.

## Runtime configuration precedence and parity

For changed settings, inspect startup loading and name the effective source per
runtime, override order, required/optional classification, permitted defaults and
derived/generated or hand-maintained copies. Environment-variable presence does
not prove a loader reads it. Keep one owner for each meaning; reuse the target's
schema/generator/parity test rather than adding a universal configuration framework.

Synthetic export service: its declared loader uses an approved override, then a
runtime config document; development defaults apply only in development. A required
signing setting must be present and valid before serving the affected operation.
An optional page-size setting can use its documented bounded default. State how
the browser receives public service URLs and how an older rollback binary reads
the retained compatible setting. Never copy signing secrets into client config.

Use sanitized fixtures to check missing/invalid required settings fail with an
actionable redacted diagnostic, the declared override wins, development values
cannot silently supply production settings, and required mirrors agree semantically
(including units/URL meaning). Versioned runtimes may intentionally use different
representations; test compatibility, not byte equality. Check rollback readers and
retirement before removing old values. Not every missing optional setting should
crash the service. No secret fetch, live configuration write or production startup
is required for this synthetic contract; report actual runtime parity unverified
when only loader/schema source was inspected.

For typed agent/UI streams or interactive history, use the AI owner’s [streaming interaction contract](../../orbyn-ai-application/references/streaming-interactions.md). Delivery replay and business-effect receipts are different contracts; retain current authorization, concurrency and reconciliation at this service boundary.
