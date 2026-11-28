---
name: rea-tool-design
description: "Audit, design or change REA tools or CLI/MCP contracts when working on the REA project; not ordinary Orbyn API work."
---

# Design a REA tool contract

Use this local method to audit, investigate, design or change REA tooling itself.
Ordinary APIs belong to
[backend design](../orbyn-backend-design/SKILL.md); unsettled ownership belongs to
[architect](../architect/SKILL.md). Read the target checkout's instructions and
nearest existing contracts from disk, including its tool-design, testing and
client-verification guides (under `docs/development/` in recent REA revisions,
`docs/` in older ones). Source, docs and a connected catalog can
represent different revisions; record which supports each decision.

No runtime installation, source-pin change, publication or model configuration
follows from this skill; follow the user's scope and existing project policy.

For provider-backed work, run the analyst's task through REA and compare it with the
native provider and independent artifact observations where available. Check partial
results, recovery and session boundaries, and report what was not exercised. Choose
the evidence that tests the proposed contract; do not chase parity with the
provider's own API.

## Audit existing tools

Scope a few representative analyst tasks, run the live workflow for each (with no
runnable REA environment, audit from source only, never install a runtime, and mark
live behaviour unverified), and keep
reproduced bugs, supported limits, design opportunities and unverified claims apart.
Check rendered prompts, guided workflows and packaged skill advice against the live
contracts, and try the handoffs they suggest. Report working alternatives and
evidence limits next to the findings.

For tool-description wording and agent trials, start from representative workflow
boundaries and repeat failures or ambiguous outcomes. Keep the arguments an agent
actually sent apart from the final claims its evidence supports, and report the
runtime and model versions and whether the inputs were synthetic or production.
Reuse the project's evaluation tooling instead of copying a harness into a skill.

## Choose the boundary

State the analyst question, target identity, expected facts, allowed effects and
nearest existing operation. Extend an operation when intent and semantics match;
add one for a distinct outcome or authority boundary. Prefer provider-neutral
public concepts while reporting provider-specific availability and limitations.
Do not combine unrelated inspect, mutate and runtime modes just to reduce tool count.

Use inspection for object facts, discovery for candidates, tracing for supported
relationships and comparison for explicit paired observations. Compose a workflow
only when repeated use demonstrates a join that can preserve choices, evidence
and unknowns. Add a new cache, orchestration language or mandatory multi-call plan
only for an actual requirement existing primitives cannot satisfy.

## Specify the contract before implementation

Define strict inputs, target/admission identity, meaningful options, output fields,
coverage and errors. Keep observed, derived and inferred relationships distinct.

Keep the requested answer and provenance usable inline, with supported
summaries/paging for large facts and access to full evidence. Report unknown
coverage as unknown, not as an empty complete result; complete static direct edges
do not establish all runtime edges. Use the shared
[evidence contract](../reverse-engineer-anything/references/evidence-and-recovery.md)
for summary-versus-dossier composition and integrity failures.

When local CLI observations feed a deeper operation, accept them only as the
contract's supported context. Bind target digest/architecture and selection at
admission, and produce real engine evidence; arbitrary local text is not an
engine-issued dossier. Keep local and engine facts distinguishable in exports.

## Declare effects and resource owners

Declare process, filesystem, network, UI and mutation effects. Identify resource
owners and transitions: admission, readiness, active work, cancellation, observed
exit and verified release.

- A launch handle is not readiness; process exit does not prove output closure.
- Attach ownership does not imply permission to kill the target.
- Retain partial results and the primary diagnostic if cleanup fails; bind recovery
  to unresolved owners and block conflicting replacement work.
- Shared producers need independently cancellable waits and an explicit final-owner
  cleanup.

## Check list and schema shape

- High-cardinality discovery and graph tools take optional per-call pagination
  (`limit`/`offset`) or traversal bounds (`max_depth`/`max_nodes`) that stop
  producer work early when supplied, keep unpaged behavior when omitted, and report
  `partial` coverage with explicit continuation facts when truncated.
- Keep input schemas flat. A redundant root union whose branches share identical
  fields can push a compact advertised schema out of inline delivery. After a
  contract change, refresh the advertised-schema summary and run the project's docs
  check, as its contributing guide directs.

## Keep layers in place

Keep provider interpretation in its owning layer. Reuse the same application
semantics and typed errors in CLI and MCP rather than reparsing raw reports.
Review actual generated catalog/schema ownership in the target before edits;
do not hand-edit generated files to hide drift or invent unavailable capabilities.
Reuse the shared application runners rather than adding pass-through wrapper
services, and migrate callers directly with no re-export shims. When moving or
deleting files, search mutation-test configs, CI scope lists and startup-import
tests for the old path.

## Deliver within scope

For design-only work, return the proposed input/result, effects, state/error model,
closest alternative, compatibility migration and verification plan. For authorized
implementation, migrate affected consumers and generated contracts together.
Choose checks at real trust, integrity, cancellation and cleanup boundaries; keep
mock-provider coverage and live-engine evidence separate.

See the [worked example](references/worked-example.md) and
[source record](../reverse-engineer-anything/references/source-record.md).
