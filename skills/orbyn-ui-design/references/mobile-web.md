# Mobile web input and viewport

This guide is for browser surfaces; it does not substitute for native Expo/RN.
Detect capabilities rather than user-agent/device names. Hybrid touch/mouse/pen
and hardware keyboard may coexist; `hover`/`pointer` media queries are hints,
not permission to hide the only action from another input method.

Start visual press feedback on pointer down if useful; commit through cancellable
click/keyboard activation. Track pointer identity and cancel on scroll intent,
pointercancel, lost capture or unmount. Do not perform destructive actions on down.
Scope `touch-action` to the gesture's axis only when needed; keep pinch zoom and
native scrolling available. Never disable root zoom, selection, link menus or
callouts merely to feel native. Content should remain selectable; decorative
controls may use local selection rules when that does not hide information.
Scope `-webkit-tap-highlight-color: transparent` to controls that supply their own
`:active` feedback rather than setting it globally on `html`, which inherits and
silences tap feedback on plain links and buttons without custom press states.

Choose viewport strategy from the task: `100svh` reserves a stable small viewport;
`100dvh` follows browser chrome but may resize during scroll. Neither promises
keyboard clearance. Use safe-area env insets with fallbacks without double-counting
them against a bar's own height (size the inner row, or use `box-sizing: border-box`
with `height: calc(<bar-height> + env(safe-area-inset-bottom, 0px))` and matching
bottom scroll padding), scrollable content and tested keyboard/visualViewport
behavior before fixed bottom actions. Keep
focused input and submit reachable in portrait/landscape and browser chrome changes.
Hide floating mobile bottom action bars (marking them `inert` while hidden)
whenever the hero CTA or footer CTA is already visible in the viewport so identical
CTAs do not appear twice at once. Maintain `>= 44px` tap-target height and
`>= 8px` spacing between adjacent mobile targets.
For interactive calculators, estimators, or configurators on `375–390px` viewports,
keep live calculated results visible while the visitor edits inputs (via an inline
readout above controls, a pinned summary bar visible during editing, or an in-view
sheet) rather than relying on a fixed dock that stays hidden until scrolled past.
Order narrow mobile layouts so the primary visual centerpiece stays visible inside
the opening viewport instead of sinking below stacked input controls.
Do not disable zoom to avoid input auto-zoom; choose readable input typography
that works with actual browser accessibility settings. A universal 16px rule does
not replace testing a scaled user setting.

Use a bounded sheet scroll container with deliberate overscroll behavior; local
containment may prevent accidental scroll chaining but can change pull-to-refresh
or navigation. Verify nested scrolling, sticky headers, long forms, safe area and
back navigation on claimed devices. Preserve browser autocomplete/inputmode/label,
password managers and native selection. Theme-color/browser chrome is optional
platform styling, not proof of app installation or input correctness.

At narrow widths (360–375 px), never hide clipped table columns with
`overflow: hidden`. Either reflow rows into label–value pairs or wrap the table
in an `overflow-x: auto` container that reveals scrollable edges via
`background-attachment: local, scroll` shadows (or a CSS `mask-image` edge fade
when the background is non-solid):

```css
.table-scroll-wrap {
  overflow-x: auto;
  background-color: var(--bg-surface);
  background-image:
    linear-gradient(90deg, var(--bg-surface) 25%, transparent),
    linear-gradient(270deg, var(--bg-surface) 25%, transparent),
    radial-gradient(farthest-side at 0 50%, rgb(var(--ink) / 0.16), transparent),
    radial-gradient(farthest-side at 100% 50%, rgb(var(--ink) / 0.16), transparent);
  background-position: left center, right center, left center, right center;
  background-size: 24px 100%, 24px 100%, 10px 100%, 10px 100%;
  background-repeat: no-repeat;
  background-attachment: local, local, scroll, scroll;
}
```

When a dark band sits inside a light page (or a light band inside a dark page),
set `color-scheme: dark` or `color-scheme: light` on that band's container so
native checkboxes, radios, `<select>` pickers, and scrollbars match the local
surface polarity instead of rendering inverted or appearing filled.

Test hybrid hover/touch, keyboard cancellation, scroll vs press, pinch zoom,
selection, open keyboard, bottom action visibility, RTL and long text. Emulation
qualifies CSS/event behavior only; mobile Safari/Chrome keyboard and viewport
need actual device evidence. [Motion](motion.md) and [stress fixtures](stress-fixtures.md)
share the same real component/data boundary.
