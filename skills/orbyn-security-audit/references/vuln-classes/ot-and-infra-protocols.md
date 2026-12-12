# OT and infrastructure protocols

Use during an explicitly requested local source audit of industrial control systems, short-range RF stacks, DNS resolvers, or consensus/cluster daemons ([audit protocol](../protocol.md)). Each class lists where it lives in code, what proves it at `path:line`, the traps that make a candidate false, and the fix at the owning boundary ([remediation patterns](../../../orbyn-security-remediation/references/finding-patterns.md)).

## Industrial, OT, and ICS field protocols

- **Where it lives:** Modbus/TCP, DNP3, OPC-UA, and BACnet protocol servers, field-gateway translators, coil/register dispatch tables, and PLC command handlers.
- **Proof:** at `path:line`, a handler dispatches write/coil/register/program-mode function codes without authenticating the source or enforcing per-unit/address-range ACLs, lacks zone segmentation between control and enterprise networks, translates authenticated upstream calls into unauthenticated cleartext field commands vulnerable to replay, or allows negotiation down to an anonymous/unencrypted security policy (`SecurityPolicy#None`).
- **False-positive traps:**
  - Dispatch uses a default-deny table mapping authenticated peer roles to allowed function codes, object types, and register ranges, and refuses unauthenticated security policies.
  - Read-only telemetry gateways sit behind hardware data diodes or enforce strict protocol-level write blocking.
  - Replay protection (DNP3 Secure Authentication challenge/sequence numbers or TLS/DTLS channels) guards every state-changing command.
- **Fix:** enforce default-deny function and register ACLs per authenticated peer, prohibit downgrade to cleartext or anonymous modes, and preserve caller identity across gateways.

## Short-range RF pairing and provisioning

- **Where it lives:** BLE GATT server/client handlers, SMP pairing configuration (`IO_CAP`, MITM flags), Zigbee trust-center key-distribution handlers, and wireless provisioning flows.
- **Proof:** at `path:line`, BLE pairing permits "Just Works" or unauthenticated legacy pairing on sensitive characteristics, GATT write/notify handlers omit encryption/MITM security-level checks, devices reuse static pairing keys across units, or Zigbee commissioning transmits the network key in cleartext or accepts frames after protection started without sequence-counter validation.
- **False-positive traps:**
  - Sensitive GATT characteristics require authenticated LE Secure Connections pairing with MITM protection and reject downgrade attempts.
  - Replay/frame counters persist across reboots and plaintext frames are dropped once link protection is active.
  - Provisioning uses per-device out-of-band install codes or ephemeral ECDH keys rather than a shared static key.
- **Fix:** require MITM-protected LE Secure Connections or per-device install codes, enforce link security levels on every characteristic, drop plaintext after protection starts, and persist replay counters.

## DNS resolver integrity

- **Where it lives:** recursive/stub DNS resolvers, UDP/TCP query matchers, cache-admission logic, DNSSEC validators, and search-suffix expansion helpers.
- **Proof:** at `path:line`, outbound queries use predictable transaction IDs or fixed source ports, cache admission stores off-bailiwick authority/additional/glue records outside the queried delegation zone, search-suffix expansion lets an external label resolve inside a private domain, or DNSSEC validation failures fail open or downgrade to unvalidated answers.
- **False-positive traps:**
  - Each query uses CSPRNG-selected transaction IDs and randomized ephemeral source ports (or DNS-over-TLS/HTTPS), and validates matching `(txid, port, question)` before caching.
  - Cache admission strips records outside the queried bailiwick and enforces strict DNSSEC `SERVFAIL` fail-closed behavior when signatures fail or downgrade.
  - Search-list resolution is disabled for fully qualified inputs or isolated from internal trust decisions.
- **Fix:** randomize query IDs and source ports per request, drop off-bailiwick glue/authority records, fail closed on DNSSEC validation errors, and avoid search-suffix expansion on trust decisions.

## Distributed consensus and cluster protocols

- **Where it lives:** Raft/Paxos RPC handlers (`AppendEntries`, `RequestVote`, `InstallSnapshot`), replicated state-machine `apply` functions, peer TLS/auth configs, and cluster membership handlers.
- **Proof:** at `path:line`, cluster peer RPCs (`AppendEntries`, membership changes, snapshot transfers) accept unauthenticated network peers or skip term/prevLogIndex/snapshot-digest verification, or the state-machine `apply` path reads wall clocks, random numbers, unsorted map iteration, or floats causing silent state divergence across replicas.
- **False-positive traps:**
  - Peer listeners enforce mutual TLS with pinned cluster-member identities and verify term/index monotonicity and snapshot checksums before mutating log state.
  - State-machine transitions operate strictly on deterministic integer arithmetic, sorted collections, and replicated log timestamps with identical admission/execution bounds.
  - Unauthenticated listeners serve read-only local health probes isolated from consensus RPCs.
- **Fix:** mutually authenticate cluster peers, validate term, log-index, and snapshot integrity before log mutation, and keep replicated state-machine execution strictly deterministic.

## Source

Independently authored for read-only source review; reviewed for ideas from [cloudflare/security-audit-skill](https://github.com/cloudflare/security-audit-skill) (MIT).
