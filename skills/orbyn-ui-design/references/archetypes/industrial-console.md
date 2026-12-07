---
version: "1.0"
name: "Industrial Console"
category: "operations-telemetry"
polarity: "dark"
tags: "telemetry, operations, high-density, sharp-radii, tabular-mono"
description: "Slate-black operations console with crisp 1px borders, tabular monospace metrics, uppercase micro-labels, sharp 2-4px radii, and strict status colors."
colors:
  primary: "#38BDF8"
  on-primary: "#05131B"
  canvas: "#090C10"
  surface: "#10151C"
  surface-raised: "#171E28"
  ink: "#E6EDF5"
  ink-muted: "#91A0B3"
  border: "#25303F"
  focus: "#56C9FA"
  success: "#2BC47D"
  on-success: "#061A10"
  warning: "#E6A82E"
  on-warning: "#1A1203"
  danger: "#F25C69"
  on-danger: "#1C0508"
typography:
  display:
    fontFamily: "IBM Plex Sans"
    fontSize: "2rem"
    fontWeight: "600"
    lineHeight: "1.15"
    letterSpacing: "-0.02em"
  heading:
    fontFamily: "IBM Plex Sans"
    fontSize: "1.375rem"
    fontWeight: "600"
    lineHeight: "1.25"
    letterSpacing: "-0.015em"
  title:
    fontFamily: "IBM Plex Sans"
    fontSize: "1rem"
    fontWeight: "600"
    lineHeight: "1.35"
    letterSpacing: "0em"
  body:
    fontFamily: "IBM Plex Sans"
    fontSize: "0.875rem"
    fontWeight: "400"
    lineHeight: "1.5"
    letterSpacing: "0em"
  body-sm:
    fontFamily: "IBM Plex Sans"
    fontSize: "0.8125rem"
    fontWeight: "400"
    lineHeight: "1.4"
    letterSpacing: "0em"
  caption:
    fontFamily: "IBM Plex Mono"
    fontSize: "0.6875rem"
    fontWeight: "600"
    lineHeight: "1.3"
    letterSpacing: "0.08em"
  mono:
    fontFamily: "IBM Plex Mono"
    fontSize: "0.8125rem"
    fontWeight: "500"
    lineHeight: "1.45"
    letterSpacing: "0em"
rounded:
  control: "2px"
  card: "4px"
  badge: "2px"
  modal: "4px"
spacing:
  unit: "4px"
  gutter: "12px"
  section: "32px"
components:
  button-height: "34px"
  input-height: "34px"
  touch-target-min: "44px"
---
## Overview
Engineered for fleet monitors, incident queues, hardware telemetry, and industrial control planes where dense numerical readouts and unmistakable fault states prevent operator error.

## Colors
| Role | Token | Hex | Background | Contrast |
| --- | --- | --- | --- | --- |
| Primary ink | `ink` / `canvas` | `#E6EDF5` / `#090C10` | `canvas` | `16.61:1` |
| Muted ink | `ink-muted` / `surface-raised` | `#91A0B3` / `#171E28` | `surface-raised` | `6.29:1` |
| Primary CTA | `on-primary` / `primary` | `#05131B` / `#38BDF8` | `primary` | `8.79:1` |
| Focus ring | `focus` | `#56C9FA` | `canvas` | `10.39:1` |
| Status | `on-success` / `on-warning` / `on-danger` | `#061A10` / `#1A1203` / `#1C0508` | `success` `#2BC47D` / `warning` `#E6A82E` / `danger` `#F25C69` | `7.99:1` / `8.84:1` / `6.06:1` |

## Themes
Dark instrument-slate polarity (`#090C10` -> `#10151C` -> `#171E28`). Avoid warm sepia browns or playful pastels; keep semantic emerald, amber, and red strictly tied to health and alert states.

## Typography
Pair technical `IBM Plex Sans` labels with `IBM Plex Mono` (`tnum`, `zero` slashed zero where supported) across counters, timestamps, and logs, plus `0.6875rem` uppercase micro-labels (`0.08em` tracking) for panel headers.
### Font Substitutes
- Console sans: `IBM Plex Sans` (SIL OFL 1.1); substitute `Inter` (SIL OFL 1.1) or `Space Grotesk` (SIL OFL 1.1).
- Monospace telemetry: `IBM Plex Mono` (SIL OFL 1.1); substitute `JetBrains Mono` (SIL OFL 1.1).

## Layout
Dense 12-column panel matrix (`1440px` max, `12px` gutters) framed by crisp `1px solid {colors.border}` partitions and pinned alert/status header bars.

## Responsive Behavior
Breakpoints at `640px`, `1024px`, and `1440px`. Reflow multi-pane telemetry grids to stacked priority order below `1024px` (active alerts first), keep compact `34px` toolbar controls wrapped in `44px` hit areas on touch devices, and preserve `16:9` chart viewports with horizontal pan inside tables only.

## Elevation and Depth
Zero blur shadows on dashboard panels; separate panes using `1px solid {colors.border}` and crisp tonal contrast (`{colors.canvas}` vs `{colors.surface}`). Reserve `1px` bright focus/selection outlines for active rows.

## Shapes
Sharp mechanical radii: `2px` on buttons, inputs, and status tags; `4px` on telemetry cards and confirmation dialogs.

## Components
- **Buttons:** Sharp `2px` cyan primary (`{colors.primary}` / `{colors.on-primary}`) and hairline secondary action buttons; destructive overrides confirm explicitly.
- **KPI & Log Rows:** Uppercase micro-label above large `tnum` monospace readout; alternating subtle row rules (`{colors.border}`).
- **Focus Ring:** `2px solid {colors.focus}` with `2px` offset.
- **Status Indicators:** Pair `{colors.success}`, `{colors.warning}`, and `{colors.danger}` fills with dark ink, distinct geometry/icons, and single-word state (`NOMINAL`, `DEGRADED`, `FAULT`).

## Do's and Don'ts
- **Do** enforce `tnum` on every counter, latency, and timestamp so streaming updates never jump horizontally.
- **Do** pair every fault/warning colour with explicit icon + text state.
- **Don't** round controls into soft consumer pills (`9999px`) inside an industrial console.
- **Don't** animate decorative background glows on nominal telemetry panels.

## Agent Iteration Guide
- Modify one telemetry card, table, or alert banner per iteration using `{colors.*}` tokens.
- Keep `2–4px` radii and `1px` border structure intact.
- Verify status badge contrast and narrow-screen priority ordering after edits.
