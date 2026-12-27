# Accessibility audit

Use for a focused accessibility review or fix of controls, forms, dialogs and
hover-only or hidden content. Targets and thresholds are in the
[WCAG 2.2 checklist](design-rules.md#wcag-22-checklist); focus ownership and
modal rules are in [UX rules](ux-rules.md#focused-editors-and-modal-ownership) and
[design rules](design-rules.md#layout-panels-and-overlays). This page adds the
order of work. Report each finding as the exact snippet, the failure in one
sentence and a small fix.

## Boundaries first

- Minimal, targeted changes. Do not refactor unrelated code or rewrite the screen.
- Native HTML before ARIA. No `role` or `aria-*` where `button`, `a`, `input`,
  `label`, `ul` or `dialog` already carries the meaning.
- No UI library migration. Fix within the stack; for a complex widget (menu,
  dialog, combobox) prefer the project's accessible primitive over new custom
  behavior.

## Order of work

Fix earlier items first.

1. **Accessible names (critical).** Every control, input, select and textarea has
   a name. Icon-only buttons get `aria-label` or `aria-labelledby`; decorative
   icons get `aria-hidden`. No "click here" links.
2. **Keyboard (critical).** No `div`/`span` buttons without full keyboard support;
   use the native element. Everything is reachable by Tab, focus is visible, no
   `tabindex` above 0, Escape closes overlays.
3. **Focus and dialogs (critical).** Move focus in on open, contain it while open,
   return it to the trigger on close, and do not scroll the page unexpectedly.
4. **Semantics (high).** Lists use `ul`/`ol` with `li`, no skipped heading levels,
   `th` for table headers. A role that is used has its required attributes.
5. **Forms and errors (high).** Link errors and helper text with
   `aria-describedby`, set `aria-invalid` on invalid fields, announce required
   fields, and explain why a submit is disabled.
6. **Announcements (medium-high).** Critical errors use a live region; loading
   uses `aria-busy` or status text; a toast is never the only carrier of critical
   information; expanders use `aria-expanded` and `aria-controls`.
   Keep the status visible, then announce it once without moving focus: web
   `aria-live="polite"`, Android `liveRegion`, iOS 17+
   `AccessibilityNotification.Announcement` at low priority.
7. **Contrast and states (medium).** Enough contrast for text and icons. Hover-only
   behavior has a keyboard equivalent. Disabled state does not rely on colour
   alone. Never remove an outline without a visible replacement.
8. **Media and motion (low-medium).** Meaningful or empty `alt`, captions for
   speech, no autoplay with sound, and reduced motion honored for non-essential
   movement ([motion](motion.md)).

## Common fixes

```html
<!-- icon-only button -->
<button aria-label="Close"><svg aria-hidden="true">...</svg></button>
<!-- clickable div -> native button -->
<button type="button" onclick="save()">Save</button>
<!-- error linked to its field -->
<input id="email" aria-invalid="true" aria-describedby="email-err">
<span id="email-err">Enter an address like name@example.com</span>
```

## Runtime browser inspection

Use DevTools, Playwright `page.evaluate`, or browser MCP together—visual pixels alone miss semantic defects:

- **Accessibility tree vs pixels:** inspect the live accessibility tree alongside screenshots to distinguish `opacity: 0` (still exposed to AT/focus) from `display: none` or `aria-hidden="true"`, and catch CSS `order`/flex/grid/float visual ordering that diverges from DOM reading order.
- **Hit-testing transparent native controls:** a native `radio` or `checkbox` set to `opacity: 0` inside its own `<label>` remains a valid accessible control when pointer hits resolve to that control or its label directly underneath; reject opaque covers or detached overlays that intercept pointer events.
- **Audit filtering:** review preserved browser `Issues` and filter Lighthouse JSON to failing checks (`score !== null && score < 1`) instead of pasting full reports.
- **Overlay keyboard walk:** step `Tab` and `Shift+Tab` through open dialogs, drawers, and menus while watching accessibility-tree focus to confirm containment and detect keyboard traps.
- **Read-only DOM probes:** check page globals and unlabelled form fields without mutating state (`input[type="image"]` buttons are verified separately via `alt`/ARIA name):

```js
(() => {
  const hasText = node => Boolean(
    node && (node.textContent.trim() || node.getAttribute('aria-label')?.trim() || node.querySelector('img[alt]:not([alt=""])'))
  );
  return {
    globals: {
      lang: document.documentElement.lang,
      title: document.title,
      viewport: document.querySelector('meta[name="viewport"]')?.content ?? null,
    },
    orphaned: [...document.querySelectorAll(
      'input:not([type="hidden"]):not([type="submit"]):not([type="button"]):not([type="reset"]):not([type="image"]):not(:disabled):not([hidden]), select:not(:disabled):not([hidden]), textarea:not(:disabled):not([hidden])'
    )]
      .filter(el => !(
        [...(el.labels ?? [])].some(hasText) ||
        el.getAttribute('aria-label')?.trim() ||
        el.getAttribute('aria-labelledby')?.trim().split(/\s+/).some(id => hasText(document.getElementById(id))) ||
        el.title?.trim()
      ))
      .map(el => ({ tag: el.tagName, id: el.id || null, name: el.name || null, type: el.type ?? null })),
  };
})()
```

- **Contrast accuracy:** never parse `getComputedStyle` colours with a naive regex—transparent child backgrounds (`rgba(0, 0, 0, 0)`) get misread as opaque `#000000`, and `oklch()` / `color(srgb ...)` values break. Inspect composited layers in DevTools, run `axe-core`, or pass exact hex/alpha pairs to `scripts/colour_contrast.py`.

Reviewed inspiration, observed 2026-12-18 (originally reviewed 2026-12-07 at `dff6128a`): `ChromeDevTools/chrome-devtools-mcp` `skills/a11y-debugging` at `2446cc747d575c314884db321b30896c317fc326` (BSD-3-Clause, switched upstream from Apache-2.0; independently written stack-neutral inspection workflow and fixed read-only probe, buggy upstream contrast snippet omitted, zero code or text imported).
