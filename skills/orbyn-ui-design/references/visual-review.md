# Review changed UI and hand it to a person

Use before capturing UI, briefing a visual inspector or presenting a preview.
Follow the consuming project's visual-review policy and the changed surface.

## Decide whether the change is visible

Trace what changed to the person using it. Look beyond file names. A formatter
can add text to a receipt. A stylesheet can change only an accessibility
technique while preserving every visible state.

- Identify the affected screen, trigger and state. Check displayed copy,
  layout, navigation, focus, scrolling and transient feedback. For mixed work,
  include each affected visible outcome even if most edits are internal.
- Compare the same state on the base and candidate. For a menu that wraps
  after a retry on a narrow screen, capture the open menu at that width after
  the retry. An idle desktop view misses the change. For timing or motion, add
  interaction evidence where still images miss the effect.
- For a nonvisual change, give the reason and the relevant check. For example,
  a screen-reader name change with unchanged visible text and focus behavior
  calls for an accessible-name check. Follow the project's evidence rules.
  If the diff is inconclusive, inspect the affected state or report the gap.

## Choose proportional evidence

Choose the [evidence surface](prototypes.md#choose-the-evidence-surface-before-building)
before building a harness or capturing UI. Identify the loaded candidate/window and
adapters, honoring actual-app intent or reporting its blocker. Use proportional
evidence, avoiding a blanket sweep for unrelated changes. Use tests/API evidence
for functional behavior and reuse valid prior UI evidence. For a material
layout/interaction risk or reproduced visual defect, inspect the relevant flow when
authorized.

Choose only cases relevant to the named risk, and leave unchanged states and screens
out of the matrix. Stop when those cases are checked. Verify actual CSS viewport,
zoom, and screenshot provenance before diagnosing a cropped or scaled image.

Before reusing a capture, identify its build or revision and check for changes
to the route, shared components and resolved tokens since then. Recapture the
affected state if its appearance may have changed. If freshness is unknown,
label the image historical and leave current appearance unverified.

For a critique, first record where your eye lands, what seems actionable and
where you hesitate. Then compare automated findings with that reading. Check
disagreements against the rendered state and applicable requirements. Keep
reproduced issues a tool missed and explain any dismissed warning.

Inspect usability directly: review density, discoverability, and task completion as
well as containment, because passing builds, DOM dimensions and screenshot metadata
miss these. Before packaging a web-backed (WebView) desktop build, verify live
rendered browser views at desktop and minimum window widths to catch CSS grid
header drift, action-bar misalignment, horizontal table overflow, and unstyled
controls that typechecks and unit tests miss. Browser checks remain distinct from
installed-native verification, which must run on the native surface because
browser review does not cover it. On rendered web pages, also check single-line
desktop nav wrapping, scrolled header separation, below-the-fold desktop scroll
captures, zero clipped display words at narrow phone width (`390x844`), and—on
`375–390px` screens with interactive estimators or calculators—both a live output
that remains visible while editing inputs and a primary visual centerpiece inside
the opening viewport. For pinned or scroll-driven showcases, inspect captures at
every half-viewport scroll increment across section hand-overs to catch dead
wordless frames, leftover cropped image or card edge stubs from preceding bands,
simultaneous adjacent scroll beats, and text clipped inside pinned containers.
Inspect rendered image assets directly for subject fit, lighting match, and
material/palette harmony (verifying missing portraits use a disclosed stand-in
photo, silhouette, or monogram rather than flat color slabs), and flag
starter-dialect inertia (palette swaps leaving `> 75%` of spacing, radius, and
control structure at starter defaults) or anti-slop over-corrections (repeated
`<dl>` ledger grids across sections, photo-stuffing on non-photo directions,
gradient-filled display text, or decorative four-KPI-card strips).

Example: a desktop build showed the native macOS title bar (traffic lights and the
app name) above the app's own toolbar, so the window had two title bars. Every
browser review passed, because the preview has no OS chrome; only a screenshot of
the built window showed it. A change to window chrome, title bar or app shell is
therefore checked on the built window, and the window config gets a test.
To compare a whole set of designs with the built product, run a
[design drift check](../../architect/references/design-drift.md#designs-against-the-built-product).

- **User screen-recording and walkthrough intake:** accept a short user screen
  recording or real-world walkthrough video as primary review evidence. Extract key
  timestamped frames (and spoken or captioned notes) where the user points out what
  feels right or off, map each timestamp to the owning component or state, confirm the
  reproduction against source, and fix the verified issues in one targeted pass.

## Brief an independent inspector

If an independent visual role is requested, use the session/subagent topology in
[coordination](../../orbyn-workflow/references/project-policy.md#delegation-and-host-configuration).
Give that inspector the candidate checkout/ref, URLs, exact states, viewport sizes,
themes, and a Markdown report destination. Specify whether its assignment is
capture-only or includes analysis, following the user's current authorization.
Report delegated pixel review as delegated; do not label it personal inspection.

## Fix, recheck and report

Fix reproduced problems and request a targeted recheck. Cap visual polish and
repair loops at **2–3 bounded rounds** before stopping and reporting remaining open
findings. Retain failed attempts and unverified states. If browser permission or
export is rejected, report the blocked action and use an allowed handoff; do not
bypass it through another browser, port, transport, or indirect export. Integrate
a scoped checkpoint only when its acceptance evidence supports it, and report it
as a checkpoint rather than the whole task. Include a compact pre-publish handoff
ledger (`Verify before publishing:`) listing every stand-in photo, `.example`
contact, assumed hour or price, deferred canonical domain, client-supplied
asset slot, and any design-suggested guarantee, service tier, or policy
commitment flagged as explicit "proposals to confirm" so unconfirmed offers
never read as verified client facts.

## Keep design records true to the build

- **Retire a string everywhere.** Screens in a design file that embed the same
  block keep old text when one screen changes. Before a design change ships, search
  the whole design file for each retired string and have the edit script assert it
  now appears zero times.
- **Mark a design as shipped from the build.** Before you change a screen's status
  from planned to shipped, read the shipped user-visible strings and test names and
  compare them with the screen. Redraw the differences in the same change. Leave
  unbuilt screens planned, with a note that says why.

## Deliver a preview the human can use

When presenting new or changed UI for human design review, offer or reuse the live
feedback method in [review packages](review-packages.md), without requiring a
separate invocation. Reuse an existing component preview for a small button change;
respect audit-only requests and avoid rebuilding unchanged pages. For requested
interactive comments, settings or durable records, deliver that path. Cover each
affected page, component/instance and control; bind feedback to actual source/state
and separate browser draft, submitted feedback, repo save and accepted design
decisions. Keep requested durable source/settings/reviews with the consuming design
owner, then reconcile its existing design document and focused regressions within
scope.

For a requested prototype or preview, produce the actual app route/story or a
self-contained HTML artifact as appropriate, open it with supported host tools when
possible, and provide the verified link plus states to try. Follow the
[prototype method](prototypes.md) for deterministic demo controls, simulation labels,
rendering evidence and transfer into the real frontend/backend.

For stateful flows, use [behavior preview](behavior-preview.md) to connect relevant
scenarios, state/rule IDs and actual checks. Hand lifecycle statecharts to `architect`
and critical property checks or drift to `tdd`; retain visual, model and
implementation evidence separately. Small visual work stays small.

Use the [artifact lifecycle](../../orbyn-workflow/references/artifact-lifecycle.md)
for storage, server lifetime and cleanup. Confirm the human can exercise the
interaction; a source file or screenshot alone leaves that open.

- **Short, privacy-safe PR demo clips:** When recording a UI or motion clip for
  a PR, use isolated fictional data (never real user databases, tokens, or
  private repos), keep the clip short and light (under ~12 seconds and ~1.5 MB,
  trimming dead thinking pauses), watch the clip and inspect a full-size
  frame/poster for blank frames or leaked data before sharing, and upload or
  link it in the PR body without committing it to the repo.
- **Side-by-side PR visuals:** Present UI or user-visible PR media with the
  plain-English summary and `| Before | After |` table in
  [PR delivery](../../orbyn-workflow/playbooks/opening-a-pr.md#keep-prs-small-and-open-drafts-early).

## Audit an existing surface from evidence

Use for "review/refine/clean up this UI" or a design handoff, not for a change
you are verifying. Read-only on product source: write nothing except a plan
folder the user names or approves, and record documentation changes in the plan
for its executor. This is a focused design-consistency critique; a comprehensive
multi-flow fault inventory follows the [UX audit](ux-audit.md), which this method's
three-finding limit does not truncate.

1. **Select the surface.** Honor the stated scope; otherwise one deployable app
   and one surface family for a main task. Say what you picked. Trace from routes
   and layouts through components, variants and resolved tokens. A link counts
   only if proven by render, import, props, config or inheritance; similar names
   or proximity do not.
2. **Reconstruct the product's own system.** Check the design document and local
   guidance. Use one only if it is current and governs this surface; drafts and
   migrations are intent. Resolve tokens and variants on the traced path. Missing
   documentation is not a finding. Note audited surface, sources, documented
   decisions, owners and consumers, explicit exceptions (`None documented` if no
   source names one).
3. **Prove each finding.** Candidates from search or repetition are not findings.
   Keep one only with all three: a binding rule for this property and scope (or a
   direct contradiction within one task); proof the owner or value reaches the
   surface at runtime; one correction the evidence determines, naming the token,
   variant or exemplar. Reject candidates that need invented intent or offer
   alternatives. Source proves token, type, colour, spacing, layout, copy and
   variant violations. Hierarchy, density, clarity and discoverability need a
   screenshot or user evidence. Drop functional bugs, accessibility semantics,
   routes and performance unless asked.
4. **Vet.** Re-open every cited line and try to falsify it. Delete a candidate
   when it mismatches the code, the rule does not govern it, a deliberate reason
   exists, several corrections fit or another finding shares its root cause.
   - **Pre-flag slop gate:** before reporting visual or layout choices as generic
     template slop, check whether they are execution-sensitive—backed by real
     brand identity or genuine domain structure—and drop supported matches. Keep
     unconditional content fakes: hollow slogans, padded filler verbs, unsourced
     claims or numbers, and missing loading, empty, or error states.
5. **Report.** Top three at most, ordered by confidence, user impact, reach and
   cost: a table of problem, evidence, one proposed change, scope, confidence.
   Then one "improve first" pick, or "No supported findings were found." Ask
   which to plan; never implement unasked.
6. **Write plans** for selected findings, one per change. A plan is self-contained
   because its executor has not seen this audit: outcome, commit written against,
   evidence chain (surface, problem, design evidence, owner, affected surfaces,
   uncertainty), design decision, reuse (tokens, components, exemplar path; a new
   primitive only with proof the system cannot express it), numbered changes with
   path, change, what to preserve and how to verify, scope (inherit, verify,
   exclude), validation (task, states and viewports, reuse check, exact repository
   command), stop conditions, and the decision to record in design documentation
   after acceptance. Re-open sources first and reconcile an existing plan rather
   than duplicate it.

## Check for objective defects

Run `python3 scripts/ui_check.py <source>` from the skill folder before review. Exit 1 means
an image with no alternative text or disabled zoom. Everything else is a warning to read
against the code: focus rings removed, buttons and links with no name, clickable `div`s,
positive `tabIndex`, `transition: all` and missing reduced-motion support. Opt-in flags add
extra warning checks: `--hygiene` (placeholder residue, dead forms, missing `<img>` dimensions,
unmuted autoplay `<video>`, missing `<html lang>`, duplicate/identical title and description),
`--check-assets` with `--max-image-kib` (default `400`, raster header and size-budget checks),
`--motion-budget <ms>` (project-supplied budget; infinite loops exempt; spring settle estimate),
and `--save-baseline` / `--baseline` (CSS `font-family` and non-pill `border-radius` drift;
also tracks motion durations and easings via `motion-token-drift`).
The report lists skipped files, and counts raw controls beside shared ones, which shows drift
worth tidying.

It judges no taste, and a pass says nothing about how the screen looks, so it never replaces
this review. On one real application it gave no errors and 7 warnings, of which 4 were real
candidates: a focus style on a wrapper with a different name still reads as missing.

## Adversarial UX and UI-perf sweeps

When sweeping an app for UI speed and polish wins—redundant client re-renders
or fetches, oversized bundles or images, layout thrash, unvirtualized long lists,
or sluggish interactions—run an adversarial build loop:

- **Disprove before building:** send every proposed fix to a separate read-only
  reviewer first to **try to disprove the win** (checking whether complexity or
  visual risk outweighs the measured gain); build **only survivors**, **one
  small PR per visual win**.
- **"UI/UX Win" scorecard:** open each PR with a scorecard containing
  side-by-side `| Before | After |` screenshots or captures, the concrete
  measured UX delta (CLS, INP, bundle KB, or click/step count), and explicit
  merge risk (`low`, `medium`, or `high`); rank multi-PR sweeps **high win + low
  risk at the top** in a table.
- **Hard human-review fence:** changes touching **brand identity, primary
  navigation, checkout/billing, auth, or destructive confirmation dialogs**
  always wait for explicit human design/owner review (and never merge any PR
  without explicit owner authorization).
- **Fresh-perspective stop loop:** when one pass runs dry, prompt a fresh
  read-only reviewer with one new UX angle (e.g., *"where else do users wait,
  lose focus, or hit dead ends?"*); stop automatically when **two consecutive
  rounds** find nothing worth shipping.
