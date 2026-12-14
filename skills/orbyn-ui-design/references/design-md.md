# Create or update DESIGN.md

Use when asked to document a product's design language for people and coding
agents. The file records the system that governs the product, not every value in
the code. Edit only the design document: no product source, dependencies or
config. For a live HTML specimen canvas showing palette shares, font cards,
interactive states and an application study rather than a Markdown token spec,
see [taste canvas](taste-canvas.md).

## Where it lives

Find the target's existing design document and its exact filename case first (see
[project context](../../orbyn-setup/references/project-context.md)); use
`DESIGN.md`/`design.md` only when none exists. One file per product. If a
repository holds several deployable products and the request does not name one,
ask before writing. Public-URL mode produces a draft in the workspace, labelled
reconstructed.

## Pick the mode

- **Repository** (preferred, whenever source exists): source can establish values,
  token names, component owners and documented rationale.
- **Public URL, no source**: needs a rendered browser. Inspect DOM, computed styles
  and loaded stylesheets at desktop and mobile widths, on the page plus up to three
  same-origin templates. It can establish observable patterns and computed values
  only, never token names, ownership or intent. Without rendered inspection, ask
  for screenshots or source; never build the file from copy or markup alone.

## Collect evidence

Record per candidate: role, value, source, scope, recurrence.

Repository order: existing design document and guidance; `package.json`/manifests for token tooling (`style-dictionary`, `@tokens-studio`, Tailwind `@theme` or theme config) and theme naming comments (`--warm-*` vs `--cool-*`); tokens/themes/globals; shared primitives and variants; representative routes; local styles. A source counts only if the product imports, inherits or renders it; skip proposals, migrations, examples, generated output and legacy code. Consolidate near-duplicate hex literals into one canonical semantic token and group extracted colours by role (`Foundation → Accent/Interactive → Text Hierarchy → Functional States`).

URL mode: keep a ledger of page, viewport, element role, computed value and the matching loaded declaration. Keep a value when the computed value matches a loaded declaration, or the same value recurs for the same role across samples. Otherwise omit it. Use a custom-property name only if its declaration and use are both visible; invent no aliases. Explicitly mark unobserved hover/focus states, breakpoints, and functional status colours as **unknown** instead of guessing them from a single rendered view.

## What belongs

- Exact values for named shared tokens and roles, in the frontmatter.
- Intent and application rules the sources support, in prose.
- Product character only from stated intent or a design reference. In URL mode
  state observable purpose and presentation only.
- A "don't" only when a governing source states the prohibition.

## What does not

- Utility classes, repeated literals or component values turned into scales.
- One page's styling presented as a product rule.
- Invented personality, audience or emotional rationale.
- Citations, audit notes, rejected candidates or open questions; report those
  in chat.
- Token inventories, component config or source syntax in prose.
- Advice that changes nothing ("be polished").

## Shape

- Frontmatter or interleaved ```` ```yaml ```` blocks merged into one token tree:
  `version`, `name`, `description`; add `colors`, `typography`, `rounded`,
  `spacing`, `components`, `motion` (`duration` in `ms`, `delay`, `timingFunction`),
  and `omitted` (`string[]` or `{ section, reason? }[]` for intentional omissions)
  when a governing source defines them. Each top-level schema key and `##` section
  heading may appear at most once. References look like `{colors.primary}`.
- Token groups are mappings. Typography entries are named scales holding
  `fontFamily`, `fontSize`, `lineHeight` (unitless recommended), plus optional
  `fontWeight`, `fontFeature`, and `fontVariation`; never `sans: Inter`. One source
  radius variable becomes `rounded.base`; derive no steps. Convert `oklch()` or
  `rgb()` tokens to sRGB hex before running contrast checks.
- Prose starts with an Overview, then only the sections that have evidence, in
  this order: Colors, Themes, Typography (including optional `Font Substitutes`
  for open-licence swaps and OpenType numeric rules such as
  `font-variant-numeric: tabular-nums` / `tnum` when financial or tabular data
  appears), Layout, Responsive Behavior (breakpoints, 44px minimum touch targets,
  panel collapsing, and image aspect-ratio/crop rules), Elevation and Depth,
  Shapes, Motion & Micro-interaction, Voice & Content Strategy (tone,
  capitalization, canonical terminology, verb-led CTA labels, empty/loading/error
  copy, date/unit formatting), Components, Do's and Don'ts, and Agent Iteration
  Guide (edit one component at a time, cite `{token}` references directly,
  preserve the single signature element, and re-run lint after changes).
- Alternate themes and responsive overrides use nested `colors.light.*` /
  `colors.dark.*` and `typography.sm.*` / `spacing.lg.*` sub-maps (falling back
  to a Themes table only if a target exporter drops nested modes). Mixing flat
  hyphenated keys (`colors.primary-light`) with nested keys (`colors.primary.light`)
  that flatten to the same CSS variable is a collision error.
- External `@path#fragment` references (written as an inline code span ending in
  a file extension, e.g., `` `@tokens.md#colors` ``) resolve relative to the
  `DESIGN.md` directory against a Markdown heading slug, HTML `id`, or
  `<!-- COMPONENT: name -->` marker; leading `/` or `..` escaping the `DESIGN.md`
  directory is an error.
- Update, do not overwrite: keep accepted decisions unless the user or current
  governing evidence replaces them.

Pick the token naming that fits the project's export target (Tailwind 4, Tailwind
3 or neutral design tokens).

## Start from a reference DESIGN.md

When starting from a built-in starting system ([archetypes/README.md](archetypes/README.md))
or an authorized local snapshot indexed by `scripts/design_catalog.py`:

1. **Check the licence first:** never copy or redistribute non-MIT files from an
   ignored `orbyn-references/` download into tracked repository files.
2. **Scrub third-party identity:** remove external brand names, logos, marks,
   and copied layouts so the resulting system is original.
3. **Swap proprietary typefaces:** replace closed-licence fonts with SIL OFL or
   Apache-2.0 substitutes under `Font Substitutes`.
4. **Verify contrast:** check all foreground/background pairs, focus rings, and
   status chips with `scripts/colour_contrast.py`.
5. **Preview interactively when useful:** render a live HTML specimen canvas
   under `taste/<slug>/` via [taste canvas](taste-canvas.md).

Reviewed inspiration, observed 2026-12-07: `VoltAgent/awesome-design-md` at
`7bbe41f49bf73c902d5825b4374976c3be3f3f62` (mixed licence: MIT root with 50
files carrying non-redistributable `getdesign.md License`; format concepts
reviewed only, no upstream files imported), `google-labs-code/design.md@db977b3c`
(Apache-2.0, schema/interleaved YAML/motion/omitted/nesting/fragment concepts),
and `google-labs-code/stitch-skills@7a82e1be` (`extract-design-md`, Apache-2.0,
token-system discovery and functional colour grouping).

## Validate

Check factual drift separately from document structure. Trace changed claims
to the active theme and its uses, or to observed styles in URL mode.
For example, a valid export can still name an obsolete focus color. Flag
differences between approved intent and shipped behavior for the owner,
preserving the distinction in the document.

Run the format's linter and one export for the chosen target (the reference tool
is `npx @google/design.md lint` and `... export --format <target>`), then check:

- Every populated frontmatter category appears in the export; a missing category
  is a failure even with exit 0.
- When updating, diff against the previous file and restore any accepted
  decision that disappeared.
- Create no export files.
- Do not show the draft before it passes. If a limit of the exporter drops
  supported information, keep the information and report the limit.

Report: mode, product or URL, file written, sources used, what was omitted and
why, lint and export results.
