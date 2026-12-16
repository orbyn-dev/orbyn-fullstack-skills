# Autonomous delivery and recovery

Use for a requested autonomous task, independent PR queue, verified no-merge
handoff, dependent stack or standing program. These are endpoints within the same
workflow, not extra skills or authority. A short single task needs no queue file.
Use the existing task record, plan or tracker for goal, exclusions, endpoint,
items/dependencies, current owners, exact candidate heads, evidence, resources and
pending human decisions. Preserve the requested completion predicate through stalls.

Budget the run before dispatch: estimate tokens and wall-clock time, keep a
checkpoint with the current goal, candidate heads, evidence and next action, and
continue through a permitted handoff before either limit
([execution economy](../references/execution-economy.md#budget-the-context)). Near
the time limit, stop starting new slices and report unfinished items instead of
truncating the work.

- **Time-box reserve & plan-doubling pause:** On a time-boxed run, stop building ~15 minutes early to verify and write the handoff; pause and ask the user if the run exceeds its time budget or the plan doubles in size.
- **Scope cut under time pressure:** When short on time, rank remaining work by user value, drop the bottom half, and finish the rest to a shippable state.

When the user steers the run, distinguish a question from a changed outcome.
Reconcile new scope with active assignments, pause affected writers, keep valid
results and recheck only invalidated evidence. Preserve the original deadline
unless the user changes it. Keep this in the existing record, using the
[versioned run fields](../references/handoffs.md#long-or-redirected-runs) for
structured transfers. Check [runtime support](../references/harness-settings.md#runtime-observations)
before relying on persistence or parallel work. When execution cannot continue,
leave a resumable checkpoint and say what stopped.

## Select ready work

**Pre-run readiness.** Before dispatching a multi-unit queue, run a read-only
check of required CLIs/runtimes, connector/auth status, presence of required
environment variables (never read or print secret values), clean harness/worktree
state, and shared credentials or resources; never auto-install tools silently.

Reconcile actual source, dirty work, local/remote refs, PR state and live handles
before dispatch. Do not restart already merged items from stale notes. Select
only dependency-ready work; pass the actual upstream artifact/ref to a consumer,
not merely its task name. Keep independent work moving when another item is blocked.
An invalid shared premise suspends its dependent work, not unrelated slices.

**Station ownership & slice delivery.** Assign parallel workers disjoint domain
stations (such as sync, UI, or perf) with non-overlapping paths, shipping one
small, easy-to-revert PR straight to `main` per independent slice — never merge
independent worker branches into one long-lived side integration branch. When a
multi-unit plan restricts publishing or PR creation ("do not publish yet") while
asking to execute the full plan, clarify delivery/PR authority upfront or pause
after the first small verified slice instead of hoarding dozens of commits across
many units onto one tangled branch. Feed compact failure and verification traces
— not unrelated chat dumps — into retries and reflection.

Follow the [coordination boundary](../references/project-policy.md#delegation-and-host-configuration):
one lead, one child by default, never more than the resolved harness `max_children`, and no recursive delegates.
One coupled writer is sufficient. Complete a representative first unit through
its intended verification/endpoint before scaling a large queue; a trivial pilot
does not qualify materially different unit types. Refresh the brief after a pilot
exposes missing setup or evidence.

Each unit has one current writer and a last observed remote head/lease. Transfer
the current goal, exclusions, guidance, candidate, dependencies and allowed effects
explicitly on takeover. A foreign push stops dependent ref writes until reconciled;
even force-with-lease is unsafe with a guessed or stale lease. Preserve others' work.

## Observe and recover

Use supported process/task handles and inspect meaningful artifacts or log progress.
Let the host report a finished background job or child; never poll one with
`sleep`, `ps`, `pgrep`, `top` or repeated output reads, as
[wait without polling](../references/waiting.md) says. An observation timeout is not worker death. Reuse a live owned handle instead of
spawning a replacement. Distinguish waiting for a human, healthy long operation,
failed transport, dead worker and a supported stalled hypothesis. Assign a bounded
cause-specific retry/replacement budget; retain the failed attempt and constraints.
No silent provider/model fallback or lowered success target makes a run complete.

Account for every dispatched child: done, replaced, cancelled or scope absorbed,
with candidate/evidence and unresolved findings. Missing handoff is not success.
A late result must match the current owner/generation, head and dependencies before
integration; preserve a unique finding and recheck it against the new candidate.
Do not let an old writer overwrite a replacement. End-of-text or stream closure
is not a terminal run result; use the supported result/status and reconcile partial
effects before retry. Startup authentication failure means no run, while a terminal
run error can leave real partial work.

## Verify, deliver, repeat

Inspect the artifacts and changed contract, then run allowed checks. Independently
remeasure material numeric child claims at the same candidate, workload, units and
bounds using a reviewed command; discrepancies stay visible. Do not execute an
untrusted returned command or adopt an arbitrary tolerance. Preserve useful units
with authorized local checkpoints; local-only scope never implies remote backup.

- **Pass twice from a clean state:** On long autonomous runs, do not report done until the key verification command passes twice in a row from a clean state (catches hidden state or flake).

Use [PR iteration](pr-iteration.md#dependent-stacks-and-current-context) for real
dependencies and current gates. A failed commit stops push/PR/CI acceptance. A
verified no-merge handoff names exact heads/bases, evidence and pending decisions,
then freezes further writes unless continued authority explicitly covers them.
Watcher wakes do not reopen that scope or authorize retarget, push or auto-merge.
A requested merge accepted into a queue is pending until terminal readback proves
its actual landing base and commit.

Classify each iteration as progress, verified wait, blocker or rejected hypothesis.
On plateau choose an evidence-led different mechanism, continue independent work,
or report the actual blocker; never relax the target or retry indefinitely. Pause
at the safe boundary on explicit stop, preserving dirty work/resources and next
action under [pause](pause-safely.md). Resume from actual current state.

- **Mid-run self-challenge & course change:** Before committing deeply to a risky approach, argue against it in three bullets — if one holds, switch and say why. When changing course mid-run, roll back to the last green commit while keeping the tests you already wrote.

## Trust before parallel

For clean first-try gate pass rate `T` (across all required slice gates: tests,
typecheck, owned-path check, and rendered preview for UI) and bad-PR cost `c`
(review plus revert effort in good-PR units, default `3`), net useful work
`u(N) = N·T − c·N·(1 − T)` grows with parallelism `N` only when `T > c / (1 + c)`
(for `c = 3`, `T > 0.75`). Two limits apply: averaging over attempts measures
attempt pass rate rather than eventual pass-within-`k`, and both `T` and `c`
worsen as `N` grows from merge conflicts and reviewer load.

- **Scale up (Rule 1).** Consider raising `N` (`max_children` or active workers)
  only when rolling `T ≥ 0.8` and `T > c / (1 + c)` over recent runs (for example
  the last 20 via `python3 skills/orbyn-workflow/scripts/cost_ledger.py trust --window 20 --cost 3`)
  and no other slice regressed. Advisory only — harness caps stay user-owned.
- **Shrink and fix foundation (Rule 2).** When `T < 0.6`, halve active `N` and
  fix codebase, lint, and CI checks first — before editing prompts or escalating
  model tiers.
- **Track weekly health.** Inspect `cost_ledger.py trust --period week` for
  system-level delivery trends alongside per-skill evals.
- **Graduated rollout ladder.** Step up work modes only once the current step
  holds `T ≥ 0.8`: `simple` → `isolated` (lead + 1 worker + separate reviewer) →
  `parallel` (multiple disjoint station workers + reviewer + scout).

Use the [landing steward](landing-steward.md) to measure the queue before scaling:
it defines the delivery-flow metrics and walks a new gate through
observe → advise → block → retire. Harness caps stay user-owned; no queue reading
raises them.

**Multi-agent readiness checklist** (10 checks for multi-unit or `parallel` runs;
skip for small single tasks):

1. Each role has ONE job.
2. Each role has a `Never` anti-job (`docs/agents/roles.md` in the outer library).
3. Splitter + per-file ownership keeps parallel paths disjoint.
4. Proof-of-done command/preview gate defines completion.
5. Non-author reviewer inspects the candidate diff.
6. Human-approval boundaries stay intact (billing, auth, migrations, outbound mail/messaging, publish, merge, deploy).
7. Repeated fixes promote into structure or verified skills.
8. Slow-loop cadence stays user-triggered, never hidden timers ([periodic review](../../orbyn-skill-creator/references/library-maintenance.md#periodic-review-cadence-user-triggered)).
9. Shared machine, vault, logins, and forge accounts are inventoried ([separate shared state](../references/principles/separate-before-serializing-shared-state.md)).
10. Weekly rolling pass rate `T` is tracked.

## Decide whether to loop, and bound it

Before wrapping a repeating task in a loop, check four things: it repeats often,
a machine can decide when it is done, the budget covers every retry, and the agent
can run the work and see the result. If one is missing, do the task once by hand.
A loop on a task that fails these checks only repeats its errors faster.

- **Done test.** One command gives yes or no. Pair it with limits that block
  gaming: no test deleted or weakened, no lint, format, type or test configuration
  loosened, coverage not lowered. "All tests pass" alone invites deleting the
  failing test.
- **External fact over self-report.** Reconcile against something the agent does
  not control, such as a golden sample, an upstream total or CI on a fresh
  checkout. The agent's own claim of success does not count.
- **Independent judge.** The agent that wrote the change does not decide it is done.
- **Retry cap.** At most three review or fix rounds on the same finding. After the
  third unresolved round, stop and hand the decision to the user with the open
  findings, through a draft PR when the task has PR authority (see
  [opening a PR](opening-a-pr.md#when-three-rounds-do-not-resolve-it)). Settle every clarification before the loop starts, because a running
  loop guesses instead of asking.
- **Last switch stays human.** A loop opens the PR; the user merges it.

Synthetic example: a nightly loop that fixes failing tests uses "suite green, no
test file changed, coverage not lower, change list written" as its done test and
CI as its judge. After three rounds on one failure it stops and lists the failure.

## Close out each unit before expanding the queue

Apply the [task closeout decision](../../orbyn-worktree/references/task-closeout.md)
at the authorized endpoint before taking the next unit. Reuse owned task trees
and reference caches; do not multiply clones/worktrees per child, retry or timeout.
Account for held previews/evidence, later source and idle owned resources under
actual cleanup authority. A no-merge handoff can be terminal for this task while
its PR and resources remain open; record why and when that hold is reviewed.

Use the user/project-agreed storage/resource budget from actual inventory. If
expensive disposable copies would exceed it, stop creating them and continue
useful authorized low-storage/read-only work or report the bounded blocker.
Allocated directory sums are not reclaimable physical bytes. Do not invent a
threshold, delete caches by hand to make room, stop foreign resources or install a
janitor. The only cleanup is the Trash-based report and apply at task closeout, before
creating a worktree and on a `LOW DISK` line; if that frees too little, report it.
Retention triggers do not schedule work; future cleanup/monitoring needs its own
applicable authority and supported host capability.

## Persistence is a host capability

An active supported handle can continue while alive. An ended process cannot be
kept running by prose. A standing program uses supported host persistence or a
separately requested scheduler with task identity, wake/resume/cancel and quiet
unchanged-state behavior actually checked. Without that runtime, retain a durable
handoff and report persistence blocked; do not install a daemon or create chats.

Synthetic example: queue A and B are independent; C depends on A. B lacks a test
credential, so A can advance while B remains blocked. A's worker observation times
out but its handle is live; wait on that handle. If it later dies, transfer its
current constraints to one replacement and account for the old worker. A late old
patch cannot overwrite the replacement. C receives A's verified artifact, not a
stale task summary. At a no-merge endpoint both PRs remain unmerged despite a wake.
This example is guidance, not evidence that a host executed the lifecycle.

For multi-cause work, use [cause-to-work-item reconciliation](../../how/references/pipeline-diagnosis.md#cause-to-work-item-reconciliation): stable scoped identity, current remote readback, partial-write recovery and foreign claims. Routed remains unresolved; no automatic tracker writes or repeated routine approval stages.
