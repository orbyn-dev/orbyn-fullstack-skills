# API contract and breaking-change audit

Use this guide when auditing HTTP, gRPC or GraphQL contracts before shipping a
change or reviewing a published interface. It focuses on contract accuracy,
backward compatibility and wire standards.

- Security, authorization flaws and OWASP API threat reviews belong in
  [orbyn-security-audit](../../orbyn-security-audit/SKILL.md).
- Request bounds, idempotency storage, concurrency and write-safety rules live
  in [production service contracts](service-contracts.md).
- Durable storage and wire-format cutovers belong in
  [orbyn-data-migration](../../orbyn-data-migration/SKILL.md).

## 1. Check route and handler inventory before diffing

A spec diff only measures what the schema claims. Before comparing two schemas,
reconcile the declared contract (OpenAPI, `.proto` or GraphQL SDL) against the
actual server routing table, RPC registrations or resolver map:

- Find live routes or RPC methods missing from the schema (shadow endpoints)
  and schema entries whose server handlers were deleted or renamed.
- Compare server auth middleware against declared security metadata so a
  public route is not documented as authenticated, or vice versa.
- Verify real status codes, response shapes and content types against schema
  definitions. Report code-to-spec drift separately from schema-to-schema
  changes so reviewers know whether the spec itself is trustworthy.

## 2. Audit breaking changes against the released baseline

Always compare the candidate contract against the **released baseline** that
live consumers depend on (production release tag, deployed artifact or schema
registry snapshot), not merely the prior commit on a working branch. Multiple
branch commits can mask or accumulate breakage relative to deployed callers.

Classify every schema change into three tiers:

| Tier | Meaning | Typical examples |
| --- | --- | --- |
| `breaking` | Callers built for the baseline can fail | Removing a path, operation, response field or 2xx status; changing a field type; adding a required request field or parameter; narrowing a request enum; removing a response enum value; removing a supported media type; requiring auth on a previously public operation |
| `dangerous` | Tolerant callers survive, strict or generated callers may break | Adding a new enum value to a response or GraphQL union/enum; removing a documented error code; removing an optional request field; dropping auth when callers expect enforcement |
| `non-breaking` (`info`) | Additive changes safe for existing callers | Adding a new path or operation; adding an optional response field; adding an optional request parameter with a backward-compatible default |

### Tooling by protocol

- **OpenAPI / HTTP:** Run the bundled offline
  [spec_diff.py](../scripts/spec_diff.py) helper for a zero-dependency first
  pass. When a full-featured diff tool is installed, use `oasdiff` to cover
  headers, cookies, callbacks, webhooks and `oneOf`/`anyOf` compositions that
  the stdlib helper reports as uncompared.
- **Protobuf / gRPC:** Run `buf breaking` against the released tag or image
  with the compatibility mode matching your promise:
  - `WIRE`: binary wire encoding stays readable across deployments.
  - `WIRE_JSON`: wire plus Protobuf JSON field-name compatibility.
  - `FILE` or `PACKAGE`: preserves generated code symbols and imports.
  - In proto3, always mark deleted field numbers and field names with
    `reserved` (`reserved 4, 9; reserved "legacy_name";`) so future edits never
    reuse a tag or JSON name and silently corrupt payloads.
- **GraphQL:** Run `graphql-inspector diff` against the live production SDL to
  separate breaking removals and non-null tightening from dangerous additions
  (such as new enum values or changed argument defaults) and safe extensions.

## 3. REST and webhook contract standards checklist

Apply these standards to new public or cross-team APIs. On existing endpoints,
preserve wire compatibility rather than reshaping every payload during an
unrelated change (see [production service contracts](service-contracts.md)).

- **RFC 9457 Problem Details:** Return structured errors with media type
  `application/problem+json` and standard members (`type`, `title`, `status`,
  `detail`, `instance`, plus stable domain extensions). Avoid returning
  error envelopes inside `200 OK` responses.
- **RFC 8594 `Sunset` and RFC 9745 `Deprecation` headers:** Announce planned
  removals ahead of cutover using `Deprecation` (RFC 9745) and `Sunset`
  (RFC 8594 HTTP-date) response headers, paired with
  `Link: <docs-url>; rel="sunset"` pointing consumers to migration guidance.
- **IETF `RateLimit` headers:** Publish quota state with standard
  `RateLimit` and `RateLimit-Policy` headers alongside `429 Too Many Requests`
  and `Retry-After`, rather than inventing conflicting custom headers on new
  endpoints.
- **IETF `Idempotency-Key` header semantics:** Document `Idempotency-Key` on
  non-idempotent write endpoints (`POST`, etc.) and specify consistent status
  codes:
  - `400 Bad Request`: required `Idempotency-Key` header missing or malformed.
  - `422 Unprocessable Content`: key reused with a different request payload.
  - `409 Conflict`: an identical key is currently in flight (concurrent retry).
  - See [production service contracts](service-contracts.md) for receipt
    storage, retention and reconciliation rules.
- **Standard Webhooks v1.0.0:** For outbound webhooks, emit `webhook-id`,
  `webhook-timestamp` (checked against a bounded replay window) and
  `webhook-signature` (versioned HMAC over `id.timestamp.body`). Support
  dual-secret signing during key rotation so receivers can verify using either
  the previous or new secret until cutover finishes.
- **Contract linting and testing:** Reach for the project's established tools
  when deeper verification is needed:
  - **Spectral** or **Redocly CLI** for custom OpenAPI style and governance
    rulesets in CI.
  - **Schemathesis** for schema-driven fuzzing and property checks against a
    running HTTP or GraphQL server.
  - **Pact** for consumer-driven contract verification between independent
    services.

## 4. Offline OpenAPI helper scripts

Two stdlib-only Python 3.11+ scripts live under `skills/orbyn-backend-design/scripts/`.
Both are offline, read-only (except an explicit `--out` report file), accept
OpenAPI 3.x **JSON only** (convert YAML locally with a checked converter first),
and never print example payload values.

### Lint a single OpenAPI JSON spec

```sh
python3 skills/orbyn-backend-design/scripts/openapi_lint.py path/to/openapi.json
python3 skills/orbyn-backend-design/scripts/openapi_lint.py path/to/openapi.json --format json --out report.json
```

Checks `OAL001`–`OAL014` (missing/duplicate `operationId`, anonymous routes,
undefined or unused security schemes, missing explicit 4xx or 5xx/default
responses, unpaginated `GET` lists, `POST` without `Idempotency-Key`, 2xx
error-envelope heuristics, missing request-body schemas, inconsistent path
casing, broken local `$ref`, and skipped external `$ref`).
Exit codes: `0` PASS, `1` CONCERNS (warnings only), `2` usage/input error,
`3` FAIL (errors present).

### Diff candidate OpenAPI JSON against the released baseline

```sh
python3 skills/orbyn-backend-design/scripts/spec_diff.py baseline.json candidate.json
python3 skills/orbyn-backend-design/scripts/spec_diff.py baseline.json candidate.json --fail-on dangerous --format json
```

Reports `breaking`, `dangerous` and `info` findings across paths, methods,
status codes, parameters, basic auth changes, media types, object properties,
required fields, types, enums and flattened `allOf` schemas. Known limits:
external `$ref` targets, headers, cookies, callbacks, links and webhooks are
not compared, and `oneOf`/`anyOf` nodes emit an `info`
`composition-not-compared` notice so you know where to follow up manually or
with `oasdiff`.
The process returns `0` when no blocking changes appear, `1` when any
`breaking` finding is detected (adding `--fail-on dangerous` also fails on
`dangerous` items), and `2` when an input file cannot be loaded or parsed.
