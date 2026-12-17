# Finding evidence and variant checks

Use during an explicitly requested local source audit or when verifying a patched
finding ([audit protocol](protocol.md)). Everything stays read-only: no request to a
live system, no exploit and no scan the person did not ask for.

## Name the deciding observation first

Before reading for a candidate, write the one observation that would decide it, such
as "the query at `path:line` has no tenant predicate" or "the guard list for this
route group omits `PUT`". Then check for that observation and record what you saw. If
you cannot say what would decide it, the candidate is not ready to verify.

Follow the flow to where the effect lands. A redirect, queue message, callback,
middleware hop or framework hook is a step, not the end: trace past it before you
judge. Many false negatives stop at the first handler, and many false positives stop
before the later check that blocks them.

## What a finding record keeps

Each candidate, whatever its verdict, keeps:

- the source identity: repository, exact revision and any dirty files read;
- the entry point and lower-trust actor, then each hop to the effect at `path:line`;
- the control that should hold and where it is missing or bypassed;
- the deciding observation, its result and the counterevidence checked;
- who verified it, on which source, and what they checked.

A disproved lead stays as `rejected` with its reason. A documented negative ("no
tenant predicate missing on the three order routes; checked read, update, delete") is
coverage; a lead dropped without a record is not.

## A signal is evidence, not a verdict

A mechanical signal tags a candidate; it never confirms one or sets its severity. That
covers a validator pass, a grep or Opengrep match, a scanner record, a passing or
failing test and a pattern that matches a known bad shape. Only the
[seven-question gate](protocol.md#4-challenge-candidates-independently) and an
independent verifier promote a candidate to `confirmed`.

Name what the signal can and cannot show:

- Unencoded output at `path:line` proves an injection point, not that script runs:
  the sink context and content security policy decide that.
- String-built SQL proves an unsafe sink, not that a lower-trust input reaches it.
- A redirect built from a parameter proves an open redirect only when no allowlist
  or host check runs before it.

A class with no factual check from source alone stays `needs_validation` with the
missing fact named. It is not demoted to `rejected` or promoted to `confirmed` to make
the report look finished. When reporting `NEEDS-VALIDATION` leads, group related
hypotheses by the deciding owner check or question so owners can resolve linked
items in a single verification step.

## Keep secrets and personal data out of evidence

Sort what you saw before you retain anything:

| Kind | Examples | Treatment |
| --- | --- | --- |
| Secrets | Keys, tokens, passwords, session values, private keys, connection strings | Never retained. Give the location and kind. |
| Other people's personal data | Names, emails, phone numbers, addresses, account ids from fixtures, logs or dumps in the target | Masked. Keep the field name and type, which show the exposure. |
| Audit metadata | Paths, lines, routes, operation names, dummy principal ids, revisions | Kept; it lets someone reproduce the review. |

- Mask before writing to the run folder, not when drafting the report.
- Mask the value behind a sensitive key name (`password`, `token`, `secret`,
  `api_key`, `session`, `authorization`, `cookie`), and known token shapes such as
  cloud access keys, JWTs and private-key headers, wherever they appear.
- Quote only the lines that show the defect, and bound every excerpt.
- Captures in the target (request archives, packet captures, logs, database dumps)
  are cited by path and kind, never copied.
- Before delivery, search the retained files for the sensitive key names and token
  shapes above, then look at every hit, including hits outside the recorded secret
  locations. Never type a real secret, or part of one, into a command. A hit that
  shows an unmasked value means the run is not ready; a masked value beside its key
  name is the expected result.

### Local helper scripts

- **Evidence redactor (`scripts/redact.py`)**: deterministic stdlib scrubber for text,
  JSON and HAR captures. Replaces headers (`Authorization`, `Cookie`, `Set-Cookie`),
  bearer/basic tokens, JWTs, private-key blocks, cloud/API token shapes, sensitive
  JSON/form/query fields, optional `--emails`, and repeatable `--scrub STRING` literals
  into a separate output file (never overwrites in place). Verify output with
  `--check CANARY [...]` (or `--check-only`), which fails if any canary survives in
  raw, URL-encoded, JSON-escaped or base64 form. Best effort only — human review is
  still required; Chrome DevTools HAR export strips some headers by default yet still
  leaves query-string and request/response body tokens exposed.
- **Sensitive-log scanner (`scripts/log_scan.py`)**: read-only stdlib static scan across
  Python, JS/TS, Go, Java, Ruby and C# that flags logging calls referencing sensitive
  identifiers (`SENSITIVE_IN_LOG`), dumping whole request/response objects or their
  headers/body/cookies (`WHOLE_OBJECT`, such as `req.headers` or `request.body`), or
  emitting ad-hoc print output in non-test files (`UNSTRUCTURED_PRINT`), with
  secret-shaped literals masked in every output snippet (`--json`, `--exclude GLOB`).
  Output is mechanical leads only; promote findings only through the
  [seven-question gate](protocol.md#4-challenge-candidates-independently).

## Check variants and regressions

Use this when verifying a patched finding and when auditing a later revision of a
target audited before.

1. **Diff the revisions.** Compare the audited revision with the new one, read-only.
   Changed and new files are unreviewed surface. Reopen an unchanged unit when a
   changed caller, mount, configuration, shared helper or dependency can change what
   reaches it or which controls apply. Other unchanged units keep their verdict,
   stated against the revision that earned it. The first audit has no baseline, so it
   reports no regressions. With no change since the audited revision, say so and do
   not repeat the audit.
2. **Search the siblings.** For each fixed finding, search the same root cause
   elsewhere: other API versions (`/v1` beside a fixed `/v2`), sibling handlers, other
   methods on the same route, copies of the helper and the alternate path to the same
   effect. A fix in one place often misses its siblings.
3. **Read removed controls first.** A guard, middleware, annotation, validation or
   rule deleted or loosened in the diff is the strongest lead, reported finding or not.
4. **Load newly relevant classes.** A new framework, parser or dependency in the diff
   brings its [class file](vuln-classes.md) or architecture checks into scope.
5. **Classify.** A change is a lead, not a finding: it goes through the gate and an
   independent verifier. A closed id whose invariant fails again is `regression`; a
   sibling with the same root cause is a new finding whose rationale names the
   original id.

Never settle a doubt by completing an exploit against a running system. An unanswered
question keeps the finding `needs_validation`, with the safe check that would answer it.

## Source

Adapted from Claude-BugHunter by elementalsouls
(https://github.com/elementalsouls/Claude-BugHunter at
a72c7289a88cf8cb9d4e20c47c48da6a0098f8db): the evidence-hygiene, regression-hunting
and exploit-completion skills (content, CC BY 4.0) and the redaction and
corroboration rules in `engine/verifier.py` (code, MIT), rewritten for read-only
source review. Licence: [claude-bughunter-LICENSE.txt](vuln-classes/claude-bughunter-LICENSE.txt).

Helper scripts `scripts/redact.py` and `scripts/log_scan.py` are adapted from
`Lelekhoa1812/Liam-SKILL.MD` at `91ccbeb191103efc82cc5c86802b691f188d383b` (MIT).
Licence: [LICENSE-liam-skill-md.txt](../scripts/LICENSE-liam-skill-md.txt).
