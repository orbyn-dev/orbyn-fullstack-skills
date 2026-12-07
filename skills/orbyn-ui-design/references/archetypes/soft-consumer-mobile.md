---
version: "1.0"
name: "Soft Consumer Mobile"
category: "consumer-marketplace"
polarity: "light"
tags: "consumer, mobile-first, rounded-cards, soft-shadow, coral-cta"
description: "Warm white consumer marketplace canvas with generous 12-16px rounded cards, soft elevation shadows, and a decisive deep-rose primary CTA."
colors:
  primary: "#C8284B"
  on-primary: "#FFFFFF"
  canvas: "#FFFDFB"
  surface: "#F8F4F1"
  surface-raised: "#FFFFFF"
  ink: "#211A1B"
  ink-muted: "#635557"
  border: "#EAE2DD"
  focus: "#A81E3D"
  success: "#196B42"
  on-success: "#FFFFFF"
  warning: "#8B5300"
  on-warning: "#FFFFFF"
  danger: "#B41D2D"
  on-danger: "#FFFFFF"
typography:
  display:
    fontFamily: "DM Sans"
    fontSize: "2.25rem"
    fontWeight: "700"
    lineHeight: "1.14"
    letterSpacing: "-0.025em"
  heading:
    fontFamily: "DM Sans"
    fontSize: "1.5rem"
    fontWeight: "700"
    lineHeight: "1.22"
    letterSpacing: "-0.02em"
  title:
    fontFamily: "DM Sans"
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
    fontFamily: "Inter"
    fontSize: "0.875rem"
    fontWeight: "600"
    lineHeight: "1.4"
    letterSpacing: "0em"
rounded:
  control: "12px"
  card: "16px"
  badge: "9999px"
  modal: "20px"
spacing:
  unit: "4px"
  gutter: "16px"
  section: "40px"
components:
  button-height: "48px"
  input-height: "48px"
  touch-target-min: "44px"
---
## Overview
Built for booking flows, local marketplaces, and mobile-first consumer storefronts where friendly rounded geometry, warm surfaces, and an unmistakable checkout CTA drive confident action.

## Colors
| Role | Token | Hex | Background | Contrast |
| --- | --- | --- | --- | --- |
| Primary ink | `ink` / `canvas` | `#211A1B` / `#FFFDFB` | `canvas` | `16.85:1` |
| Muted ink | `ink-muted` / `surface` | `#635557` / `#F8F4F1` | `surface` | `6.47:1` |
| Primary CTA | `on-primary` / `primary` | `#FFFFFF` / `#C8284B` | `primary` | `5.44:1` |
| Focus ring | `focus` | `#A81E3D` | `canvas` | `7.09:1` |
| Status | `on-success` / `on-warning` / `on-danger` | `#FFFFFF` | `success` `#196B42` / `warning` `#8B5300` / `danger` `#B41D2D` | `6.52:1` / `6.30:1` / `6.66:1` |

## Themes
Warm off-white daylight polarity (`#FFFDFB`) with soft stone-blush utility sections (`#F8F4F1`) and pure white elevated listing cards (`#FFFFFF`).

## Typography
Friendly geometric `DM Sans` headings establish warmth and hierarchy, paired with clear `Inter` listing descriptions and `tnum` pricing/rating numerals (`$48.00 · 4.9`).
### Font Substitutes
- Display & heading sans: `DM Sans` (SIL OFL 1.1); substitute `Plus Jakarta Sans` (SIL OFL 1.1).
- Body & metadata sans: `Inter` (SIL OFL 1.1); substitute `Public Sans` (SIL OFL 1.1).

## Layout
Mobile-first single-column stream expanding cleanly to a 4-column card grid inside a `1200px` desktop container (`16px` gutter, `40px` section gaps), with a sticky mobile booking bar when pricing actions scroll out of view.

## Responsive Behavior
Breakpoints at `480px`, `768px`, and `1200px`. Use 1-up cards on phone, 2-up on tablet, and 4-up on desktop; keep all buttons and inputs at `48px` height (`>= 44px` touch target); lock listing thumbnails to `4:3` or `1:1` with `object-fit: cover` so uneven photos never break grid alignment.

## Elevation and Depth
Soft warm ambient shadows (`0 4px 16px rgba(33, 26, 27, 0.08)`) paired with `1px solid {colors.border}` on `{colors.surface-raised}` cards and sticky checkout sheets (`0 -4px 20px rgba(33, 26, 27, 0.08)`).

## Shapes
Approachable `12px` controls and search pills, `16px` listing cards, `9999px` filter chips, and `20px` bottom sheets.

## Components
- **Buttons:** Decisive deep-rose primary CTA (`{colors.primary}` / `{colors.on-primary}`, `48px` tall); neutral outline secondary on `{colors.surface-raised}`.
- **Search & Filter Bar:** Grouped `12px` or pill bar with generous touch padding and clear active-filter count.
- **Focus Ring:** `2px solid {colors.focus}` with `2px` offset.
- **Status Pills:** Semantic badge with icon + plain copy (`Available`, `Limited`, `Sold out`).

## Do's and Don'ts
- **Do** keep one decisive `{colors.primary}` checkout/booking CTA visible per card or sheet.
- **Do** format prices, ratings, and dates with `tnum` and clear labels.
- **Don't** invent fake scarcity counts, unverified reviews, or hidden fees.
- **Don't** squeeze icon buttons below `44px` on touch screens.

## Agent Iteration Guide
- Adjust one listing card, filter bar, or checkout sheet per pass using `{colors.*}` and `{rounded.*}` tokens.
- Protect `{colors.primary}` strictly for primary commitment actions and active tab indicators.
- Re-verify mobile viewport wrapping and sticky-bar clearance after layout changes.
