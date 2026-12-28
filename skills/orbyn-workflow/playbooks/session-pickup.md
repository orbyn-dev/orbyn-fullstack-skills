# Resume existing work

After compaction, transfer or an unexplained mismatch, recover the current
contract **before the next consequential action**, even without a host event.
Check the latest user corrections, deadline, active plan section and remaining
acceptance criteria against the [recovery preflight](../references/resume-check.md).
Reconcile pending writes by reading their destination before any retry.
A summary helps locate the evidence and grants no permission.

Read the current handoff, request and actual git/process state. Recover the next unfinished step and preserve file ownership. Reuse valid evidence. Do not restart the project, clone old plans uncritically or create a new chat to resume the current task.

Use the parent [workflow](../SKILL.md) and repository scope. For a moved checkout,
stale session cwd or changed/failed runtime, apply setup's conditional
[continuation readiness](../../orbyn-setup/references/setup-method.md#resume-after-a-workspace-or-runtime-change).
Verify the next command's supported installed runner and distinguish actual
checkout from saved host binding; explicit workdir success is not a rebind.
Current matching readiness/check evidence remains reusable.

Use the [task record](../references/task-record.md) when existing notes do not
identify the candidate, checked behavior and next step. Reconcile the record with
current files before reusing it; avoid a second tracker for the same work.
For a substantive continuation, its [versioned form](../references/handoffs.md)
can be checked against the current revision and retained dirty snapshot. Resolve
changed ownership, user steering and failed/unrun checks before continuing.
Check the original deadline and [run history](../references/handoffs.md#long-or-redirected-runs)
before dispatch. An expired window calls for a progress report. A context switch
does not restart the clock or revalidate stale evidence.

For an autonomous program, reconcile every active unit, already-landed PR, dirty patch, remote head and owned process before selecting the next unfinished item under [autonomous delivery](autonomous-run.md). A prior summary cannot overwrite newer source or reopen a frozen no-merge handoff.

Use the worktree owner's [reuse/replacement decision](../../orbyn-worktree/SKILL.md#reuse-before-cloning-or-replacing)
before making another checkout. Verify the existing task/PR branch and correct
base/dependency, including later local work; stale cwd is not a missing clone.
Reconcile its [closeout hold](../../orbyn-worktree/references/task-closeout.md)
in the same record instead of restarting completed or frozen work.

## Check drop vs. continue, then summarize

Before picking up an older branch or PR, fetch `origin` and inspect both the live
base branch and teammates' open or merged PRs. Confirm whether the problem still
reproduces, was already resolved or superseded, or whether another contributor's PR
is already closer to landing. Recommend **drop** only with concrete evidence—never
close PRs or issues or post on someone else's PR without explicit permission. Stop
background processes launched by the prior task strictly via their recorded handle
(task ID, verified PID plus command line, or named resource), never by port or broad
process name.

When continuing, open with a scannable four-bullet plain-English recap (readable in
under 15 seconds):

- **What this is:** one sentence describing the goal.
- **Where it stands:** PR or issue link, branch/rebase status and live CI or review state.
- **What remains:** one to three concrete blockers or remaining tasks.
- **Next step:** one recommended action first.
