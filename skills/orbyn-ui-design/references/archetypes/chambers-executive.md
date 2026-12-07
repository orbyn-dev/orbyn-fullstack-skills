---
version: "1.0"
name: "Chambers Executive"
category: "enterprise-advisory"
polarity: "light"
tags: "executive, advisory, charcoal-nav, zero-radius, deep-teal"
description: "Authoritative advisory layout pairing a deep charcoal navigation band, spacious light-weight serif headings, zero-radius buttons, and deep teal accents."
colors:
  primary: "#0F5E5E"
  on-primary: "#FFFFFF"
  canvas: "#FAFAF8"
  surface: "#F1F1EE"
  surface-raised: "#FFFFFF"
  ink: "#181A1B"
  ink-muted: "#52575A"
  border: "#D6D7D2"
  focus: "#0B4B4B"
  success: "#196643"
  on-success: "#FFFFFF"
  warning: "#875200"
  on-warning: "#FFFFFF"
  danger: "#A8202A"
  on-danger: "#FFFFFF"
  nav-canvas: "#1C1F21"
  nav-ink: "#F5F5F2"
  nav-ink-muted: "#B4B8BA"
  scrim-base: "#0E1012"
typography:
  display:
    fontFamily: "Libre Baskerville"
    fontSize: "2.75rem"
    fontWeight: "400"
    lineHeight: "1.16"
    letterSpacing: "-0.015em"
  heading:
    fontFamily: "Libre Baskerville"
    fontSize: "1.75rem"
    fontWeight: "400"
    lineHeight: "1.26"
    letterSpacing: "-0.01em"
  title:
    fontFamily: "Inter"
    fontSize: "1.0625rem"
    fontWeight: "600"
    lineHeight: "1.38"
    letterSpacing: "0em"
  body:
    fontFamily: "Inter"
    fontSize: "1rem"
    fontWeight: "400"
    lineHeight: "1.65"
    letterSpacing: "0em"
  body-sm:
    fontFamily: "Inter"
    fontSize: "0.875rem"
    fontWeight: "400"
    lineHeight: "1.5"
    letterSpacing: "0em"
  caption:
    fontFamily: "Inter"
    fontSize: "0.75rem"
    fontWeight: "600"
    lineHeight: "1.35"
    letterSpacing: "0.06em"
  mono:
    fontFamily: "Inter"
    fontSize: "0.875rem"
    fontWeight: "500"
    lineHeight: "1.5"
    letterSpacing: "0em"
rounded:
  control: "0px"
  card: "0px"
  badge: "2px"
  modal: "2px"
spacing:
  unit: "4px"
  gutter: "28px"
  section: "80px"
components:
  button-height: "44px"
  input-height: "44px"
  touch-target-min: "44px"
---
## Overview
Tailored for legal counsel, management advisory practices, institutional research portals, and executive briefings requiring composed restraint and timeless formal hierarchy.

## Colors
| Role | Token | Hex | Background | Contrast |
| --- | --- | --- | --- | --- |
| Primary ink | `ink` / `canvas` | `#181A1B` / `#FAFAF8` | `canvas` | `16.71:1` |
| Muted ink | `ink-muted` / `surface` | `#52575A` / `#F1F1EE` | `surface` | `6.47:1` |
| Deep teal CTA | `on-primary` / `primary` | `#FFFFFF` / `#0F5E5E` | `primary` | `7.55:1` |
| Charcoal nav band | `nav-ink` / `nav-ink-muted` | `#F5F5F2` / `#B4B8BA` | `nav-canvas` `#1C1F21` | `15.17:1` / `8.29:1` |
| Scrim overlay text | `nav-ink` | `#F5F5F2` | `scrim-base` `#0E1012` | `17.45:1` |
| Focus ring | `focus` | `#0B4B4B` | `canvas` | `9.47:1` |
| Status | `on-success` / `on-warning` / `on-danger` | `#FFFFFF` | `success` `#196643` / `warning` `#875200` / `danger` `#A8202A` | `6.95:1` / `6.49:1` / `7.23:1` |

## Themes
Warm architectural stone light canvas (`#FAFAF8`) anchored by a deep charcoal navigation band (`#1C1F21`) and muted stone callout bands (`#F1F1EE`).

## Typography
Spacious regular-weight (`400`) `Libre Baskerville` display headings project authority without heavy strokes, paired with neutral `Inter` prose and uppercase `0.06em`-tracked section kickers.
### Font Substitutes
- Display serif: `Libre Baskerville` (SIL OFL 1.1); substitute `Source Serif 4` (SIL OFL 1.1) or `Newsreader` (SIL OFL 1.1).
- UI & body sans: `Inter` (SIL OFL 1.1); substitute `IBM Plex Sans` (SIL OFL 1.1).

## Layout
Measured `1180px` container (`28px` gutters, `80px` vertical section spacing) beneath a full-bleed `72px` charcoal header band; lead hero imagery uses a dark gradient scrim (`rgba(14, 16, 18, 0.68)` over `{colors.scrim-base}`) behind white headlines.

## Responsive Behavior
Breakpoints at `640px`, `960px`, and `1180px`. Collapse multi-column practice briefs into single-column stacks below `960px`, maintain `44px` minimum tap targets on navigation drawers and rectangular CTAs, and lock editorial portraits/banners to `3:2` or `16:9` with `object-fit: cover`.

## Elevation and Depth
Flat architectural surfaces separated by `1px solid {colors.border}` rules and tonal stone bands; avoid decorative blur shadows across content blocks.

## Shapes
Crisp `0px` square geometry on buttons, inputs, and briefing panels; `2px` maximum on status tags and modal frames.

## Components
- **Buttons:** Zero-radius deep teal primary (`{colors.primary}` / `{colors.on-primary}`, `44px` height); `1px` outlined secondary buttons.
- **Photographic Scrims:** Directional dark gradient wash (`{colors.scrim-base}` at `0.72` opacity) guaranteeing `>= 4.5:1` under `{colors.nav-ink}` overlay typography.
- **Focus Ring:** `2px solid {colors.focus}` (`#5ED4D4` on `nav-canvas`) with `2px` offset.
- **Status Badges:** Formal `2px` tags pairing semantic colour with clear label text (`Published`, `Pending`, `Archived`).

## Do's and Don'ts
- **Do** keep serif display headings at regular weight (`400`) with generous leading.
- **Do** verify every hero overlay against its photographic scrim opacity before delivery.
- **Don't** introduce rounded pill buttons (`9999px`) that undercut formal zero-radius architecture.
- **Don't** crowd narrow viewports with dense multi-column legal indexes.

## Agent Iteration Guide
- Revise one section band, nav item, or briefing card per pass using `{colors.*}` and `{rounded.*}` tokens.
- Maintain `0px` button/card radii and regular-weight serif headings throughout.
- Re-check scrim contrast over photography if imagery brightness changes.
