# Claim and transfer tracked work

Apply this to an existing tracked implementation or takeover. Reading a ticket,
preparing a plan and reviewing a PR don't require assignment. Routine untracked
work needs no ticket. Use the project's existing tracker and ownership rules.

## Choose ready work

For backlog triage, take a bounded snapshot of eligible work in the requested
scope. Use the owner's priority order, then existing queue order for ties.
Report incomplete coverage or unresolved priorities. Never replace an explicit
assignment with an easier item. A planning request ends with a recommendation.

Check each task against the latest plan, active branches and ownership record.
Require clear acceptance criteria, satisfied prerequisites and no competing
writer. An old claim stays held until released. Treat an ambiguous shared
account or stale snapshot as unknown. Show the first ready choice, blocked
dependencies and the next question for their owner. Escalate cycles for a
decision on sequencing. Keep unrelated ready work available.

For repeatable triage, optionally pipe an ordered list into
[ready_work.py](../scripts/ready_work.py) from the library root. Use unique
project-qualified IDs across projects. Include completed prerequisites as
evidence. Mark a prerequisite done only when verified. Map an unresolved
external gate or incomplete acceptance criteria to blocked. For missing data
use unknown state or claim, or null dependencies. An empty list means the
dependencies were checked and none remain.

```sh
python3 skills/orbyn-workflow/scripts/ready_work.py <<'JSON'
[
  {"id":"A","state":"open","claim":"free","needs":["B"]},
  {"id":"B","state":"open","claim":"held","needs":[]},
  {"id":"C","state":"open","claim":"free","needs":[]}
]
JSON
```

C is the candidate. A waits for B, whose owner retains it. The offline helper
reports reasons and one cycle if present. A null candidate means nothing is
ready in this sample. It cannot reserve work or validate freshness. Before
editing, recheck the live record and follow the claim procedure below. If a
peer claimed C meanwhile, stop and refresh the selection.

## Start or resume

1. Match the tracker, project and issue ID to the target checkout. Read the
   parent, plan, latest handoff and all prerequisites. Check existing branches,
   open and merged PRs, other active sessions and the last verified revision.
   Confirm the work remains necessary. Pick a ready child, leaving unrelated
   children available. Parent coordination and child implementation are separate.
2. Before editing, claim an available child as the authenticated engineer when
   authorized. Prefer a conditional assignment if supported. Read back the
   current owner, open state and dependencies. For an existing assignment to
   yourself, verify who is actually working before resuming. A shared account
   cannot distinguish sessions. Record the current worker, scope and branch in
   the [task record](task-record.md) and agree disjoint boundaries or use the
   project's exclusive claim mechanism before parallel work.
3. Stop dependent edits on a foreign owner, ambiguous claim, blocker, missing
   access or unknown state. Keep investigation local. Never infer abandonment
   from age. Reconcile changed ownership before pushing or updating the tracker.
   Offline, record a pending claim locally and recheck on reconnect. Where the
   project itself is local-only, use its shared ownership record instead.

## GitHub example

Run [issue_claim.py](../scripts/issue_claim.py) from this skill for GitHub.com
with authenticated GitHub CLI access. The first command reads only. Use the
second only when the user has authorized assignment to the named engineer and
you have checked project-specific prerequisites and existing work.

```sh
python3 scripts/issue_claim.py example/project 42
python3 scripts/issue_claim.py example/project 42 --claim-as dev-example
```

The helper checks native blockers across pages. Verify any other dependencies
and visibility separately. It only adds the signed-in account. Assignment is
not an atomic lock. If two people claim at once, a write can leave both
assigned. After a timeout, conflicting readback or lost response, inspect the
live issue before retrying. Coordinate ownership and preserve other assignees.
An unassigned result is only a snapshot.

## Pause or transfer

A short pause keeps the assignment. Before releasing, publish the authorized
handoff and verify the next engineer can reach the plan, branch, PR, evidence,
blockers and next action. Keep private recovery details local. If publishing
fails, retain ownership and record the gap. With release authority, remove
only your own assignment and verify the result. A successor reads the handoff,
claims the issue, verifies the actual revision and continues. Record a merged
PR separately from integrated verification or release.
