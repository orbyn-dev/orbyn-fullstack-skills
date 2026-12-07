---
version: "1.0"
name: "Obsidian Devtool"
category: "developer-tools"
polarity: "dark"
tags: "dark-mode, developer-tools, precision, tabular, hairline"
description: "Cool-stepped charcoal-black workspace with muted periwinkle accents, 1px hairline separation, and crisp tabular telemetry."
colors:
  primary: "#8592FF"
  on-primary: "#0B0D11"
  canvas: "#0B0D11"
  surface: "#12151C"
  surface-raised: "#1A1E28"
  ink: "#EDF0F7"
  ink-muted: "#9BA3B4"
  border: "#262C3A"
  focus: "#8D9BFF"
  success: "#2EA067"
  on-success: "#08120D"
  warning: "#D99B26"
  on-warning: "#120D04"
  danger: "#E05260"
  on-danger: "#140608"
typography:
  display:
    fontFamily: "Inter"
    fontSize: "2.25rem"
    fontWeight: "600"
    lineHeight: "1.15"
    letterSpacing: "-0.025em"
  heading:
    fontFamily: "Inter"
    fontSize: "1.5rem"
    fontWeight: "600"
    lineHeight: "1.25"
    letterSpacing: "-0.02em"
  title:
    fontFamily: "Inter"
    fontSize: "1.0625rem"
    fontWeight: "600"
    lineHeight: "1.35"
    letterSpacing: "-0.01em"
  body:
    fontFamily: "Inter"
    fontSize: "0.875rem"
    fontWeight: "400"
    lineHeight: "1.55"
    letterSpacing: "0em"
  body-sm:
    fontFamily: "Inter"
    fontSize: "0.8125rem"
    fontWeight: "400"
    lineHeight: "1.45"
    letterSpacing: "0em"
  caption:
    fontFamily: "Inter"
    fontSize: "0.75rem"
    fontWeight: "500"
    lineHeight: "1.35"
    letterSpacing: "0.01em"
  mono:
    fontFamily: "JetBrains Mono"
    fontSize: "0.8125rem"
    fontWeight: "400"
    lineHeight: "1.5"
    letterSpacing: "0em"
rounded:
  control: "6px"
  card: "10px"
  badge: "6px"
  modal: "10px"
spacing:
  unit: "4px"
  gutter: "16px"
  section: "48px"
components:
  button-height: "36px"
  input-height: "36px"
  touch-target-min: "44px"
---
## Overview
Built for issue trackers, code reviewers, CLI companions, and desktop-dense dark workbenches where calm contrast and rapid keyboard scanning matter more than decoration.

## Colors
| Role | Token | Hex | Background | Contrast |
| --- | --- | --- | --- | --- |
| Primary ink | `ink` / `canvas` | `#EDF0F7` / `#0B0D11` | `canvas` | `17.05:1` |
| Muted ink | `ink-muted` / `surface-raised` | `#9BA3B4` / `#1A1E28` | `surface-raised` | `6.58:1` |
| Primary CTA | `on-primary` / `primary` | `#0B0D11` / `#8592FF` | `primary` | `6.99:1` |
| Focus ring | `focus` | `#8D9BFF` | `canvas` | `7.65:1` |
| Status | `on-success` / `on-warning` / `on-danger` | `#08120D` / `#120D04` / `#140608` | `success` `#2EA067` / `warning` `#D99B26` / `danger` `#E05260` | `5.75:1` / `7.99:1` / `5.23:1` |

## Themes
Dark-only polarity built on three stepped cool-charcoal values (`#0B0D11` -> `#12151C` -> `#1A1E28`). Avoid pure `#000000` voids or bright white flash surfaces; keep command bars on `{colors.surface-raised}`.

## Typography
Pair `Inter` at tight negative tracking on headings with `font-variant-numeric: tabular-nums` (`tnum`) on timestamps, durations, diffs, and IDs. Keep body prose at 14px (`0.875rem`) for high information density without crowding.
### Font Substitutes
- UI sans: `Inter` (SIL OFL 1.1); substitute `IBM Plex Sans` (SIL OFL 1.1) or `Public Sans` (SIL OFL 1.1).
- Monospace: `JetBrains Mono` (SIL OFL 1.1); substitute `IBM Plex Mono` (SIL OFL 1.1).

## Layout
Use a 12-column fluid workspace grid inside a `1280px` max container (`16px` gutter, `240px` collapsible navigation rail). Separate pane regions with `1px solid {colors.border}` dividers rather than large blank margins.

## Responsive Behavior
Breakpoints at `640px`, `1024px`, and `1280px`. Collapse the side rail into a slide-over drawer below `1024px`, keep primary actions at `44px` minimum hit area on touch viewports (`36px` visual control inside a `44px` tap wrapper), and preserve `aspect-ratio: 16 / 9` on media previews with `object-fit: cover`.

## Elevation and Depth
Depth comes from surface lightness steps and `1px` crisp hairlines (`{colors.border}`), never heavy blur shadows. Reserve subtle drop shadow (`0 12px 32px rgba(0, 0, 0, 0.45)`) solely for floating command palettes and menus.

## Shapes
Controlled `6px` radii on buttons, inputs, and badges; `10px` on cards, drawers, and command dialogs. Avoid full pills on dense toolbar controls.

## Components
- **Buttons:** Primary uses `{colors.primary}` fill with `{colors.on-primary}` label; secondary uses `{colors.surface-raised}` with `1px solid {colors.border}`.
- **Inputs & Command Bars:** `{colors.surface}` background, `1px` border, monospace shortcut hints in `{colors.ink-muted}`.
- **Focus Ring:** `2px solid {colors.focus}` with `2px` offset on `{colors.canvas}` or `{colors.surface}`.
- **Status Badges:** Pair semantic fills (`{colors.success}`, `{colors.warning}`, `{colors.danger}`) with dark ink and an explicit icon plus single-word label (`Active`, `Blocked`, `Failed`).

## Do's and Don'ts
- **Do** use `tnum` across every table column, timer, and numeric badge.
- **Do** mark keyboard shortcuts and code identifiers in `{typography.mono.fontFamily}`.
- **Don't** stack glowing neon gradients behind dark cards or introduce pure white modals.
- **Don't** convey build or check state by colour dot alone; always include text or icon state.

## Agent Iteration Guide
- Change one surface or component token at a time and cite `{colors.*}` and `{rounded.*}` directly.
- Protect the cool-stepped monochrome restraint: `{colors.primary}` belongs strictly to primary CTAs, active tabs, and focus outlines.
- Re-run contrast checks after any surface lightness adjustment before shipping.
