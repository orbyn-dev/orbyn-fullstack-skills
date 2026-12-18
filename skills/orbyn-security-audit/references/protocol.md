# Orbyn audit protocol

This is the local execution and evidence contract for
[orbyn-security-audit](../SKILL.md). The agent performs the authorized phases
from the ordinary audit request; no additional skill invocation is required.
Read only relevant source and threat boundaries. Installing or editing this
workflow does not authorize a target audit.

## 1. Define a reproducible scope

Record target path, source revision, dirty files, requested paths, exclusions,
permitted tools/execution, output location, roles and hard budget in
`run-metadata.json`. Keep target source read-only and use a new owned output
directory outside it unless the user explicitly selected an ignored location.
Record unavailable tools and source; do not silently widen scope or change models.
The lead alone owns shared metadata, coverage, findings and reports. Each worker
has its own scratch directory; no worker writes another worker’s files.

Map entry points, lower-trust principals/inputs, authority, durable effects,
external dependencies and existing controls in `architecture.md`, keeping it
concise (~1,000 words max). Cover four reconnaissance tracks:

1. **Stack and offline checks:** languages, frameworks, runtime targets and
   local build or test commands that run without network access.
2. **Principals and authorization:** actor roles, trust boundaries, auth
   middleware and tenant-isolation layers.
3. **Entry surfaces and sinks:** exposed routes, duplicated handlers, parser
   boundaries and dangerous sinks (command execution, SQL, templates, file paths,
   outbound requests).
4. **Execution feasibility:** whether bounded local reproduction fits inside the
   OS sandbox rules in section 3. When no sandbox exists for running target code,
   warn the user upfront before planning that no finding can reach `confirmed`
   through reproduction.

When the target includes an owner-authored `THREAT-MODEL.md`, treat its claims
as unverified leads: check them against code, report contradictions, and never
let a repository's out-of-scope or `Not wanted` list suppress `critical` or
high-confidence `high` findings. Mark missing middleware, deployment or provider
evidence as unknown rather than assuming it is absent. Use the
[boundary guide](threat-boundaries.md) to select relevant checks; irrelevant
layers need no new investigation stage.

## 2. Track actual coverage

`coverage-ledger.json` is an array of units. Each unit records a stable identity
from canonical surface/boundary/subsystem/attack-class references, starting
paths, selected/excluded check blocks and reasons, prior status, attempts, wave,
assigned agent, reviewed paths, local checks, result fingerprints and unresolved
facts. The bundled ledger validator defines exact fields and constraints; its
`canonicalCoverageId` export derives IDs consistently from canonical references.
Use this contract instead of inventing a parallel ledger format.

| State | Meaning |
| --- | --- |
| `planned` / `in_progress` | Assigned or underway; no completed coverage claim |
| `covered` | Specific reviewed source/checks support the recorded boundary conclusion |
| `candidate` | A source-grounded possible violation awaits disposition |
| `blocked` / `deferred` | Missing evidence/capability or budget prevents completion |
| `not_applicable` / `out_of_scope` | Reasoned exclusion, with its scope basis retained |

Carry-forward rules across revisions:

- **Same source, confirmed:** retain the prior finding's fingerprint.
- **Changed source:** invalidate prior verdicts on affected units until rechecked.
- **Prior `needs_validation`:** keep open until resolved by new evidence.
- **Prior `rejected`:** suppresses only the identical claim on unchanged source.
- **Archived `attempts`:** keep prior attempts strictly separate from live unit
  evidence and current `agent_id` ownership.

A search hit, tool success or assigned agent is not inspected coverage. Validate
the ledger when created and after changes. Every deployed control or external
attachment that source alone cannot prove (such as edge policies, IAM bindings,
or broker ACLs) must become its own individual coverage ledger unit anchored to
the declaring or omitting source files rather than remaining in prose alone;
review that source and close the unit as `covered`, `blocked` with the missing
operational fact, or `candidate` (yielding `needs_validation`) when deployed
state is decisive. Reserve capacity for independent
verification and a final coverage review before hunting; stop taking new units
when that reserve would exceed the user’s budget.

When a [threat model](threat-model.md) exists for the target, read its
`threat-model.json` first and seed the ledger from it instead of by hand:

```sh
python3 scripts/threats_to_ledger.py /path/to/owned-audit/threat-model.json --root /path/to/target --out /path/to/owned-audit/coverage-ledger.json
```

The converter refuses a model that fails `scripts/check_threat_model.py`, never
overwrites, and writes only to the path given, which must sit in an ignored
folder. It seeds only threats still open for investigation, one `planned` unit
each. It prints every other threat with its reason (`retired`, `protected`,
`resolved`, `decision` or `no handoff`); keep that line in the coverage notes. A
threat handed to `remediation` stays seeded. A unit takes the
model's architecture as `surface`, the boundary's guide row as `boundary`, the
boundary name as `subsystem` and `tm:T<n>` as `attack_class`, so the threat id is
inside the coverage id and survives every later wave. The cited paths become
`starting_paths`. A planned unit claims no review. Re-read the cited lines
yourself, then change the unit to `covered`, `candidate` or `blocked` through
the normal fields. Add a unit by hand for a `protected` threat only when its
counterexample covers a path you are about to rely on. The threat model's evidence
is a lead, not a verdict.

Before closing the run, reconcile the threat ids with the
[checker's ledger mode](threat-model/artifact-contract.md#handoff). The bundled
ledger validator does not compare fingerprints with threats.

## 3. Investigate a boundary hypothesis

Trace accepted input through propagation to the effect/control. Record actual
file/line anchors and the actor, resource, intended invariant and possible result.
Consider controls on the entire reachable path and try a concrete counterexample
to the hypothesis. Deduplicate by root cause/boundary, not by title. Retain rejected
leads and exact blockers. Avoid anchoring a new pass on earlier confirmed examples.

Run two compact hunting passes across candidate boundaries:

- **Absent and uneven controls:** compare sibling routes and handlers for missing
  guards; check for security options dropped during clone or serialization; look
  for per-request state escaping into module globals or pooled connections; inspect
  first-run or setup races; watch for helpers written for trusted input reused on
  untrusted input; verify check and use operate on the same canonicalized form.
- **Wildcard and obvious checks:** look for half-finished features, risky feature
  interactions, reverted security fixes, unset production environment defaults,
  and `TODO`/`HACK` notes flagging security assumptions.

Static inspection is read-only. Target-controlled execution requires explicit
authority and an OS-enforced sandbox with external networking disabled, an empty
allowlisted environment, read-only target/toolchain, isolated scratch writes and
bounded CPU, memory, processes, disk, output size and wall time. Allow isolated
loopback only for the bounded local fixture. Use dummy principals and secrets;
never expose credentials, host sockets, another role’s data or production services.
Do not install dependencies or bypass unavailable isolation. Tune scratch and
per-file size limits per runtime instead of enforcing one global cap smaller
than a runtime's startup writes; if a process terminates within one second under
a size cap, raise that single cap once to a known-good limit for that runtime,
re-run the same minimal check, and record the applied limit before judging the
target. Continue source work
and mark the missing decisive result when those controls cannot be enforced.

## 4. Challenge candidates independently

Give each unique candidate to a fresh permitted verifier on the same source.
The verifier attempts to disprove reachability, actor authority, missing controls
and claimed consequence. A second pass by the author is not independent evidence.
Record the role/model, reviewed source, actual checks and observed result. If
independent roles are unavailable, keep the run incomplete and return preliminary
observations. Do not relabel unverified work to make the report appear complete.

Before a candidate becomes `confirmed`, it must clear seven questions. A "no" you can
show makes it `rejected`, with the reason; a question you cannot answer from the
evidence leaves it `needs_validation`. Never try to settle a doubt by exploiting.

1. **Reachable?** Which actor reaches it, through which entry point and with what
   input, traced step by step from the source.
2. **Real consequence?** Concrete harm to a named asset, not "technically possible".
3. **In scope?** The root cause is in code this audit covers, not a dependency or
   environment someone else owns (record those separately).
4. **Realistic preconditions?** It does not need access the threat model does not give
   this actor, such as a role above theirs, physical access or a victim's secret. An
   actor using a role they do have to reach a higher one is still a finding.
5. **Unintended?** It is not behaviour the owner intends and has accepted as a risk.
   Documented behaviour can still be a finding when it breaks a security requirement.
6. **Not stopped elsewhere?** Check layer order: an input validator that rejects first
   can look like a missing auth check, and a later check can block what an earlier
   one lets through. Read the whole path, not the first guard.
7. **New?** It is not a duplicate of an existing finding or root cause.

Run the questions again against the severity you intend to claim, not only against
"is this a bug": a primitive that reads state is not proof of one that changes it.
Do not downgrade severity merely because only some deployments enable a feature
or because exploitation requires the actor position the control is meant to defend
against. Treat tenant- or customer-authored rules, templates or scripts in a
shared system as untrusted input, unlike operator-owned configuration.
A finding later disproved becomes `rejected` with the reason, never silently removed.
The [vulnerability classes](vuln-classes.md) list each class's usual false positives.

Evidence proves the bug, not the data. Quote the code and config that matter;
for a secret found in source, give its location and kind, never its value. Mask
tokens, cookies, keys and other people's personal data in anything retained, keep
only the fields that show the defect, and never retain raw request captures
([evidence rules](evidence-and-variants.md#keep-secrets-and-personal-data-out-of-evidence)).

Use distinct scratch roots. Target-controlled processes must finish before any
result is retained. Promote only allowlisted, size-bounded regular single-link
files using no-follow directory-relative handles, with identity/type/size checked
before and after reading and exclusive no-follow destination creation. Never
recursively copy untrusted scratch or promote links, devices, sockets, FIFOs,
changing files or archives. If those controls are unavailable, do not retain that
artifact as decisive execution evidence; record the blocker. Retain only minimum
non-secret evidence and never copy the ambient environment.

## 5. Reconcile records

`findings.json` is an array conforming to the local
[record schema](upstream/audit-records/report-schema.json). Preserve stable
fingerprints across verdict changes and include the required source traces,
evidence, validation/rejection rationale and unresolved facts.

| Verdict | Evidence and priority |
| --- | --- |
| `confirmed` | A real reachable boundary failure with independently demonstrated consequence; severity limited to that consequence |
| `needs_validation` | A specific source-grounded hypothesis with an exact unresolved fact and safe validation plan; no severity |
| `rejected` | A disproved hypothesis with its reason and retained source evidence |

A finding that comes from a threat keeps its id in `fingerprint`, since the pinned
schema has no other field for it: exactly `tm:T<n>`, or `tm:T<n>/<slug>` when one
threat yields several findings. The id comes first, is never renumbered, and
sorting by fingerprint still holds. Remediation and verification key on this string.

An unsupported best-practice preference, guessed deployment setting or absent
second defense is not a confirmed vulnerability. Missing verification capacity
means incomplete work, not an invented finding verdict. Fresh record review checks
source anchors and consistency before prose is derived. Material replacement of
a claim needs another independent review within the actual budget.

The agent invokes the validators for authorized artifacts from the skill directory:

```sh
node references/upstream/audit-records/validate-findings.cjs /path/to/owned-audit/findings.json --repo /path/to/target
node references/upstream/audit-records/validate-coverage-ledger.cjs /path/to/owned-audit/coverage-ledger.json --repo /path/to/target --findings /path/to/owned-audit/findings.json --parent <lead-agent-id>
```

`validate-findings.cjs --repo <target>` verifies that every `trace` and
`evidence` file resolves inside `<target>` and every line number stays in range.
`validate-coverage-ledger.cjs` verifies that every `local` check artifact exists
as a regular non-symbolic-link file under the ledger directory; `--repo` checks
`starting_paths` and `reviewed_paths` in `<target>`, `--findings` reconciles
candidate fingerprints with `findings.json`, `--parent` confirms no live unit or
check is owned by the lead agent, and `--skill <dir>` optionally validates block
names against Markdown headings in `<dir>`.

With a threat model, confirm no threat id was lost between model, ledger and findings:

```sh
python3 scripts/check_threat_model.py /path/to/owned-audit/threat-model.json --ledger /path/to/owned-audit/coverage-ledger.json --findings /path/to/owned-audit/findings.json
```

Node and the record helpers must be available locally; no download is implied.
Helper success proves structure/consistency only, never source truth, runtime
consequence or independence. Preserve required helper license/provenance metadata.

## 6. Deliver the actual result

Generate `REPORT.md`, `FINDINGS-DETAIL.md` and `NEEDS-VALIDATION.md` directly
from the reviewed JSON records and coverage ledger. State source/scope, actual checks, confirmed results, rejected
leads, blockers, deferred coverage and smallest proposed fixes at their owning
boundary. Keep prose and JSON consistent and retain prior failed receipts.
Set run status to complete only when scoped coverage and independent validation
are finished and both validators pass. Treat sparse checkouts, unresolved Git
LFS pointer files, needed variant searches that were not run, and
dependency-check errors as explicit coverage gaps rather than clean coverage.
Otherwise record incomplete status, exact
reason, affected candidates/units and next evidence needed. A finite audit cannot
promise exhaustive absence of vulnerabilities.

### Optional offline helpers

Use the bundled standard-library helper for mechanical reconnaissance, diff
packaging and citation/SARIF export without network access or target execution:

```sh
python3 scripts/audit_helpers.py deps --repo <target>
python3 scripts/audit_helpers.py seeds --repo <target> [--max-commits 200]
python3 scripts/audit_helpers.py diff-packet --repo <target> --base <ref> [--head HEAD] [--max-bytes 200000] [--include-tests] [--allow-truncate]
python3 scripts/audit_helpers.py verify-citations --repo <target> --findings <findings.json> [--sarif] [--include-rejected]
```

These commands are strictly offline, read-only on `<target>`, make zero network
requests and execute no target code or package hooks. Outputs from `deps` and
`seeds` are heuristic leads only—never confirmed findings—and never replace
reading the source and clearing the seven-question gate.

## 7. Verify a remediation

A fresh verifier, never the author of the patch, checks each remediated finding
against the original invariant. It re-reads the patched source, runs the finding's
own `not_run` check from the threat model when execution is authorized under
section 3, and tries the alternate path to the same effect. It returns `closed`,
`still open` or `regression` for each id, with the lines read and the checks run.
An unrun check keeps the id `still open` with the missing result named. A passing
focused test the engineer added is evidence, not the verification. Search the fixed
root cause in its siblings and diff the revisions as in
[variant checks](evidence-and-variants.md#check-variants-and-regressions).

Remediation, live checks, issue publication, messages and hosted scanner runs
remain separately authorized effects. Return the local result without requiring
the human to invoke another workflow merely to finish report generation.
