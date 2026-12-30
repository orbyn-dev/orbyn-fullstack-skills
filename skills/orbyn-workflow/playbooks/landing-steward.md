# Landing steward

Use this when you own a queue rather than one PR: several open PRs, a backlog of
review, a merge queue, or a team adopting a new delivery gate. The steward is a
role, not a new authority. It routes, measures and reports; it does not approve,
merge, push or re-enable checks beyond the user's actual authority. The consuming
project's rules and the user's own instruction win; when a queue habit, metric or
gate below conflicts with them, follow the project.

For one PR's review, fixes or merge, use [PR iteration](pr-iteration.md) and
[opening a PR](opening-a-pr.md); this playbook owns the queue around them.

## Coordinate competing landings

When several changes can advance the same branch, agree on one active
coordinator for that host, destination repository and base branch. Keep builds,
review and independent fixes parallel. A lone PR with no competing writer
uses the ordinary merge procedure.

- Prefer the provider's protected merge queue for ordering. Let it integrate
  eligible entries without a second manual merge path. If coordinating by
  hand, use an existing exclusive claim and read it back, or have the team
  explicitly agree on one owner in its existing issue or plan. Identify the
  person or session even under a shared login. A local lock cannot exclude
  other machines. If ownership is disputed, pause conflicting writes only.
- Before each action, verify the owner's current mandate and the user's
  merge authorization for that change. Recheck the destination, base commit,
  exact head, dependencies, review requirements and required checks. Match
  evidence to the current candidate, including the integration revision when
  applicable. Pin the head in the merge request where supported. Use project
  protections to guard concurrent updates. If the target moves, reassess the
  diff and affected checks. Never push directly to the base or bypass a gate
  to settle a race.
- Land prerequisites before dependents. Let an independent ready item pass
  a blocked one where policy allows. With a manual queue, confirm each result
  before the next conflicting action. On timeout or takeover, read the current
  PR, queue entry, base history and merge result before retrying. An accepted
  enqueue is pending. If the result is unknown, hold the affected action.
- At transfer, confirm the previous writer has stopped or lost its write
  claim under the project's rules. Hand over pending entries, pinned revisions
  and the next unresolved action. The successor verifies ownership and live
  state before acting. Neither silence nor a stale timestamp proves release.

For example, B depends on A and C is independent. A times out on enqueue.
The next coordinator finds A in the queue and leaves it there. C can enter
the same queue if authorized. After A lands, compare B with the actual new
base, refresh any stale checks and confirm review still applies before B goes in.

## The job, in task order

**1. Inventory the queue.** Take one current snapshot with the provider's own
fields. On GitHub:

```sh
gh pr list --state open --limit 100 \
  --json number,title,author,isDraft,createdAt,updatedAt,reviewDecision,reviewRequests,mergeStateStatus,mergeable,headRefOid,baseRefName,statusCheckRollup,labels
```

For each PR record: author, draft or ready, age since it became ready (not since
it opened), current head, review state, required checks at that head, conflicts
and merge state. Take ready-for-review from the PR timeline when the provider
exposes it (`gh api repos/{owner}/{repo}/issues/<n>/timeline` on GitHub); when it
does not, measure from opening and label the age "since opened", not "since
ready". When the list returns exactly the limit, or a field is missing, read the
individual PRs with `gh pr view <n> --json ...` and say the snapshot was partial.
Write the snapshot time. Re-read once after acting; never turn the inventory into
a poll loop or a second watcher.

**2. Classify each blocked PR into one owner.** Use one of: author action,
reviewer action, CI or infrastructure, base or conflict, pending human decision,
stale or abandoned. Name the exact next action, its owner (a person, or a role
with a name behind it) and what unblocks it. "Waiting" is not an owner. A PR with
green checks and no reviewer is reviewer action, not author action. A PR with no
named owner is the steward's first fix.

**3. Keep the queue reviewable.** Apply the [PR budget](opening-a-pr.md#keep-prs-small-and-open-drafts-early)
to each layer. Schedule independent work and dependencies under
[build while waiting](build-while-waiting.md#stack-only-what-depends-on-n).
When capacity runs out, queue the remaining slices separately.

**4. Protect review latency.** Track the time from ready-for-review to the first
substantive review, and from approval to landing. A substantive review examined
the diff and left an actionable verdict or approval; a bot summary, an author
comment or an approval on a draft does not count. Use the project's stated review
window; if it has none, agree one with the owner before quoting it. When a PR
waits past it, route it to a named reviewer or take the decision to the person who
owns the area. A repeated ping to the same channel is not routing. Drafts are not
waiting on review; leave them out of the review-latency population.

**5. Watch the merge queue.** A queued or auto-merge PR is pending, not landed.
Read back the terminal merged state, the landing base and the merge commit. A
failed queue entry returns to its author with the actual failure: the job, test
or base that failed. Do not re-enqueue or re-run it blindly; name the cause first.
Check that the queue tested the entry's actual candidate, not an older head.

**6. Close the loop.** For landed and abandoned work, hand off to the single
closeout method in [task closeout](../../orbyn-worktree/references/task-closeout.md).
Do not keep a second registry beside it. The queue snapshot, metric window and
gate observations are evidence inputs to that closeout, not a parallel tracker.

## Delivery-flow metrics

Write down the window (dates), the population (which PRs, repositories or teams)
and the missing data before quoting a number. Use the project's own baseline and
compare like with like; do not import a benchmark or invent a target. Report a
median and range for skewed times. Metrics judge the flow, not individuals; never
rank people by them.

| Metric | Definition | Source | Honest denominator |
| --- | --- | --- | --- |
| Lead time | First commit on the change to terminal landing | Branch commit list plus the provider's merge timestamp | Changes that landed in the window; state whether the clock starts at first commit or first push |
| Review wait | Ready-for-review to first substantive review | Provider ready-for-review and review-submitted events; with no ready event, the metric is unavailable, not zero, rather than measured from opening | PRs that became ready in the window; report PRs that never got a substantive review separately, not as zero |
| Queue time | Approval to terminal landing | Approval event plus merge timestamp, or the provider's queue enter/exit events | PRs that required approval and landed in the window; a PR merged without a separate approval is excluded, not counted as zero |
| Batch size | PRs, files and changed lines per landing | Merge metadata and the landed diff (`changedFiles`, `additions`, `deletions`) | Landings in the window; report how many PRs each landing contains, and keep generated or lockfile-only churn separate |
| Revert and incident rate | Landed changes later reverted or traced to an incident | Revert commits, incident records and the project's follow-up window | Landings old enough to have had that window; recent landings are not yet observable, never clean |
| Stale share | Open PRs past the project's window with no owner action | The queue snapshot plus the last author or reviewer action and current owner | Open PRs at the snapshot; report ready PRs and drafts separately, because a draft is not waiting on review |

Keep the raw snapshot so someone can recheck the numbers. When review events or
incident records are absent, report the metric as unknown rather than filling in a
zero. Before acting on a number, name the limiter: a review wait may be a reviewer
shortage, a batch that is too large, or a queue that serializes everything.

## Adopt a new gate in stages

A new gate or policy moves through four steps. Each step has a named owner, a
stated window, a backtest and an explicit return condition. Never make a gate
blocking and add a new approval rule in the same step; sequence them and measure
each separately.

1. **Observe.** Record only: post nothing, block nothing. Run the check on live
   and past changes and write what it would have said. Window: enough changes to
   see the real failure modes, stated as a count or a time box. Return to no gate,
   or rewrite the check, when the would-be results do not reproduce.
2. **Advise.** Report the would-be failure to the author or reviewer without
   blocking. Track accepted advice, false positives and anything a reviewer caught
   that the gate missed. Return to observe when false positives exceed the agreed
   budget or the advice is ignored because nobody trusts it.
3. **Block.** Make it a required check for exactly the paths and scopes it owns,
   following [check selection](../../orbyn-ci-design/references/change-scope.md).
   Keep the advisory report running so a rejection stays explainable. Return to
   advise, by removing the required flag, when false positives exceed the budget
   in the window.
4. **Retire.** When a test, formatter or other gate now covers the rule, remove
   this one and record the replacement and its owner. Restore the blocked step
   when the replacement does not hold.

Backtest before each step on changes that already landed, including at least one
safe change the gate would wrongly block. A gate that has not produced a false
positive in the sample has not been tested; find the nearest safe change and check
the result by hand. Use the [evaluation method](../../orbyn-skill-creator/references/evaluations.md)
for the sample and record the revision set. Test the blocking step on that same
sample before it becomes required.

## Bulk backlog triage (issues and stale PRs)

When the owner asks to clear a large backlog of open issues and PRs, check every
open item against live `main`, recent commits and previously closed items. Stay
within the resolved harness `max_children`, watch host RAM and CPU, and batch
metadata reads via GraphQL (with REST fallback per
[GitHub rate limits](pr-iteration.md#establish-the-ci-gate)) rather than
hammering per-item calls.

- **7-day maintainer-touch guard:** leave alone any PR or issue a maintainer
  commented on, reviewed, edited or pushed to in the last 7 days.
- **Classify and stop before closing:** group candidates clearly into
  `already fixed`, `duplicate`, `stale/obsolete`, `out of scope` or `too minor`
  relative to current goals, and stop before closing anything. Present a preview
  report showing totals by bucket, up to 20 representative examples—explicitly
  including the **least-confident** calls—and **3 sample closing comments**.
- **Recheck and close only after explicit owner approval:** right before closing
  each approved item, recheck its live activity and skip any item with fresh
  activity. Leave a concise reason using the
  [authorized comment format](pr-iteration.md#format-authorized-pr-comments),
  noting it was an automated triage pass that can be reopened if mistaken.
- **Ranked remaining shortlist:** finish with a ranked shortlist of the top
  remaining open items the maintainer should look at first.

## Worked failure: the PR nobody owned

A PR is green and ready, then sits for four days. The author thinks CI is the
gate; the area reviewers think someone else took it; the queue has no owner for
it. The steward's snapshot shows an empty `reviewDecision`, no `reviewRequests`,
a current head and an age since ready of four days. The classification is reviewer
action with no named owner, not author action: the head is current and every
required check passed.

The steward assigns the reviewer named by the project's review rules or area
roster, records the review wait from ready to that assignment, and reports the
missing owner. The durable fix is a named reviewer rota for the next window, not
another reminder to the same channel. After the assignment the review starts, and
the next snapshot measures the wait again.

## Limits

- The steward routes and measures. It cannot invent merge authority, approve its
  own work, force a queue, or change a required check or branch rule without the
  owner of that control.
- A green queue is not proof that the landed change works. Landing state,
  deployment and production behavior are separate claims; read back each one.
- Do not turn a metric into a target without checking what the target changes. A
  review-wait target invites rubber-stamping; a batch-size target can split one
  coherent change into fragments no reviewer can judge. Re-measure the outcome
  after any target.
- A single snapshot is an observation, not a trend. Say how many PRs, days and
  events a claim covers.
- A bot or agent review never fills a human approval slot; the project's rules
  decide what an approval covers and who may merge.

Reviewed inspiration, observed 2026-12-10: [Our PRs doubled every 45 days](https://claude.dev/blog/our-prs-doubled-every-45-days/). Independently authored; no source text imported.
