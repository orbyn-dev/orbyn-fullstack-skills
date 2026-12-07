---
version: "1.0"
name: "Signal Fintech"
category: "fintech-data"
polarity: "mixed"
tags: [fintech, tabular-nums, indigo-cta, data-dense, dual-mode]
description: "Crisp cool-white ledger canvas and deep navy dark dashboard mode with accessible indigo CTAs and strict semantic status indicators."
colors:
  primary: "#4338CA"
  on-primary: "#FFFFFF"
  canvas: "#F9FAFC"
  surface: "#F1F4F9"
  surface-raised: "#FFFFFF"
  ink: "#0F1B33"
  ink-muted: "#4E5D78"
  border: "#D8E0EC"
  focus: "#3730A3"
  success: "#0E6F4E"
  on-success: "#FFFFFF"
  warning: "#925700"
  on-warning: "#FFFFFF"
  danger: "#B91C2E"
  on-danger: "#FFFFFF"
  dark-canvas: "#0A1120"
  dark-surface: "#121C31"
  dark-ink: "#F1F5FC"
  dark-ink-muted: "#9FB0CC"
  dark-border: "#233252"
  dark-primary: "#818CF8"
  dark-on-primary: "#0A1120"
typography:
  display:
    fontFamily: "Plus Jakarta Sans"
    fontSize: "2.5rem"
    fontWeight: "700"
    lineHeight: "1.12"
    letterSpacing: "-0.03em"
  heading:
    fontFamily: "Plus Jakarta Sans"
    fontSize: "1.5rem"
    fontWeight: "600"
    lineHeight: "1.25"
    letterSpacing: "-0.02em"
  title:
    fontFamily: "Plus Jakarta Sans"
    fontSize: "1rem"
    fontWeight: "600"
    lineHeight: "1.4"
    letterSpacing: "-0.01em"
  body:
    fontFamily: "Plus Jakarta Sans"
    fontSize: "0.9375rem"
    fontWeight: "400"
    lineHeight: "1.55"
    letterSpacing: "0em"
  body-sm:
    fontFamily: "Plus Jakarta Sans"
    fontSize: "0.8125rem"
    fontWeight: "400"
    lineHeight: "1.45"
    letterSpacing: "0em"
  caption:
    fontFamily: "Plus Jakarta Sans"
    fontSize: "0.75rem"
    fontWeight: "600"
    lineHeight: "1.35"
    letterSpacing: "0.02em"
  mono:
    fontFamily: "JetBrains Mono"
    fontSize: "0.8125rem"
    fontWeight: "500"
    lineHeight: "1.45"
    letterSpacing: "0em"
rounded:
  control: "8px"
  card: "12px"
  badge: "9999px"
  modal: "14px"
spacing:
  unit: "4px"
  gutter: "20px"
  section: "56px"
components:
  button-height: "40px"
  input-height: "40px"
  touch-target-min: "44px"
---
## Overview
Crafted for payment ledgers, treasury dashboards, billing portals, and analytical workspaces that require effortless scanning of balances, deltas, and settlement states.

## Colors
| Role | Token | Hex | Background | Contrast |
| --- | --- | --- | --- | --- |
| Primary ink | `ink` / `ink-muted` | `#0F1B33` / `#4E5D78` | `canvas` `#F9FAFC` / `surface` `#F1F4F9` | `16.42:1` / `6.03:1` |
| Dark mode ink | `dark-ink` / `dark-ink-muted` | `#F1F5FC` / `#9FB0CC` | `dark-canvas` `#0A1120` / `dark-surface` `#121C31` | `17.24:1` / `7.73:1` |
| Light CTA | `on-primary` / `primary` | `#FFFFFF` / `#4338CA` | `primary` | `7.90:1` |
| Dark CTA | `dark-on-primary` / `dark-primary` | `#0A1120` / `#818CF8` | `dark-primary` | `6.32:1` |
| Focus ring | `focus` / `dark-primary` | `#3730A3` / `#818CF8` | `canvas` / `dark-canvas` | `9.51:1` / `6.32:1` |
| Status | `on-success` / `on-warning` / `on-danger` | `#FFFFFF` | `success` `#0E6F4E` / `warning` `#925700` / `danger` `#B91C2E` | `6.17:1` / `5.86:1` / `6.43:1` |

## Themes
Supports a crisp cool-white editorial/portal light theme (`#F9FAFC`) and an analytical slate-navy dark dashboard mode (`#0A1120`), switching semantic borders and indigo CTA contrast automatically.

## Typography
Pair `Plus Jakarta Sans` UI headings with `font-variant-numeric: tabular-nums` (`tnum`) on every currency column, percentage delta, and ledger row, plus `JetBrains Mono` for transaction IDs and webhook keys.
### Font Substitutes
- UI sans: `Plus Jakarta Sans` (SIL OFL 1.1); substitute `Inter` (SIL OFL 1.1) or `IBM Plex Sans` (SIL OFL 1.1).
- Monospace: `JetBrains Mono` (SIL OFL 1.1); substitute `IBM Plex Mono` (SIL OFL 1.1).

## Layout
Use a `1320px` max container with `20px` gutters, sticky summary KPI strip, and wide aligned ledger tables rather than card grids when comparing amounts.

## Responsive Behavior
Breakpoints at `640px`, `960px`, and `1280px`. Stack KPI summaries 2-up on tablet and 1-up on mobile; allow horizontal scroll strictly inside table containers with pinned leading label columns; enforce `44px` tap targets on action buttons and row menus.

## Elevation and Depth
Raised cards (`{colors.surface-raised}`) sit over `{colors.canvas}` with `1px solid {colors.border}` and light shadow (`0 1px 3px rgba(15, 27, 51, 0.06)`). Keep table rows flat.

## Shapes
`8px` controls, `12px` summary cards, `14px` confirmation modals, and pill status badges.

## Components
- **Buttons:** Indigo primary CTA (`{colors.primary}`); destructive confirmations require `{colors.danger}` with explicit consequence text.
- **Inputs & Currency Fields:** Right-aligned `tnum` numeric entry with prefix/unit adornment inside `{colors.surface-raised}`.
- **Focus Ring:** `2px solid {colors.focus}` (`{colors.dark-primary}` in dark mode) with `2px` offset.
- **Status Badges:** Pair emerald (`Settled`), amber (`Pending`), and crimson (`Failed`) fills with distinct leading icons (`check`, `clock`, `alert`) so deltas never rely on hue alone.

## Do's and Don'ts
- **Do** align numeric columns right and lock `tnum` across every figure.
- **Do** pair positive/negative colour cues with `+`/`−` signs and directional arrows.
- **Don't** turn multi-row financial comparisons into staggered marketing cards.
- **Don't** display synthetic sample balances without a clear `Demo` label.

## Agent Iteration Guide
- Modify one ledger widget or form state per pass, citing `{colors.*}` and `{typography.*}` tokens.
- Keep `{colors.primary}` focused on primary commitments; avoid flooding charts with accent indigo.
- Re-check both light and dark surface ratios whenever adjusting muted ink tokens.
