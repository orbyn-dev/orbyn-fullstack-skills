# Cloud and deployment

Use during an explicitly requested local source audit ([audit protocol](../protocol.md)). Each class lists where it lives in code, what proves it at `path:line`, the traps that make a candidate false, and the fix at the owning boundary ([remediation patterns](../../../orbyn-security-remediation/references/finding-patterns.md)).

## Workload identity and IAM role confusion

- **Where it lives:** IAM policies, trust relationships (`AssumeRole`), cross-account federation rules, instance metadata configs, and workload service-account bindings.
- **Proof:** at `path:line`, a role policy grants wildcard actions/resources selectable via caller input, cross-account trust omits external ID or source-account/audience conditions, or workloads reach IMDSv1 without hop limits or tokens from URL-fetching paths.
- **False-positive traps:**
  - Broad IAM grants sit behind an organization SCP that restricts effective actions, or input cannot select target resources.
  - Instance metadata enforces IMDSv2 session tokens with hop limit 1 and blocks outbound requests from SSRF paths.
  - Service accounts are unmounted (`automountServiceAccountToken: false`) on unprivileged workloads.
- **Fix:** scope IAM policies and trust conditions to specific principals and audiences, require IMDSv2, and disable unnecessary service-account token mounts.

## Origin exposure and edge stage ordering

- **Where it lives:** origin ingress/firewall rules, reverse-proxy/CDN stage pipelines, virtual-host defaults, and edge cache-override rules.
- **Proof:** at `path:line`, an origin listener accepts direct requests bypassing edge WAF/auth, the default virtual host serves protected routes for unknown `Host` values, or edge stage ordering runs cache lookup before WAF/authentication or overrides origin `private`/`no-store` directives.
- **False-positive traps:**
  - Origin firewalls or private links admit only authenticated edge peers, and the default vhost returns `404`/`403` for unknown names.
  - Edge pipelines enforce WAF and authentication prior to cache lookup and honor origin `private`/`no-store` headers across failover regions.
  - Cached entries belong strictly to public, non-personalized documentation or marketing assets.
- **Fix:** restrict origin ingress to authenticated edge peers, deny unrecognized virtual hosts, and execute auth and WAF before cache lookup while preserving origin cache directives.

## Preview hostnames and static-asset bypasses

- **Where it lives:** default platform hostnames, preview/branch URL routing configs, static-asset exclusion manifests, and edge-to-origin forwarded-header trust.
- **Proof:** at `path:line`, preview hostnames or static-asset route exclusions serve handlers or internal endpoints without the primary auth middleware, or internal bindings/alternate routes trust client-supplied edge metadata headers (`X-Forwarded-*`, client-IP, identity headers).
- **False-positive traps:**
  - Preview and default platform domains enforce the same access control policy or are disabled in production configs.
  - Static-asset exclusions cover strictly public client assets with no dynamic handlers or secret files reachable.
  - Backend handlers authenticate callers independently and strip or verify proxy metadata at the boundary.
- **Fix:** apply uniform authentication across preview, default, and custom hostnames, restrict static exclusions to public assets, and verify identity at the backend.

## Orchestrator RBAC and admission webhooks

- **Where it lives:** Kubernetes `Role`/`ClusterRole`/`RoleBinding` manifests, `ValidatingWebhookConfiguration`/`MutatingWebhookConfiguration`, Kyverno/Gatekeeper policies, and workload `TokenRequest` specs.
- **Proof:** at `path:line`, RBAC grants wildcard verbs or `impersonate`/`bind`/`escalate`/`secrets` to low-trust subjects or cross-namespace groups, admission webhooks omit `UPDATE`/ephemeral-container/subresource scopes or set `failurePolicy: Ignore`, or workloads select privileged service accounts or accept unverified `TokenRequest` audiences.
- **False-positive traps:**
  - Roles scope strictly to named resources in one namespace, and admission webhooks enforce `failurePolicy: Fail` across `CREATE`/`UPDATE`, ephemeral containers, and controller-managed children.
  - Projected service tokens carry short TTLs and explicit audiences verified via `TokenReview` at the receiving service.
  - Dev-only overlays granting broad RBAC are proven excluded from production deployment targets.
- **Fix:** remove RBAC wildcards and escalation verbs, bind short-lived audience-scoped tokens, and enforce fail-closed admission policies across all pod specs and subresources.

## Secret injectors and KMS boundaries

- **Where it lives:** `ExternalSecret`/Vault injector annotations, secret-binding operators, IAM/KMS key policies, encryption wrappers, and local emulator fallback switches.
- **Proof:** at `path:line`, a shared secret injector resolves tenant-supplied paths or annotations under its own broad cluster identity without verifying tenant ownership, KMS policies allow key export or omit mandatory `encryption_context` bindings, new writes accept deprecated key versions, or production config permits fallback to a local key or emulator.
- **False-positive traps:**
  - The injector impersonates or enforces namespace/tenant ownership before fetching any referenced secret path.
  - KMS policies deny export, mandate tenant-bound encryption context, encrypt only under the active key version, and invalidate caches on rotation.
  - Emulator fallback is compiled or gated strictly to local test harnesses outside production deployment configs.
- **Fix:** authorize secret references against the requesting workload's tenant scope, enforce KMS encryption context and active key versions, and remove production emulator fallbacks.

## Dangling DNS, reclaimed names, and IaC drift

- **Where it lives:** Terraform/CloudFormation DNS records (`CNAME`, alias, NS delegation), bucket/registry/route teardown scripts, and IaC `lifecycle { ignore_changes }` or pruning blocks.
- **Proof:** at `path:line`, DNS aliases or service routes persist after target resources are deleted allowing subdomain/name takeover, deleted tenant namespaces or custom domains allow a later actor to reclaim live bindings/traffic, or `ignore_changes`/disabled reconciliation drops security-group, IAM, or encryption controls out of drift checks.
- **False-positive traps:**
  - Teardown sequences remove DNS delegations and route claims before deleting the backing resource, and reserved names lock until references drain.
  - `ignore_changes` applies strictly to non-security metadata (such as tags or replica counts) with documented owner and expiry.
  - An organization-level policy prevents out-of-band weakening or external claim of the zone or namespace.
- **Fix:** delete DNS and route bindings before releasing underlying targets, keep security attributes under continuous reconciliation, and revoke grants before name reuse.

## Sandbox attachment and egress enforcement

- **Where it lives:** container/sandbox launcher code (`unshare`, seccomp, AppArmor/SELinux, cgroups), outbound proxy configs, `NO_PROXY` lists, and multi-region/serverless egress rules.
- **Proof:** at `path:line`, sandbox launch code continues unconfined or attaches cgroup/seccomp/MAC policy only after `exec`, `NO_PROXY` exemptions fail to canonicalize hosts or miss IPv6/port forms, or proxy failure falls back to direct egress letting workloads reach IMDS (`169.254.169.254`) or internal networks.
- **False-positive traps:**
  - All namespaces, cgroups, syscall filters, and MAC profiles attach and verify synchronously prior to `exec`, aborting launch on any failure.
  - Outbound proxies normalize IPv4/IPv6/ports before `NO_PROXY` matching, fail closed on proxy outage, and deny metadata egress.
  - Equivalent deny-by-default egress policies apply across main, queue, and serverless worker runtimes.
- **Fix:** attach and verify sandbox confinement fail-closed before `exec`, fail closed on outbound proxy errors, and normalize canonical IPs/IPv6 across `NO_PROXY` and egress rules.

## Remote shell and tunnel peer isolation

- **Where it lives:** SSH client calls, `sshd_config`, `known_hosts`/`authorized_keys`/certificate-principal maps, and WireGuard/IPsec tunnel peer configs (`allowed_ips`, pushed routes).
- **Proof:** at `path:line`, SSH clients auto-accept unknown host keys (`StrictHostKeyChecking=no`), `authorized_keys`/principals lack forced-command or source/forwarding constraints across jump hosts, or tunnel peers declare overlapping `allowed_ips` ranges or accept unvalidated pushed routes.
- **False-positive traps:**
  - Host keys verify against pinned `known_hosts` or CA certificates, and authorized keys pin narrow principals, source CIDRs, and disabled port/agent forwarding.
  - Tunnel configurations assign disjoint `allowed_ips` per authenticated public key and filter pushed routes locally on rekey or failover.
  - Access runs over an ephemeral bastion that enforces per-session short-lived certificates and audits commands.
- **Fix:** pin SSH host keys and restrict principal capabilities, enforce disjoint tunnel `allowed_ips` bound to peer keys, and filter pushed routes on every rekey.

## Source

Independently authored for read-only source review; reviewed for ideas from [cloudflare/security-audit-skill](https://github.com/cloudflare/security-audit-skill) (MIT).
