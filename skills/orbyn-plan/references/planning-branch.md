# One planning branch per initiative

Use this for multi-PR delivery, migrations, shared work or a handoff that must
survive a session. Keep a small fix in its issue or PR. Honor the project's
existing location, branch rules, work mode and publication scope. A request for
an in-chat proposal stops in chat. In simple mode, use the existing approved
local record until a separate checkout is permitted. Never switch a dirty tree.

## Choose the identity and checkout

1. Look up the existing parent, plan and related branches before creating
   anything. Use `plan/<parent-id>-<slug>`, for example `plan/42-inbox`. Without
   a tracker, use a stable local key such as `plan/work7-inbox`. Record a later
   issue as an alias so existing links survive. Respect a provider's canonical
   key in the document even when the branch needs lowercase.
2. Follow [worktree ownership](../../orbyn-worktree/SKILL.md) and cleanup rules.
   Confirm the repository, approved sibling path, owner, source and base. When
   authorized, fetch the default branch and check the remote for an existing
   plan. Mark offline snapshots provisional. Reconcile with the remote before
   first publication.
3. Use the [local helper](../scripts/plan_branch.py) from this skill's directory
   for the default layout. Choose **one** command. Substitute approved paths
   and a verified base. The remote example uses a previously fetched ref.

```sh
python3 scripts/plan_branch.py 42-inbox --repo "$repo" --tree "$tree" --base origin/main
python3 scripts/plan_branch.py 42-inbox --repo "$repo" --tree "$tree" --local
python3 scripts/plan_branch.py 42-inbox --repo "$repo" --tree "$tree" --remote origin
```

Initialization creates an uncommitted `docs/work/42-inbox/plan.md`. Recovery
checks out existing contents unchanged. If a checkout already exists, inspect
it and resume only after confirming ownership. On any error inspect partial
state before retrying. The helper never fetches, commits or publishes. Recheck
instructions, branch, revision, diff and status in the selected tree.

## Connect the records

Keep one authoritative plan. Reuse its sections for decisions and architecture
until a separate document earns its place. Add a stable heading per deliverable,
for example `## Inbox list`, and link its actual tracker item and relative
`handoffs/43-inbox-list.md` once present. Include prerequisites, accountable
owner, acceptance, rollback, PR and evidence links. Record integrated checks
separately from individual PR checks. Confirm current ownership in the tracker.

When authorized, publish only reviewed documentation and verify access as a
reader. Keep private recovery details and raw media outside Git. Use the
provider's file link to the live branch, including the section anchor. Each
[GitHub tracking issue](github-subissues.md) or equivalent should stand alone:

| Record | Information to include |
| --- | --- |
| Parent | Goal, completion criteria, branch, plan link and linked slices |
| Child | Parent, direct plan section, scope, acceptance, blockers, assignee, implementation branch, PR, latest handoff summary and link |
| Handoff | Child link, tested revision, evidence, remaining work and next action |

Verify both directions after publication. With no remote authority, keep
pending links in the local record. For providers without sub-issues, use
linked tasks and explicit prerequisite IDs.

## Update and finish

Keep implementation PRs independent of planning commits. Use the default
branch as their base except for genuine [stack dependencies](../../orbyn-workflow/references/pr-stacks.md).
Never merge the planning branch into production. Route durable product docs
through a separate reviewed change. Classify CI by the actual diff.

When a dependency crosses teams, name the decision owner and
[resolve the shared question](../../orbyn-workflow/references/issue-handoff.md#resolve-a-shared-question)
through the shortest authorized route. Link the outcome from affected issues.

Serialize writes to a shared planning ref. Give each contributor a separate
handoff file and coordinate edits to shared sections. Check the latest tip
before publishing, use a normal fast-forward push and reconcile concurrent
changes on rejection. Preserve both versions of conflicts for owner review.
Never force-push or assume a stale assignee has yielded ownership.

At completion, verify integrated results, record any release limits and freeze
the final plan revision. Retain a reachable ref under project policy. Replace
live links with verified commit permalinks in affected issues before retiring
any working copy. Keep the planning branch while anything depends on it. Ref
removal requires separate authority and a verified durable replacement.
