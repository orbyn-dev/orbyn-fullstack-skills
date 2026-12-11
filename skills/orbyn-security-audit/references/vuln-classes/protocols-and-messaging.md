# Protocols and messaging

Use during an explicitly requested local source audit ([audit protocol](../protocol.md)). Each class lists where it lives in code, what proves it at `path:line`, the traps that make a candidate false, and the fix at the owning boundary ([remediation patterns](../../../orbyn-security-remediation/references/finding-patterns.md)).

## Binary framing, canonicalization, and union defaults

- **Where it lives:** Protobuf/Thrift/Cap'n Proto/binary unmarshalers, gateway converters, version adapters, and `oneof`/enum switch statements.
- **Proof:** at `path:line`, two parsers disagree on message boundaries, duplicate fields, unknown fields, numeric widths, or encoding normalization, or an enum zero value (`0`), missing `oneof` discriminator, or default switch case grants privileged routing or skips validation.
- **False-positive traps:**
  - Every hop uses one deterministic schema parser with strict unknown/duplicate-field rejection and identical numeric bounds.
  - Exhaustive dispatch explicitly rejects zero-value enums and unset union discriminators prior to authorization.
  - Divergent values alter only non-security telemetry metadata with no impact on principal, resource, or control flow.
- **Fix:** validate message structure once with canonical decoding, reject unset union fields and zero-value enums explicitly, and keep one authoritative representation from decode to policy.

## Envelope versus payload identity mismatch

- **Where it lives:** message envelopes, gRPC/broker metadata extractors, middleware auth context, and downstream RPC or queue handlers.
- **Proof:** at `path:line`, authorization checks an authenticated envelope header, peer certificate, or routing key while the handler executes against an unverified `tenant_id`, `sender`, or `subject` field inside the payload body, or accepts an unsigned sibling field after MAC/signature verification.
- **False-positive traps:**
  - The handler derives actor and tenant solely from verified transport/envelope identity or rejects mismatches between envelope and body.
  - Downstream business logic consumes only the exact struct parsed from authenticated bytes, ignoring unverified sibling fields.
  - The service runs behind an authenticated gateway where body fields are strictly overwritten before dispatch.
- **Fix:** derive principal and tenant exclusively from authenticated channel or signed envelope state, reject conflicting payload claims, and discard unsigned sibling fields.

## RPC interceptor parity and streaming authorization

- **Where it lives:** gRPC/RPC interceptor registrations, grpc-gateway/JSON transcoders, reflection/health endpoints, and bidirectional/server streaming loops.
- **Proof:** at `path:line`, auth interceptors cover unary RPCs while skipping stream methods, transcoded HTTP routes, compatibility aliases, or exposed reflection/health handlers, or a stream checks permission only at initial connect and fails to authorize subsequent per-item targets or detect mid-stream revocation.
- **False-positive traps:**
  - Interceptors register globally on both unary and stream server hooks with a deny-by-default method map, and transcoding delegates through the same server boundary.
  - Health/reflection endpoints expose zero sensitive descriptors or stay gated to private admin listeners.
  - Stream handlers validate authorization on every incoming message and re-check membership/revocation on state changes.
- **Fix:** enforce deny-by-default auth across unary, stream, and transcoded paths alike, gate metadata endpoints, and authorize every stream message and long-lived subscription tick.

## Broker ACLs, topic isolation, and dead-letter leakage

- **Where it lives:** Kafka/AMQP/NATS/SQS topic and routing-key builders, consumer-group configs, wildcard subscriptions, and dead-letter/error-topic producers.
- **Proof:** at `path:line`, caller-influenced topic names, routing keys, or reply queues permit cross-tenant publish/subscribe or wildcard capture, untrusted queue payloads trigger admin/control-plane actions without producer authentication, or dead-letter/retry queues retain raw secrets or multi-tenant payloads readable by broader operators.
- **False-positive traps:**
  - Topic and routing-key construction derives namespaces strictly from server-verified tenant IDs and forbids wildcard characters.
  - Broker ACLs isolate tenant queues, and control-plane consumers require signed/authenticated producer provenance.
  - Dead-letter handlers strip credentials and PII before routing failures into shared diagnostic queues.
- **Fix:** scope topics and routing keys to server-derived tenant namespaces, authenticate control-plane messages independently, and redact sensitive fields before dead-letter routing.

## Outbox ordering, idempotency, and duplicate delivery

- **Where it lives:** queue consumers, transactional outbox/inbox tables, offset commit/ack handlers, and sequence/version checks.
- **Proof:** at `path:line`, a consumer acknowledges a broker message before durable DB commit (losing security-relevant revocations/writes) or commits before acking without idempotent deduplication (replaying side effects on redelivery), or stale/out-of-order messages overwrite newer authorization or cancellation state.
- **False-positive traps:**
  - Outbox relays commit state and event records in one database transaction before publishing, and consumers deduplicate atomically by unique event ID.
  - State updates compare monotonic version/sequence numbers or tombstones so delayed stale events cannot regress newer state.
  - Downstream operations are naturally idempotent under retry without duplicating grants or charges.
- **Fix:** pair transactional outbox writes with atomic consumer deduplication, commit durable state before acknowledging, and enforce monotonic version checks against stale replays.

## GraphQL DataLoader keys and federation boundaries

- **Where it lives:** GraphQL field resolvers, `DataLoader` batch keys, Apollo/schema federation entity resolvers (`_entities`), and global node lookups.
- **Proof:** at `path:line`, a `DataLoader` caches records by bare ID without including the caller's principal/tenant in the cache key, or a federation/nested entity resolver checks access only at the root query while exposing protected properties on federated or nested edges.
- **False-positive traps:**
  - `DataLoader` instances are instantiated per request/principal or embed tenant and role in every batch cache key.
  - Entity and field resolvers invoke the shared data-access policy layer uniformly across root, nested, and federated paths.
  - Cached entries hold strictly public, tenant-independent catalog records.
- **Fix:** scope `DataLoader` instances or cache keys to the caller's principal and tenant, and enforce object and field authorization inside every entity and nested resolver.

## Webhook raw-byte HMAC and SSE stream resume

- **Where it lives:** webhook signature verifiers, body-parsing middleware ordering, and SSE / WebSocket `Last-Event-ID` or resume-token handlers.
- **Proof:** at `path:line`, webhook HMAC verification runs over parsed, normalized, or re-serialized JSON/form objects instead of the exact raw request bytes and timestamp, or SSE/stream reconnection resumes from a client-supplied `Last-Event-ID` without re-authenticating and binding the cursor to the same principal and tenant.
- **False-positive traps:**
  - Raw-body capture middleware preserves exact wire bytes and verifies timestamp + HMAC before any JSON or form parsing runs.
  - Stream reconnects authenticate the current session/token, verify the resume ID belongs to the caller's tenant, and filter replayed events per ACL.
  - Unauthenticated streams carry only public non-tenant broadcast announcements.
- **Fix:** verify webhook signatures and timestamps against exact raw wire bytes before parsing, and re-authenticate and authorize every SSE/socket resume cursor and replayed event.

## Handshake negotiation, downgrade, and state machines

- **Where it lives:** SASL/auth mechanism selectors, protocol version negotiation, downgrade retry loops, and multi-step command state machines.
- **Proof:** at `path:line`, negotiation accepts peer-chosen weak/anonymous mechanisms or downgrades protocol versions on error retry instead of closing, clients skip verifying server authentication proofs before sending credentials, or command handlers fail to verify per-connection state across pipelined, error, or reset transitions.
- **False-positive traps:**
  - Negotiation selects exclusively from a server-owned allowlist enforcing minimum version and assurance, aborting on mismatch without insecure retry.
  - Clients verify server proofs before transmitting secrets, and protocol transcripts authenticate offered/selected parameters.
  - Every command handler checks connection-local state and resets state cleanly on errors, timeouts, or upgrades.
- **Fix:** enforce server-pinned mechanism and version minimums with fail-closed teardown, verify server proofs, and validate connection state on every command and transition.

## Source

Independently authored for read-only source review; reviewed for ideas from [cloudflare/security-audit-skill](https://github.com/cloudflare/security-audit-skill) (MIT).
