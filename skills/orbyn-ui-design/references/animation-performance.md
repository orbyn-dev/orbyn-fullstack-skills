# Diagnose motion cost

Capture the same completed interaction, content size, concurrent workload, build,
viewport, hardware and runtime before and after a change. Inventory driver and
per-frame work: RN JS/UI threads or browser style/layout/paint/composite/React.
A screenshot shows a pose; `transform` or CSS spelling cannot prove compositor
execution, a GPU path or a frame-rate guarantee.

Use the target profiler to locate long tasks, repeated layout reads/writes,
invalidated paint, inherited CSS-variable work, rerenders or expensive effects.
Compare idle and busy-load behavior through the real component; never simply remove
the workload for the after result. Localize frequently changing variables where
measured descendant invalidation is the cause. Batch reads then writes; prefer
supported compositor-friendly properties when they preserve the actual layout,
hit-testing, clipping and text sharpness. Scaling an expanding text panel is not
a semantic replacement for height/layout. Small bounded layout animation can be
acceptable when measurements support it.

`will-change`, layers, blur and offscreen surfaces consume memory and can increase
work; add only for a measured need and remove with the animation owner. Keep frames
free of network/state cross-runtime chatter and heavy logging. A JS-blocked WAAPI
animation may still visually progress while click delivery is delayed: record both,
not just apparent smoothness. RN worklets have a separate runtime contract.

Retain traces, interaction start/end and failures. Report observed duration/frame
or task metrics and sample count, not an invented universal threshold. Include
correctness checks (focus, final pose, input, text/layout and cleanup) so a faster
but incomplete interaction cannot win. Browser emulation and debug JS traces do
not establish release-device smoothness. Use the existing performance playbook
for cause/budget, then [motion](motion.md) for correction, [layout shift](layout-shift.md)
for unexpected load or post-interaction jumps, and [mobile verification](../../tdd/references/mobile-verification.md)
for native evidence.

## Frame-cost rules

Start from these when writing or reviewing motion code; the profiler decides
exceptions.

- Never interleave layout reads and writes in one frame (read `getBoundingClientRect`,
  write style, read again). Batch every read, then every write.
- Predetermined motion that must stay smooth while the page loads or scripts run
  belongs in CSS on `transform`/`opacity`, which the compositor keeps running.
  `requestAnimationFrame` and JS-driven layout animation drop frames under that
  load; keep JS for dynamic or interruptible motion.
- Only `transform` and `opacity` are reliably compositor-only. `filter`,
  `clip-path` and `background-color` are composited in some engines and repaint in
  others: measure on each target before relying on them.
- To hide an element, fade `opacity`, then set `visibility: hidden` when the fade
  ends so it stops taking clicks. Do not animate `display` or `visibility` itself,
  except for the native dialog exit below.
  When a dialog or menu closes, make it `inert` at once, which removes it from
  clicks, keyboard focus and assistive technology; only the visual removal waits for
  the fade. Dropping pointer events alone still lets Tab reach it. A native
  `<dialog>` opened with `showModal()` keeps the rest of the page inert until
  `close()` runs, so close it first. `close()` sets `display: none` at once, so the
  fade needs `display` and `overlay` in its transition with
  `transition-behavior: allow-discrete`; where that is unsupported, fade a
  non-interactive copy.
- Measure once, then animate with `transform`/`opacity`. For layout-like effects
  use FLIP: record first, apply the final state, record last, play the inverse
  transform back to identity.
- Do not drive animation from `scroll` events or `scrollY`. Prefer scroll or view
  timelines (`animation-timeline: scroll()` / `view()`) where supported, with a
  non-animated fallback.
- Every `requestAnimationFrame` loop has a stop condition (finished, hidden,
  unmounted). Do not run several animation systems that each measure or mutate
  layout on the same element.
- Pause looping or offscreen animation with `IntersectionObserver`; do not poll
  scroll position for visibility.
- Layout, paint-heavy and filter animation (width, height, gradients, masks, blur)
  belongs only on small isolated surfaces. Keep animated blur small, brief and
  never continuous or full-screen; try opacity and translate first.
- Animated CSS variables that inherit invalidate every descendant. Scope them to
  the element, and do not use them to drive transform or opacity.
- View transitions suit navigation-level changes. Avoid them for interaction-heavy
  UI or anything needing interruption or cancellation, and treat size changes as
  layout work.
- Work within the existing animation library; do not migrate or mix APIs in one
  component to fix performance.
- Cap live WebGL contexts at `<= 4` per page; draw static shader or ambient
  grounds once to a raster image and release the WebGL context immediately.
- Bound below-the-fold transfer and per-frame cost so offscreen media, canvases,
  and effects do not stall initial fold rendering or drain idle power.
