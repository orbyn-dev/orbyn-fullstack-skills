# Asynchronous UI state and recovery

Use when changing fetch/search/save flows, optimistic updates, subscriptions or
screen lifetime. Read the actual framework/lifecycle and shared domain contract.
Keep loading, domain progress and presentation state distinct; a view should not
invent its own durable operation lifecycle.

When a button's handler calls several state actions, trace their order for a
later reset of an earlier change: [state actions through a handler](../../how/references/impact-map.md#trace-state-actions-through-a-handler).

## Own each request and result

Identify the inputs, identity/scope, operation key or request generation, and
cleanup owner. A result may update the view only while it belongs to the current
request and resource. Cancel supported work on replacement/disposal, and reject
stale results independently when the underlying effect cannot be cancelled.
Cancellation does not roll back an already committed server write.

Example: search A starts, search B starts, B resolves, then A resolves. The visible
result must remain B. An abort request alone is insufficient if A's operation
ignores cancellation or completed before the signal; compare the current request
identity before applying its result.

Account changes and permission revocation also change ownership. Clear or fence
cached results according to the actual cache owner; a URL or component name alone
is not a tenant-safe cache key. Current server-side authority remains required.

When markers or badges come from many async answers, settle each key from its own
answer, drop answers from a superseded pass, and when the feature turns off, clear
the set and invalidate the current pass so its late answers are dropped too. Replacing the whole set on the first answer makes the other markers
flicker or vanish mid-pass.

## Preserve the person's work

For a failed save, retain the draft and original identity/version. Distinguish
local edit, pending submission, known committed result and unknown outcome. A
retry must reuse or reconcile the operation contract rather than duplicate an
external action. An optimistic update needs a defined conflict/rebase/rollback
owner and must not overwrite a newer confirmed update with an old snapshot.

Keep long-lived subscriptions and event listeners attached to the appropriate
lifecycle. Define reconnect ordering, duplicate handling and cleanup where relevant.
Avoid a second local domain-status store that continually synchronizes with the
canonical result. Platform focus, selection and expansion state can remain local.

When authorized, check the relevant out-of-order response, account/scope change,
failed-save recovery and disposal path at the actual renderer width. Inspect
keyboard/accessibility state for changed interactions. A screenshot or unit stub
alone does not establish the complete recovery flow or installed-native behavior.

Return state ownership, sequence/failure behavior, implemented recovery and actual
evidence. Use the backend owner for committed effects and the local language
guides for JS promises, Kotlin coroutines, Swift actors or other actual runtimes.

Reviewed 24 October 2026 against [AbortController's supported cancellation contract](https://developer.mozilla.org/en-US/docs/Web/API/AbortController).
The stale-result method and examples are independently authored and framework-neutral.

For turn-bound voice playback, transcript finalization and barge-in, use the provider-neutral [speech method](../../orbyn-ai-application/references/speech.md); actual capture permissions and native/audio surface require their own observation.

## Generation and transport lifetimes

Plugin generation, route identity and mounted screen identity are distinct leases.
A reload during await must fence callbacks even when a route name repeats. Do not
let a late persistence load replace newer in-memory state; compare generation and
operation identity at application time. A command reply does not imply all events
are delivered, and a snapshot is not an event barrier.

- Re-check cancellation after every `await` during async event subscription or
  session acquisition, and immediately dispose any newly resolved handle if
  unmounted or cancelled mid-`await` so fast remounts or strict double-effects do
  not leak listeners.
- Attach listeners before calling async `open()` and hold early events in a
  bounded buffer until the session ID resolves (flushing matching events on
  success, and discarding the buffer plus disposing the pre-attached listener on
  cancel or `open()` failure/rejection) so initial frames are not dropped and
  failed opens do not leak listeners.

For a PTY surface, identify the owned terminal session independently from its PID.
Process exit can precede transport EOF; preserve pending output until the actual
stream ends. Enforce bounded buffers in bytes with explicit overflow/backpressure
and multibyte-boundary handling, not only character counts. Reconnect/resize/input
require current session ownership; PID reuse is not continuity. Windows paths,
keyboard protocol and EOF need their own actual-surface checks.

For reactive locale/theme/loading transitions, use
[localization and RTL](localization-rtl.md). A smaller Suspense boundary reduces
the affected region; it does not prevent suspension or prove focus continuity.

## Notification identity

Notifications observe an operation; they do not own the durable result. Keep stable
operation ID plus current attempt/generation and intended surface. Retry may update
the same notification; a late old success/error cannot overwrite the new attempt,
dismiss another surface, or duplicate the outcome. Remove subscriptions on unmount
without discarding a still-owned operation. Keep completed/error status available
in the task view after the toast disappears. Multiple notification surfaces are
legitimate when intentionally targeted. For an installed Sonner version inspect
its actual `toast` ID/update/promise/dismiss and toaster-target APIs; do not install
it or assert root-only mounting universally. No toast conveys authorization or
replaces field-level errors, recovery and accessible live feedback.

For goal/routine grouping, quiet no-change results and meaningful failure/decision
escalation, use the content owner's [attention method](../../orbyn-content-design/references/outcomes-and-attention.md#group-routine-results-around-the-decision).
It does not replace operation identity, delivery deduplication or durable review.

For agent/model event streams, the AI owner’s [streaming interaction contract](../../orbyn-ai-application/references/streaming-interactions.md) connects projection convergence and passive history to current effects. Keep request generations and draft ownership here; a stream snapshot is not an automatic overwrite or completion witness.

## Keep slow reads from starving the screen

Applies to a webview or browser talking to an HTTP/1.1 origin: about 6 connections
per host and port are shared by event streams and every call, so a few slow reads
delay fast ones. Confirm this by measurement first
([method](../../orbyn-workflow/playbooks/perf-issue.md#slow-screen-over-a-local-or-http11-service)).

- **Slow lane:** known-slow GETs share a cap of about 6, minus long-lived streams,
  minus at least 2 kept for interactive calls. Add a lane timeout so a hung read cannot hold a slot forever.
- **Priority:** what the person is looking at goes first; reads triggered by change
  events go last. Cap event bursts so they cannot fill the lane ahead of the next click.
- **Polls stay out of the lane.** A poll that waits behind slow reads shows state
  that is no longer true. Mutations and explicit refreshes advance one shared
  monotonic generation/sequence counter while background polls capture and check
  it before applying (as in [own each request](#own-each-request-and-result)), so
  a poll starting mid-mutation never discards a confirmed commit; acquire a
  synchronous in-flight lock before `await` to prevent overlapping ticks, and
  avoid clearing existing error banners upfront on silent background cycles.
- **Do not reuse an in-flight GET that started before a write or action.** A read
  after an action starts fresh, as in [own each request](#own-each-request-and-result).
  Sharing such a read once caused stale data after an action.
- **Quiet re-reads:** on a change event, refresh without a loading state. On a
  transient failure keep the last good data and mark it stale or show the error
  beside it; an auth or scope failure clears it as described above. Re-read after
  the event stream reconnects following a gap. A Refresh button forces a real read.
- **Check neighbours:** a cap can slow a screen that needs the laned call; give the
  visible one foreground priority and re-measure it.

## Loading indicators

- **Delay before showing, then hold briefly:** Wait a short, project-tuned
  grace period (typically a few hundred ms) before revealing a loader so fast
  responses never flash. Once shown, keep it visible for a brief minimum hold
  before swapping to content so the screen does not flicker.
- **Match the indicator to the job:** Use layout-shaped skeletons for loading
  content regions to prevent layout shift, and spinners or progress bars for
  pending actions. Show determinate progress whenever completion is known
  instead of an indefinite loop.
- **Announce state accessibly:** Mark updating regions with `aria-busy` and a
  `role="status"` text label (keeping action labels visible beside inline
  indicators). Under `prefers-reduced-motion: reduce`, render a static
  indicator with text rather than spinning or pulsing loops.
- **Pause unseen loops and bound waits:** Pause or stop repeating loaders when
  off-screen or when the tab is hidden. Never leave a loader as the only end
  state: pair every wait with a bounded timeout that moves to an error and
  retry path.
