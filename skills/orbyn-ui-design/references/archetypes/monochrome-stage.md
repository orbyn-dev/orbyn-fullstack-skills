---
version: "1.0"
name: "Monochrome Stage"
category: "platform-builder"
polarity: "mixed"
tags: "high-contrast, alternating-bands, hairline-grid, geometric, minimal"
description: "Alternating stark white and near-black structural bands separated by 1px hairlines, geometric sans display, and a single action-blue interactive token."
colors:
  primary: "#0A0A0B"
  on-primary: "#FFFFFF"
  canvas: "#FFFFFF"
  surface: "#F7F7F8"
  surface-raised: "#EFEFF1"
  ink: "#0A0A0B"
  ink-muted: "#55555C"
  border: "#E2E2E6"
  focus: "#0055D4"
  success: "#166E3E"
  on-success: "#FFFFFF"
  warning: "#8C5600"
  on-warning: "#FFFFFF"
  danger: "#C41E2E"
  on-danger: "#FFFFFF"
  dark-canvas: "#0A0A0B"
  dark-surface: "#141417"
  dark-ink: "#FAFAFA"
  dark-ink-muted: "#A6A6B0"
  dark-border: "#27272C"
  dark-focus: "#66A3FF"
typography:
  display:
    fontFamily: "Geist"
    fontSize: "3.5rem"
    fontWeight: "600"
    lineHeight: "1.05"
    letterSpacing: "-0.04em"
  heading:
    fontFamily: "Geist"
    fontSize: "2rem"
    fontWeight: "600"
    lineHeight: "1.18"
    letterSpacing: "-0.03em"
  title:
    fontFamily: "Geist"
    fontSize: "1.125rem"
    fontWeight: "500"
    lineHeight: "1.35"
    letterSpacing: "-0.015em"
  body:
    fontFamily: "Geist"
    fontSize: "0.9375rem"
    fontWeight: "400"
    lineHeight: "1.6"
    letterSpacing: "0em"
  body-sm:
    fontFamily: "Geist"
    fontSize: "0.875rem"
    fontWeight: "400"
    lineHeight: "1.5"
    letterSpacing: "0em"
  caption:
    fontFamily: "Geist"
    fontSize: "0.75rem"
    fontWeight: "500"
    lineHeight: "1.35"
    letterSpacing: "0.02em"
  mono:
    fontFamily: "Geist Mono"
    fontSize: "0.8125rem"
    fontWeight: "400"
    lineHeight: "1.5"
    letterSpacing: "0em"
rounded:
  control: "6px"
  card: "8px"
  badge: "9999px"
  modal: "12px"
spacing:
  unit: "4px"
  gutter: "0px"
  section: "72px"
components:
  button-height: "40px"
  input-height: "40px"
  touch-target-min: "44px"
---
## Overview
Built for developer infrastructure platforms, deployment consoles, and architectural landing pages that express structure through visible hairline grids and stark polarity shifts.

## Colors
| Role | Token | Hex | Background | Contrast |
| --- | --- | --- | --- | --- |
| Light ink | `ink` / `ink-muted` | `#0A0A0B` / `#55555C` | `canvas` `#FFFFFF` / `surface-raised` `#EFEFF1` | `19.79:1` / `6.44:1` |
| Dark band ink | `dark-ink` / `dark-ink-muted` | `#FAFAFA` / `#A6A6B0` | `dark-canvas` `#0A0A0B` / `dark-surface` `#141417` | `18.96:1` / `7.62:1` |
| Monochrome CTA | `on-primary` / `primary` | `#FFFFFF` / `#0A0A0B` | `primary` | `19.79:1` |
| Action-blue focus | `focus` / `dark-focus` | `#0055D4` / `#66A3FF` | `canvas` / `dark-canvas` | `6.46:1` / `7.77:1` |
| Status | `on-success` / `on-warning` / `on-danger` | `#FFFFFF` | `success` `#166E3E` / `warning` `#8C5600` / `danger` `#C41E2E` | `6.30:1` / `6.09:1` / `5.88:1` |

## Themes
Alternates `{colors.canvas}` (`#FFFFFF`) and `{colors.dark-canvas}` (`#0A0A0B`) by full-width section band or app-wide theme toggle. On dark bands, invert monochrome buttons (`#FAFAFA` fill, `#0A0A0B` ink) and switch focus/link blue to `{colors.dark-focus}`.

## Typography
Tight negative tracking (`-0.04em`) on `Geist` display headlines establishes geometric authority; reserve `Geist Mono` with `tnum` for endpoints, build hashes, and latency metrics.
### Font Substitutes
- Geometric UI sans: `Geist` (SIL OFL 1.1); substitute `Plus Jakarta Sans` (SIL OFL 1.1) or `Inter` (SIL OFL 1.1).
- Monospace: `Geist Mono` (SIL OFL 1.1); substitute `JetBrains Mono` (SIL OFL 1.1).

## Layout
Use a `1200px` framed hairline grid where cell borders (`1px solid {colors.border}`) touch edge-to-edge (`gutter: 0px`) and internal cell padding (`24px`–`32px`) creates breathing room.

## Responsive Behavior
Breakpoints at `640px`, `900px`, and `1200px`. Hairline grids collapse from 3-column to 1-column with top/bottom borders only below `640px`; keep `44px` tap targets on mobile controls and preserve `16:9` diagram frames without clipping labels.

## Elevation and Depth
Flat architectural planes separated by `1px` borders (`{colors.border}` / `{colors.dark-border}`). Avoid drop shadows on cards; allow subtle elevation only on overlaid popovers.

## Shapes
Clean `6px` control corners, `8px` panel containers, and pill status indicators. Keep outer grid cells flush (`0px`) inside the hairline frame.

## Components
- **Buttons:** Solid monochrome primary CTA (`{colors.primary}` / `{colors.on-primary}`); ghost outline secondary with `1px solid {colors.border}`.
- **Links & Interactive Accents:** Single action-blue token (`#0055D4` light, `#66A3FF` dark) for inline links, active toggles, and focus outlines.
- **Navigation:** Sticky `64px` top bar with `1px` bottom rule and condensed monospace route badges.
- **Status Badges:** Semantic pill with icon + text (`Ready`, `Queued`, `Error`).

## Do's and Don'ts
- **Do** let monochrome contrast and grid alignment carry hierarchy before adding colour.
- **Do** keep action blue exclusively for interactive links, active states, and focus rings.
- **Don't** scatter decorative pastel gradients across flat hairline cells.
- **Don't** mix rounded floating cards inside a flush `0px`-gutter grid frame.

## Agent Iteration Guide
- Edit one band or grid cell at a time using `{colors.*}` tokens for both light and dark chapters.
- Preserve the single-blue restraint: introduce no second decorative brand colour.
- Verify dark-band contrast separately whenever modifying `#0A0A0B` / `#141417` tokens.
