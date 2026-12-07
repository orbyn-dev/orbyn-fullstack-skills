---
version: "1.0"
name: "Atmospheric Glass"
category: "glass-ambient"
polarity: "dark"
tags: [glassmorphism, dark, translucent, gradient-backdrop, ambient]
description: "Deep-indigo dark-tinted translucent glass surfaces over an atmospheric indigo-violet-magenta gradient backdrop with a protective scrim and solid reduced-transparency fallback."
colors:
  primary: "#93C5FD"
  on-primary: "#0B1326"
  canvas: "#0B1326"
  surface: "#131B2E"
  surface-raised: "#1D263E"
  ink: "#F1F5FF"
  ink-muted: "#B8C4DE"
  border: "#687BA6"
  focus: "#A5B4FC"
  success: "#34D399"
  on-success: "#052016"
  warning: "#FBBF24"
  on-warning: "#1F1402"
  danger: "#FB7185"
  on-danger: "#26050D"
typography:
  display:
    fontFamily: "Inter"
    fontSize: "2.5rem"
    fontWeight: "600"
    lineHeight: "1.1"
    letterSpacing: "-0.03em"
  heading:
    fontFamily: "Inter"
    fontSize: "1.5rem"
    fontWeight: "600"
    lineHeight: "1.22"
    letterSpacing: "-0.02em"
  title:
    fontFamily: "Inter"
    fontSize: "1.0625rem"
    fontWeight: "600"
    lineHeight: "1.35"
    letterSpacing: "-0.01em"
  body:
    fontFamily: "Inter"
    fontSize: "0.9375rem"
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
  control: "10px"
  card: "18px"
  badge: "9999px"
  modal: "22px"
spacing:
  unit: "4px"
  gutter: "20px"
  section: "48px"
components:
  button-height: "40px"
  input-height: "40px"
  touch-target-min: "44px"
---
## Overview
Built for ambient telemetry hubs, spatial control decks, and atmospheric overview surfaces where frosted dark panes float cleanly over a rich multi-stop backdrop without sacrificing text legibility.

## Colors
| Role | Token | Hex | Background | Contrast |
| --- | --- | --- | --- | --- |
| Primary ink (solid) | `ink` / `canvas` | `#F1F5FF` / `#0B1326` | `canvas` | `16.95:1` |
| Primary ink (worst glass) | `ink` / composited standard glass | `#F1F5FF` / `#231530` | `rgba(11, 19, 38, 0.72)` over scrimmed `#DB2777` | `15.76:1` |
| Primary ink (worst elevated) | `ink` / composited elevated glass | `#F1F5FF` / `#1C1834` | `rgba(15, 24, 48, 0.84)` over `#621B48` (8-bit scrimmed `#DB2777`) | `15.65:1` |
| Muted ink (solid raised) | `ink-muted` / `surface-raised` | `#B8C4DE` / `#1D263E` | `surface-raised` | `8.57:1` |
| Muted ink (worst glass) | `ink-muted` / composited standard glass | `#B8C4DE` / `#231530` | `rgba(11, 19, 38, 0.72)` over scrimmed `#DB2777` | `9.82:1` |
| Primary CTA | `on-primary` / `primary` | `#0B1326` / `#93C5FD` | `primary` | `10.26:1` |
| Focus ring | `focus` | `#A5B4FC` | `canvas` / `surface-raised` / `#231530` | `9.28:1` / `7.53:1` / `8.62:1` |
| UI border | `border` | `#687BA6` | `canvas` / `surface-raised` / `#231530` | `4.38:1` / `3.55:1` / `4.07:1` |
| Status | `on-success` / `on-warning` / `on-danger` | `#052016` / `#1F1402` / `#26050D` | `success` `#34D399` / `warning` `#FBBF24` / `danger` `#FB7185` | `8.92:1` / `10.85:1` / `7.03:1` |

## Themes
Dark-tinted translucent glass over a deep-indigo, violet, and magenta ambient backdrop (`linear-gradient(135deg, #0B1326 0%, #4338CA 52%, #DB2777 100%)`) veiled by a protective dark scrim (`rgba(11, 19, 38, 0.58)`). Standard glass panels use `rgba(11, 19, 38, 0.72)` and elevated overlays use `rgba(15, 24, 48, 0.84)` with `backdrop-filter: blur(20px) saturate(135%)`—never un-tinted white-alpha glass directly over bright pink or violet stops.

Include a mandatory `@media (prefers-reduced-transparency: reduce)` fallback that replaces translucent panels and blurs with solid opaque tokens (`canvas: #0B1326`, `surface: #131B2E`, `surface-raised: #1D263E`) and `backdrop-filter: none`.

## Typography
Clean geometric `Inter` across display titles, panel headers, and body copy, paired with `JetBrains Mono` (`font-variant-numeric: tabular-nums`) for live readouts, coordinates, and timestamps. Never rely on `text-shadow` to rescue low-contrast text over translucent layers.
### Font Substitutes
- UI & display sans: `Inter` (SIL OFL 1.1); substitute `IBM Plex Sans` (SIL OFL 1.1) or `Public Sans` (SIL OFL 1.1).
- Monospace & tabular metrics: `JetBrains Mono` (SIL OFL 1.1); substitute `IBM Plex Mono` (SIL OFL 1.1).

## Layout
Spacious modular bento grid (`1280px` max container, `20px` gutter) floating over the full-bleed scrimmed ambient stage (`min-height: 100dvh`), keeping background artwork calm and unobstructed around focused workspace cards.

## Responsive Behavior
Breakpoints at `640px`, `1024px`, and `1280px`. Stack multi-column glass decks into single-column cards below `768px`, preserve `44px` minimum touch targets on interactive controls, and cap concurrent blurred layers on mobile viewports to avoid scroll compositing lag.

## Elevation and Depth
Depth combines dark-tinted translucent fills (`rgba(11, 19, 38, 0.72)` -> `rgba(15, 24, 48, 0.84)`), `backdrop-filter: blur(20px) saturate(135%)`, a crisp `1px solid rgba(255, 255, 255, 0.18)` outer refraction edge, and soft dark elevation (`0 18px 42px rgba(4, 8, 20, 0.55)`) on raised overlays. Interactive controls use `{colors.border}` (`#687BA6`) so input and button boundaries meet non-text contrast independently of the specular rim.

## Shapes
Generous `18px` card radii, `22px` modal and drawer shells, `10px` inner controls, and pill (`9999px`) status chips.

## Components
- **Primary Button:** Solid high-contrast `{colors.primary}` (`#93C5FD`) fill with `{colors.on-primary}` (`#0B1326`) label.
- **Glass Card & Overlay:** `rgba(11, 19, 38, 0.72)` (or `rgba(15, 24, 48, 0.84)` elevated) with `1px solid rgba(255, 255, 255, 0.18)` refraction edge, dropping to solid `{colors.surface}` / `{colors.surface-raised}` under `@media (prefers-reduced-transparency: reduce)`.
- **Inputs & Controls:** Dark glass fill with `1px solid {colors.border}` (`#687BA6`) and `{colors.ink}` text.
- **Focus Ring:** `2px solid {colors.focus}` (`#A5B4FC`) with `2px` offset.
- **Status Badges:** Solid `{colors.success}`, `{colors.warning}`, and `{colors.danger}` fills paired with dark ink (`on-success`, `on-warning`, `on-danger`) and explicit text labels.

## Do's and Don'ts
- **Do** keep the protective dark scrim (`rgba(11, 19, 38, 0.58)`) between vibrant backdrop stops and glass panes.
- **Do** ship `@media (prefers-reduced-transparency: reduce)` solid fallbacks (`#0B1326`, `#131B2E`, `#1D263E`) in the same stylesheet.
- **Don't** place white-alpha glass (`rgba(255, 255, 255, 0.1–0.25)`) directly over `#DB2777` or bright violet stops.
- **Don't** depend on `text-shadow` or hover blur shifts for readable text.

## Agent Iteration Guide
- Adjust backdrop stop saturation, scrim opacity, or glass alpha together and re-verify worst-case composited contrast via `scripts/colour_contrast.py`.
- Keep interactive CTAs solid (`{colors.primary}` / `{colors.on-primary}`) rather than translucent so primary actions remain unmistakable.
- Test both translucent rendering and `prefers-reduced-transparency: reduce` before delivery.

Reviewed inspiration, observed 2026-12-07: `google-labs-code/design.md` `examples/atmospheric-glass` (`db977b3c`, Apache-2.0 — visual concept independently reworked with dark-tinted WCAG-AA glass fills and reduced-transparency fallback).
