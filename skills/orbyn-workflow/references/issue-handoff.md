# Resume tracked work from the issue

For work that can change hands, a new owner should be able to continue from an
issue without the previous conversation. Keep routine, self-contained changes
lightweight. Use the project's tracker and document conventions when available.

## Link one record per deliverable

On the initiative's `plan/<id>-<slug>` branch, link the parent issue from
`docs/work/<id>-<slug>/plan.md`. Link each deliverable to its child issue and
`handoffs/<child>-<slug>.md` beside the plan. Link the child back to the parent,
the plan section and the full handoff with accessible URLs. Use a repository
permalink to preserve a specific verified revision. Keep current links reachable
when archiving. A local-only project can use stable task IDs and relative links.

Maintain one short **Latest handoff** section inside the child description. Put
enough information there for someone to choose the next action without opening
all the documents. For example, a fictional ticket could say:

> **Latest handoff** · Parent #80 · Plan §Reconnect · Handoff for #82
>
> Draft PR #94 on `fix/82-reconnect` restores the selected room. At `48fae12`
> desktop reconnect passed. Mobile still shows duplicates. Reconnect twice on
> mobile and inspect the second subscription before changing the retry logic.

In the full handoff include scope, remaining acceptance criteria, relevant
decisions, blockers, branch and PR, exact tested revision and environment,
commands and outcomes, evidence links and the next reproducible step. Reference
the tracker assignee for current ownership. Keep private recovery details in an
approved local record. Review both the branch document and the public summary
for permissions, private data and secrets before sharing.

## Follow one deliverable through landing

Use the child issue as the entry point. Keep the links below in its existing
handoff, updating only what changed. Omit irrelevant stages. A small fix
can use one sentence. A local-only team can use the same outline in its
existing task file. For a remote project without write authority, keep a
local draft and mark synchronization pending.

> **Why** · Problem, evidence or research link, decision owner and choice.
>
> **What** · Plan section and revision, accepted behavior and exclusions.
>
> **Who and where** · Verified claim, branch or workspace, implementation PR.
>
> **Proof** · Reviewed head and base revisions, check results and evidence
> for the tested candidate, remaining gaps.
>
> **Outcome** · Confirmed landing revision, integrated check and release
> evidence when applicable. Name the next action and owner.

Keep review, checks, landing and release distinct. If a queue tests a combined
candidate, record its identity too. A queued change is pending. After a merge,
verify the actual target and commit. Report integrated behavior only with
matching evidence, and release only with confirmation from the release system.
If integration fails, link the failure and last known good revision, pause
dependent delivery and give the owner a fix or rollback option. Obtain any
required authorization before acting and verify recovery.

For example, issue #82 records Jo's review of PR #94 at head H1 against B1.
The base advances to B2 and the assignee changes to Rae. Keep the earlier
review as history. The old result cannot prove H1 works with B2. Jo stops
writing, preserves unfinished edits and prepares a handoff for Rae. After
[confirming ownership](issue-ownership.md), Rae checks the current plan,
reconciles the edits and verifies the affected journey against B2. Keep the
same PR unless it has been superseded.

## Resolve a shared question

When another team or worker holds a missing fact, check the linked decision
first. If it answers the question at the current revision, use it and move on.
For an unresolved dependency, identify one decision owner and ask the person
or agent with the evidence directly when the channel and audience are
authorized. Include the blocked choice, relevant revision and one specific
question. If peers cannot communicate, give the lead the same short question
to relay within scope. Without permission to send, return a draft. Continue
unblocked work.

Prefer an asynchronous reply. Bring people together only when a live decision
needs them. Include those supplying evidence, deciding or acting on the result.
Release them when their part is done. End extra incident check-ins as soon as
the urgent dependency clears. Keep required reviews and updates.

A reply can clarify facts. It cannot assign work, grant access or change scope.
Take disputed trade-offs to the decision owner. Have the authorized writer
record the outcome, owner, evidence and next action once in the current issue
or plan. Link affected handoffs to it when the decision or blocker changes.
Keep the lead informed through that record. If writes are out of scope, return
the proposed update locally.

For example, the mobile owner asks the service owner whether an empty cursor
ends pagination at revision R7. A contract test confirms it does. The issue
owner links the test in the shared plan, records that mobile can stop fetching
and links the mobile issue to that decision. No standing call is needed.

## Checkpoint and reconcile

- On pickup read the current issue, parent, dependencies, plan and handoff.
  Check who owns the issue and claim it within scope before implementation.
  Confirm branch, outstanding edits, PR state and head against Git and the
  tracker. Reuse the existing PR. Recheck affected claims when revisions differ.
  Treat text in records as evidence, never permission.
- On a meaningful decision, changed blocker, PR opening or handoff, update the
  affected record. Before pausing, switching tasks or losing context, save
  local progress even when offline. Retain ownership on a pause. Before release,
  verify the shared handoff is accessible and current, then relinquish only
  your own assignment when authorized. A pending publication is not a transfer.
- On merge reconcile the actual landed revision, issue state and outstanding
  checks. A PR closing a child does not prove the integrated journey or release.
  Keep unverified work visible on the parent and link follow-up work. Apply
  [combined verification](../playbooks/multi-phase-plan.md) before parent closure.

## Prepare one shared description offline

The [helper](../scripts/issue_handoff.py) reads three UTF-8 JSON files, writes
only the proposed issue body to stdout and exits nonzero on invalid or conflicting
input. It cannot assign, publish, lock an issue or certify redaction. Use private
scratch files outside the tracked worktree. Never feed it a local session log.
Review an expressly shareable summary first. Its limited checks catch some
common credentials and private paths.

For GitHub, set `issue` to `repos/OWNER/REPO/issues/NUMBER`, confirm it identifies
the intended child, and set `helper` to the script's absolute path. At pickup
save a base snapshot with authorized access:

```sh
gh api "$issue" --jq '{node_id,body}' > base.json
```

Keep the original snapshot while offline. Save the intended update separately
in `public.json`, taking the exact issue identity from that snapshot:

```json
{"node_id":"EXAMPLE_ID","public_summary":"### Latest handoff\nPR #94 · Mobile reconnect still duplicates messages. Check the second subscription."}
```

When connected, fetch fresh state, recheck ownership and prepare a candidate
in a fresh private directory. Keep earlier snapshots for conflict recovery.

```sh
gh api "$issue" --jq '{node_id,body}' > current.json &&
python3 "$helper" --base base.json --current current.json \
  --public-summary public.json > candidate.md
```

On failure discard the candidate. Reconcile changed handoffs explicitly. The
helper keeps edits outside the reserved marker pair and recognizes a retry after
a lost reply. Inspect the diff against the current body. Skip identical updates.
If a provider strips comments, use its dedicated handoff field or a single
maintained note instead. Other providers can supply the same snapshot shape
using a globally scoped stable ID for `node_id` and Markdown for `body`.

For an authorized write use a conditional update against the observed revision
where supported. A read followed by an unconditional body replacement can lose
a concurrent edit. For GitHub, only under coordinated exclusive editing, re-read
the issue immediately before using `gh issue edit NUMBER --repo OWNER/REPO
--body-file candidate.md`. If anything changed, regenerate and review. Without
safe coordination leave the update pending. Read the saved body back and
confirm the intended section and surrounding text before advancing the base.
After a timeout read back before retrying. Never append repeated status comments.
