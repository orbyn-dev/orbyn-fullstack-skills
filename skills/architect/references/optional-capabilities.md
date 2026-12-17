# Optional capabilities

Use this when features can be enabled independently or several hosts need the
same behavior. Start with one bundled, read-only module wired by its caller.
A configuration switch and a direct call may be enough. Add discovery or a
plugin framework only when real consumers need independent installation or
replacement and the host can enforce the resulting trust boundary.

## Trace one call

A document editor and a batch tool both offer an optional outline. Each host
binds a reader to one authorized document. The outline receives a typed
`readHeadings() → headings | denied | unavailable` service and returns an
outline or a failure. The editor owns the reader until the document closes.
The batch tool releases it after each item. Neither caller needs to expose a
filesystem, a credential or an unrestricted host object.

- Declare required services and compatible versions explicitly. Resolve them
  before activation. Reject missing dependencies and cycles without partially
  starting a feature. Use a documented fallback for optional services.
- Keep permission checks, credential use and audit in the host. Check access
  at the operation, including after revocation. A denied read returns no
  headings. Record the decision without logging document contents or secrets.
- Keep instruction text such as `SKILL.md` separate from executable extensions.
  Reading guidance grants no execution authority. Select only approved,
  compatible revisions of the feature and its dependencies before loading
  code. Avoid importing everything just to discover what is available.
- A narrow interface helps trusted code cooperate. Untrusted code can bypass
  an in-process interface. Require an enforceable isolation boundary with
  mediated access or decline to load it.

## Prove the lifecycle

Use the smallest checks that distinguish the relevant outcomes.

| Situation | Observable result |
| --- | --- |
| Disabled at startup | No feature initialization, subscriptions, reads or background work. The host still works. |
| Startup fails after subscribing | Release acquired resources in reverse order. Retrying creates one subscription. |
| Scope closes or feature is disabled during a read | Stop new work, cancel or drain the read, discard late results and release resources. Repeated cleanup is safe. |
| Upgrade fails | Validate the new revision before switching. Keep or restore the previous working revision and prevent double registration. |

For persistent state, check that the old revision can read the new format before
promising rollback. Otherwise preserve a restorable copy and account for writes
since the switch, or plan a forward repair before rollout. Exercise recovery
with representative state. A stateless outline needs no migration machinery.
