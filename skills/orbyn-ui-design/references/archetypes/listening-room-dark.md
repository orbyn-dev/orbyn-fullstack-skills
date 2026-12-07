---
version: "1.0"
name: "Listening Room Dark"
category: "media-audio"
polarity: "dark"
tags: "dark-mode, audio-media, emerald-play, warm-surface, editorial-serif"
description: "Warm near-black listening environment with elevated charcoal surfaces, bright emerald play controls with dark ink, and crisp media aspect ratios."
colors:
  primary: "#22C56E"
  on-primary: "#08140D"
  canvas: "#0C0B0B"
  surface: "#171514"
  surface-raised: "#221F1D"
  ink: "#F5F3F0"
  ink-muted: "#ACA59E"
  border: "#2E2A27"
  focus: "#34D880"
  success: "#22C56E"
  on-success: "#08140D"
  warning: "#E5A93B"
  on-warning: "#171004"
  danger: "#F0646E"
  on-danger: "#1A0608"
typography:
  display:
    fontFamily: "Instrument Serif"
    fontSize: "3rem"
    fontWeight: "400"
    lineHeight: "1.06"
    letterSpacing: "-0.015em"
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
    fontFamily: "DM Sans"
    fontSize: "0.9375rem"
    fontWeight: "400"
    lineHeight: "1.55"
    letterSpacing: "0em"
  body-sm:
    fontFamily: "DM Sans"
    fontSize: "0.8125rem"
    fontWeight: "400"
    lineHeight: "1.45"
    letterSpacing: "0em"
  caption:
    fontFamily: "DM Sans"
    fontSize: "0.75rem"
    fontWeight: "500"
    lineHeight: "1.35"
    letterSpacing: "0.01em"
  mono:
    fontFamily: "DM Sans"
    fontSize: "0.8125rem"
    fontWeight: "500"
    lineHeight: "1.4"
    letterSpacing: "0em"
rounded:
  control: "9999px"
  card: "12px"
  badge: "9999px"
  modal: "16px"
spacing:
  unit: "4px"
  gutter: "20px"
  section: "48px"
components:
  button-height: "44px"
  input-height: "40px"
  touch-target-min: "44px"
---
## Overview
Built for audio players, podcast studios, curated listening rooms, and media libraries where album artwork leads visual colour and playback controls stay unmistakable.

## Colors
| Role | Token | Hex | Background | Contrast |
| --- | --- | --- | --- | --- |
| Primary ink | `ink` / `canvas` | `#F5F3F0` / `#0C0B0B` | `canvas` | `17.75:1` |
| Muted ink | `ink-muted` / `surface-raised` | `#ACA59E` / `#221F1D` | `surface-raised` | `6.73:1` |
| Play CTA | `on-primary` / `primary` | `#08140D` / `#22C56E` | `primary` | `8.31:1` |
| Focus ring | `focus` | `#34D880` | `canvas` | `10.56:1` |
| Status | `on-success` / `on-warning` / `on-danger` | `#08140D` / `#171004` / `#1A0608` | `success` `#22C56E` / `warning` `#E5A93B` / `danger` `#F0646E` | `8.31:1` / `9.05:1` / `6.29:1` |

## Themes
Warm near-black stage (`#0C0B0B`) rising through warm charcoal surfaces (`#171514` -> `#221F1D`) so vibrant cover art never clashes with cold blue-grey chrome.

## Typography
Use `Instrument Serif` sparingly for curated collection titles and editorial headers, backed by crisp geometric `DM Sans` across track rows, queues, and playback metadata with `tnum` on timestamps (`03:42`).
### Font Substitutes
- Editorial display: `Instrument Serif` (SIL OFL 1.1); substitute `Newsreader` (SIL OFL 1.1) or `Source Serif 4` (SIL OFL 1.1).
- UI & body sans: `DM Sans` (SIL OFL 1.1); substitute `Plus Jakarta Sans` (SIL OFL 1.1) or `Inter` (SIL OFL 1.1).

## Layout
Persistent `240px` library rail, fluid central stage (`1280px` max grid with `20px` gutters), and a pinned bottom `72px` transport bar anchored over `{colors.surface}`.

## Responsive Behavior
Breakpoints at `640px`, `960px`, and `1280px`. Collapse the library rail into a bottom tab strip on narrow screens while keeping the mini-player bar above it; enforce `44px` touch targets on play/skip/seek controls; lock square covers to `aspect-ratio: 1 / 1` and episode banners to `16 / 9` with `object-fit: cover`.

## Elevation and Depth
Subtle warm surface stepping (`#0C0B0B` -> `#171514` -> `#221F1D`) plus soft ambient lift (`0 16px 36px rgba(0, 0, 0, 0.55)`) only on floating queue drawers and artwork play buttons.

## Shapes
Circular/pill primary transport buttons (`9999px`), `8px` artwork thumbnails inside `12px` collection cards, and `16px` modal sheets.

## Components
- **Play Button:** Bright emerald (`{colors.primary}`) pill/circle with `{colors.on-primary}` dark icon/label—never white text on bright emerald.
- **Scrubber & Volume:** Track on `{colors.border}`, active progress fill in `{colors.primary}`, keyboard-steppable thumb with visible focus ring.
- **Focus Ring:** `2px solid {colors.focus}` with `2px` offset.
- **Media Status:** Explicit `Playing`, `Buffering`, and `Offline` badges with icon + text.

## Do's and Don'ts
- **Do** pair bright emerald `{colors.primary}` strictly with dark `{colors.on-primary}` (`#08140D`).
- **Do** enforce `tnum` on track durations and remaining-time counters so controls never jitter.
- **Don't** tint the entire page background from every hovered card; keep artwork colour contained or softly scrimmed.
- **Don't** drop playback controls below `44px` hit targets on mobile.

## Agent Iteration Guide
- Adjust one transport, row, or card component per iteration using `{colors.*}` tokens.
- Protect `{colors.primary}` exclusively for primary playback/queue actions and active progress.
- Re-check image aspect ratios and focus visibility over dark artwork scrims after edits.
