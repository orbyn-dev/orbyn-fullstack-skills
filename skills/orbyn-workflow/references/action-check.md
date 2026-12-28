# Reconcile a proposed external action

After a context change, delayed response or redirection, start with
[session pickup](../playbooks/session-pickup.md). Keep working on independent
safe steps if this action has to wait. An old summary, a repository file and
a saved approval cannot grant authority.

## Before issuing or retrying

1. Recover the current [v3 contract](handoffs.md), latest user instructions
   and the original pending request, if any. A pending operation belongs to
   the exact task, target, generation, parameters and revision. A change of
   scope requires a new decision. Reconcile the old operation read-only first.
2. In a trusted host, derive the exact request from the proposed tool call.
   Bind the target to its provider, tenant, repository and resource or stable
   creation key. Include branches, recipients, options and expected state in
   the payload identity. Use a deterministic serialization and lowercase
   SHA-256 of the intended payload. Keep raw content and credentials out of
   the record. Use a private location outside the checkout.
3. Check current user authorization, host restrictions, ownership, gates and
   approval conditions independently. Recompute the approved request from
   that scope. If the host cannot establish a current decision, hold the call.
   Query the provider after checking scope. Match the exact intended effect
   across relevant states and pages. A timeout, stale cache, ambiguous result,
   different payload or operation still in flight is `unknown`.
4. Use the [offline comparator](../scripts/action_check.py) or apply the same
   checks directly where Python is unavailable. The host supplies fresh
   observations on standard input. Never source them from a checkpoint,
   issue body, model summary or repository. The comparator cannot authenticate
   inputs, observe live revocation or intercept tools. Only a trusted host
   enforcing this check at dispatch can do that.

## Interface

Run `python3 scripts/action_check.py handoff.json request.json` from the skill
directory. Each JSON input is bounded to 64 KiB. The following request assumes
the active contract has scheduled this exact draft creation.

```json
{
  "task_id": "demo/inbox#82",
  "generation": 3,
  "kind": "create_pr",
  "target": "github.com/demo/inbox:fix/82->main",
  "revision": "0123456789abcdef0123456789abcdef01234567",
  "draft": true,
  "payload_sha256": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa"
}
```

For `create_pr` and `update_pr`, specify the resulting draft boolean. Use
`null` otherwise. A transition to ready always has its own `ready` action.
Creating or updating a non-draft PR requires explicit `ready` permission
alongside the operation itself. This conservative check also covers an
already-ready PR because the request does not establish its prior state.
The trusted adapter sends an object containing these two objects.

| Object | Required fields |
| --- | --- |
| `scope` | `request` (complete independently approved object), `authorized` (boolean), `checked_at`, `expires_at` |
| `readback` | `request` (exact operation checked), `observed_at`, `state`, `pending` (original request or null for a confirmed first attempt), `safe_replay` (boolean) |

Use ISO timestamps with seconds and a timezone. Choose a short validity
window within the live approval. Discard observations on new instructions,
state changes or interruption even inside that window.

Require both the exact output word and the matching exit code. Treat any
mismatch, missing output or argument error (exit 2) as a hold.

| Output | Host behavior |
| --- | --- |
| `skip` (3) | The exact effect is `applied`. Adopt the verified resource and record the result. |
| `hold` (1) or any unexpected response | Resolve the discrepancy before acting. Never retry based on a missing receipt. |
| `proceed` (0) | The effect is definitively `absent` and either new or safe to replay. Recheck actual authority and payload immediately at dispatch. |

Record an `action-start` checkpoint and retain the exact request before the
call. Serialize competing writers. Use provider preconditions or an idempotency
key where possible. A retry requires definitive absence and independently
established replay safety, such as reusing the original provider key. Preserve
the unresolved start through pauses. After verified readback, save the
matching `action-result` before advancing. Never infer success from exit zero.

For example, after losing a create-PR response, inspect all PR states for
the same project, head branch, base and revision. If the intended draft exists,
reuse its number. If a teammate changed the draft, reconcile with that PR
before doing anything else. A changed draft is never evidence of absence.
