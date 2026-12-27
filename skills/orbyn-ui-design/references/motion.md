# Motion that preserves the interaction

Use for ordinary product motion, not only illustration. State purpose (feedback,
continuity, hierarchy or explanation), trigger, frequency, actual driver, affected
properties, current pose/velocity, completion and cancellation. A frequent task
may need immediate spatial feedback; no fixed timing/easing/frequency rule fits
all products. Keep accessible no-motion completion, and take every curve, duration
and spring from the project's existing motion tokens; never invent a literal
`cubic-bezier` because it looks familiar.

## Construction and interruption

1. Implement final static layout, semantic state and keyboard action first.
2. Identify the source/trigger and measure origin after collision/placement. An
   edge-flipped popover animates from the resolved anchor, not a fixed center.
3. Animate from the currently presented value. On reversal cancel/retarget using
   the live pose and, for a spring/drag, velocity; do not restart at an endpoint.
4. Keep exiting content alive only through its visual lifetime; remove it from
   tab order/input/AT at the correct semantic close boundary. Opacity alone does
   not hide a control. Do not leave a background dialog focusable.
5. Fence animation callbacks by owner/generation. Old exit completion cannot hide
   reopened content; teardown cancels frames/listeners/timers and releases capture.

CSS transitions fit state changes; CSS keyframes fit repeatable sequences; WAAPI
supports explicit control; a supported motion library fits measured gestures or
shared-layout needs. Choose from actual dependencies; no default replacement.
For WAAPI retargeting, read current computed presentation before cancelling,
then animate toward the current desired state. Apply final semantic state through
the real component, not just `fill: forwards`. Version-specific APIs need actual
browser checks. `transition: all` (and `transition` shorthand that omits a property
name, e.g. `transition: 400ms ease`) can animate unintended layout; explicit
properties help reasoning but cannot prove performance by themselves.

## Verify mid-flight interruption

Clicking once, waiting for motion to settle, and taking a screenshot never tests
interruptibility. On every interactive transition (dialogs, menus, drawers, popovers,
accordions, tabs, toggles), explicitly exercise mid-flight reversals before calling
the interaction done:

- Trigger close, reverse, `Escape`, or a rapid re-click/tab change *halfway through*
  an active transition (for example around 30% and 70% elapsed), both slowed down in
  DevTools to reveal subtle snaps and at real speed, with `prefers-reduced-motion`
  both off and on.
- Click controls behind a closing overlay while its exit fade is still running to
  confirm the page is immediately interactive.
- Toggle a control rapidly several times and confirm it settles in the final
  requested state with focus restored cleanly.

Fail the check if any of these defects occur during motion:

- **Visual jump or teleport:** the element snaps to an endpoint before reversing
  (typically caused by CSS `@keyframes` instead of transitions with `@starting-style`
  or mount-state hooks).
- **Restart from 0%:** re-triggering resets the transition back to its initial frame
  (often from remounting via a changing `key` or re-applying mount-only initial values).
- **Ignored input or locked controls:** clicks are dropped, buttons stay disabled, or
  the next view waits on an `isAnimating` guard or sequential exit-then-enter mode.
- **Blocked controls or stale teardown:** a fading backdrop still intercepts pointer
  events, or an uncanceled timer/`animationend` hides freshly reopened content.

Apply semantic state changes immediately on user input—motion displays the current
state and never blocks it. Interruption applies when the *same* element changes
target mid-flight (a toggled menu, a swiped toast, or existing stacked items
shifting to make room); a brand-new element entering once does not restart older
siblings. Record which controls and mid-flight triggers were tested,
and state plainly if verification was limited to code inspection without a live
browser or touch device.

## Pointer and gesture ownership

A drag owns one pointer ID. Capture only that pointer, ignore unrelated pointers,
release on up/cancel/lost capture/unmount, and distinguish press feedback from
committed activation. Preserve keyboard, focus and an accessible non-gesture path.
On takeover snapshot live position/velocity, use relative translation and clamp
against measured geometry. Project release only when that matches the task, select
an admissible snap and issue one end/threshold commit. A cancelled destructive
interaction does not commit. Swipe/haptics are not exclusive feedback.

### Gesture feel

A gesture has two phases, and most wrong-feeling gestures mix them up:

- **While the pointer is down, the element follows it exactly.** Write the position
  straight to the dragged element's transform each move. No easing, duration or
  spring while tracking, no state re-render per move, and no parent custom property
  that restyles every child.
- **On release, physics finishes the motion.** Start a spring from the release
  velocity rather than a fixed-duration curve, so a fling and a slow drag land
  differently. Anything a gesture can catch mid-flight uses springs or transitions,
  never keyframes, which restart from zero.
  Turn off a drag library's built-in release momentum when your own spring
  finishes the motion, so two systems do not move the element. A CSS-only
  component such as a sheet or hold-to-confirm may finish with a transition.
- **Decide on distance or speed, and measure the last move.** Commit when the drag
  passes its distance threshold or the release is a fast flick; a distance-only
  rule ignores flicks. Compute release speed from the final non-zero move
  segment (clamping tiny elapsed deltas, e.g. ~8 ms, and ignoring zero-delta
  duplicate drag callbacks) rather than averaging over the whole drag or a wide
  ~100 ms window (such as Motion's `info.velocity`), which smooths away rapid
  reversals. Treat release speed as zero if the pointer rested still past ~50 ms
  before lifting, because a stationary pointer emits no new moves.
- **Let a flick back cancel.** A velocity commit must point the same way the
  element is displaced (`sign(velocity) === sign(offset)`). A brisk flick back
  toward rest cancels dismissal even if the drag already crossed the distance
  threshold. Below both, snap back quickly.
- **Handle cancel, catch, and exit bounds.** Skip distance and velocity checks
  and return to rest on `pointercancel` (including drag libraries that still
  invoke `onDragEnd` for it). When catching a moving element with self-tracked
  state on pointer-down, read its live computed transform
  (`getComputedStyle`) instead of the target state so it does not jump. Animate
  dismissed elements past the viewport edge rather than just one box width.
- **Resist at the edges.** Past a boundary, move a fraction of the pointer's
  distance instead of stopping dead.
- **Bounce only after force.** A small overshoot fits the end of a drag; the same
  element closed by a button settles with none.
- **One value drives the rest.** Derive linked effects (overlay opacity, the page
  scaling behind a sheet) from the drag value, so they stay matched when the user
  reverses mid-gesture.
- **Leave the way it came.** Dismiss along the axis the element entered on, which
  users find without being told.
- **Holds are asymmetric and pointer-checked.** Show hold-to-confirm progress
  linearly from an empty start, since it measures time, and cancel fast on early
  release. Drive destructive completion from a press timer cleared on release or
  cancel rather than `transitionend` (re-pressing while draining reverses and
  shortens a CSS transition, firing early). Cancel on `pointermove` when the
  pointer slides outside the button's bounding box, because captured touch
  pointers do not emit `pointerleave` while pressed.

Prefer the project's established sheet or drawer component over a hand-built drag;
build one only when nothing covers the interaction. Reduced motion keeps tracking,
since the user produces it, and drops fling momentum, bounce and decoration. Check
gestures on a real touch device: trackpads and 60 Hz screens hide problems a phone
shows. Distances, speeds and spring values are starting points to tune, not rules.

## Accessibility and review

Reduced motion may select an immediate final state; preserve task completion,
focus, feedback and cleanup. Respond to a changed preference while mounted.
Keep `@media (prefers-reduced-motion: reduce)` selectors at or above the
specificity of start/end state rules (such as `[data-starting-style]`), and
restate the full `transition` shorthand whenever changing `transition-property`
so durations and `allow-discrete` stay aligned.
Supported reduced-transparency/increased-contrast preferences get readable solid
surfaces (setting both surface and foreground tokens after light/dark theme
rules so dark mode keeps contrast); unsupported settings remain unverified
rather than invented properties.
Keep colour-wipe or iris-animated button labels in a single text element (such as
one `<span>`, avoiding stacked background clips that mispaint) and verify text
contrast mid-sweep while the fill crosses the letters; for custom radio or
checkbox transitions, an `opacity: 0` native control nested inside its own
`<label>` remains valid for accessible hit-testing, unlike detached overlays or
opaque covers that block hits.
Review rapid open-close-open, delayed readiness, pointer takeover/cancel/multitouch,
keyboard and hidden focus, stale completion, reduced motion and route unmount.
Separate behavioral/accessibility defects from stylistic taste. A valid review may
recommend no animation. Require a visible pause control on any page or hero motion
loop lasting `> 5s`. [Performance](animation-performance.md) owns trace claims;
[mobile motion](mobile/motion.md) keeps RN/UI runtimes explicit.

Useful vocabulary: origin is the resolved spatial source; interruption is a new
intent before completion; takeover preserves presentation/velocity; exit lifetime
is the interval before visual removal; settling is completion within the chosen
position/velocity tolerance. A glossary helps feedback without restricting language.

[Selected methods and notices](mobile/sources.md) preserve adaptation lineage.

## Scroll reveal on server-rendered pages

Do not default to fading every below-the-fold section from `opacity: 0` on scroll;
keep ordinary reading sections visible at rest and reserve scroll reveals for
deliberate focal transitions. Hidden-until-revealed content must stay indexable and
readable without JS.

- Scope any initial `opacity: 0` scroll-reveal rule behind a root JS class or
  attribute (`.js`, `.has-js`, or `html[data-js]`) set before first paint under
  `prefers-reduced-motion: no-preference`, or pair it with a `<noscript>` opacity
  reset (`opacity: 1 !important; transform: none !important;`) so blocked or
  failed scripts never leave content hidden (`ui_check.py --hygiene` flags
  unscoped `opacity: 0` reveals as `reveal-no-fallback`; wrapping in
  `prefers-reduced-motion: no-preference` alone does not protect no-JS views).
  Drive state with data attributes (`data-reveal`) so pages stay server-rendered
  and need no client wrapper.
- Add a bounded pre-paint timeout failsafe (~`0.7–2.5s`) whenever JavaScript
  triggers reveals so a slow or failed module load never traps content invisible.
- Keep both start and end states of scroll-scrubbed sections complete and legible,
  and avoid scroll-triggered reveal animations inside dense cards.
- For pinned or scroll-driven showcases, walk captures at half-viewport scroll steps
  across section hand-overs to reject wordless dead frames, leftover cropped media
  or card edge stubs, adjacent scroll-beat overlap, and text clipped inside pinned
  containers.
- Tilt and magnetic effects run only on `(pointer: fine)`.
- A reveal transform and a tilt transform on one element conflict; put one on a
  wrapper.
- Trigger with `IntersectionObserver`; see [frame-cost rules](animation-performance.md#frame-cost-rules).

## Removing motion

Removal is subtraction: keep motion that has a stated reason or prevents a jarring
jump. Before deleting an animation, check:

- hidden start states (opacity 0, an initial state, fill-forwards)
- code that waits for it (transition end, exit-complete callbacks, timeouts)
- unmount timing
- a layout animation masking a shift (keep it and report the shift)
- focus moved in an animation callback
- tests that wait on its classes or durations

Then delete orphaned keyframes, wrappers and imports. Propose dropping a motion
dependency; do not remove it unasked.

## Choreography

For two or more things moving on one event, cast and relate them before timing.

1. **Cast.** Name the lead (the one thing to notice; moves first, furthest), supports
   (follow, shorter and smaller), decoration (fade only, or nothing) and what stays
   still. Several leads is a hierarchy problem; motion will not fix it. Most groups
   shrink here: a panel slides and its rows are simply there.
2. **Relate each pair.** Same object or moment: run together. Order carries no
   meaning: together. Order carries meaning (reading order, cause then effect, one
   arrives first) and both at once would look broken: sequence, starting the second
   just before the first ends. Otherwise overlap with a short stagger. When a child's
   motion cannot be driven directly (shared layout), move the parent and let it carry.
3. **Rules.** One entrance per container (no parent entrance plus child stagger).
   No stagger on frequent or keyboard-opened surfaces. Vary distance, duration and
   delay by role; equal steps read as a queue. A leaving item stops taking space at
   once so siblings close the gap while it fades. Exits run together, shorter, and
   mirror the entry direction. Nothing visible waits to be clickable.
4. **Sync secondary motion** to the moment it belongs to (the press, the landing), not
   to an earlier trigger. Scale duration by the size of the change.
5. **Check.** Re-trigger mid-sequence stops in-flight animations; reduced motion
   collapses the group to one appearance rather than shortening it; scrub a
   recording, since a wave and a queue sound alike in the head.

Product groups are usually under about 300 ms in total. Modals, drawers, sheets and
toasts are the usual exceptions (up to about 500 ms), and first-run or marketing
moments may take longer. These are starting values, not laws. Animated or staggered
hero typography must stay visible and legible at rest (never stranded at
`opacity: 0`); prefer crisp ease-out responses (`140–240ms`) over sluggish
`ease-in` on interactive controls, and skip idle floating or bobbing loops as well
as decorative pulsing or pinging status dots (`animate-ping` / `animate-pulse`
micro-dots) on static badges or eyebrows when nothing is actually live or streaming.

### Budgets, springs and loops

- **Check a spring against the budget:** An underdamped spring's
  (`damping² < 4 × stiffness × mass`) oscillation envelope decays at rate
  `damping / (2 × mass)`, so settling within ~2% takes roughly
  `8 × mass / damping` (e.g. `stiffness: 400, damping: 28, mass: 1` settles
  in ~`0.29 s`). At higher damping (`c² ≥ 4km`), the slow pole
  `p = (c − √(c² − 4km)) / (2m)` dominates and settle is roughly `4 / p`,
  which can be much longer. Duration-based springs (`duration` /
  `visualDuration` + `bounce`) state the time directly; measure the real
  settle in a recording with [motion-match](../../motion-match/SKILL.md)
  when it matters.
- **Never inherit library default durations:** Chart, carousel and animation
  components often ship defaults of a second or more. Check defaults when
  adding a component and set duration and easing (such as chart draw-ins)
  explicitly from project motion tokens.
- **Bound long stagger:** Cap total stagger delay (per-item step up to a
  ceiling) so a list or grid finishes inside the group budget; animate only
  the first screenful of a long list and let the rest appear without delay.
- **Loops are periods, not transitions:** Infinite loaders and spinners are
  exempt from transition budgets and follow
  [loading indicators](async-state.md#loading-indicators).
- **Budget check:** `ui_check.py --motion-budget <ms>` (opt-in, warnings only,
  project-supplied budget, infinite loops exempt, spring settle estimate)
  flags literal over-budget durations and delays. The check is static and
  conservative: classes built outside class attributes, CSS custom properties
  and runtime values are not checked.

## Library note

Motion 14.2 and later hardware-accelerates the `x`, `y`, `scale` and `rotate`
shorthands on HTML elements; older versions need a full `transform` string to stay
smooth under a busy main thread. Check the installed version. Layout animations
(`layout`, `layoutId`), `onUpdate` / `transformTemplate` callbacks, inertia, and
per-frame motion-value bindings still run on the main thread in every version.

## Code-driven composition

For code-driven UI motion and an editable preview, use the existing
[motion composition and inspector](../examples/spatial-review/motion/README.md).
Keep live gesture velocity, interrupted presence, keyboard takeover and reduced
motion separate from deterministic export seeks. Keep optional graphics/audio
backends out of ordinary product UI prerequisites.

Read when the task needs script-driven timelines, scroll scenes or drag physics: [orbyn-scripted-motion](../../orbyn-scripted-motion/SKILL.md).
