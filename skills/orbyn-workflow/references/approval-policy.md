# Approval policy

Use this when a change needs review or approval, or when you set a PR's risk level
before opening it. The consuming project's instructions, CODEOWNERS, branch
protection and release rules win; this file supplies defaults where they are silent.
It is a policy contract, not an enforcement mechanism: a host enforces only what its
own configuration carries, and an agent obeys the rest.

The risk labels are defined in
[opening a PR](../playbooks/opening-a-pr.md#state-how-to-test-the-risk-and-how-to-undo-it).
This file maps each label to the evidence and approvers it requires.

For an external action after interruption, steering or a lost response, apply
[the action check](action-check.md) before issuing or retrying the operation.

## Approval unit

An approval covers one candidate: head SHA, stated intent, scope paths, risk class
and any conditions attached to it. Record them in the approval receipt, with the
approver and date ([reapproval](#reapproval)). An approval applies only to what its
approver saw; it never carries to a later push, another purpose or a wider diff.

## Default matrix

| Tier | Independent agent review | Human approvals | Extra evidence | Examples |
| --- | --- | --- | --- | --- |
| low | one review by an agent that did not write the change | none where the consumer allows it; otherwise the consumer's minimum | required checks green; a proven undo | docs, tests, isolated internals, a change behind an off flag |
| medium | one | one human approver, plus the owning area where the project names one | required checks green; the affected tests or a caller trace | an ordinary behavior change with tests |
| high | one, plus the owner or security review its class needs | two humans, or one human plus the required owner or security approver | required checks, a migration and rollback plan, and a security scan where applicable | data, money, auth, migrations, public APIs, CI or release workflows |

An independent agent review means an agent that did not author the change, on a
different model family where one is available. A same-family reviewer is a separate
review, and the PR names it
([review before the PR](lead-contract.md#review-before-the-pr)).

Some paths always keep a human, whatever the tier: auth, billing, credentials,
security, compliance, release, CI workflows and the target's CODEOWNERS. An agent
review or approval never fills a human slot, and an agent never self-approves.

## Change classes

Classify the change before choosing checks or approvers. A change spanning classes
takes the union of their evidence, and the strictest class sets the tier.

| Class | Recognise it by | Extra evidence |
| --- | --- | --- |
| docs/test-only | only docs, fixtures or tests; no runtime path | the link/catalog check or the touched suite; no product build |
| behavior-only | runtime behavior inside an existing contract | affected tests, a caller trace and a named undo |
| dependency | lockfile, manifest or vendored code | lockfile diff, advisory and changelog review, licence check, affected tests, owner review |
| public contract/schema | API, wire format, stored schema or generated types | consumer inventory, compatibility and migration plan, regenerated artifacts |
| security/auth/billing/data | permissions, secrets, payments or personal data | security or data owner approval, authorization and negative tests, an audit-trail plan |
| CI/release | workflows, gates, deploy or publish jobs | validation on a real run, credential-scope review, a branch-protection diff |
| irreversible (modifier) | a revert cannot recover the state | a forward-repair or restore plan proven on a copy, a named data owner, staged exposure |

An unclassified change gets broad checks — the full affected suite and owner review —
and the high tier until you can classify it.

## Optional low-risk lane

A consumer may opt in to a lower-approval lane; no agent turns it on. Preconditions
are a low-risk class, every required signal green, a proven rollback and a current
baseline for the affected outcome. The lane may allow zero or one human approval.

It never covers a human-only path, and an agent never self-approves under it. Before
the change ships, name the monitor that shows the affected outcome and the project's
observation window. When reverts or incidents attributable to the lane exceed the
baseline, restore the prior approval policy; the project names the threshold and
window ([health and recovery](../../orbyn-ci-design/references/rollout-recovery.md#lower-approval-lanes-and-break-glass)).

## Reapproval

Record an approval receipt with these fields, in the PR body or a pinned comment:

- head SHA
- intent
- scope paths
- risk class
- stated conditions
- approver
- date

The approval is stale when a new push adds a path or purpose, raises the risk class,
changes a public contract or schema, expands the scope, leaves a condition unmet or
adds a dependency. Ask the approver again for those.

Do not reapprove for a cosmetic push or for a fix that answers prior review comments
inside the approved scope. A new push still needs fresh CI at its own head
([establish the CI gate](../playbooks/pr-iteration.md#establish-the-ci-gate)).

## Expedited paths

Every PR states a `Decision:` line: `none` (no human decision beyond the normal
approval), `reversible` (one human decision covers the change and its undo) or
`owner decision` (a named owner decides before merge). A human decision is required
for anything on the human-only list above and for a new dependency, a public API, a
schema or an irreversible action, whatever the line says.

### Break-glass

Record the incident id, incident owner, each relaxed rule by name, an expiry and a
post-hoc review date. An agent never declares break-glass. Never relax a human-only
security or compliance approval without its owner; the owner decides that
explicitly.

### Security fast lane

A security owner may approve a fast lane with targeted checks — the reported
trigger, its alternate path and one legitimate control — and post-merge
verification. No verification is skipped, and no human-only compliance approval is
relaxed ([existing security findings](../../orbyn-security-remediation/SKILL.md)).

## Keep the policy small

Keep a default plus named exceptions: three tiers, six classes and the irreversible
modifier. Backtest every new rule against historical safe and unsafe changes. It must
catch a real past miss and permit the legitimate neighbour; retire a rule only when
its risk is gone; one that never fired is not dead.
Record the trial with the
[evaluation method](../../orbyn-skill-creator/references/evaluations.md) and check
the diff file by file with [diff review](../../interrogate/references/diff-review.md).

A check follows a named risk, failure mode or change class. Emphasis such as
IMPORTANT, MUST or "be extra careful" adds no check and changes no tier.

## Policy changes and trust

Reuse the harness trust rules instead of inventing a configuration system: a
committed repository file may only tighten; the user alone may loosen; the owner's
local file may raise delegation limits within the harness cap. Neither is a
permission or approval override. Unknown keys are rejected, and a change to policy is
base-controlled and reviewed ([harness settings](harness-settings.md#trust)). A
tightening adds approvers, classes or checks; it never removes them.

## Worked example

- **Dependency bump.** Update an existing package. Class: dependency. Risk: medium
  unless the package reaches a human-only path. Evidence: lockfile diff, advisory and
  licence check, affected tests, owning-area review, and a revert of the lockfile and
  its regenerated output. `Decision: reversible`. A new dependency instead needs an
  owner decision and the stricter evidence.
- **Auth change.** Change token validation. Class: security/auth/billing/data. Risk:
  high. Approvers: two humans, or one human plus the security owner. Evidence: the
  authorization and negative tests, a threat or finding check, a rollback plan that
  can run without the new path, and monitored exposure. `Decision: owner decision`.

Reviewed inspiration, observed 2026-12-10: [Our PRs doubled every 45 days](https://claude.dev/blog/our-prs-doubled-every-45-days/). Independently authored; no source text imported.
