---
version: "1.0"
name: "Studio Workspace"
category: "productivity-saas"
polarity: "light"
tags: [productivity, workspace, neutral-chrome, pastel-tags, readable-density]
description: "Quiet white and warm-gray workspace shell with neutral chrome, comfortable reading density, and contrast-verified pastel category tags."
colors:
  primary: "#262522"
  on-primary: "#FFFFFF"
  canvas: "#FFFFFF"
  surface: "#F7F6F3"
  surface-raised: "#FFFFFF"
  ink: "#1F1E1B"
  ink-muted: "#5F5D57"
  border: "#E5E3DC"
  focus: "#1D5FD6"
  success: "#1A6B44"
  on-success: "#FFFFFF"
  warning: "#8A5400"
  on-warning: "#FFFFFF"
  danger: "#B32626"
  on-danger: "#FFFFFF"
  tag-blue-bg: "#E6EFFC"
  tag-blue-ink: "#163F7A"
  tag-amber-bg: "#FBF1DC"
  tag-amber-ink: "#663E00"
  tag-sage-bg: "#E5F3EB"
  tag-sage-ink: "#154D30"
  tag-rose-bg: "#FCE8EC"
  tag-rose-ink: "#7D1B2E"
typography:
  display:
    fontFamily: "Inter"
    fontSize: "2.25rem"
    fontWeight: "700"
    lineHeight: "1.18"
    letterSpacing: "-0.025em"
  heading:
    fontFamily: "Inter"
    fontSize: "1.5rem"
    fontWeight: "600"
    lineHeight: "1.28"
    letterSpacing: "-0.02em"
  title:
    fontFamily: "Inter"
    fontSize: "1.0625rem"
    fontWeight: "600"
    lineHeight: "1.4"
    letterSpacing: "-0.01em"
  body:
    fontFamily: "Inter"
    fontSize: "0.9375rem"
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
  card: "8px"
  badge: "6px"
  modal: "12px"
spacing:
  unit: "4px"
  gutter: "20px"
  section: "48px"
components:
  button-height: "36px"
  input-height: "36px"
  touch-target-min: "44px"
---
## Overview
Built for collaborative knowledge bases, document editors, and project workspaces where user-authored content provides the colour and neutral chrome stays quietly out of the way.

## Colors
| Role | Token | Hex | Background | Contrast |
| --- | --- | --- | --- | --- |
| Primary ink | `ink` / `canvas` | `#1F1E1B` / `#FFFFFF` | `canvas` | `16.67:1` |
| Muted ink | `ink-muted` / `surface` | `#5F5D57` / `#F7F6F3` | `surface` | `6.09:1` |
| Primary CTA | `on-primary` / `primary` | `#FFFFFF` / `#262522` | `primary` | `15.33:1` |
| Focus ring | `focus` | `#1D5FD6` | `canvas` | `5.74:1` |
| Pastel tags | `tag-blue-ink` / `tag-amber-ink` / `tag-sage-ink` / `tag-rose-ink` | `#163F7A` / `#663E00` / `#154D30` / `#7D1B2E` | `tag-*-bg` | `8.94:1` / `8.30:1` / `8.59:1` / `8.65:1` |
| Status | `on-success` / `on-warning` / `on-danger` | `#FFFFFF` | `success` `#1A6B44` / `warning` `#8A5400` / `danger` `#B32626` | `6.50:1` / `6.27:1` / `6.52:1` |

## Themes
Calm daylight canvas (`#FFFFFF`) paired with a warm-stone sidebar surface (`#F7F6F3`). Pastel category chips carry saturated dark ink pairs rather than washed-out grey labels.

## Typography
Set document titles and body prose in `Inter` with generous `1.6` line height inside a comfortable `72ch` editor column; use `JetBrains Mono` for inline code spans and slash-command tokens.
### Font Substitutes
- Workspace sans: `Inter` (SIL OFL 1.1); substitute `Plus Jakarta Sans` (SIL OFL 1.1) or `IBM Plex Sans` (SIL OFL 1.1).
- Monospace: `JetBrains Mono` (SIL OFL 1.1); substitute `IBM Plex Mono` (SIL OFL 1.1).

## Layout
Collapsible `248px` warm-gray navigation sidebar, `48px` breadcrumb top bar, and centered `760px` document canvas (expanding to `1200px` for table/board views).

## Responsive Behavior
Breakpoints at `640px`, `960px`, and `1200px`. Collapse the sidebar into a swipeable overlay below `960px`, keep toolbar controls inside a `44px` minimum tap region on touch devices, and preserve `16:9` embedded cover banners with `object-fit: cover`.

## Elevation and Depth
Minimal elevation: flush sidebar (`{colors.surface}`), hairline-bordered database cards (`1px solid {colors.border}`), and crisp popover shadows (`0 8px 24px rgba(31, 30, 27, 0.1)`) reserved for slash menus and pickers.

## Shapes
Clean `6px` controls and property tags, `8px` database cards, and `12px` modal dialogs.

## Components
- **Buttons:** Quiet dark-neutral primary (`{colors.primary}` / `{colors.on-primary}`); subtle transparent hover (`{colors.surface}`) for toolbar icons.
- **Category Tags:** Soft tinted chips (`tag-blue-bg`, `tag-amber-bg`, `tag-sage-bg`, `tag-rose-bg`) paired exclusively with their verified dark `tag-*-ink` token.
- **Focus Ring:** `2px solid {colors.focus}` with `2px` offset.
- **Status Badges:** Semantic pill/chip with icon + label (`Synced`, `Offline`, `Conflict`).

## Do's and Don'ts
- **Do** keep chrome neutral so user headings, tables, and tags stay readable.
- **Do** use matched `tag-*-ink` on `tag-*-bg` pairs—never white or light grey text on pastels.
- **Don't** crowd narrow editor views with nested borders around every block.
- **Don't** drop inline table/property touch targets below `44px` on touch devices.

## Agent Iteration Guide
- Edit one editor block, sidebar item, or property chip at a time using `{colors.*}` tokens.
- Protect the quiet warm-stone chrome; avoid turning action buttons bright neon.
- Re-verify any new pastel tag pair with `colour_contrast.py` before adding it to the palette.
