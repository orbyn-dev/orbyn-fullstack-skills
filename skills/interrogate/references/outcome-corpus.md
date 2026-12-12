# Measure review against outcomes

Use this after a change causes an incident, revert, fix-forward, blocked canary or
public issue, and when deciding whether a review checklist still earns its keep.
The result is a catch rate with a visible denominator and a shorter list of review
rules that observed outcomes support.

## What it is

An outcome corpus is a private ledger of changes that caused an observed outcome.
It belongs to the consuming project, beside its incident records, Git history and
canary data. It is not a shared library dataset, and this library ships no rows.
The method is shared; the evidence stays private.

Three questions the corpus answers:

- Did review catch the changes that later hurt users?
- Which checklist items have evidence behind them, and which are habit?
- Which safe changes did a gate wrongly block?

## Sources

| Source | Include when |
| --- | --- |
| Incident | A user-visible failure has a timeline and an identifiable causing change. |
| Public issue | A reported defect has user impact and a fix or workaround. |
| Revert | A merged change was reverted, with the revert linked to the original change. |
| Fix-forward | A later fix names the earlier change and the escaped behavior. |
| Failed canary promotion | A canary blocked a promotion for a defect the earlier gate missed. |
| Safe-blocked change | A gate blocked a change that was later shown to be safe; this is a false positive, not a catch. |

A change enters the corpus only when the project can name both the causing change
and the observed outcome. A suspicion, a review comment or a style disagreement is
a lead, not a row.

## Schema

Keep one row per causing change. The fields work in JSON, CSV or the project's
tracker. Each row is one unique causing change, so the catch-rate denominator
counts changes, not outcome events.

| Field | Required | Meaning |
| --- | --- | --- |
| `change` | yes | Causing change SHA, 7 to 40 hexadecimal characters. |
| `signal` | yes | `incident`, `revert`, `fix-forward`, `canary-block`, `public-issue` or `safe-blocked`. |
| `impact` | yes | One line naming who or what was affected; no private text. |
| `path` | yes | Causing path or stable area name, used for per-path counts. |
| `review` | yes | `caught`, `missed` or `unknown` from replaying the change through the named gate. |
| `gate` | when replaying | The checklist item, review rule or automated check used in the replay. |
| `evidence` | when available | Issue, incident or revert link or identifier; keep the private target in the project. |
| `date` | yes | Outcome date as `YYYY-MM-DD`. |
| `notes` | optional | Short context, override or evidence gap; no private issue text. |

`review` records the replay result, not the reviewer's memory. Build rows with
`unknown` until the change has been replayed; then record `caught` or `missed`.
A change the original review flagged but shipped anyway keeps that override in
`notes`. For `safe-blocked`, the signal marks the false positive, and every
`safe-blocked` row stays out of catch-rate arithmetic.

The [ledger helper](../../orbyn-workflow/scripts/outcome_ledger.py) writes the
JSON-array form, validates each field and prints the counts and catch rate.

## Build the corpus

1. **Fix the window.** Use the last 12 months. Record the start date, end date and
   every system searched, such as the incident tracker, Git history, canary log and
   issue tracker. A different window is a different corpus; say which one you used.
2. **Collect candidate outcomes.** Search the sources above for user impact. Read
   revert and fix-forward messages for the original SHA, and read the canary log for
   promotions that failed. Keep the search queries so the next build can repeat them.
3. **Map each outcome to the causing change.** Use the revert parent, the fix
   message, `git blame`, the incident timeline and the deploy record. When several
   changes are plausible, keep the one the evidence supports and note the doubt.
   When no single change can be named, count it as an unattributed coverage gap
   outside the corpus; do not invent a SHA.
4. **Deduplicate.** One incident can produce an issue, a revert and a fix-forward.
   Keep one row per causing change, merge the incident, revert and fix-forward
   evidence into that one row, keep the strongest signal, and count the merged
   outcomes in the coverage totals.
5. **Classify the signal.** Use the strongest observable outcome: an incident with
   user impact outranks a revert that prevented one, which outranks a fix-forward.
   Do not upgrade a row because a review comment was severe.
6. **Include safe changes.** Add the changes a gate blocked that were later shown to
   be safe. They measure false positives and stop the corpus from rewarding a gate
   that blocks everything.
7. **Record coverage and missing evidence.** Count outcomes found, mapped,
   unattributed, deduplicated and replayable, and list the trackers, periods or
   canaries you could not read. Put `unknown` in `review` when the change, base or
   gate evidence is gone.
8. **Keep private data private.** Keep incident details, customer names, logs and
   links in the consuming project. The shared skill gets the method and synthetic
   examples only, never a copied issue or a private row.

## Replay against the current gate

1. **Pin the corpus revision.** Record the row count, the replay date and the Git
   commit if the corpus is stored in the repository. Every reported rate names this
   revision.
2. **Replay the causing diff.** Apply the current checklist or automated check to
   the original change, at its base, without the outcome knowledge. For a human
   checklist, give the reviewer the same rubric and no sight of the incident. Record
   `caught` when the gate flags the defect and `missed` when it does not.
3. **Keep unreplayable rows unknown.** An old dependency, a deleted service or a
   missing diff is an evidence gap, not a miss. Report it separately.
4. **Compute the catch rate.** Use `caught / (caught + missed)`. Unknown rows and
   `safe-blocked` rows are outside the denominator. Report the numerator, the
   denominator and the corpus revision, for example `3 caught / 5 decided
   (revision 2026-12-10, 17 rows)`.
5. **Count false positives.** Report the number of safe changes the gate blocked,
   with the number of safe changes replayed as the denominator when it is known.
   A false-positive count without a denominator is a raw count, not a rate.
6. **Change one rule.** Add or tighten one checklist item or check that flags the
   original change, and show that it passes a legitimate adjacent change. Where an
   automated test is the durable guard, backfill it from the fix history with the
   [suite audit](../../tdd/references/suite-audit.md). A rule nothing enforces is
   judgment, so say that.
7. **Replay again.** Re-run the corpus at the new revision and report the before and
   after rate with both denominators. A rate from a changed corpus cannot be
   compared with the old one.
8. **Keep comments out of the label set.** A review comment is a lead. The outcome,
   the revert or the reproduced test is the label. Never turn one subjective comment
   into a corpus row or a saved lesson without recurrence or an observed outcome.

## Worked example (synthetic)

A notes API adds an optional tenant filter to its list endpoint. Review approves the
change because the permission check still runs. A week later, a request without the
filter returns notes from every tenant. The change is reverted.

The first row:

| Field | Value |
| --- | --- |
| `change` | `a1b2c3d` |
| `signal` | `revert` |
| `impact` | Cross-tenant note list |
| `path` | `notes/query.py` |
| `review` | `unknown` before replay |
| `gate` | Review checklist: tenant-scoped queries |
| `evidence` | `INC-41` |
| `date` | `2026-11-18` |

Replay at corpus revision 1: the checklist checks that permission is enforced, but
not that an omitted filter defaults to the caller's tenant, so the change is
`missed`. The report is `0 caught / 1 decided`, which is below the five-outcome
threshold: `insufficient-data`, four more decided outcomes needed.

The team adds one item: "A new list or query filter defaults to the caller's tenant;
a missing filter has a test." The item flags the original diff, where `tenant is
None` adds no predicate, and it passes a legitimate adjacent change that requires an
explicit tenant argument. Replay at revision 2 marks the row `caught`. The report is
now `1 caught / 1 decided`, still `insufficient-data`, so it is a reason to keep
replaying, not a claim that review now catches tenant leaks.

## Limits

- **Small sample.** Below five decided outcomes, report `insufficient-data` and the
  number still needed. A rate from two or three rows is an anecdote.
- **Selection bias.** The corpus contains outcomes someone noticed and recorded.
  Silent defects, unread trackers and unlogged canaries are absent, so the rate is
  not the gate's true sensitivity.
- **Replay is not production.** A rule that flags an old diff proves it can flag that
  shape. It does not prove future coverage; an automated check or a behavior test
  does more than a paragraph.
- **A caught defect is not proof of future coverage.** It shows one change in the
  corpus was flagged at one revision. Re-run after the code or checklist changes.
- **Missing evidence stays `unknown`.** Do not guess `caught` or `missed` to make the
  denominator look complete.
- **A rate is not a target by itself.** A gate can raise its catch rate by blocking
  more safe changes; report the false-positive count beside it.
- **Rules drift.** Record the corpus revision and replay date. Mixing revisions
  produces a number that measures the corpus, not the gate.
- **Private data stays private.** Never copy incident text, customer details or
  private links into a shared skill, commit message or public issue.

## Read next

- [Backfill tests from fix history](../../tdd/references/suite-audit.md) turns a
  replayed miss into a regression test at the program's edge.
- [outcome_ledger.py](../../orbyn-workflow/scripts/outcome_ledger.py) records the
  JSON-array corpus and prints the catch-rate report.
- [diff-review.md](diff-review.md) runs the replay as a file-by-file review with
  coverage and fact-checked findings.

Reviewed inspiration, observed 2026-12-10: [Our PRs doubled every 45 days](https://claude.dev/blog/our-prs-doubled-every-45-days/). Independently authored; no source text imported.
