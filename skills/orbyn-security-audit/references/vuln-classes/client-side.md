# Client side

Use during an explicitly requested local source audit ([audit protocol](../protocol.md)). Each class lists where it lives in code, what proves it at `path:line`, the traps that make a candidate false, and the fix at the owning boundary ([remediation patterns](../../../orbyn-security-remediation/references/finding-patterns.md)).

## Reflected and stored XSS

- **Where it lives:** server templates that print request or database values (Jinja, Razor, ERB, Blade, JSP), string-built HTML in handlers, error and search pages, email and PDF templates rendered in a browser, audit logs (such as failed-login usernames), HTTP request metadata (`User-Agent`, `Referer`), contact/registration fields, webhook payloads, and support tickets rendered later in back-office dashboards or SOC/admin views, and responses that set `text/html` for data that should be JSON.
- **Proof:** trace an attacker-writable value (query parameter, profile field, comment, filename, request header, imported record, webhook/log entry) to an HTML output point and show the escaping turned off or wrong for that context: raw filters such as `|safe`, `Html.Raw` or `{!! !!}`, values placed in an attribute without quotes, inside a `<script>` block, or in an `href`. For stored or out-of-band (blind) XSS, trace the full producer-to-viewer path—naming who views the persisted value (support, admin, or analyst), on which origin, and under what CSP and `Referrer-Policy`—and check both naive regex/closed-tag filters that miss unclosed dangling tags (`<svg ... attr=` without `>`) and partial-HTML sinks where `script-src` blocks scripts yet unescaped resource tags (`<img>`, `<style>` / `@font-face`, or `<link>`, including `referrerpolicy="unsafe-url"` attributes) leak internal admin URLs, query parameters, or policy metadata out-of-band.
- **False-positive traps:**
  - The engine escapes by default and the value is printed in plain text context.
  - The response is `application/json` or `text/plain` with `nosniff`, or back-office log/error viewers render values strictly as plain text or escaped strings in non-HTML tooling.
  - Not a trap: a WAF or input filter in front of the sink is never a reason to dismiss it. Only correct output encoding or sanitizing at the sink closes the path.
  - The value passes through a maintained sanitizer with a strict allowlist before rendering.
- **Fix:** keep auto-escaping on and escape for the exact output context across public, email, and back-office/log viewers alike; replace naive closed-tag regexes with a real HTML parser/sanitizer where rich HTML is needed; and pair encoding with strict CSP (`default-src`, `img-src`, `style-src`) and `Referrer-Policy` (`no-referrer` or `same-origin`) on internal admin surfaces.

## DOM XSS

- **Where it lives:** client code reading `location`, `document.referrer`, `window.name`, storage, `postMessage` data or API responses, and writing them to `innerHTML`, `outerHTML`, `insertAdjacentHTML`, `document.write`, `eval`, `new Function`, `setTimeout` with a string, jQuery `.html()` or `$(...)` with markup, deep-merge/path-assignment helpers (prototype pollution), dynamic `<script>` / `importmap` / JSONP loaders, or a navigation sink such as `location.href` or `src`.
- **Proof:** show the source, every transformation, and the sink at `path:line`, all in shipped code: a URL sink missing scheme allowlists (`javascript:`); DOM clobbering reaching a sink; recursive key assignment polluting `Object.prototype` into an active rendering/navigation gadget; or dynamic/third-party scripts, import maps, or JSONP callbacks loaded without Subresource Integrity (SRI) or fixed URLs.
- **False-positive traps:**
  - The value goes through `textContent`, a framework binding that escapes, or `setAttribute` on an attribute that is not a URL, an `on*` event handler or `srcdoc` (those three are sinks).
  - The source is not attacker-controlled, or deep merge uses `Object.create(null)` / rejects `__proto__`/`constructor`/`prototype` keys (or no gadget exists).
  - Trusted Types or a sanitizer runs before the sink, and external scripts carry SRI hashes over pinned origins.
  - The code is dead or only in a development build.
- **Fix:** replace the sink with a text API or framework binding; reject prototype keys in merges; pin script/import-map sources with SRI; and sanitize at the sink with URL scheme allowlists.

## HTML injection

- **Where it lives:** the same output points as XSS where scripts are blocked or stripped but markup survives: notification emails, rendered Markdown, invitation and share pages, and sanitizers configured to allow forms, links, `<meta>` or `<base>`.
- **Proof:** show attacker markup rendered on a trusted page or email and what it achieves without script: a fake login form posting elsewhere, a link that looks like the product, `<base>` or `<meta refresh>` changing where relative URLs or the page go, or dangling/unclosed markup (which naive closed-tag regex filters fail to strip) capturing later page content or triggering subresource loads.
- **False-positive traps:**
  - Only harmless formatting tags survive and links are rewritten or marked external.
  - The content is shown in a sandboxed iframe or a plain-text email part.
  - The user can only inject into their own view.
- **Fix:** escape by default; if rich content is a feature, use a sanitizer allowlist that drops forms, `base`, `meta` and unsafe URL schemes.

## Unsafe rendering in frameworks

- **Where it lives:** escape hatches: React `dangerouslySetInnerHTML`, Vue `v-html`, Angular `bypassSecurityTrustHtml`, `bypassSecurityTrustUrl` and related `bypassSecurityTrust*` calls, Svelte `{@html}`, Markdown renderers with HTML enabled, and `href` or `src` bound to user data. Whether a `javascript:` URL is blocked depends on the framework version (React 19 blocks it, earlier React only warns), so check the version pinned in the lockfile.
- **Proof:** show attacker-controlled content reaching the escape hatch at `path:line` with no sanitizer on that path, or show mutation XSS (mXSS) where sanitized markup is re-serialized, cloned, adopted into `<template>`, or transitioned across SVG/MathML foreign namespaces after sanitization. For client-side template injection, show user input compiled as a template (Angular or Vue rendering server HTML that contains template syntax).
- **False-positive traps:**
  - The bound value is a constant, translation string or trusted CMS field only staff can edit; state who can write it.
  - A sanitizer such as DOMPurify runs as the very last step in the exact DOM parsing context (`RETURN_DOM` / matching namespace) with no post-sanitization string edit or reparse.
  - The Markdown renderer has HTML disabled and links filtered.
  - A search hit in a test, story or demo file that never ships.
- **Fix:** remove the escape hatch or move sanitization into one shared rendering component, inserting the directly sanitized DOM tree without downstream re-serialization.

## postMessage and client-side trust

Authority the client holds (hidden fields, role flags in storage, checks done only in the browser) belongs to [SPA-backed APIs trusting the client](access-control.md#client-held-authority).

- **Where it lives:** `message` event listeners, OAuth and payment popups, embedded widgets, browser extensions and iframes talking to a parent.
- **Proof:** show a listener that acts on `event.data` without checking `event.origin` against an exact value (or without verifying `event.source` when sibling frames share the origin), or with a weak check (`indexOf`, `endsWith` without a dot, a regex without anchors), and what it does: writes HTML, navigates, stores a token, calls an API. For a sender, show sensitive data posted with a `*` target origin to a window another site can control.
- **False-positive traps:**
  - The listener only accepts a fixed message type with no effect beyond display.
  - Both exact `event.origin` and expected `event.source` window/port match a configured constant or opened handle.
  - `postMessage` sends with a `*` target but the data is not sensitive.
- **Fix:** check the exact `event.origin`, expected `event.source`, and message schema in the listener, and send with an explicit target origin.

## Service workers, browser storage, and cross-tab state

- **Where it lives:** `navigator.serviceWorker.register`, `Service-Worker-Allowed` headers, `fetch`/cache handlers, `localStorage`/`sessionStorage`/`IndexedDB`, and `BroadcastChannel` or `storage` listeners.
- **Proof:** at `path:line`, attacker-influenceable URLs/MIME types or over-broad `Service-Worker-Allowed` scopes hijack registration or `importScripts`; service-worker or origin storage caches personalized responses without account/tenant scoping and leaks them after logout or account switch; or `BroadcastChannel`/`storage` events accept cross-tab auth/state changes unbound to the active session.
- **False-positive traps:**
  - Service workers load from pinned same-origin JS URLs with narrow scope, strict `Content-Type`, and no unpinned external imports.
  - Logout and account-switch handlers purge Cache Storage, IndexedDB, and web storage atomically, and cross-tab broadcasts verify session/account IDs.
  - Stored client tokens carry no cross-account reader or stale post-revocation validity.
- **Fix:** lock down worker script URLs, MIME types, and scopes; key offline caches by account/tenant; purge storage on logout/account switch; and bind cross-tab messages to the active session.

## XS-Leaks, window openers, and analytics capture

- **Where it lives:** authenticated routes probed cross-origin, `Cross-Origin-Opener-Policy` / `Cross-Origin-Resource-Policy` headers, `window.open` targets, and analytics or session-replay SDK initializers (`gtag`, `sentry`, `posthog`).
- **Proof:** at `path:line`, an attacker origin infers confidential user/object state via load/error events, frame counts, redirects, or response sizes under ambient cookies without COOP/CORP/`SameSite` protection; retained `window.opener` allows cross-origin navigation; or session-replay/analytics SDKs auto-capture sensitive form inputs, rendered secrets, or query tokens before masking or consent.
- **False-positive traps:**
  - `COOP: same-origin`, `CORP: same-origin`/`same-site`, `Fetch Metadata` checks, and `Lax`/`Strict` cookies block cross-origin state probing.
  - `window.open` links use `noopener` or rely on modern browser implicit `noopener` defaults.
  - Analytics and replay SDKs mask sensitive inputs/DOM nodes by default, allowlist properties, strip URL tokens, and respect logout/consent boundaries.
- **Fix:** enforce COOP, CORP, and Fetch Metadata checks on sensitive endpoints; isolate opened windows; and mask inputs, redact URL tokens, and allowlist telemetry properties before capture.

## Browser extensions

- **Where it lives:** extension `manifest.json` (`host_permissions`, `externally_connectable`, `web_accessible_resources`), `runtime.onMessage` / `onMessageExternal` handlers, and `chrome.storage` / content-script bridges.
- **Proof:** at `path:line`, the manifest exposes broad host wildcards, external origins, or sensitive web-accessible resources; background handlers act on `onMessage` without verifying `sender.id`, `sender.origin`, `sender.tab`, and message schema; or content scripts push privileged `chrome.storage` secrets into the untrusted page world.
- **False-positive traps:**
  - Manifest permissions specify minimal exact hosts and origins, and `onMessage` handlers validate sender origin, extension ID, and per-action permissions.
  - Credentials stay strictly inside the isolated background worker while content scripts treat page DOM and `window.postMessage` as untrusted.
- **Fix:** narrow manifest host/external permissions, verify `sender` origin/frame/identity on every extension message, and keep privileged secrets out of content scripts and page worlds.

## Source

Adapted from Claude-BugHunter by elementalsouls (https://github.com/elementalsouls/Claude-BugHunter at 7d56ca5f3705778be9751685df0989f521fdacde; code MIT, content CC BY 4.0), rewritten for read-only source review (licence: [claude-bughunter-LICENSE.txt](claude-bughunter-LICENSE.txt)), with service-worker, browser-storage, XS-Leak, mXSS, SRI, extension, analytics, `event.source`, and prototype-pollution enrichments reviewed for ideas from [cloudflare/security-audit-skill](https://github.com/cloudflare/security-audit-skill) (MIT).
