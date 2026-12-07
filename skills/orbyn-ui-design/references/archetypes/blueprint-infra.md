---
version: "1.0"
name: "Blueprint Infra"
category: "infrastructure-docs"
polarity: "light"
tags: "documentation, structural-grid, technical, emerald-amber, mono-badges"
description: "Cool off-white structural canvas with visible hairline grid lines, dark slate ink, emerald/amber status accents, and compact code badges."
colors:
  primary: "#0B6E4F"
  on-primary: "#FFFFFF"
  canvas: "#F5F7FA"
  surface: "#EBEEF4"
  surface-raised: "#FFFFFF"
  ink: "#111827"
  ink-muted: "#4B5565"
  accent-amber: "#8A5300"
  border: "#CFD7E3"
  focus: "#0B6E4F"
  success: "#0B6E4F"
  on-success: "#FFFFFF"
  warning: "#8A5300"
  on-warning: "#FFFFFF"
  danger: "#B42318"
  on-danger: "#FFFFFF"
typography:
  display:
    fontFamily: "Space Grotesk"
    fontSize: "2.5rem"
    fontWeight: "600"
    lineHeight: "1.12"
    letterSpacing: "-0.03em"
  heading:
    fontFamily: "Space Grotesk"
    fontSize: "1.5rem"
    fontWeight: "600"
    lineHeight: "1.25"
    letterSpacing: "-0.02em"
  title:
    fontFamily: "Space Grotesk"
    fontSize: "1.0625rem"
    fontWeight: "600"
    lineHeight: "1.35"
    letterSpacing: "-0.01em"
  body:
    fontFamily: "Space Grotesk"
    fontSize: "0.9375rem"
    fontWeight: "400"
    lineHeight: "1.6"
    letterSpacing: "0em"
  body-sm:
    fontFamily: "Space Grotesk"
    fontSize: "0.875rem"
    fontWeight: "400"
    lineHeight: "1.5"
    letterSpacing: "0em"
  caption:
    fontFamily: "IBM Plex Mono"
    fontSize: "0.75rem"
    fontWeight: "500"
    lineHeight: "1.4"
    letterSpacing: "0.04em"
  mono:
    fontFamily: "IBM Plex Mono"
    fontSize: "0.8125rem"
    fontWeight: "400"
    lineHeight: "1.55"
    letterSpacing: "0em"
rounded:
  control: "4px"
  card: "6px"
  badge: "4px"
  modal: "8px"
spacing:
  unit: "4px"
  gutter: "20px"
  section: "64px"
components:
  button-height: "38px"
  input-height: "38px"
  touch-target-min: "44px"
---
## Overview
Tailored for API references, infrastructure documentation, SDK portals, and architectural specs where technical scannability and structural clarity come first.

## Colors
| Role | Token | Hex | Background | Contrast |
| --- | --- | --- | --- | --- |
| Primary ink | `ink` / `canvas` | `#111827` / `#F5F7FA` | `canvas` | `16.53:1` |
| Muted ink | `ink-muted` / `surface` | `#4B5565` / `#EBEEF4` | `surface` | `6.48:1` |
| Primary CTA | `on-primary` / `primary` | `#FFFFFF` / `#0B6E4F` | `primary` | `6.25:1` |
| Amber callout | `accent-amber` | `#8A5300` | `surface` `#EBEEF4` | `5.45:1` |
| Focus ring | `focus` | `#0B6E4F` | `canvas` | `5.83:1` |
| Status | `on-success` / `on-warning` / `on-danger` | `#FFFFFF` | `success` `#0B6E4F` / `warning` `#8A5300` / `danger` `#B42318` | `6.25:1` / `6.33:1` / `6.57:1` |

## Themes
Light engineering-paper polarity (`#F5F7FA`) with crisp white code/card wells (`#FFFFFF`) and cool slate inset zones (`#EBEEF4`). Keep code blocks on `{colors.surface-raised}` with `1px solid {colors.border}` or an intentional dark code container if user-configured.

## Typography
Pair `Space Grotesk` headings and technical prose with `IBM Plex Mono` for HTTP methods, CLI flags, environment keys, and uppercase section labels (`0.04em` tracking, `tnum` on port/byte counts).
### Font Substitutes
- Technical sans: `Space Grotesk` (SIL OFL 1.1); substitute `IBM Plex Sans` (SIL OFL 1.1) or `Inter` (SIL OFL 1.1).
- Monospace: `IBM Plex Mono` (SIL OFL 1.1); substitute `JetBrains Mono` (SIL OFL 1.1).

## Layout
Three-column documentation shell inside `1360px` max width: `240px` left tree nav, `720px` main spec column, and `240px` sticky on-page anchor rail over a faint `1px` structural grid (`{colors.border}` at 35% opacity).

## Responsive Behavior
Breakpoints at `640px`, `1024px`, and `1280px`. Collapse the right table of contents below `1280px` and move the left tree into a header menu drawer below `1024px`; guarantee `44px` tap targets on copy-code buttons and nav links; scroll wide code fences internally without breaking page width.

## Elevation and Depth
Flat schematic depth defined by `1px solid {colors.border}` lines and subtle surface steps (`{colors.canvas}` -> `{colors.surface-raised}`). Avoid drop shadows outside search popovers.

## Shapes
Crisp `4px` corners on controls and inline code badges, `6px` on callout panels and code blocks, `8px` on search dialogs.

## Components
- **Buttons:** Rectangular `4px` emerald primary CTA (`{colors.primary}`) and hairline outline copy/action buttons.
- **Code Badges:** Compact `4px` monospace chips (`GET`, `POST`, `DEPRECATED`) combining semantic fill/border with explicit text.
- **Focus Ring:** `2px solid {colors.focus}` with `2px` offset.
- **Callouts:** Left `3px` accent rule (`{colors.primary}` for tips, `{colors.accent-amber}` for deprecation warnings, `{colors.danger}` for breaking changes) with icon + heading.

## Do's and Don'ts
- **Do** align section grids to visible hairline coordinates and label endpoints in monospace.
- **Do** include a keyboard-accessible copy control on every multi-line snippet.
- **Don't** turn technical docs into oversized marketing hero cards.
- **Don't** hide deprecation or breaking-change warnings behind colour alone.

## Agent Iteration Guide
- Update one doc component or callout variant at a time using `{colors.*}` and `{rounded.*}` tokens.
- Keep `4px`/`6px` schematic sharpness intact; reject soft pill overrides on method badges.
- Confirm both `{colors.primary}` and `{colors.accent-amber}` pass contrast on `{colors.surface}` after edits.
