# Accounts and sessions

Use during an explicitly requested local source audit ([audit protocol](../protocol.md)). Each class lists where it lives in code, what proves it at `path:line`, the traps that make a candidate false, and the fix at the owning boundary ([remediation patterns](../../../orbyn-security-remediation/references/finding-patterns.md)).

## Account takeover paths

- **Where it lives:** email and phone change, social sign-in that merges accounts by email, invitation and referral acceptance, sign-up claiming an existing address, SCIM/deprovisioning handlers, password set/verify paths, and support impersonation.
- **Proof:** a path at `path:line` that changes or retains account authority without proof: an email change missing reauthentication or old-channel confirmation; external login merged by unverified email; invite/referral acceptance skipping issuer authority recheck, taking role/target from request fields, or allowing self-referral; SCIM/offboarding failing to revoke every password, key, factor, device, session, and external link in one transaction; or divergent password normalization/length truncation across signup, change, admin reset, and login.
- **False-positive traps:**
  - The change requires recent reauthentication (cite it).
  - The provider's email claim is accepted only when marked verified by a trusted issuer.
  - The existing account must approve the link, and deprovisioning atomically revokes all sessions, keys, and linked subjects.
  - Only the caller's own unverified account is affected, and all password paths share one normalization and length policy.
- **Fix:** bind identity changes to reauthentication and confirmation; link external identities by issuer and subject; recheck invite/referral issuer and consume once; apply identical password normalization everywhere; and revoke all credentials atomically on deprovision.

## Password reset

- **Where it lives:** reset token generation, storage, lookup, expiry and consumption, the code that builds the reset link, and the handler that sets the new password.
- **Proof:** at `path:line`, a token from a non-cryptographic source (`Math.random`, a timestamp), stored in plain form, without expiry or single use, not bound to the account (password applied to a user id from the request), a link host taken from the request, or the token in a response.
- **False-positive traps:**
  - The generator is a CSPRNG of adequate length (check the call, not the variable name).
  - The token is hashed and found by lookup.
  - A generic "if the account exists" message is not enumeration.
  - The link base comes from configuration.
- **Fix:** a CSPRNG token, hashed at rest, short-lived, single-use and bound to one account, a configured link base, and session revocation on reset.

## MFA bypass

- **Where it lives:** the state between the first and second factor, guards that test "signed in" rather than "fully authenticated", the OTP verify handler, recovery codes, remember-device cookies, and MFA enrol and disable endpoints.
- **Proof:** a session issued after the password step reaches protected routes at `path:line` because the guard ignores the pending-MFA state; or OTP verification discards its result, accepts reused codes, has no attempt bound, or is skipped by a client-sent flag; or MFA can be disabled without the second factor.
- **False-positive traps:**
  - The token you traced was only issued after a completed MFA step.
  - An attempt limit exists in a shared limiter keyed per account.
  - A one-step TOTP clock tolerance is standard.
- **Fix:** one authentication state machine, guards on the fully-authenticated state, per-account attempt limits, single-use codes and reauthentication for MFA changes.

## Session handling

- **Where it lives:** session id generation, login and privilege-change handlers, logout, password change, cookie attributes, refresh-token rotation and the server-side session store.
- **Proof:** at `path:line`, a session id kept across login or privilege change (fixation), logout or password change leaving server-side sessions or refresh tokens valid, refresh-token reuse going undetected, ids from a weak source, or tokens placed in URLs or logs.
- **False-positive traps:**
  - The framework regenerates the id on login in the configured version.
  - Short-lived stateless tokens without revocation are a design choice, a finding only against a stated invariant.
  - A missing `HttpOnly` or `SameSite` attribute alone is a hardening note until paired with a reachable primitive.
- **Fix:** regenerate on every authentication change, revoke server-side on logout and reset, rotate refresh tokens with reuse detection, and set cookie defaults in one place.

## JWT and token cryptography

- **Where it lives:** verification code: `decode` versus `verify` calls, algorithm options, key selection by `kid`, `jku` or `x5u`, claim checks and signing secrets in configuration.
- **Proof:** at `path:line`, a token accepted without signature verification; the algorithm read from the token header instead of pinned, admitting `none` or key confusion (a public key used as an HMAC secret); `kid` used in a file path or query; keys fetched from a token-supplied URL; `exp`, `aud` or `iss` unchecked; a weak or committed secret.
- **False-positive traps:**
  - The library pins the algorithm from the configured key type in the version in use.
  - `decode` only routes before a later `verify` on the same path.
  - `kid` maps through a fixed key set.
  - The secret lives only in a test fixture.
- **Fix:** verify with an explicit algorithm allowlist and fixed keys per issuer, and check `exp`, `nbf`, `aud` and `iss`.

## OAuth and OpenID Connect

- **Where it lives:** the client callback, state and nonce handling, redirect URI registration and matching, code exchange, PKCE and ID token validation.
- **Proof:** at `path:line`, a callback that never compares `state` with a value bound to the session; redirect URIs matched by prefix, substring or loose regex; public clients exchanging codes without PKCE; ID tokens accepted without signature, `aud`, `iss` or `nonce` checks; users identified by email rather than issuer and subject; tokens in URLs that reach logs or `Referer`.
- **False-positive traps:**
  - The library checks `state` and `nonce` (cite the config).
  - The registry uses exact matching.
  - A URI variation that still lands on the registered origin is safe only if nothing on that origin redirects onward or serves attacker-controlled content.
  - Missing PKCE on a confidential client is still worth recording, since current OAuth security guidance (RFC 9700) says those clients should use it too.
- **Fix:** library-managed state, nonce and PKCE, exact redirect matching, ID tokens validated per OIDC, identity keyed by issuer and subject.

## SAML

- **Where it lives:** the assertion consumer service, the signature verification call, the element the application reads afterwards, canonicalisation, audience, recipient and time checks, and the replay cache.
- **Proof:** at `path:line`, the signature verified over one element while identity is read from another (signature wrapping), a verification result ignored or replaced by a presence check, unsigned assertions accepted, audience, recipient or expiry unchecked, no assertion-id replay cache, or an XML parser with external entities enabled.
- **False-positive traps:**
  - The library returns the verified assertion and the application reads only from that object.
  - Canonicalisation treats comments identically for signer and reader in the pinned version.
  - Library defaults enforce audience and time (cite them).
- **Fix:** read identity only from the library's verified output, require signed assertions, and validate audience, recipient, time window and replay.

## Brute force, lockout and bot controls

- **Where it lives:** login, OTP, reset-token, sign-up and voucher endpoints, rate-limit middleware and its keys, auth-result caches, client-IP resolution and CAPTCHA verification calls.
- **Proof:** a guessable-secret endpoint at `path:line` with no per-account attempt bound; a limiter keyed only on a client-settable header, reset whenever a new challenge issues, or allowing unauthenticated third parties to trigger indefinite owner lockout; a verifier accepting a stored hash directly as proof or keying an auth-result cache without the full credential and target; or a CAPTCHA token unchecked or unbound to the action.
- **False-positive traps:**
  - A gateway enforces the limit (cite its config, or mark unknown), and temporary lockouts back off or challenge without blocking legitimate recovery.
  - Keyspace and lifetime make guessing infeasible, so show the arithmetic.
  - Identical responses mean no enumeration, and auth caches key on the full verified credential hash and resource scope.
  - CAPTCHA guards only a low-value action.
- **Fix:** share per-account and per-source limits across challenge reissues without permanent third-party lockout, never accept raw stored hashes or under-keyed auth caches, resolve client IP against a trusted proxy list by walking `X-Forwarded-For` from the right past verified proxy hops (never trusting the spoofable leftmost entry or blindly taking the single rightmost entry when multiple proxies sit in front or connections arrive directly), and bind CAPTCHA server-side to the action.

## WebAuthn, passkeys, and step-up auth

- **Where it lives:** passkey registration and assertion verifiers, account-discovery/linking callbacks, and step-up or reauthentication enforcement gates.
- **Proof:** at `path:line`, WebAuthn registration or login skips checking server-issued challenge, RP ID, expected origin, `userHandle`, or policy-required user verification/presence (`UV`/`UP`), confuses credentials during passkey linking/discovery, or a step-up proof upgrades a session without binding to principal, current session, target action/resource, expiry, and single use across UI, API, batch, and resume paths.
- **False-positive traps:**
  - A maintained FIDO/WebAuthn library validates challenge, RP ID, origin, signature, `userHandle`, and `UV`/`UP` flags against stored session state.
  - Passkey linking requires an active authenticated session and fresh user verification before attaching the credential.
  - Step-up tokens record single-use consumption, narrow expiry, and exact operation/resource scope verified on every alternate route.
- **Fix:** verify challenge, RP ID, origin, `userHandle`, and `UV`/`UP` via a standard WebAuthn verifier bound to the initiating session, and scope step-up tokens to one session, action, resource, and short single-use lifetime.

## API keys, sender-constrained tokens, and device identity

- **Where it lives:** API-key validators, revocation caches, DPoP / `cnf` / `jkt` proof verifiers, and device enrollment, attestation, claim, or factory-reset handlers.
- **Proof:** at `path:line`, an API key reaches broader tenants, scopes, or environments than assigned, accepts prefix-only matching or publishable keys on secret endpoints, or outlives revocation in cache; a sender-constrained token (`cnf`/`jkt`) skips DPoP proof verification (bound key, method, canonical target URI, freshness, single-use `jti`) or falls back to plain bearer; or device enrollment/factory-reset trusts client-declared IDs/serials without attestation nonce/key proof or leaves prior-owner bindings active.
- **False-positive traps:**
  - API keys look up by prefix only to locate the record, then verify the full secret hash in constant time and enforce server-side scopes and short-TTL/invalidated revocation checks.
  - DPoP proofs bind tightly to the canonical URI, method, `ath` token hash, and nonce/jti replay cache with plain-bearer fallback disabled.
  - Factory reset and ownership transfer atomically wipe device keys and revoke previous-owner credentials in one transaction.
- **Fix:** enforce server-side API-key scopes and constant-time full verification with immediate revocation; verify sender-constrained proofs on every route without bearer fallback; and bind attested device keys per unique bootstrap credential wiped on reset.

## Source

Adapted from Claude-BugHunter by elementalsouls (https://github.com/elementalsouls/Claude-BugHunter at 9ba66b1b3a7d84c501202a527cdc22b2051c5711; code MIT, content CC BY 4.0), rewritten for read-only source review (licence: [claude-bughunter-LICENSE.txt](claude-bughunter-LICENSE.txt)), with WebAuthn, API-key, DPoP, step-up, SCIM, and device-lifecycle enrichments reviewed for ideas from [cloudflare/security-audit-skill](https://github.com/cloudflare/security-audit-skill) (MIT).
