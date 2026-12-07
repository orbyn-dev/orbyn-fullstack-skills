---
version: "1.0"
name: "Broadsheet News"
category: "news-publishing"
polarity: "light"
tags: "editorial, multi-column, rules-not-cards, serif-display, ink-blue"
description: "Paper-white multi-column editorial grid separated by 1px hairline rules instead of cards, high-contrast serif headlines, and ink-blue links."
colors:
  primary: "#1A4D8F"
  on-primary: "#FFFFFF"
  canvas: "#FDFDFB"
  surface: "#F5F4F0"
  surface-raised: "#FFFFFF"
  ink: "#121212"
  ink-muted: "#545454"
  border: "#D6D4CE"
  focus: "#133E75"
  success: "#1A683B"
  on-success: "#FFFFFF"
  warning: "#8A5200"
  on-warning: "#FFFFFF"
  danger: "#A82020"
  on-danger: "#FFFFFF"
typography:
  display:
    fontFamily: "Newsreader"
    fontSize: "2.75rem"
    fontWeight: "600"
    lineHeight: "1.08"
    letterSpacing: "-0.02em"
  heading:
    fontFamily: "Newsreader"
    fontSize: "1.5rem"
    fontWeight: "600"
    lineHeight: "1.2"
    letterSpacing: "-0.015em"
  title:
    fontFamily: "Newsreader"
    fontSize: "1.125rem"
    fontWeight: "500"
    lineHeight: "1.3"
    letterSpacing: "-0.005em"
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
    fontFamily: "IBM Plex Mono"
    fontSize: "0.75rem"
    fontWeight: "500"
    lineHeight: "1.35"
    letterSpacing: "0.04em"
  mono:
    fontFamily: "IBM Plex Mono"
    fontSize: "0.8125rem"
    fontWeight: "400"
    lineHeight: "1.5"
    letterSpacing: "0em"
rounded:
  control: "2px"
  card: "0px"
  badge: "2px"
  modal: "4px"
spacing:
  unit: "4px"
  gutter: "24px"
  section: "56px"
components:
  button-height: "40px"
  input-height: "40px"
  touch-target-min: "44px"
---
## Overview
Designed for journalism editions, policy journals, and digest front pages where dense story hierarchy relies on column rules, typographic scale, and crisp paper contrast rather than boxed cards.

## Colors
| Role | Token | Hex | Background | Contrast |
| --- | --- | --- | --- | --- |
| Primary ink | `ink` / `canvas` | `#121212` / `#FDFDFB` | `canvas` | `18.39:1` |
| Muted ink | `ink-muted` / `surface` | `#545454` / `#F5F4F0` | `surface` | `6.88:1` |
| Ink-blue link/CTA | `on-primary` / `primary` | `#FFFFFF` / `#1A4D8F` | `primary` | `8.39:1` |
| Focus ring | `focus` | `#133E75` | `canvas` | `10.45:1` |
| Status | `on-success` / `on-warning` / `on-danger` | `#FFFFFF` | `success` `#1A683B` / `warning` `#8A5200` / `danger` `#A82020` | `6.80:1` / `6.39:1` / `7.26:1` |

## Themes
Classic paper-white daylight polarity (`#FDFDFB`) with subtle newsprint inset bands (`#F5F4F0`) for briefs, corrections, or archive indexes.

## Typography
Commanding `Newsreader` headlines carry lead-story weight, paired with `Inter` for body copy and `IBM Plex Mono` for datelines, edition numbers, and market ticks (`tnum`).
### Font Substitutes
- Editorial serif: `Newsreader` (SIL OFL 1.1); substitute `Source Serif 4` (SIL OFL 1.1) or `Libre Baskerville` (SIL OFL 1.1).
- UI & article body sans: `Inter` (SIL OFL 1.1); substitute `IBM Plex Sans` (SIL OFL 1.1).
- Monospace metadata: `IBM Plex Mono` (SIL OFL 1.1); substitute `JetBrains Mono` (SIL OFL 1.1).

## Layout
Use an asymmetric 12-column editorial grid (`1240px` max, `24px` gutter) with `1px solid {colors.border}` horizontal and vertical column rules separating stories instead of card containers.

## Responsive Behavior
Breakpoints at `640px`, `960px`, and `1240px`. Drop vertical column rules when stacking to a single column below `960px` and keep horizontal rule dividers; keep `44px` tap targets on section tabs and story actions; enforce `3:2` or `16:9` photo frames with `object-fit: cover` and explicit captions.

## Elevation and Depth
Zero elevation across editorial grids; depth comes purely from typography scale, whitespace, and `1px` rules. Reserve faint shadow (`0 8px 24px rgba(18, 18, 18, 0.12)`) only for edition drawers or modal alerts.

## Shapes
Sharp architectural `0px` story blocks and `2px` controls, inputs, and edition tags; `4px` on dialogs.

## Components
- **Hyperlinks & Buttons:** Underlined or ink-blue (`{colors.primary}`) text links; crisp `2px`-radius primary buttons (`{colors.primary}` / `{colors.on-primary}`).
- **Masthead & Section Rules:** Double top/bottom hairline rules (`2px` ink over `1px` `{colors.border}`) anchoring datelines and section jumps.
- **Focus Ring:** `2px solid {colors.focus}` with `2px` offset.
- **Editorial Tags:** Compact `2px` tags (`Analysis`, `Correction`, `Live`) pairing semantic colour with clear label text.

## Do's and Don'ts
- **Do** separate stories with thin rules and deliberate typographic hierarchy.
- **Do** underline inline hyperlinks in body prose in addition to `{colors.primary}` colour.
- **Don't** wrap every headline teaser in a rounded shadowed card.
- **Don't** stretch photography across arbitrary heights without fixed aspect ratios.

## Agent Iteration Guide
- Refine one masthead, story slot, or brief rail at a time using `{colors.*}` and `{rounded.*}` tokens.
- Keep `0–2px` sharp geometry; reject pill badges on datelines or cards.
- Check long multi-line headlines at narrow widths to prevent rule collisions.
