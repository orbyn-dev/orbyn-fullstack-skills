# Platforms

Use during an explicitly requested local source audit ([audit protocol](../protocol.md)). Each class lists where it lives in code, what proves it at `path:line`, the traps that make a candidate false, and the fix at the owning boundary ([remediation patterns](../../../orbyn-security-remediation/references/finding-patterns.md)).

## GraphQL

See also [protocols and messaging](protocols-and-messaging.md#graphql-dataloader-keys-and-federation-boundaries) and [query and GraphQL fan-out](availability-and-resources.md#query-and-graphql-fan-out).

- **Where it lives:** resolvers, field and type directives (`@auth`), schema-level middleware, DataLoader batching, and server setup for introspection, depth, complexity and batching limits.
- **Proof:** show a resolver for a sensitive field or mutation that loads by an argument id without checking the caller owns it, or that relies on a parent resolver's check that does not run on another path to the same type (a nested edge, a node lookup, a different query). For cost, show no depth or complexity limit and a resolver whose work grows with the query. For rate limits, show that a limit counted per HTTP request lets aliases or batched operations make many login, OTP or reset attempts in one request.
- **False-positive traps:**
  - Introspection on its own exposes structure, not data.
  - Batched aliases may run one after another; a unique constraint still stops a double effect.
  - Authorization sits in a shared data-access layer below the resolver; read it.
  - A mutation reachable by GET that the server rejects at execution.
- **Fix:** authorize in the data-access layer every resolver uses, and set depth, complexity and batch limits in server config.

## gRPC

See also [protocols and messaging](protocols-and-messaging.md#rpc-interceptor-parity-and-streaming-authorization).

- **Where it lives:** service implementations, interceptors, `.proto` files, reflection and health registration, grpc-gateway or JSON transcoding config, and proxies that set identity metadata.
- **Proof:** show a method with side effects or sensitive reads that no auth interceptor covers (interceptors often apply per server or by method-name match), or a backend that trusts identity metadata a client or gateway can set.
- **False-positive traps:**
  - Health and reflection are often public by design.
  - The service binds only to a private interface behind an authenticating proxy; cite both.
  - The method is anonymous by intent, such as a public catalog read.
- **Fix:** enforce authentication and per-method authorization in one interceptor with a deny-by-default method list, and strip identity metadata at the edge.

## WebSocket

- **Where it lives:** upgrade handlers, socket.io, SignalR or Phoenix channel join and room logic, and per-message handlers.
- **Proof:** show the handshake authenticating by cookie with no `Origin` check (so another site can open the socket as the victim), or message handlers that act without checking the caller's rights to the target room, record or action. Authentication at connect does not authorize each message.
- **False-positive traps:**
  - Auth by a token in the first message or a header a browser cannot send cross-site is not exposed to cross-site hijacking.
  - The handler re-checks authorization through a shared service.
  - A message that is accepted but has no server-side effect.
- **Fix:** check `Origin` against an allowlist at upgrade, and authorize every message and room join on the server.

## LLM and RAG features

Moved to [AI and LLM systems](ai-and-llm.md); also pair with [RAG](../threat-model/architectures/rag.md), [agentic AI](../threat-model/architectures/agentic-ai.md), and [tool credential boundaries](../threat-model/tool-credential-boundaries.md).

## CI/CD

Moved to [supply chain and release](supply-chain-and-release.md); also pair with [CI/CD supply chain](../threat-model/architectures/cicd-supply-chain.md).

## Kubernetes and cloud config

Moved to [cloud and deployment](cloud-and-deployment.md).

## Framework pitfalls

Exposed debug endpoints, actuators and client-bundled environment variables belong to [source and secret leaks](server-fetch-and-files.md#source-and-secret-leaks). Verify exact defaults against the lockfile or container image version before confirming.

- **Where it lives:** framework and proxy configuration files alongside route handlers:
  - **Next.js / Node / Express / Vite:** Next.js server actions and `images.remotePatterns`; Express with `NODE_ENV` unset (dev stack traces), default `MemoryStore` sessions, `cors({origin: true})`, and broad `trust proxy`; Vite `import.meta.env.DEV`/`PROD` vs `--mode` mismatches and `VITE_` public env inlining.
  - **Django / Flask:** Django `ALLOWED_HOSTS=['*']`, `PickleSerializer` cookie sessions, `SECURE_PROXY_SSL_HEADER`, and `'autoescape': False`; Flask default/committed `SECRET_KEY`, `SESSION_COOKIE_SAMESITE=None` (omits `SameSite` by default), extension-gated autoescape (`.html`/`.htm`/`.xml`/`.xhtml`/`.svg` only), unbounded `MAX_CONTENT_LENGTH`, and over-counting `ProxyFix`.
  - **Rails / Spring Boot / Laravel:** Rails `config.hosts` disabled in production, `:marshal` cookie serializer (`load_defaults < 7.0`), and `ActionController::API` lacking CSRF; Spring Boot Actuator `management.endpoints.web.exposure.include`, `spring.h2.console.enabled`, `csrf().disable()`, `server.forward-headers-strategy`, and SpEL evaluation; Laravel `$guarded = []`.
  - **nginx / Caddy / Envoy:** nginx `alias` missing trailing `/` (parent traversal), decoded `$uri` CRLF injection, `location` `add_header` dropping parent security headers, and `proxy_pass` with vs without URI normalization; Caddy directive sort order outside `route`, case-insensitive `path` matching, and unauthenticated `:2019` admin API; Envoy `normalize_path`/`merge_slashes` off by default, `ext_authz` `failure_mode_allow: true`, and `headers_with_underscores_action` admitting `x_user` alongside `x-user`.
- **Proof:** attacker input or request routing reaching the unsafe default or misconfigured feature at `path:line`, pinned to the deployed framework/proxy version.
- **False-positive traps:**
  - The pattern sits in code no route reaches, or a dev overlay excluded from production.
  - The framework or proxy version pinned in the lockfile/image already closes the default; verify the version in tree.
  - A schema, DTO, or upstream proxy normalizes and enforces the invariant before the framework layer.
- **Fix:** lock down the framework/proxy defaults in one central config file (pinned hosts, strict path normalization, fail-closed `ext_authz`, safe serializers, exact proxy hop counts) and verify deployed versions.

## TLS and network config

- **Where it lives:** HTTP clients, TLS server config, reverse proxy and ingress settings, SNI virtual-host routing, session-ticket/resumption caches, 0-RTT early-data handlers, cookie flags, HSTS headers, mTLS, internal service settings, and custom or relayed ephemeral DH/X25519 handshakes.
- **Proof:** show a client that turns off certificate or hostname checks (`verify=False`, `rejectUnauthorized: false`, an accept-all trust manager) on a path carrying credentials or data, a service that terminates mTLS and trusts a client-cert header the edge does not strip, TLS SNI or session-ticket resumption crossing tenant/host boundaries without binding the validated host/tenant, 0-RTT early data reaching non-idempotent state changes, or an unauthenticated ephemeral DH/X25519 key exchange — or one lacking mutual authentication when peers are not authenticated inside the channel — allowing active MITM or peer impersonation.
- **False-positive traps:**
  - A missing header or older cipher with no reachable attacker position is hardening, not a finding.
  - Disabled verification only in tests or a local tool.
  - TLS terminated by a managed load balancer configured elsewhere; mark it unknown.
  - Early data (`0-RTT`) is gated strictly to replay-safe idempotent reads.
- **Fix:** keep verification on in shared client setup, bind SNI and resumed TLS sessions to the target tenant/host, block 0-RTT on state-changing routes, set HSTS and secure cookies at the edge, strip identity headers from clients, and prefer standard authenticated protocols (TLS, Noise) over custom key exchange — or mutually sign the full handshake transcript (domain separator, both ephemeral keys, peer identities, and a fresh nonce or timestamp checked against bounded clock skew) with pinned long-term identity keys (e.g., Ed25519).

## Source

Adapted from Claude-BugHunter by elementalsouls (https://github.com/elementalsouls/Claude-BugHunter at 9ba66b1b3a7d84c501202a527cdc22b2051c5711; code MIT, content CC BY 4.0), rewritten for read-only source review (licence: [claude-bughunter-LICENSE.txt](claude-bughunter-LICENSE.txt)), with framework-default and TLS enrichments reviewed for ideas from [cloudflare/security-audit-skill](https://github.com/cloudflare/security-audit-skill) (MIT).
