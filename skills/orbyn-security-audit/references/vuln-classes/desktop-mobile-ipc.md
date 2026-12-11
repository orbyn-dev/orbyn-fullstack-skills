# Desktop, mobile, and local IPC

Use during an explicitly requested local source audit ([audit protocol](../protocol.md)). Each class lists where it lives in code, what proves it at `path:line`, the traps that make a candidate false, and the fix at the owning boundary ([remediation patterns](../../../orbyn-security-remediation/references/finding-patterns.md)).

## Electron and WebView isolation

- **Where it lives:** Electron `BrowserWindow`/`webview` `webPreferences`, `preload` scripts exposing `contextBridge`, Android `WebView` / iOS `WKWebView` configurations, and navigation/origin delegates.
- **Proof:** at `path:line`, a window loading remote or untrusted content disables `contextIsolation` or `sandbox`, enables `nodeIntegration` or `allowFileAccessFromFileURLs`, exposes raw `ipcRenderer` or arbitrary file/shell wrappers via `preload`, or validates origins only at initial load instead of on redirects, subframes, popups, and error pages.
- **False-positive traps:**
  - The WebView loads strictly bundled, immutable local assets with remote navigation and popup windows blocked at the delegate.
  - The `preload` script exposes only narrow methods with strict argument validation, never raw IPC channels or Node APIs.
  - Origin checks execute at call time inside every bridge handler as well as on every navigation/redirect callback.
- **Fix:** enable `contextIsolation` and `sandbox`, disable `nodeIntegration` and file-URL cross-origin access, keep `preload` bridges narrow, and re-verify origin at every navigation and bridge call.

## Mobile intents and exported components

- **Where it lives:** `AndroidManifest.xml` (and build-merged manifests), `PendingIntent` builders, `Activity`/`Service`/`BroadcastReceiver`/`ContentProvider` classes, and intent-forwarding handlers.
- **Proof:** at `path:line`, an exported component (explicitly or via implicit intent filter) lacks signature/permission checks in the final merged manifest, a `PendingIntent` uses `FLAG_MUTABLE` with an implicit intent allowing a third-party app to alter target or extras, or a component forwards caller-supplied intents under the app's own privileged identity.
- **False-positive traps:**
  - The component sets `android:exported="false"` or requires a `signature`-level custom permission in the final merged manifest (note: unmerged manifests require `needs_validation`).
  - `FLAG_MUTABLE` is paired with an explicit component target and required only by a system inline-reply/autofill API without privileged extras.
  - Forwarded intents are stripped of grant flags and restricted to an explicit allowlist of safe public actions.
- **Fix:** mark internal components `exported="false"`, build `PendingIntent` with `FLAG_IMMUTABLE` and explicit components, and never forward untrusted caller intents with app privileges.

## Deep links, universal links, and incoming URI grants

- **Where it lives:** `assetlinks.json`, `apple-app-site-association`, URL/deep-link routers, and `ContentResolver` / `openFileDescriptor` handlers accepting external URIs.
- **Proof:** at `path:line`, universal/app links use wildcard hosts/paths, missing package/signing-certificate pinning, or unverified fallback scheme handlers that process auth/state mutations without session binding; or an incoming `content://`/`file://` URI resolves into the app's own private storage or follows symlinks instead of opening a safe descriptor once.
- **False-positive traps:**
  - Domain association files pin exact package IDs and release signing fingerprints with HTTPS `autoVerify` enabled and strict path matching.
  - Incoming URIs are opened via `ContentResolver.openFileDescriptor` after rejecting `file://` paths inside private app directories, validated on the descriptor, and released promptly.
  - Deep-link routes only navigate UI views without mutating state or trusting callback tokens without state/PKCE binding.
- **Fix:** pin exact app IDs and certificates in `assetlinks`/`applinks`, bind auth callbacks to current session state, and open incoming URIs via a single descriptor check rejecting private paths.

## Mobile credential storage and device backups

- **Where it lives:** iOS Keychain queries (`kSecAttrAccessible`), Android Keystore / `EncryptedSharedPreferences` wrappers, backup catch blocks, `allowBackup` manifest flags, and `dataExtractionRules` / `fullBackupContent` XML.
- **Proof:** at `path:line`, Keychain items use overly permissive accessibility (e.g., `Always`) or sync across devices when device-bound, Keystore initialization errors fall back to plaintext files or `SharedPreferences`, or `allowBackup` / extraction rules export tokens, keys, or trusted-device state without excluding them or rebinding on restore.
- **False-positive traps:**
  - Keychain items specify `WhenUnlockedThisDeviceOnly` or `AfterFirstUnlockThisDeviceOnly` scoped to the app's own access group.
  - Keystore failures fail closed and prompt reauthentication instead of writing plaintext fallbacks.
  - Sensitive files and preferences are explicitly excluded in both `fullBackupContent` and `dataExtractionRules` (API 31+).
- **Fix:** enforce device-only locked Keychain attributes, fail closed on Keystore errors with no plaintext fallback, exclude credentials from backups, and re-authenticate on device restore.

## Biometric gates, screen capture, and network pinning

- **Where it lives:** `BiometricPrompt` / `LAContext` callbacks, window `FLAG_SECURE`, iOS background snapshot/clipboard/notification builders, and TLS pinning setup across all HTTP stacks.
- **Proof:** at `path:line`, biometric auth trusts a boolean success callback without unlocking a hardware-backed `CryptoObject`/key bound to the action, sensitive screens lack `FLAG_SECURE`/snapshot redaction/sensitive clipboard expiry, lock-screen notifications leak private payloads, or TLS pinning covers the primary HTTP client while skipping WebViews, background sessions, or bundled SDKs.
- **False-positive traps:**
  - Biometric success releases an enrolled hardware-backed key (`CryptoObject` / Keychain access control) invalidated on enrollment changes, and rechecks action authorization before commit.
  - Sensitive views set `FLAG_SECURE` or mask the app-switcher snapshot, and clipboard writes mark `EXTRA_IS_SENSITIVE` with auto-clear.
  - One unified network security config or trust policy governs every HTTP client, WebView, and background download session.
- **Fix:** bind biometric checks to hardware-backed key operations, protect sensitive screens, clipboards, and notifications from capture, and apply one fail-closed pinning policy across every network stack.

## Local IPC peer authentication and socket lifecycle

- **Where it lives:** Unix domain socket servers, Windows named pipes, macOS XPC listeners, D-Bus/Binder services, and native-messaging hosts.
- **Proof:** at `path:line`, an IPC server trusts caller-supplied PIDs, process names, or claimed principal fields instead of kernel peer credentials (`SO_PEERCRED`, `audit_token_t`, XPC code-signing requirement, pipe client impersonation), creates sockets/pipes in world-writable directories or with permissive modes, or uses predictable correlation IDs/reused descriptors across peers.
- **False-positive traps:**
  - Connections verify OS peer UID/code-signing entitlements (`SecTask`/XPC audit token) and bind every method to that verified identity.
  - Socket files are created inside a `0700` user/service-owned directory with restrictive ACLs set at creation time.
  - Correlation IDs are CSPRNG-generated per authenticated connection rather than globally sequential.
- **Fix:** authenticate IPC peers via OS kernel credentials or code-signing audit tokens, enforce per-peer authorization, restrict socket/pipe ACLs at creation, and isolate per-connection request state.

## Desktop URL-scheme registration and privileged helpers

- **Where it lives:** desktop protocol-handler registration (`setAsDefaultProtocolClient`, `.desktop` `Exec=`, Windows registry command templates), single-instance lock forwarding, and `sudo`/polkit/UAC/XPC privileged helpers.
- **Proof:** at `path:line`, a registered URL-scheme template invokes a shell or omits an `--` end-of-options marker allowing argument injection, second-instance forwarding accepts unauthenticated args from any local process, or a privileged helper trusts unnormalized paths, working directories, or options from an unprivileged caller.
- **False-positive traps:**
  - Launcher templates pass `"%u"` after `--` directly to the binary without a shell, and startup parsers reject unexpected flags on URL invocations.
  - Second-instance channels verify peer UID/token before forwarding, and the primary instance re-authorizes the final parsed route.
  - The privileged helper validates normalized paths, rejects symlinks via descriptor-relative open, and restricts operations to a fixed allowlist.
- **Fix:** pass protocol URLs as single quoted arguments after `--` without a shell, authenticate second-instance IPC, and make privileged helpers independently normalize and authorize every argument.

## Local-network discovery and loopback listeners

- **Where it lives:** mDNS/Bonjour/NSD/SSDP discovery advertisers and resolvers, and local HTTP/WebSocket daemon listeners (`127.0.0.1` vs `0.0.0.0`).
- **Proof:** at `path:line`, discovery broadcasts advertise tokens, user IDs, or host secrets, clients trust and send credentials to a discovered peer without mutual authentication, or local desktop companion listeners bind to `0.0.0.0` or skip `Host` header and token validation on loopback allowing DNS rebinding or cross-origin local requests.
- **False-positive traps:**
  - Discovery beacons contain only opaque pairing capability flags, and connecting requires mutually authenticated TLS/pairing verification.
  - Local daemons bind strictly to `127.0.0.1` / `::1`, enforce strict `Host` and `Origin` allowlists, and require per-session authentication tokens.
  - Wildcard binding is gated behind an explicit user-enabled LAN-sharing toggle with authenticated transport.
- **Fix:** keep discovery records free of secrets, require mutual authentication after resolving a peer, bind local listeners to loopback, and validate `Host`, `Origin`, and auth tokens on every request.

## Source

Independently authored for read-only source review; reviewed for ideas from [cloudflare/security-audit-skill](https://github.com/cloudflare/security-audit-skill) (MIT).
