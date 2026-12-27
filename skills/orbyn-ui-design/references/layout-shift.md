# Audit and prevent layout shift

Unexpected layout movement causes mis-taps on shifting controls and breaks reading
continuity. Distinguish direct user-triggered response (such as opening a disclosure
or expanding a row right as clicked) from unrequested jumps caused by late images,
fonts, async data, injected chrome, or delayed UI updates.

## Reproduce shifts reliably

Warm caches, locally installed fonts, and fast development servers hide almost every
shift. Always reproduce under cold, realistic conditions before calling a screen stable:

- **Disable cache and throttle:** Turn off HTTP caching and apply slow network latency
  and bandwidth throttling (for example a Slow 4G profile), plus CPU throttling on
  mobile emulation.
- **Cover mobile and desktop viewports:** Audit both a narrow mobile viewport (such as
  `390×844`) and a wide desktop viewport (such as `1440×900`). Also check desktop views
  with persistent non-overlay scrollbars so scrollbar appearance and scroll-lock shifts
  stay visible.
- **Audit cold load and post-interaction flows:**
  1. *Initial load:* wait past `load` and network idle for a few extra seconds so
     late fonts, hydration swaps, third-party embeds, and delayed banners surface.
  2. *Post-interaction:* submit forms with validation errors, click controls whose
     labels change (`Save` → `Saving…`, `Copy` → `Copied!`), watch ticking counters or
     prices update, hover/select tabs and links, open dialogs or menus, filter/sort/page
     lists, and wait for async toasts or notices.
- **Measure and watch visually:** Record browser `layout-shift` PerformanceObserver
  entries (or the DevTools Performance Layout Shifts track) *and* inspect a playback
  or frame capture. The Layout Instability API misses `transform` jitter, shifts
  inside cross-origin iframes, in-place text width jitter when neighbors do not move,
  and off-screen shifts.

## Fix the cause, not the symptom

Browser shift reports identify the element that *moved*. Always trace upward and
sideways to the element that *appeared, resized, or reflowed*—that upstream node is
the root cause.

- Group repeated shifts across routes back to the owning shared component (avatar,
  card, header, field wrapper) and fix the source once.
- Make final geometry known before late content arrives. Never mask a shift by hiding
  the page until load finishes, fading shifting blocks in, or delaying render; hiding
  a jump makes the app slower without fixing stability.

## Common causes and fixes

| Shift pattern | Root cause | Geometry-preserving fix |
| --- | --- | --- |
| Image or inline SVG shoves content down | Missing intrinsic dimensions | Set explicit `width` and `height` attributes (with `max-width: 100%; height: auto` in CSS) and store dimensions for uploaded or CMS media. |
| Avatar, video, or embed pops from tiny to full size | Unsized wrapper or default replaced-element box | Size the avatar wrapper so fallback and image share one box; apply `aspect-ratio` to video/iframes and `min-height` wrappers to third-party embeds. |
| Async section or list jumps when loaded | Unreserved slot or mismatched skeleton | Match skeleton boxes to real `line-height`, spacing, and expected row count (or render the real component in a loading mode); size lazy/suspense fallbacks. |
| Filtering, sorting, or table load collapses and expands | Cleared data or auto-sized columns | Keep previous rows visible with a quiet pending indicator while refetching; use `table-layout: fixed` with explicit column widths. |
| Page text or headings reflow mid-load | Late web font swap or icon font pop-in | Preload critical above-the-fold fonts; define a metric-matched fallback `@font-face` (`size-adjust`, `ascent-override`, `descent-override`, `line-gap-override`) generated from real font metrics—never guessed—or use `font-display: optional`; use sized inline SVGs instead of icon fonts. |
| Banner, toast, or notice pushes page down | Late in-flow chrome insertion | Render toasts and late notices as fixed overlays, reserve their slot up front, or render them on the server before first paint. |
| Sticky header, scrollbar, or mobile toolbar shifts layout | Shrinking header, scrollbar toggle, or `dvh`/`100vw` | Keep sticky header in-flow height fixed; use `scrollbar-gutter: stable` (or compensate scroll-locked overlays with scrollbar padding); prefer `svh` over `dvh` for stable sections and `100%` over `100vw`. |
| Form validation pushes the submit button away | Error text inserted into flow below inputs | Reserve a validation line below inputs or place an error summary above the form before submission. |
| Button, counter, or hovered tab jitters in place | Variable label width, proportional digits, or hover border | Stack multi-state button labels in one grid cell (`visibility: hidden` on inactive labels) and hide text behind spinners; use `font-variant-numeric: tabular-nums` (declared after any `font:` shorthand, which resets it) with realistic `ch` min-widths; use transparent borders or `outline`/`box-shadow` on hover/focus. |
| Header, theme, or sidebar swaps after load | Client-only state read during hydration | Resolve session, sidebar, and theme state on the server or before first paint, and use CSS media queries for layout breakpoints. |
| Feed or chat jumps while reading or jumping to `#anchor` | Items prepended above the viewport or late content above target | Prefer an explicit "new items" pill over silent top-insertion; when prepending history, offset `scrollTop` by the `scrollHeight` delta; set `scroll-margin-top` for sticky headers. |

## Verification receipt

Run the exact same capture setup before and after the fix—unchanged throttling, cold
cache, viewports, and scripted interactions—so the comparison isolates the code change.

- Triage fixes worst-first by user impact:
  1. **Mis-tap:** an interactive control shifts while reachable, risking an accidental click.
  2. **Jump:** visible content moves without a direct user trigger.
  3. **Jitter:** small or repeated in-place movement (ticking digits, hover borders, changing button labels).
- Report **before vs. after CLS** for each audited route and viewport, citing the
  fixed component (`file:line`) and severity.
- Confirm **zero unintended visible jumps** on both cold reload and post-interaction
  flows via frame or video review, and verify no new shift appeared elsewhere.
- Separately record external causes outside application control (such as third-party
  embeds or variable ad slots) along with the reserved-slot mitigation applied.

For frame-cost profiling see [motion performance](animation-performance.md); for
interruptible transitions see [motion](motion.md#verify-mid-flight-interruption).
