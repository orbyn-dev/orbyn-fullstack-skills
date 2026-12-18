# Mobile boundaries, extensions and migration

Apply to demonstrated Expo/RN or an explicit native integration. Inspect the
actual runtime, native tree and host contract before generation. Existing
[vertical ownership](vertical-codebase.md) still applies: route files adapt URLs
and layout; capability modules own behavior/data; native hosts own native lifecycle.
Preserve target-native ownership; no automatic scaffolding or macro migration.

## Route, DOM and native UI boundary

Keep Router screens/layouts separate from reusable/platform-specific components;
platform extensions resolve behind a common interface. Native DOM components use
an explicit supported `use dom` boundary and serializable props. Functions require
the framework's supported callback bridge, not arbitrary function/object transfer.
Document JSON types, limits, errors, cancellation and owner generation. Refs, layout,
assets and event propagation cross different runtimes: measure container size,
keyboard/scroll and message origin rather than assuming RN style semantics or DOM
availability. Bundle asset paths for the actual native/WebView origin; sanitize
untrusted HTML, navigation and incoming messages. Native permissions stay native;
a DOM bridge cannot authorize camera/files or expose arbitrary native calls.

## Module and native view checklist

1. Choose local module vs distributable package. Use the installed create-expo-module
   CLI options only after inspecting help and target scope; never run an upstream
   scaffold simply because a guide names it. Keep npm/native names and paths stable.
2. Register Apple module classes and Android fully qualified module names in the
   supported `expo-module.config.json`; inspect autolinking output for the actual
   build variant. A JS wrapper without native registration is incomplete.
3. Define sync/async/event/view APIs: JS name, type/nullability/default/requiredness,
   actor/queue, pre-first-await execution, error mapping and cancellation owner.
4. Own `OnCreate`/`OnDestroy`, observation start/stop, app/activity listeners and
   native-view mount/prop/event lifetimes. Release listeners/player/file/resources;
   after disposal no callback may publish to another JS owner.
5. Config plugins modify configuration deterministically and idempotently through
   supported mods, preserving unrelated Info.plist/entitlement/manifest/Gradle data.
   Never write raw secrets into app config or destructive string-replace native files.
6. Build the matching binary, resolve the module by name in the running app, call
   sync/async paths, subscribe/unsubscribe events, deny permission, cancel/unmount
   during callbacks and verify view prop/event behavior. TS compile does not prove it.

A minimal supported DSL shape is `Name("Counter")`, `Function("read")` and an
`AsyncFunction("reset")` with deliberate queue/actor; the TS wrapper calls
`requireNativeModule("Counter")`. It is a shape, not a compiler-qualified module.
Check the target's ExpoModulesCore version and native toolchain before selecting
signatures. Native views additionally map prop updates and event payload names to
the installed `requireNativeView` contract, avoiding double listener registration.

## Brownfield: integrated and isolated

| Approach | Owner/compatibility | Verify |
| --- | --- | --- |
| Integrated native host | RN/Expo dependencies and native build in host; shared runtime/resources | Version alignment, autolinking, AppDelegate/activity hooks and host lifecycle |
| Isolated artifact | Producer builds framework/AAR/library against a declared host ABI/toolchain contract | Correct architecture, signing/resource/dependency packaging, host embedding and artifact identity |

Record host and producer commits, React/RN/Expo and native ABI/toolchain versions,
artifact hash, supported platform/flavor and entry module. Initial props carry a
fresh request ID and validated payload. The native host owns one presentation and
one correlated result; dismiss/back/swipe/RN cancel converge on the same one-shot
completion. Remove listeners before closing, invalidate request on teardown and
reopen with new props/ID. A stale listener cannot complete the next presentation.
No presentation callback is an authorization bypass for host effects.

Troubleshoot missing symbol/autolinking, duplicate RN/runtime, architecture slice,
resource bundle, entry module, Metro URL and release embedded bundle separately.
Test a matching Release host/artifact with Metro stopped, cold start, result,
cancel from both sides, swipe/back, reopen and background. Debug server success
leaves release integration open. Do not regenerate a manually maintained host.

## Web-to-native migration

Inventory auth/data/navigation, DOM/CSS/storage/browser APIs and platform policies;
select a narrow high-value flow and runnable native shell before broad conversion.
Map CSS layout to supported RN/native styles (no cascade/DOM assumption), HTML input
and events to native controls, localStorage to classified native storage, browser
history to real back stacks, file/media URLs to permissioned native assets. Preserve
API/session/error/idempotency contracts and record each false friend explicitly.
DOM bridges can stage specialized content but cannot pretend every browser library
is native. Test actual iOS/Android input, permission denial, deep link/back, offline
and accessibility before calling the migrated flow complete. Payments/vendor policy
requires current official target policy evidence; no universal provider or fee rule.

## Module v2 macros and annotations

Migrating from the v1 `definition()` DSL to Expo Modules API 2.0 (public beta in
SDK 59+) is conditional, not an automatic rewrite. Confirm SDK 59+ in both the
module and its host/example app, and verify paired compiler-plugin and
`ExpoModulesCore` support in installed dependencies rather than assuming version
parity. Migrate only the requested platform; when both Apple and Android are in
scope, complete and verify Swift before touching Kotlin. Convert native views
(`@ExpoView`) only when asked—Swift v2 views remain experimental and need
explicit JS sizing.

- **Apple (Swift) mixed mode:** Swift modules may migrate incrementally, leaving
  unsupported DSL items (same-JS-name overloads, `OnAppContextDestroys`, or
  unrequested views) inside `definition()`. Because `apple.modules` in
  `expo-module.config.json` lists bare Swift class names, renaming a class
  silently drops it at runtime even when compilation succeeds.
- **Android (Kotlin) whole-class rule:** SDK 59 introduces Kotlin v2 annotations
  (`@ExpoModule`, `@JS`, `@Event`, `@Record`, `@ExpoSharedObject`, `@ExpoView`)
  enabled via `expoModule { v2 = true }` (`v2 true` in Groovy) under
  `expo-module-gradle-plugin` with the v2 `Module` superclass. Because v1 and v2
  use distinct base classes, one Kotlin class cannot mix both APIs: migrate an
  entire class cleanly or keep the whole class on v1. Classpath discovery loads
  migrated `@ExpoModule` classes automatically, so remove only migrated classes
  from `android.modules` in `expo-module.config.json` while keeping v1 siblings
  registered, avoiding duplicate JS names.
- **Observing, lifecycle and event timing:** Maintain an API map of JS names,
  events/payloads, defaults/requiredness, static/instance placement, queues and
  errors, and capture baseline JS behavior before editing. Inventory no-payload
  events (v1 emitted `{}`; bare v2 events emit `undefined`). In v2, observation
  hooks (`didStartListening`/`didStopListening` on Apple; observing callbacks on
  Android) fire synchronously on the JS thread before `addListener`/`remove`
  returns instead of asynchronously afterward. On Android, v2 events emitted on
  the JS thread also run listeners synchronously before the call returns, lazy
  lifecycle listeners miss earlier app-state transitions, and the module context
  is unavailable inside Kotlin constructors.
- **Error-code and threading shifts:** v2 argument validation changes thrown
  `.code` and `.message` values—iOS changes short-argument failures from
  `ERR_INVALID_ARGS_NUMBER` to `ERR_ARGUMENTS_RANGE_MISMATCH` and omits codes on
  type mismatches; Android v2 omits codes on both argument-count and type
  errors; module-thrown `CodedException` instances keep their code without the
  v1 wrapper prefix. Audit JS callers and tests that assert `.code` or
  `.message`. v2 Swift `async` and Kotlin `suspend` exports begin on the JS
  thread and leave only on suspension or explicit dispatch (`@JS(.concurrent)` /
  `Dispatchers.IO` for blocking work; main actor / `Dispatchers.Main` for UI),
  and do not inherit v1's implicit serial queue—add explicit serialization when
  callers depend on call ordering.

Check for stale or duplicate `Name`, registration, event, or hook declarations.
Compile native targets, resolve both migrated and unmigrated modules in the
running app, and roundtrip TS/native sync/async/event/view calls against the
baseline JS checks. No macro/compiler mode change is implied by a missing API.
Retain the prior implementation and rollback path until that matrix passes.
[Runtime](../../language-best-practices/references/mobile/expo-runtime.md) and
[verification](../../tdd/references/mobile-verification.md) own the relevant
checks.
