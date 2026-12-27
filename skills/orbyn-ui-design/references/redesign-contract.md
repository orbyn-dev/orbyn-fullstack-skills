# Preserve behavior through a visual change

Use when modifying an existing UI's appearance or composition. Adapted from
Hallmark's redesign method, with Orbyn's ownership and verification boundaries;
see the [source record](hallmark-source.md) and [MIT notice](hallmark-LICENSE.txt).

## Translate the requested change

- **Bolder** — make one meaningful element lead. Check whether the new grouping
  or scale still directs attention when you blur the detail.
- **Quieter** — reduce competing accents and motion. Keep the identifying cue,
  selected state, focus and error signals easy to spot.
- **Simpler** — remove repetition first. Walk the less common path afterward
  to catch lost choices or recovery steps.

For type changes, inspect phrase breaks across widths and check that real
mixed-case labels look centered beside icons at each affected control size.
Compare the fallback and loaded faces before adjusting spacing.

## Establish the before state

Resolve audit, polish, restyle or redesign scope using the
[visual-direction method](visual-direction.md). Inspect the actual owning
components and routes, including existing uncommitted changes. Preserve others'
work; do not require the human to stash or commit merely to begin scoped work.

Record the contracts affected by the requested change, with source locations and
relevant rendered evidence when available:

- Routes, links and deep links, form fields and validation, keyboard behavior,
  focus/selection, component props, stable IDs and test hooks.
- Requests, event handlers, permission checks, loading/errors, draft retention,
  retry and cancellation, persistence and analytics/consent behavior.
- Content, legal/consent wording, prices and factual claims, asset credits,
  brand tokens and supported responsive/native behavior.

Use a compact checklist or existing tests, not a mandatory exhaustive new schema.
Counted links or fields are only a smoke check: keeping an `href` or handler name
does not prove the destination, payload, effect or authority remains correct.
Flag dubious existing facts as unverified rather than certifying or silently
rewriting them. Copy changes follow the content owner and authorized scope.

- **Baseline-diffed design-language drift:** before editing, snapshot existing
  `font-family` and non-pill `border-radius` sets with
  `python3 skills/orbyn-ui-design/scripts/ui_check.py <paths> --save-baseline <file>`,
  then compare after edits with `--baseline <file>`. That automated diff reports
  newly added `font-family` values (`font-family-drift`), newly added non-pill
  `border-radius` values (`radius-scale-drift`), and `baseline_drift.total_non_pill_radii`
  without blaming untouched legacy styles; during visual/source review, also inspect
  for `> 5` distinct non-pill radii overall, decorative card-edge border strips, and
  unbacked `> 6 KiB` inline SVGs.
- **Starter-dialect inertia and over-correction checks:** verify that a restyle or
  redesign sets spacing steps, corner radii, border widths, and control dimensions
  from the chosen design direction rather than swapping brand colors over more than
  75% untouched starter defaults. Flag anti-slop over-corrections during diff review,
  including repeated `<dl>` ledger grids on every section, photo-stuffing where a
  non-photo anchor fits better, gradient-filled display headings, and decorative
  four-KPI-card rows.

## Change the owner and exercise the contract

Edit the owning component, shared token or layout rather than appending an
override for each symptom. Keep component logic and public contracts unless
their change is explicitly part of the task. An authorized refactor may move or
remove code with callers migrated and evidence; do not forbid all deletions or
hide one behind a cosmetic request. Document deliberate contract changes.

- When a redesign retires or moves a surface, co-locate or remove its orphaned
  selectors from global stylesheets and run an import-graph reachability check from
  real app entrypoints to delete dead files and tests (or flag preview-only
  leftovers for explicit retirement sign-off).
- **Mandatory Zero-Legacy Sweep final phase:** a redesign or UI migration is not
  complete when only hero screens look right—run a final codebase sweep across
  every feature folder and stylesheet verifying **0** leftover retired legacy
  primitives or classes, **0** unstyled raw browser controls (such as `<select>`
  or `<input type="checkbox">`) where custom primitives are the migration
  target, and **0** unmigrated legacy stylesheets, backed by before/after
  captures across every supported theme (for example Light/Dark/Dim) before ship
  sign-off.
- **Hunt-and-file Performance & Leak gate on every UI PR:** while touching any
  screen or module, actively check for uncleaned SSE/WebSocket/timer/rAF/terminal
  handles, unbounded in-memory arrays, wasted streaming/typing re-renders,
  unvirtualized large lists, layout thrashing, non-composited animations, and
  waterfall fetches—when implementing, fix small leaks inline and record or
  propose deeper ones as tracked `perf(...)` follow-up issues (with `file:line`,
  impact, and proposed fix); in audit-only mode, report them without editing
  files.
- **Data depth before cosmetic polish:** when a settled layout still reads flat or
  generic, avoid surface padding such as deeper shadows, tweaked border radii,
  token churn, or decorative motion. Pick the single weakest, sparse component
  and enrich it with real domain fields, exact unrounded figures, identifiers,
  timestamps, or missing edge and failure states, verifying that upgrade before
  moving to the next element.

For stateful controls, inspect applicable default, hover, keyboard focus, active,
disabled, loading, error and success states. Not every element has all states.
Explain unavailable actions, associate errors with fields and keep draft content
through recoverable failures. A styled disabled control must also prevent the
action; an ARIA attribute alone supplies no event handling. Success reflects the
actual operation's result, or is visibly labelled as a simulation in a prototype.

Compare before and after on the same route, data and viewport for the changed
risks. Capture both states from an equivalent neutral start—unselected,
collapsed, and unfiltered—so pre-opened panels or active selections never
overstate scannability; if changing the initial selection, sort order, or filter
is itself the requested feature, disclose that new default explicitly and verify
both versions from a neutral baseline as well. Exercise preserved links/forms and relevant permissions and failure/retry
paths against the real backend when integration is in scope. Keep DOM assertions,
rendered inspection and API/persistence evidence separate. Do not weaken tests to
make a visual change appear compatible. Report unavailable native, browser or
backend evidence precisely.

For audit-only requests, return findings with source/state, severity, reproduction
and the smallest useful correction; leave product files unchanged. For an
implementation, return what changed, what was deliberately preserved or removed,
the comparison artifact/route, checks and remaining gaps. Keep pending previews
and captures according to the existing
[artifact lifecycle](../../orbyn-workflow/references/artifact-lifecycle.md).
