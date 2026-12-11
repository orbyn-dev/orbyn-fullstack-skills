# Request trust

Use during an explicitly requested local source audit ([audit protocol](../protocol.md)). Each class lists where it lives in code, what proves it at `path:line`, the traps that make a candidate false, and the fix at the owning boundary ([remediation patterns](../../../orbyn-security-remediation/references/finding-patterns.md)).

## Cross-site request forgery

- **Where it lives:** state-changing routes authenticated by ambient credentials (cookies, HTTP authentication, client certificates), CSRF middleware and its exemption list, GET/HEAD/OPTIONS or method-override handlers with side effects, double-submit cookie schemes, pre-session login/SSO-link callbacks, and body parsers.
- **Proof:** a cookie-authenticated state change at `path:line` with no session-bound token, `Origin` or `Sec-Fetch-Site` check that a cross-site page can trigger: a GET/HEAD/OPTIONS effect or method-override bypass; cookies set `SameSite=None` or unset, or relying solely on `SameSite` where a sibling subdomain origin can host untrusted content; a double-submit cookie where a parent/sibling domain can toss an unsigned token; a pre-session login/SSO-link route accepting unverified bindings; or a JSON handler also accepting form/`text/plain` bodies.
- **False-positive traps:**
  - Authentication uses a header set by script, not cookies or ambient HTTP/client-cert auth.
  - Global middleware covers the route after method overrides resolve, and rejects non-JSON content types before decoding.
  - The CSRF token is verified against server-side session state (or signed with a session-bound key for double-submit/pre-session login tokens).
  - No less-trusted sibling subdomain shares the site when relying on `SameSite`.
- **Fix:** enforce server-session-bound CSRF tokens (including on pre-session login/link routes and double-submit cookies) or strict `Origin` checks across all unsafe and overridden methods, allow no side effects on GET/HEAD/OPTIONS, and treat `SameSite` as defense in depth.

## CORS misconfiguration

- **Where it lives:** CORS middleware configuration, hand-written `Access-Control-Allow-*` headers and origin allowlist matching code.
- **Proof:** at `path:line`, the response reflects the request `Origin`, or matches it by suffix, prefix, unanchored regex or the `null` origin, together with `Access-Control-Allow-Credentials: true` on a route returning caller-specific data.
- **False-positive traps:**
  - A literal `*` cannot be combined with credentials, so browsers refuse it.
  - Credentialed reflection matters only if the session cookie is `SameSite=None` or the attacker origin is same-site, since otherwise the cross-site request carries no session.
  - `*` or reflection without credentials exposes only what an anonymous request gets, except on intranet or IP-authenticated services, where the victim's network position is the credential.
  - The allowlist is exact.
  - A trusted-subdomain list is a finding only with a named precondition.
- **Fix:** an exact origin allowlist, credentials only for those origins, and `Vary: Origin` on dynamic responses.

## Open redirect

- **Where it lives:** `next` and `returnTo` parameters on sign-in and sign-out, OAuth callbacks, link trackers, server-generated trailing-slash/canonical-host/locale redirects, and calls like `res.redirect(req.query.url)` or client-side `location` assignment.
- **Proof:** a request-controlled value (parameter or raw request path/host) reaches a redirect or navigation at `path:line` with no allowlist, or with a check that parses differently from the browser: `startsWith("/")` or trailing-slash normalization accepting protocol-relative `//` or backslash `/\` forms, or a host test by substring.
- **False-positive traps:**
  - The value is parsed and its origin compared to a fixed list.
  - Only a path is accepted and joined to a fixed origin.
  - The parameter is signed by the server.
  - A chain to token leakage is claimed but not shown.
- **Fix:** map to named destinations, or parse and compare the origin against an exact allowlist.

## Host header trust

- **Where it lives:** absolute URL building for reset links, emails, canonical tags and redirects, `request.host` and forwarded-host/identity readers, absolute-form vs `:authority` vs `Host` resolvers, host allowlist settings, and virtual-host routing.
- **Proof:** at `path:line`, request `Host`, absolute-form target, `:authority`, or forwarded-host conflicts go unresolved between hops; an unstripped underscore spelling (`X_USER`) or unsigned sibling header is read alongside a stripped/signed header (`X-User`); or caller-controlled host metadata flows into a generated link, cache key, or routing decision.
- **False-positive traps:**
  - The proxy rejects conflicting authority fields, sets `Host` from config, and drops all client-sent forwarding/identity header variants (including `_` spellings).
  - A framework host allowlist is set.
  - The link base comes from configuration, and handlers verify signed assertions rather than plain sibling headers.
- **Fix:** resolve one canonical authority rejecting conflicting `Host`/`:authority`/absolute-form targets, strip all header spelling variants at the edge, take base URLs from configuration, and verify signed assertions.

## Clickjacking and frame policy

- **Where it lives:** security-header middleware (`X-Frame-Options`, CSP `frame-ancestors`), per-route overrides and embed routes.
- **Proof:** an authenticated HTML page with a sensitive action reachable in one or a few clicks at `path:line`, served without a frame policy, whose session cookie is still sent in a third-party frame.
- **False-positive traps:**
  - The page has no sensitive action.
  - The response is JSON or another non-HTML type.
  - `Lax` or `Strict` cookies mean a framed page is signed out.
  - The route is a deliberate embed with no privileged actions.
  - A CDN sets the header (cite it).
- **Fix:** `frame-ancestors 'none'`, or an explicit list, set globally with named per-route exceptions.

## Web cache poisoning

- **Where it lives:** CDN and reverse-proxy cache rules and keys, `Vary`, `206` Partial Content / `Range` and `304` revalidation handlers, application `Cache-Control`, and handlers reflecting inputs the cache does not key on (forwarded headers, excluded query parameters, cookies).
- **Proof:** at `path:line`, an unkeyed input changes a shared cached response harmfully; `304` revalidation updates a mismatched `Vary`/encoding variant; or `206` byte ranges mix compressed vs uncompressed representation offsets or answer a full-response lookup.
- **False-positive traps:**
  - The response is `private` or `no-store`.
  - The input is part of the key or listed in `Vary`.
  - The reflection is inert.
  - The cache stores per user.
- **Fix:** key on every input that changes the output, or stop reading unkeyed inputs; cache only responses marked public.

## Web cache deception

- **Where it lives:** cache rules by file extension or path prefix, collapsed-forwarding / request-coalescing proxies, and application routing that ignores path suffixes, delimiters or encoding the cache treats differently.
- **Proof:** a route returning per-user data at `path:line` answers a path the cache classifies as static and overrides origin headers, or request coalescing / collapsed forwarding serves a credentialed upstream response to uncredentialed or cross-tenant waiters.
- **False-positive traps:**
  - The cache honours `private` and `no-store` from the origin and bypasses coalescing whenever credentials, cookies, or `Authorization` are present.
  - The router rejects extra suffixes.
  - The cache key includes the session credential.
- **Fix:** strict routing, `Cache-Control: no-store` on authenticated responses, never coalesce credentialed requests across waiters, and cache rules that respect origin headers.

## HTTP request smuggling

- **Where it lives:** front-end and back-end pairs (CDN, load balancer, ingress, application server) with their versions and configuration, HTTP/2 to HTTP/1.1 downgrade, connection reuse settings, and hand-written HTTP parsers.
- **Proof:** evidence that two hops disagree on where a message ends: the front end forwards requests carrying both `Content-Length` and `Transfer-Encoding`, or a malformed encoding; a downgrade path that does not reject header line breaks or conflicting lengths; a back-end parser version that accepts what the front end passes; and back-end connection reuse enabled. Static evidence rarely confirms this, so expect `needs_validation`.
- **False-positive traps:**
  - The front end rejects ambiguous framing in the pinned version.
  - HTTP/2 runs end to end or back-end connections are not reused.
  - There is only one server.
  - Unproven versions are unknown, not vulnerable.
- **Fix:** normalise and reject ambiguous requests at the edge, use HTTP/2 end to end or disable back-end reuse, and patch both parsers.

## Response headers, multipart parsing, and method routing

- **Where it lives:** `Location`/`Set-Cookie`/CSP header writers, multipart/form-data parsers across gateway and handler, and method-override middleware or `HEAD`/`OPTIONS` handlers.
- **Proof:** at `path:line`, untrusted data injects `\r`/`\n` into a response header, multipart handlers disagree on duplicate part names or conflicting `filename` parameters between inspector and consumer, or `X-HTTP-Method-Override` / `HEAD` / `OPTIONS` selects a different effective verb after auth, CSRF, or gateway rules ran.
- **False-positive traps:**
  - The framework rejects CR/LF bytes before writing headers, and a single strict multipart parser rejects duplicate names and malformed boundaries.
  - Method overrides are disabled or resolved once prior to gateway, auth, and CSRF checks, and `HEAD`/`OPTIONS` perform zero mutations.
- **Fix:** reject CR/LF in header values, parse multipart bodies once with strict duplicate/boundary rejection, and resolve the canonical HTTP method before any policy gate.

## Source

Adapted from Claude-BugHunter by elementalsouls (https://github.com/elementalsouls/Claude-BugHunter at 9ba66b1b3a7d84c501202a527cdc22b2051c5711; code MIT, content CC BY 4.0), rewritten for read-only source review (licence: [claude-bughunter-LICENSE.txt](claude-bughunter-LICENSE.txt)), with coalescing, range/revalidation, authority, multipart, method-override, header-spelling, and CSRF enrichments reviewed for ideas from [cloudflare/security-audit-skill](https://github.com/cloudflare/security-audit-skill) (MIT).
