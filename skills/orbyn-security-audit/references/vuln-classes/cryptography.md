# Cryptography

Use during an explicitly requested local source audit ([audit protocol](../protocol.md)). Each class lists where it lives in code, what proves it at `path:line`, the traps that make a candidate false, and the fix at the owning boundary ([remediation patterns](../../../orbyn-security-remediation/references/finding-patterns.md)).

## Password verifier storage and migration

- **Where it lives:** signup, password-change, login-verification, and hash-migration helpers calling Argon2id, scrypt, bcrypt, PBKDF2, or legacy digest functions, along with serialized verifier records.
- **Proof:** at `path:line`, passwords are stored with a fast unsalted digest, fixed or missing salt, cost or memory parameters below current baselines, an unauthenticated legacy-hash fallback that skips rehashing on login, or a pre-hash/library limit (such as bcrypt's 72-byte cutoff) that truncates long inputs silently.
- **False-positive traps:**
  - The legacy branch runs only in an offline migration test fixture, not on production login.
  - A SHA-256 pre-hash is explicitly domain-separated and keyed or encoded without null-byte truncation before bcrypt, and documented for that boundary.
  - A fast hash is used solely as a cache-lookup key after verifying a real KDF verifier, never as the authenticator.
  - The configured parameter value comes from a production-overridden environment setting you have not checked (report `needs_validation` if absent from repo).
- **Fix:** hash passwords with Argon2id (or scrypt/bcrypt at vetted work and memory settings) and a fresh per-user salt, upgrade stale verifiers transparently on login, and delete legacy fallbacks once cutover finishes.

## Authenticated encryption and context binding

- **Where it lives:** symmetric encryption wrappers, envelope-encryption helpers, sealed cookie/token encoders, client-bundle encryption helpers (`createCipheriv`, `CryptoJS` wrappers), and key-rotation metadata handlers (`encrypt`, `decrypt`, `seal`, `open`, AAD arguments).
- **Proof:** at `path:line`, ciphertext is produced with unauthenticated CBC/CTR or ECB mode (no MAC or Encrypt-then-MAC—in ECB, identical 16-byte plaintext blocks produce identical ciphertext blocks so independent blocks can be spliced across positions or captured tokens to forge claims or IDs), reuses a static or repeated nonce/IV across distinct messages under the same key (including fixed server IVs or hardcoded key/IV literals in client bundles: stream/CTR reuse enables plaintext recovery via XOR, while AES-GCM reuse leaks the authentication subkey and allows tag forgery), or omits tenant, key version, record ID, or purpose from additional authenticated data (AAD), allowing valid ciphertext from one field or tenant to verify in another.
- **False-positive traps:**
  - Every key is uniquely derived per message or per record via a KDF with a fresh random salt, making a fixed nonce single-use.
  - Context fields live inside a signed envelope or authenticated inner payload that the decryptor verifies against the target context right after opening.
  - The wrapper uses AES-GCM-SIV or deterministic key-wrapping specifically for an idempotent lookup token with no confidentiality leak.
  - Each encryption key is strictly scoped to a single tenant, record type, and purpose by key hierarchy so cross-context replay is unreachable.
  - An embedded client-side key or IV literal protects only non-sensitive public data or test fixtures, not confidential records or server-trusted tokens.
- **Fix:** use an AEAD cipher with unique nonces per key, bind tenant, key ID, field, and purpose in AAD or envelope headers, reject mismatched context on decrypt, and never use ECB, unauthenticated CBC/CTR, static IVs, or client-embedded symmetric keys for server-trusted data.

## Uniform failure and compression oracles

- **Where it lives:** decryption catch blocks, padding-removal paths, MAC/HMAC comparisons, and compression calls placed immediately before symmetric encryption.
- **Proof:** at `path:line`, padding is stripped or parsed before verifying the authentication tag, secret comparisons use early-exit `==` instead of constant-time functions, distinct error messages/status codes/timings distinguish bad padding from bad MAC or from post-unpad decoding/parse failures on unauthenticated CBC blobs, or attacker-controlled fields are compressed in the same stream as secrets before encrypting.
- **False-positive traps:**
  - The outer AEAD primitive verifies the tag inside the crypto library before returning plaintext, so the application catch block only sees one error.
  - Non-constant-time comparison operates on public identifiers or already-hashed non-secret digests where timing leaks nothing sensitive.
  - Compression runs only on public assets or payloads containing zero secret material.
  - All decrypt and verification errors collapse to one constant status, body, and connection action with no length or timing variance.
- **Fix:** verify the MAC or AEAD tag in constant time before any unpadding or decoding, return one uniform failure response, and never compress secrets alongside attacker input.

## Algorithm and parameter allowlists

- **Where it lives:** cipher/digest configuration maps, JWE/JWS/CMS/COSE negotiators, legacy compatibility shims, and wrapper defaults accepting algorithm names, modes, key sizes, or tag lengths.
- **Proof:** production code at `path:line` permits ECB mode, MD5 or SHA-1 for signatures or collision-sensitive integrity checks, truncated authentication tags, undersized symmetric/asymmetric keys, or resolves the algorithm/mode dynamically from a request header, peer message, or stored metadata without an explicit allowlist.
- **False-positive traps:**
  - MD5 or SHA-1 is used strictly for non-security cache keys, ETag generation, or legacy checksum compatibility where collision resistance is unnecessary.
  - The caller-supplied header field is mapped through a strict server-side enum that permits only vetted algorithms (e.g., AES-256-GCM, Ed25519).
  - The weak cipher appears only in a disabled-by-default compatibility flag proven off in production config.
  - Legacy HMAC-SHA1 is used strictly for keyed authentication during a bounded migration window rather than collision-sensitive signatures.
- **Fix:** resolve every cipher, digest, padding mode, key length, and tag size through a single server-owned allowlist and reject unknown or deprecated identifiers.

## Keyed hashes and length-extension MACs

- **Where it lives:** share-link, download-token, webhook, and query-parameter signing and verification helpers building signatures with `md5`, `sha1`, `sha256`, or `sha512` rather than `HMAC` or `KMAC`.
- **Proof:** at `path:line`, signing and verification compute an unkeyed Merkle-Damgård digest over concatenated secret-prefixed input (`H(secret || data)`) for caller-visible or extendable fields, allowing an attacker to append internal hash padding and trailing parameters to obtain a valid digest without knowing the secret.
- **False-positive traps:**
  - Verification uses `HMAC(secret, data)` (immune to length extension regardless of the underlying hash), `KMAC`, `BLAKE2`/`BLAKE3` keyed mode, or `SHA-3`.
  - The signed input has a fixed length or strict schema parser that rejects trailing fields and unparsed padding bytes before acting.
  - The digest serves only as a non-secret cache key or checksum with no authenticity claim.
- **Fix:** replace concatenated `H(secret || data)` constructions with standard `HMAC` (e.g., `HMAC-SHA256`) or a keyed `KMAC`/`BLAKE2` construction verified in constant time.

## Entropy and randomness lifecycle

- **Where it lives:** token, OTP, API-key, nonce, and key generators, range-sampling helpers, encoding steps, and worker/process initialization after `fork()` or snapshot restore.
- **Proof:** security values at `path:line` originate from a non-cryptographic PRNG (`Math.random`, `random.randint`, timestamps), suffer modulo bias when mapping bytes to a small alphabet, share cloned PRNG state across forked child processes or resumed VM snapshots without reseeding, or are truncated/encoded down to too few effective bits for the endpoint's rate limit and lifetime.
- **False-positive traps:**
  - The non-CSPRNG generates only jitter, sample IDs, or UI animations with no security role.
  - Sampling uses rejection sampling (`crypto.randomInt`, `secrets.randbelow`) so modulo bias does not occur.
  - The underlying OS CSPRNG (`getrandom` / `urandom` / `BCryptGenRandom`) reseeds or draws directly from kernel entropy on every call regardless of fork.
  - Encoding or formatting preserves at least 128 bits of random entropy for bearer tokens, or pairs shorter codes with strict per-principal attempt limits.
- **Fix:** draw all security tokens and keys from the platform CSPRNG via unbiased sampling, preserve sufficient bit strength through encoding, and reseed userspace PRNGs on fork or snapshot resume.

## Verified object versus consumed object

- **Where it lives:** JWS/XMLDSig/CMS/webhook signature verifiers and the business logic that deserializes, normalizes, or fetches the payload afterward.
- **Proof:** at `path:line`, the verifier returns success on raw bytes or an outer envelope while downstream code re-parses the input with a different parser (admitting duplicate keys, trailing bytes, or parser differentials), reads an unverified header/field, or fetches detached content from a separate reference after verification.
- **False-positive traps:**
  - The verification function itself parses once, verifies over the canonical or raw signed bytes, and returns the exact immutable struct that callers consume.
  - Canonicalization is identical on both sides and the parser rejects duplicate keys and trailing data before verification.
  - The detached reference is verified by cryptographic digest embedded inside the signed object before consumption.
  - Unverified header fields such as `kid` only index a closed server-owned key map and never override algorithm or fetch keys remotely.
- **Fix:** have the verifier return the exact authenticated bytes or typed object, forbid second parses or detached unsigned fetches downstream, and reject ambiguous encodings.

## Custom and vendored cryptographic primitives

- **Where it lives:** in-house implementations or vendored copies of elliptic curves, modular big-number math, pairing arithmetic, padding schemes, or signature verification.
- **Proof:** custom primitive code at `path:line` skips curve/subgroup/infinity validation on peer inputs, branches or indexes lookup tables on secret scalars/nonces/keys, leaks secrets via early returns, or lacks known-answer test vectors against a standard specification.
- **False-positive traps:**
  - The file is an unused test helper or benchmark excluded from production builds.
  - Arithmetic uses constant-time masking and complete formulas verified with published Wycheproof or NIST vectors, and inputs are validated at entry.
  - The wrapper only delegates straight to a maintained system crypto library without implementing math itself.
  - Non-constant-time branches run exclusively on public verification keys and signatures after validating curve membership and point encoding.
- **Fix:** replace custom or copied primitive math with a maintained, version-pinned cryptographic library; where custom glue remains unavoidable, validate all inputs and enforce constant-time execution tested against standard vectors.

## Source

Independently authored for read-only source review; reviewed for ideas from [cloudflare/security-audit-skill](https://github.com/cloudflare/security-audit-skill) (MIT) and [Claude-BugHunter](https://github.com/elementalsouls/Claude-BugHunter) at 7d56ca5f3705778be9751685df0989f521fdacde (MIT / CC BY 4.0).
