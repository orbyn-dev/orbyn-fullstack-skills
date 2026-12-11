# Data isolation and lifecycle

Use during an explicitly requested local source audit ([audit protocol](../protocol.md)). Each class lists where it lives in code, what proves it at `path:line`, the traps that make a candidate false, and the fix at the owning boundary ([remediation patterns](../../../orbyn-security-remediation/references/finding-patterns.md)).

## Pagination cursor and query binding

- **Where it lives:** cursor/continuation-token encoders and decoders (`next_token`, `page_token`, `after`), list/search endpoints, and database keyset pagination queries.
- **Proof:** at `path:line`, a client-supplied cursor is unsigned or unauthenticated, omits binding to the caller's principal, tenant, original filter, or sort order, or skips the row-level security / tenant predicate and page-size cap on page 2+ when resuming from the cursor.
- **False-positive traps:**
  - The server signs or encrypts the cursor with AEAD/HMAC including tenant, user, filter hash, and sort key, and rejects mismatches.
  - Every page query executes the exact same tenant and authorization `WHERE` clause regardless of whether a cursor is supplied.
  - The cursor contains only an opaque keyset ID and the query enforces ownership at the row level.
- **Fix:** integrity-protect cursors bound to principal, tenant, filter, and sort parameters, and apply full authorization predicates and page limits on every page.

## Secondary object references and polymorphic resolvers

- **Where it lives:** handlers linking or referencing `parent_id`, `attachment_id`, `target_id`, or `member_id`, and generic `node_id`, `global_id`, slug, or polymorphic type/ID resolvers.
- **Proof:** at `path:line`, the handler authorizes only the primary resource while storing or reading a caller-chosen secondary object ID owned by another tenant, or a generic polymorphic/node resolver loads an arbitrary model type without running that specific type's authorization policy.
- **False-positive traps:**
  - Every linked ID is loaded within a tenant-scoped query or explicitly checked against the caller's permissions before association.
  - The generic resolver maps the decoded type to a mandatory per-type policy registry before returning fields.
  - The referenced ID is a public catalog entry shared across all tenants by design.
- **Fix:** load and authorize every referenced secondary object under the caller's scope before linking, and route polymorphic lookups through each resolved type's policy check.

## Ambiguous composite keys and name reuse

- **Where it lives:** cache, lock, deduplication, and object-storage key builders, slug/username/tenant registration, and soft-delete or purge paths.
- **Proof:** at `path:line`, composite keys omit resource type or join raw components with an unescaped delimiter (`${tenant}:${id}`), collide after truncation, hashing, or case/Unicode folding, or allow a deleted/purged username, slug, or tenant name to be re-registered and inherit stale caches, ACLs, or grants.
- **False-positive traps:**
  - Keys use length-prefixed, hashed-tuple, or strict unambiguous encoding with explicit resource type, tenant, and environment prefixes.
  - Immutable internal UUIDs own all ACLs, storage prefixes, and cache partitions rather than mutable user-facing slugs or names.
  - Re-registration is blocked until tombstones purge every derived grant and cache entry, or uses a fresh generation ID.
- **Fix:** encode composite keys unambiguously with resource type and tenant scope, bind grants to immutable internal IDs, and purge or version namespaces before name reuse.

## Metadata and staging artifact leakage

- **Where it lives:** file upload, image/document conversion, thumbnailing, preview endpoints, and temp/staging cleanup on abort, error, or replacement.
- **Proof:** at `path:line`, uploaded media or documents retain EXIF/GPS/author metadata or original internal filenames in stored/served artifacts, or canceled, failed, or replaced uploads leave partial chunks, temp directories, or previews accessible under predictable or servable paths.
- **False-positive traps:**
  - An explicit strip/transcode pipeline re-encodes uploads with an empty metadata allowlist before storage or public release.
  - Staging files live outside served web roots in randomized directories removed by an unconditional `finally`/defer cleanup and periodic reaper.
  - Retained metadata is intentionally preserved only for private authenticated owners with zero cross-tenant exposure.
- **Fix:** store uploads under opaque IDs, strip non-allowlisted EXIF/document metadata before release, and clean up staging artifacts idempotently on every failure or abort path.

## Crash dumps, support bundles, and diagnostics

- **Where it lives:** crash/minidump handlers, `coredump` settings, diagnostic export generators, and automated support-bundle collectors.
- **Proof:** at `path:line`, processes holding keys, credentials, or multi-tenant memory enable unrestricted core dumps, or support-bundle scripts collect raw environment variables, config secrets, DB snapshots, or unredacted tenant records and store them in world-readable or broadly shared locations.
- **False-positive traps:**
  - Core dumps are explicitly disabled (`PR_SET_DUMPABLE=0` / `RLIMIT_CORE=0`) for secret-bearing processes in production manifests.
  - Support collectors strip secrets and PII via a strict field allowlist before packaging and write with `0600` permissions.
  - Diagnostic output stays strictly local to an operator-only host with encrypted storage and short TTL.
- **Fix:** disable dumps on secret-handling processes, redact or allowlist fields before assembling support bundles, and enforce private permissions and bounded retention.

## Policy-tag propagation and data-residency routing

- **Where it lives:** search-index pipelines, analytics/telemetry emitters, export workers, regional storage routers, and failover/fallback client configs.
- **Proof:** at `path:line`, classification, consent, purpose, retention, or residency tags on a record are dropped when projecting into search indexes, analytics tables, logs, or exports, or a regional storage/processing outage triggers a fallback route that sends restricted tenant data to an unauthorized region.
- **False-positive traps:**
  - Every downstream sink (search, analytics, export) carries and enforces the source policy tag at both ingestion and query time.
  - Residency-pinned tenants configure fail-closed routing that errors rather than failing over across regions.
  - Only anonymized, non-restricted aggregate counters leave the primary region under documented policy.
- **Fix:** propagate classification, consent, retention, and residency tags through every derived sink, enforce them on read/export, and fail closed instead of routing outside allowed regions.

## Warm-snapshot and cloned-worker state reuse

- **Where it lives:** serverless/VM snapshot-restore hooks, pre-warmed worker pools, container template builders, and in-memory singleton caches across invocations.
- **Proof:** at `path:line`, a snapshot/checkpoint is captured after loading secrets, tenant data, or PRNG seed state, or a warm worker resumes for a new tenant without rotating credentials, clearing temp scratch/memory caches, reseeding randomness, and re-evaluating current policy and quotas.
- **False-positive traps:**
  - Snapshots occur strictly before any tenant request or secret injection, and resume hooks reseed CSPRNGs and wipe local scratch.
  - Worker instances are single-tenant and destroyed unconditionally at request or job completion.
  - Module-level state holds only immutable public configuration or read-only reference data.
- **Fix:** capture snapshots before tenant or secret initialization, and reseed randomness, reissue credentials, wipe scratch, and reload policy on every resume or worker handoff.

## Migration defaults and dual-read or dual-write drift

- **Where it lives:** schema migrations, backfill jobs, dual-read/dual-write adapters, legacy record readers, and migration rollback paths.
- **Proof:** at `path:line`, legacy records lacking tenant, ACL, or soft-delete columns default to permissive visibility during dual-read, old writers overwrite migrated isolation fields during rollout/rollback, or incompatible ID spaces collide across merged tables.
- **False-positive traps:**
  - Schema defaults and dual-read fallbacks fail closed (denying access when owner/ACL fields are null) until backfill completes.
  - All legacy writers are fenced or stopped before switching read authority or retiring old constraints.
  - Migration scripts verify uniqueness and tenant invariants before cutover in non-production and production checks.
- **Fix:** default missing isolation fields to deny, fence legacy writers before cutover or rollback, and validate ownership invariants across both schemas throughout migration.

## Source

Independently authored for read-only source review; reviewed for ideas from [cloudflare/security-audit-skill](https://github.com/cloudflare/security-audit-skill) (MIT).
