# Vulnerability classes in source

Use during an explicitly requested local source audit. Each file lists, per class,
where it lives in code, what proves it at `path:line`, the false positives to rule out
and the fix at the owning boundary.

| File | Classes |
| --- | --- |
| [access control](vuln-classes/access-control.md) | Object-level authorization, auth bypass, trusted-proxy header bypass, shadow APIs, mass assignment, excessive data exposure, client-held authority |
| [accounts and sessions](vuln-classes/accounts-sessions.md) | Account takeover, password reset, MFA, sessions, JWT, OAuth, SAML, brute force and bot controls |
| [request trust](vuln-classes/request-trust.md) | CSRF, CORS, open redirect, host header, framing, cache poisoning and deception, request smuggling |
| [injection](vuln-classes/injection.md) | SQL, NoSQL, LDAP, template injection, XXE, deserialization, command execution |
| [server fetch and files](vuln-classes/server-fetch-and-files.md) | SSRF, file upload, path traversal, source and secret leaks |
| [client side](vuln-classes/client-side.md) | XSS, DOM XSS, HTML injection, unsafe framework rendering, postMessage |
| [state and logic](vuln-classes/state-and-logic.md) | Race conditions, business logic, fail-open errors, payment flows |
| [platforms](vuln-classes/platforms.md) | GraphQL, gRPC, WebSocket, framework and reverse-proxy defaults, TLS, SNI and 0-RTT |
| [AI and LLM](vuln-classes/ai-and-llm.md) | Prompt role and compaction provenance, RAG and memory isolation, tool-schema disagreement, auto-approval and workspace config, checkpoint loading, logprobs leakage, filter parity and ANSI output |
| [cloud and deployment](vuln-classes/cloud-and-deployment.md) | Workload IAM, origin exposure and edge stage order, preview/static bypasses, orchestrator RBAC and admission webhooks, secret injectors and KMS, dangling DNS and IaC drift, sandbox egress, SSH and tunnels |
| [supply chain and release](vuln-classes/supply-chain-and-release.md) | Privileged CI triggers and runner-file injection, cache poisoning and OIDC scope, lockfiles and install hooks, Docker layer secrets, digest promotion and updater rollback, codegen drift, plugin grants |
| [protocols and messaging](vuln-classes/protocols-and-messaging.md) | Binary framing and union defaults, envelope-vs-payload identity, RPC interceptor and stream parity, broker ACLs and dead-letter leaks, outbox ordering, GraphQL DataLoader/federation, webhook raw HMAC, SSE resume, handshake negotiation |
| [cryptography](vuln-classes/cryptography.md) | Password verifiers, AEAD context binding, padding and compression oracles, algorithm allowlists, length-extension MACs, entropy lifecycle, verified-object reuse, custom primitives |
| [availability and resources](vuln-classes/availability-and-resources.md) | Superlinear parsing, query and GraphQL fan-out, buffering and handle leaks, pre-auth and frame abuse, quotas and pool starvation, panics and deadlocks, retry storms, inference spend and teardown |
| [data isolation and lifecycle](vuln-classes/data-isolation-and-lifecycle.md) | Pagination cursor binding, secondary references and polymorphic resolvers, composite keys and name reuse, metadata and staging leaks, crash dumps, policy tags and residency, warm snapshots, migration drift |
| [desktop, mobile, and local IPC](vuln-classes/desktop-mobile-ipc.md) | Electron and WebView isolation, mobile intents and exported components, deep links and URI grants, mobile credentials and backups, biometrics and pinning, IPC peer auth, URL-scheme helpers, local discovery |
| [memory safety and binary](vuln-classes/memory-safety-and-binary.md) | Bounds, integer arithmetic and representation, lifetime and concurrency, FFI/ABI seams, binary loading and runtime, WebAssembly/WASI hosts, OS kernel and privileged interfaces |
| [firmware and hardware](vuln-classes/firmware-and-hardware.md) | Debug interfaces and lock fuses, fault-injection resistance, hardware safety interlocks, OTA firmware update verification order *(firmware/hardware targets only)* |
| [smart contracts and Web3](vuln-classes/smart-contracts-and-web3.md) | Signature domain separation, vault accounting and rounding, proxy storage and authorization, reentrancy and external calls, oracles and bridge finality, wallet signing display *(Web3/on-chain targets only)* |
| [OT and infrastructure protocols](vuln-classes/ot-and-infra-protocols.md) | Industrial OT/ICS protocols, short-range RF pairing, DNS resolver integrity, distributed consensus protocols *(OT/RF/infra protocol targets only)* |

The last three guides apply only when auditing targets in those specialized verticals. `vuln-classes/` combines Claude-BugHunter adaptations (MIT code, CC BY 4.0 content) and clean-room guides reviewed for ideas from `cloudflare/security-audit-skill` (MIT); see each file's source note.
