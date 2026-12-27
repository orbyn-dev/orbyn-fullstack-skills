# Choose and carry a visual direction

Use for a new screen/site, a requested redesign, or a visual-quality review.
For a small fix, preserve the existing direction and inspect only its affected
states. This method is adapted from Hallmark; see the pinned
[source record](hallmark-source.md) and [MIT notice](hallmark-LICENSE.txt).
It is maintained as part of Orbyn UI design and needs no upstream installation.

## Start with the actual job and material

Identify the audience, primary task, surface and requested depth: audit, polish,
restyle, or redesign. Audit produces findings; polish fixes local defects;
restyle changes visual tokens while retaining composition; redesign can change
composition within the user's scope. Do not expand a button fix into a new site.

Inspect existing design guidance, component/token owners and real content before
asking questions. Use supplied answers and reasonable stated assumptions for
reversible choices; ask only when an unresolved decision materially changes the
outcome. Brand values come from project files or authorized primary sources,
never a remembered hex value or an inferred logo. Existing brand and accessibility
requirements constrain the direction even when a fashionable alternative differs.

Inventory usable material: product views, words, images and verified facts. Mark
missing proof explicitly. Do not invent customers, quotes, prices, availability,
usage counts or successful transactions. Synthetic prototype data must be labelled.
Use a real product view when available and authorized; a fabricated browser frame
or screenshot cannot establish implemented functionality. Check each external
asset's own license and required attribution; a repository's MIT license does not
automatically cover linked photography, fonts, marks or third-party artwork.

On mixed screens, decide what each region helps the person do. In a work
area, keep familiar controls and navigation predictable. In a reading area,
give the text a comfortable measure and put visual character in the surrounding
frame. At a decision point, lead with the evidence, trade-offs and next action.
A pricing comparison may invite exploration while its checkout form stays
familiar.

## Make the composition specific

For a consequential new direction, sketch two or three genuinely different
options briefly, then choose using the person's task, content and brand. A routine
screen in an established app normally needs one consistent extension, not a theme
competition. Record a short rationale with the prototype or existing design note:

- Task and primary action; facts and material available or missing.
- Chosen idea and why this content benefits from it.
- Type roles, color roles, spacing/density, grid and motion behavior.
- Existing contracts to preserve and the view/state that will test the choice.

Separate identity from composition. If the look is open, compare directions
by what the audience recognizes and how clearly each explains the product.
If the look is settled but the layout is open, keep type, palette and real
content constant. Try different starting points, such as a timeline or an
exception list. At the intended viewport, can someone tell what to do from
the screen alone?

For a service page, the primary action may be booking an available appointment;
for an operations screen, it may be resolving one failed job without losing its
queue context. Let those jobs determine the order and forms of content. Do not
force app screens into a marketing hero, three feature cards and a signup footer.
Nor should a table become cards when scanning and comparison require aligned rows.

Use one salient idea grounded in the subject: for example, an editable route map
for a route planner, or clear availability and booking controls for a workshop.
Ask whether substituting another product's name would leave every design decision
unchanged. If so, strengthen the content and hierarchy rather than adding ornament.
Novelty is useful only when it improves comprehension, identity or task completion.

For a supplied colour reference or an unbranded palette decision, use the
[semantic-colour method](colour-palettes.md) to separate confirmed labels from
role proposals, unknowns and actual contrast evidence. Keep existing target tokens
unless their change is in scope; a swatch collection is not a complete UI theme.
To distil a visual reference into a live specimen canvas (`taste/`) or build from
one—with full fidelity only for own/licensed work and an abstract token/material
study for third-party references—use [taste canvas](taste-canvas.md).

## Turn the direction into a coherent system

Reuse the project's tokens and components. If none exist, define a small set of
semantic color, typography and spacing roles; do not create competing global
token files. Carry the same roles across routes. Vary composition with content,
not the brand palette on each page. Choose readable line lengths and a clear
type hierarchy; preserve the project's dense or spacious task requirements.

Before extracting a shared component, compare what each instance does, its
states and how it should change over time. A filter chip and a read-only
status badge can share shape tokens while keeping separate behavior and
accessibility semantics.

Give groups an explicit relationship through alignment, spacing, type or a
surface. Remove nested boxes, redundant labels and competing actions where they
obscure that relationship. Gradients, serif headings, uppercase labels and cards
are design choices, not universal defects: assess their purpose and readability.
Do not impose fixed section counts, word budgets or a favorite font on every app.

Inspect representative real content at narrow and wide sizes, including long
labels. Fix the overflow's owner; hiding page overflow can conceal unreachable
controls. Use flexible grid/flex tracks and deliberate table scrolling where
needed. Respect reduced motion and preserve essential content without decorative
animation. Avoid broad transitions and layout-shifting state feedback. Keep
focus, errors and progress immediately understandable.

Render one representative slice early when it can settle the direction cheaply:
the primary task area and an important failure/empty state, or the opening of a
marketing page. Inspect it before multiplying the pattern across screens. Use the
[prototype method](prototypes.md) for a usable HTML/app/native preview and its
storage/lifetime; no mandatory hero review or separate agent is implied.

For consequential concept comparisons, keep the same task/material and explain how
each concept changes hierarchy, typography and interaction. Render the primary
path and relevant failure state with fonts ready at the intended viewport; record
critique → revision → targeted recheck. These are selective Orbyn review choices,
not a fixed three-concept ritual, Apple-font prescription or universal card ban.
Submitted feedback and durable design decisions use [review packages](review-packages.md).
Reviewed inspiration: [Tobi's design-process article](https://x.com/tobiadonadon_/status/2106430529113301163),
read in the source research on 30 October 2026. No underlying skill implementation,
license or claimed results were verified; no article/skill text or assets imported.
Existing Hallmark adaptation notices remain applicable.

Never redesign a brand mark unasked. When a logo or mark is in scope, study the named
references, confirm the direction on a sheet of options before building, and keep 3D
for hero visuals, not marks.

## Commit to a direction, not a default

For a new screen or site with no established look, name the direction in a phrase before
styling (for example "quiet editorial", "dense instrument panel", "warm and tactile") and let
type, colour, spacing and motion all serve it. A bold or a restrained direction both work;
what fails is a mix chosen by habit. Spend the effort on one or two memorable details (a
headline treatment, a dominant colour, one orchestrated entrance) over many small effects.
Match code complexity to the look: restraint needs precise spacing and type, richness needs
the matching motion and layering.

Treat the unexamined defaults as signals to revisit: a purple gradient on white, the stock
sans at stock sizes, evenly weighted cards in a grid, an accent applied everywhere,
unmotivated warm-cream editorial clones (outside intentional paper/editorial brands),
blurry radial-gradient hero glows or floating orbs (outside deliberate layered atmosphere),
and gratuitous retro dither, halftone, or noise hero grounds without a brand or material
rationale. Pick differently from your last design for similar content. An established product
keeps its own direction and the house style stays the starting point for a new app without
one; for thirteen original, contrast-verified visual families beyond that monochrome
baseline, see [design archetypes](archetypes/README.md).
If the user explicitly requests generated raster imagery or video rather than code-drawn visuals, see [media prompts](media-prompts.md).

- **Category design-language calibration:** before setting tokens, inspect
  three to five live category peers—including local competitors and global
  category leaders—across surface polarity, chroma intensity, primary typeface
  class, text density, corner radius, leading visual medium, opening layout, and
  motion level. Treat authentic industry idioms (such as dark developer tools,
  compact public or technical utilities, raw brutalist layouts, and quiet
  editorial publications) as legitimate design languages when crafted beyond an
  untouched starter default. Anchor tokens and opening composition in those
  shared category norms unless the brief explicitly justifies one or two named
  departures.
- **Expression register decoupled from interaction depth:** separate visual
  expression register (ranging from calm utilitarian workspaces and composed
  marketing pages to high-expression art-directed showcases and experimental
  scenes) from functional interaction depth. Require explicit audience, brand,
  content, and asset fit before pushing to maximum visual expression, while
  still equipping restrained pages with rich live tools when the primary task
  needs user input. Seed interactive calculators or estimators with clearly
  labelled sample rates and assumptions instead of bare `[n]` or `—` stubs,
  and keep the primary visual centerpiece visible in the opening viewport at
  both desktop and `375–390px` mobile widths rather than dropping it beneath
  stacked inputs.
- **Business-kind restraint:** match visual grammar to the subject. Technical and
  developer products may use live UI fragments, structured diagrams, or restrained
  canvas/shader grounds—though retro dither, halftone, and noise grounds still need an
  explicit brand or material rationale rather than acting as filler; calm place, local
  service, and non-technical product sites belong on flat grounds with real photography—no
  shader, grain, dither, or duotone overlays on top of photos, and no automatic
  dark-moody hero.
- **Anchor-first multi-reference coherence:** when consulting multiple layout
  references, designate **one anchor** that owns palette, typography, radii,
  spacing, and card/button language; let secondary references inform macro layout
  geometry only.
- **Use ready-made assets for model weak spots:** choose a clean visual style models
  execute reliably, and pull vetted ready-made parts—established icon libraries, real
  vector brand logos, and vetted UI or 3D kits (honoring their licenses)—rather than
  making the model hand-craft notoriously weak areas from scratch (complex human
  faces, bespoke icon sets, or custom physics).
- **Starter-dialect inertia and over-correction tells:** watch for palette-only
  swaps that update brand colors while leaving more than 75% of spacing steps,
  corner radii, border rules, and control heights at untouched starter defaults,
  as well as anti-slop over-corrections—repeating `<dl>` ledger grids on every
  section, forcing photographs into sections where typography, color, or a
  diagram leads better, gradient-filled display headings, or decorative
  four-KPI-card rows.

Reviewed inspiration, observed 2026-11-09: [Anthropic frontend-design](https://github.com/anthropics/skills/tree/2c5958ecac7cee2b583967a2c4981d0f4a75c579/skills/frontend-design) (Apache-2.0). Independently written; no upstream text imported.
Reviewed inspiration, observed 2026-12-28: `agshinrajabov/no-slop-design` at `ae2ecc20970ff982a7f2cc7b145d859e1df9ef21` (MIT; independently written category design-language calibration, expression-register and mobile estimator guidance, three-match visual filter, and starter-dialect/over-correction checks; no upstream text or scripts imported).

## Typefaces and loading

Choose type for the content, not from a favourite list. Shortlist two or three faces
in the class the idea calls for and judge them on the real headline set on the page,
by shape and colour; a name, reputation or subject association is not a reason. A
face every first answer reaches for by habit (generic UI sans, default serif, or
overused display picks like `Instrument Serif`) is fine when the project already uses
it, the user asked, or the content genuinely fits it; otherwise choose for the subject
and state why. Confirm the licence before using a non-free face; a font file keeps its
own licence.

- One display and one body face, or one family; an extra face carries one role, such
  as a wordmark. A wordmark set in the plain body weight reads as un-branded unless
  the body voice is the brand.
- Load only the weights used, with `font-display: swap`, preconnect to the host, and a
  metric-matched fallback (`size-adjust` and the ascent/descent/line-gap overrides) so
  the swap does not reflow the fold. Prefer one variable font to several statics.
- Set `font-synthesis: none` and load the real italic or bold a heading uses.
- If the brand face ships only 400 and 500, map semibold and bold to 500 in the font
  declarations rather than letting the browser synthesize a fake bold.
- Outside code, docs, or terminal tools, avoid introducing a third monospace face
  merely for prices, timers, or counters—apply `font-variant-numeric: tabular-nums`
  on the body family instead.
- Below the hero, keep body typography to roughly three tight size steps (a fourth
  only for dense tables or dashboards); use weight and colour for minor labels
  rather than extra intermediate sizes, hold consecutive paragraphs and lists on
  one body scale, keep reading measure `<= 65ch`, and avoid sub-`13px`
  (`0.8125rem`) copy above the fold.
- Inspect the page with fonts ready, as in the concept comparison below.

## Check a page composition

For a marketing or content page, scroll one screen at a time: each screen needs one
idea at a size that carries it. A screen holding only a heading and a line wants a
bigger visual, a statement, or a merge with its neighbour.

- Fix the container width and gutters once; align section edges to that grid.
- Section heads clearly outrank item titles, and body text stays at a readable size.
  An undersized heading is a common reason a page looks unfinished.
- Space follows mass: a large gap frames a large section and leaves a hole under a
  small one. Fix an empty-looking page with a bigger visual or fuller section, not a
  smaller gap.
- Add a steps section only for a process the visitor goes through, and a schedule
  only for times they pick or plan around. Skip both when the content has neither.
- Do not repeat one skeleton (head then block) in more than two neighbours; alternate
  dense sections with quiet ones; end on what the visitor came to do.
- Narrow widths stack in reading order; visuals keep aspect ratio; only a named rail
  or table scrolls sideways.
- Squint with the words blurred: each section still has a shape.
- **Hero-led page staging:** avoid defaulting every landing page to a 50/50 split
  hero beside right media and a bottom stat strip. Match staging to the subject—
  such as a centered display headline over a wide stage, a full-bleed `100dvh`
  takeover, a layered foreground subject, or poster typography. Let hero backdrops
  bleed cleanly to `y = 0` under a borderless header that acquires clear surface
  separation on scroll, with roughly 1–2 lines of hero support copy and one
  primary CTA.
- **Sticky header & fold check:** for non-bleed pages and scrolled header states,
  favour a steady opaque header with a clean `1px` bottom hairline over
  scroll-shrinking, flipping, or pill-morphing sticky bars; confirm the next
  section's heading does not peek into the initial hero fold.
- **Photography art direction:** keep lighting and colour grade consistent across
  a page's photo set. Omit apologetic captions below images and collapse stock
  credits into a single expandable footer link rather than a multi-link credit wall.
  Avoid gradient scrims over photos unless a calm edge achieves verified `4.5:1`
  contrast at both desktop and mobile crops. Provide responsive `<picture>` crops
  or explicit `object-position` focal points (`fetchpriority="high"` and eager
  loading on the hero, `loading="lazy"` + `decoding="async"` below the fold). Never
  present identifiable third-party signage or stock portraits as client staff; log
  stand-ins only in handoff notes. Check each selected or generated image against
  three criteria—subject fit (the actual setting or work rather than a loose
  lookalike), lighting match (consistent directional/ambient light across the
  page), and material/palette harmony (fits page tokens without heavy washes)—and
  inspect rendered assets before delivery. When real portraits are missing,
  represent absent people as people using a disclosed stand-in portrait, cropped
  silhouette, or type-led monogram rather than flat colored slabs.
- **Controls and copy hygiene:** use native selection controls (segmented toggle,
  tabs, radios, switches, `<select>`) instead of bordered button clusters ("button
  walls"). Avoid decorative non-interactive chips or badges above headings or over
  photography (reserve bordered pills for interactive controls or real status cells),
  and avoid stacking tiny uppercase tracked eyebrow labels above every section heading.
  Skip fake `01`/`02` heading prefixes without a real sequence, fake `"LIVE"` dots,
  redundant `"SCROLL"` cues, and generic sparkle icons as default AI or feature decoration
  (see [AI experience](ux-rules.md#ai-experience)). Reserve button arrows (`→`, `↗`, `←`)
  for directional, step-navigation, or external-link semantics rather than appending an
  arrow to every CTA. Avoid slapping colored left border stripes (`border-l-4` accent bars)
  onto every feature or stat card—reserve left rules for genuine blockquotes or semantic
  callouts. Prefer benefit-led headings over raw specs, skip `<br><em>` italic headline
  splits and single-italic-word emphasis clichés in display headlines, avoid decorative
  middle-dot tagline chains (`Fast · Simple · Secure`) in hero or feature copy (keep `·`
  for compact metadata pairs), and keep em-dashes out of generated microcopy where plain
  punctuation reads cleaner (while preserving user-supplied text verbatim).

Reviewed inspiration, observed 2026-12-07: `google-gemini/demolab` `skills/gemini-frontend-design` at `6a5e364114af46a31afd64f833a41e3d83271da6` (Apache-2.0; independently written hero staging, type scale, and anti-clutter guidance; no upstream text imported).
Reviewed inspiration, observed 2026-12-28: `Leonxlnx/taste-skill@033b4aa63209158a6a8dd90c8a20bc2e782efbca` (MIT), and observed 2026-12-07: `Leonxlnx/tastecode@746b8787142ecdc717da0a8d0d6c8c631aa2bea0` (Apache-2.0) — independently written; zero bundled upstream assets, icons, or photos.

## Check an app screen

A working screen is judged on familiarity, not on marketing composition.

- Borrow a theme's palette, faces and radius, not its layout. Use the accent for the
  primary action and the current selection; a second neutral carries panels.
- Keep the project's shell. Add a sidebar only past about seven destinations, and
  prefer inline editing or disclosure before a modal.
- Density is a design choice: tables before cards for comparable records, controls
  32 to 40px tall with a 44px touch target.
- Every region that loads data shows loading, empty, error and full states; draw the
  states the logic has and list the rest for the owner.
- Filters, tabs and pagination live in the URL; a destructive action is undone or
  confirmed. Motion marks state change, not decoration.
- A single component needs every interactive state (default, hover, focus-visible,
  active, disabled, loading, error, success) rendered in a labelled preview.
- A framework page renders through its dev server; say when the render check did not run.

## Design engineering craft bar

Surface appearance alone never settles UI quality. Judge non-trivial components
and flows across seven engineering checks: responsive affordances and feedback,
deliberate reuse boundaries, initial load speed and smooth frame pacing, parity
across target browsers, full input support (touch, mouse/fine pointer, keyboard),
respect for user settings (`prefers-reduced-motion`, `prefers-color-scheme`,
contrast, text zoom), and semantic access for assistive technology.

- **One-off vs reusable primitive:** decide early whether a piece belongs to a
  single screen or a shared primitive. Avoid premature generic wrappers for
  one-place layouts, and avoid re-implementing existing design-system controls.
- **Cost vs experience impact:** weigh implementation complexity and ongoing
  maintenance against measurable help on the user's primary task; cut decorative
  motion or visual ornament that slows comprehension or competes with action.
- **Iterative craft without the perfection trap:** ship scoped, verified quality
  gains steadily rather than blocking release for endless polish. Record
  out-of-scope refinements separately instead of expanding a narrow fix into an
  unrequested redesign.

Reviewed inspiration, observed 2026-12-07: [Design Engineering at Vercel](https://vercel.com/blog/design-engineering-at-vercel). Independently written; no article text imported.

## Separate defects from taste

Review in this order and name the evidence for each finding:

| Finding | Treatment |
| --- | --- |
| Broken task, inaccessible action, lost data, misleading claim or permission violation | Resolve within scope or report as an explicit acceptance blocker |
| Weak hierarchy, repeated composition, excessive chrome or inappropriate density | Explain the task/content harm and propose a concrete adjustment; project intent may justify the current choice |
| Optional craft detail such as spacing rhythm or decoration | Improve proportionally; do not hold delivery for an endless aesthetic sweep |

Use the existing [design rules](design-rules.md) for accessibility and acceptance.
A linter or screenshot inventory cannot judge task usability or brand fit. Match
claims to inspected pixels, exercised interactions and actual backend effects.
An independent reviewer, when requested and supported, gets the source identity,
brief, preserved contracts and captures/routes; distinguish its findings from
the builder's own review. Return the chosen direction, working preview, evidence,
open findings and missing material without claiming user acceptance.
