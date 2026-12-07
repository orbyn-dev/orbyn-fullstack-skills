---
version: "1.0"
name: "Gallery Minimal"
category: "showcase-retail"
polarity: "mixed"
tags: [showcase, photography-first, alternating-chapters, whitespace, action-blue]
description: "Generous gallery whitespace and edge-to-edge photography tiles across alternating light and dark chapters with a single action-blue interactive token."
colors:
  primary: "#0058CC"
  on-primary: "#FFFFFF"
  canvas: "#FFFFFF"
  surface: "#F4F4F5"
  surface-raised: "#FAFAFB"
  ink: "#111113"
  ink-muted: "#57575E"
  border: "#E1E1E6"
  focus: "#0058CC"
  success: "#166B3F"
  on-success: "#FFFFFF"
  warning: "#875300"
  on-warning: "#FFFFFF"
  danger: "#BA1E2D"
  on-danger: "#FFFFFF"
  dark-canvas: "#111113"
  dark-surface: "#1B1B1F"
  dark-ink: "#F8F8FA"
  dark-ink-muted: "#A4A4AE"
  dark-border: "#2C2C32"
  dark-focus: "#66A3FF"
typography:
  display:
    fontFamily: "Instrument Sans"
    fontSize: "3.25rem"
    fontWeight: "600"
    lineHeight: "1.06"
    letterSpacing: "-0.03em"
  heading:
    fontFamily: "Instrument Sans"
    fontSize: "2rem"
    fontWeight: "600"
    lineHeight: "1.16"
    letterSpacing: "-0.025em"
  title:
    fontFamily: "Instrument Sans"
    fontSize: "1.1875rem"
    fontWeight: "500"
    lineHeight: "1.32"
    letterSpacing: "-0.015em"
  body:
    fontFamily: "Inter"
    fontSize: "1rem"
    fontWeight: "400"
    lineHeight: "1.6"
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
    fontWeight: "500"
    lineHeight: "1.4"
    letterSpacing: "0.02em"
  mono:
    fontFamily: "Inter"
    fontSize: "0.875rem"
    fontWeight: "500"
    lineHeight: "1.45"
    letterSpacing: "0em"
rounded:
  control: "9999px"
  card: "16px"
  badge: "9999px"
  modal: "20px"
spacing:
  unit: "4px"
  gutter: "16px"
  section: "96px"
components:
  button-height: "44px"
  input-height: "44px"
  touch-target-min: "44px"
---
## Overview
Built for hardware showcases, industrial design catalogs, and photography-driven storefronts where clean studio tiles, alternating light/dark chapters, and unhurried whitespace frame the object.

## Colors
| Role | Token | Hex | Background | Contrast |
| --- | --- | --- | --- | --- |
| Light ink | `ink` / `ink-muted` | `#111113` / `#57575E` | `canvas` `#FFFFFF` / `surface` `#F4F4F5` | `18.86:1` / `6.52:1` |
| Dark chapter | `dark-ink` / `dark-ink-muted` | `#F8F8FA` / `#A4A4AE` | `dark-canvas` `#111113` / `dark-surface` `#1B1B1F` | `17.78:1` / `6.95:1` |
| Action-blue CTA | `on-primary` / `primary` | `#FFFFFF` / `#0058CC` | `primary` | `6.43:1` |
| Focus ring | `focus` / `dark-focus` | `#0058CC` / `#66A3FF` | `canvas` / `dark-canvas` | `6.43:1` / `7.41:1` |
| Status | `on-success` / `on-warning` / `on-danger` | `#FFFFFF` | `success` `#166B3F` / `warning` `#875300` / `danger` `#BA1E2D` | `6.54:1` / `6.43:1` / `6.34:1` |

## Themes
Alternates pure gallery white (`#FFFFFF`) and studio charcoal (`#111113`) chapter bands to distinguish product families or editorial stories. Never leave light-mode blue focus outlines on dark chapters; switch to `{colors.dark-focus}`.

## Typography
Pair crisp geometric `Instrument Sans` headlines with neutral `Inter` captions and technical spec sheets (`tnum` on prices, dimensions, and comparison tables).
### Font Substitutes
- Display sans: `Instrument Sans` (SIL OFL 1.1); substitute `Plus Jakarta Sans` (SIL OFL 1.1) or `DM Sans` (SIL OFL 1.1).
- Body & spec sans: `Inter` (SIL OFL 1.1); substitute `IBM Plex Sans` (SIL OFL 1.1).

## Layout
Full-bleed chapter bands wrapping a `1360px` tile grid (`16px` gutters, `96px` vertical chapter rhythm). Let large photography tiles fill generous 2-up or 1+2 asymmetric grids.

## Responsive Behavior
Breakpoints at `640px`, `960px`, and `1280px`. Collapse 2-up showcase tiles into single full-width tiles below `720px`, enforce `44px` minimum tap targets on pill CTAs and variant swatches, and fix tile media to `4:3` or `16:10` with `object-fit: cover` (or `contain` over neutral studio backdrops).

## Elevation and Depth
Flat studio surfaces (`{colors.surface}` / `{colors.dark-surface}`) separated by whitespace rather than borders or drop shadows. Reserve soft scrims (`rgba(17, 17, 19, 0.55)`) only where white captions cross edge-to-edge photography.

## Shapes
Full pill primary CTAs (`9999px`), generous `16px` showcase tiles, and `20px` configuration drawers.

## Components
- **Buttons:** Single action-blue pill primary (`{colors.primary}` / `{colors.on-primary}`); secondary pill outlines using `{colors.ink}` or `{colors.dark-ink}`.
- **Variant Swatches:** Circular swatch buttons with active `2px` outer ring, explicit colour label, and `44px` tap target.
- **Focus Ring:** `2px solid {colors.focus}` (`{colors.dark-focus}` on dark chapters) with `2px` offset.
- **Availability Badges:** Semantic pills with icon + text (`In stock`, `Backorder`, `Unavailable`).

## Do's and Don'ts
- **Do** give hero photography unobstructed whitespace and concise two-line captions.
- **Do** add a verified gradient scrim whenever text sits atop an image tile.
- **Don't** introduce secondary decorative accent hues alongside `{colors.primary}` action blue.
- **Don't** place multi-paragraph marketing walls inside showcase tiles.

## Agent Iteration Guide
- Adjust one showcase chapter or tile grid per pass, referencing `{colors.*}` and `{spacing.*}` tokens.
- Preserve the single action-blue interactive token across both light and dark bands.
- Inspect image crop and text contrast over edge photography on narrow mobile widths.
