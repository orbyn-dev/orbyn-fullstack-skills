---
version: "1.0"
name: "Ivory Editorial"
category: "editorial-ai"
polarity: "light"
tags: "light-mode, editorial, serif, warm-paper, pill-controls"
description: "Warm ivory paper canvas with deep charcoal ink, serif display voice, accessible terracotta accents, and an anchored dark footer band."
colors:
  primary: "#A84226"
  on-primary: "#FFFFFF"
  canvas: "#FAF7F2"
  surface: "#F3EFE6"
  surface-raised: "#FFFFFF"
  ink: "#1D1B18"
  ink-muted: "#5D574F"
  border: "#DFD8CC"
  focus: "#9C3B20"
  success: "#216E45"
  on-success: "#FFFFFF"
  warning: "#8F5B00"
  on-warning: "#FFFFFF"
  danger: "#B32D2E"
  on-danger: "#FFFFFF"
  inverse-canvas: "#1A1815"
  inverse-ink: "#F6F2EA"
  inverse-ink-muted: "#C2BBB0"
typography:
  display:
    fontFamily: "Source Serif 4"
    fontSize: "3rem"
    fontWeight: "500"
    lineHeight: "1.1"
    letterSpacing: "-0.02em"
  heading:
    fontFamily: "Source Serif 4"
    fontSize: "1.875rem"
    fontWeight: "500"
    lineHeight: "1.2"
    letterSpacing: "-0.015em"
  title:
    fontFamily: "Plus Jakarta Sans"
    fontSize: "1.125rem"
    fontWeight: "600"
    lineHeight: "1.35"
    letterSpacing: "-0.005em"
  body:
    fontFamily: "Plus Jakarta Sans"
    fontSize: "1rem"
    fontWeight: "400"
    lineHeight: "1.65"
    letterSpacing: "0em"
  body-sm:
    fontFamily: "Plus Jakarta Sans"
    fontSize: "0.875rem"
    fontWeight: "400"
    lineHeight: "1.5"
    letterSpacing: "0em"
  caption:
    fontFamily: "Plus Jakarta Sans"
    fontSize: "0.75rem"
    fontWeight: "500"
    lineHeight: "1.4"
    letterSpacing: "0.02em"
  mono:
    fontFamily: "IBM Plex Mono"
    fontSize: "0.875rem"
    fontWeight: "400"
    lineHeight: "1.55"
    letterSpacing: "0em"
rounded:
  control: "9999px"
  card: "16px"
  badge: "9999px"
  modal: "20px"
spacing:
  unit: "4px"
  gutter: "24px"
  section: "88px"
components:
  button-height: "44px"
  input-height: "44px"
  touch-target-min: "44px"
---
## Overview
Designed for long-form writing assistants, research publications, and thoughtful product narratives where calm paper warmth and clear typographic hierarchy set the pace.

## Colors
| Role | Token | Hex | Background | Contrast |
| --- | --- | --- | --- | --- |
| Primary ink | `ink` / `canvas` | `#1D1B18` / `#FAF7F2` | `canvas` | `16.08:1` |
| Muted ink | `ink-muted` / `surface` | `#5D574F` / `#F3EFE6` | `surface` | `6.22:1` |
| Primary CTA | `on-primary` / `primary` | `#FFFFFF` / `#A84226` | `primary` | `6.05:1` |
| Inverse footer | `inverse-ink` / `inverse-ink-muted` | `#F6F2EA` / `#C2BBB0` | `inverse-canvas` `#1A1815` | `15.87:1` / `9.30:1` |
| Focus ring | `focus` | `#9C3B20` | `canvas` | `6.42:1` |
| Status | `on-success` / `on-warning` / `on-danger` | `#FFFFFF` | `success` `#216E45` / `warning` `#8F5B00` / `danger` `#B32D2E` | `6.21:1` / `5.73:1` / `6.30:1` |

## Themes
Light paper canvas (`#FAF7F2`) paired with an intentional dark closing band (`#1A1815` with `#F6F2EA` ink) for footers, legal navigation, or spotlight research notes.

## Typography
Use `Source Serif 4` for display and section headings to anchor editorial authority, paired with `Plus Jakarta Sans` at `65ch` maximum prose width for body clarity and `IBM Plex Mono` for citations or prompt snippets.
### Font Substitutes
- Display serif: `Source Serif 4` (SIL OFL 1.1); substitute `Newsreader` (SIL OFL 1.1) or `Lora` (SIL OFL 1.1).
- UI & body sans: `Plus Jakarta Sans` (SIL OFL 1.1); substitute `Inter` (SIL OFL 1.1).
- Monospace: `IBM Plex Mono` (SIL OFL 1.1); substitute `JetBrains Mono` (SIL OFL 1.1).

## Layout
Center prose columns inside a `1120px` outer frame (`680px` reading measure for essays), separated by generous `88px` vertical section spacing and `24px` column gutters.

## Responsive Behavior
Breakpoints at `640px`, `960px`, and `1120px`. Multi-column feature bands collapse cleanly to single-column reading order below `960px`; controls retain `44px` height on all viewports; editorial figures preserve native `4:3` or `16:10` framing with `object-fit: cover`.

## Elevation and Depth
Rely on subtle tonal warm shifts (`{colors.canvas}` vs `{colors.surface}` and `{colors.surface-raised}`) plus `1px solid {colors.border}`. Avoid harsh cold drop shadows; use soft warm ambient elevation only on floating menus.

## Shapes
Soft pill buttons and filter chips (`9999px`) contrast with gently rounded `16px` cards and `20px` sheets.

## Components
- **Buttons:** Pill-shaped primary buttons (`{colors.primary}`, `{colors.on-primary}`); secondary actions use `{colors.surface}` with `{colors.border}`.
- **Inputs:** Rounded `12px` text inputs or `9999px` search bars on `{colors.surface-raised}` with `44px` minimum height.
- **Focus Ring:** `2px solid {colors.focus}` with `2px` offset (`#E88A6F` on `inverse-canvas` dark bands, `7.00:1`).
- **Status Badges:** Compact pill tags pairing semantic background, white ink, icon, and plain label.

## Do's and Don'ts
- **Do** give headings generous breathing room above and tight attachment to their own lead paragraph.
- **Do** anchor the page with a high-contrast `{colors.inverse-canvas}` footer band.
- **Don't** fill large panels with saturated terracotta; reserve `{colors.primary}` for primary actions and active links.
- **Don't** mix sharp zero-radius boxes with pill buttons in the same form group.

## Agent Iteration Guide
- Adjust one component or band at a time using `{colors.*}` and `{spacing.*}` tokens.
- Keep `65ch` prose limits intact when revising card or article layouts.
- Re-verify contrast via `colour_contrast.py` if shifting warm surface tints.
