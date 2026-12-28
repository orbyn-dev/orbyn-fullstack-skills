# Recover the active slice

For a long or transferred task, keep the existing [handoff](handoffs.md).
Use the [offline helper](../scripts/resume_check.py) for a Git checkout with
Python 3.11+ and a private record location outside the tree. The agent runs
this with the exact target root, using the workflow skill directory as cwd.

```sh
python3 scripts/resume_check.py capture --repo "$repo"
```

Copy the returned `checkout` into the handoff at the checkpoint. Retain the
branch and observations in the same private task directory, for example:

```json
{
  "task_id": "example/inbox#82", "branch": "fix/82-reconnect",
  "owner": "dev", "steering_generation": 2,
  "plan_revision": "plan/80-chat@c1ea45f", "issue": "example/inbox#82",
  "blockers": [], "pr": "example/inbox#94", "pr_state": "draft",
  "pr_head": "0123456789abcdef0123456789abcdef01234567"
}
```

Use one stable task ID, accountable owner and positive generation for the
current user instructions. Increment it on corrections. Use exact plan revisions,
scoped tracker IDs and all outstanding dependencies. Use `n/a` only for
inapplicable plan, issue or PR fields. An unavailable source is unknown.
Inspect all pages before recording an empty blocker list.

On pickup gather independent observations from the latest user direction,
plan, [assignment](issue-ownership.md), PR and current branch. Never copy the
saved file as the fresh input. Check completed or closed work separately.
Keep private snapshots outside version control.

```sh
python3 scripts/resume_check.py check --repo "$repo" --handoff "$handoff" \
  --saved "$saved" --current "$current"
```

The helper reads Git and compares supplied observations. It cannot establish
their freshness or grant permission. A match still requires current authority,
record status and applicable checks. On missing or changed evidence hold the
affected action, reconcile it and reopen only dependent acceptance claims.
For example, a new owner stops edits even if HEAD is unchanged. An advanced
draft can invalidate a test without invalidating an unrelated design decision.
Continue independent safe work.

Run on a stable trusted checkout. The digest covers Git-reported staged,
unstaged and nonignored untracked files, including link targets without following
them. Check ignored inputs, hidden index flags, nested repositories and external
artifacts separately. On a moving tree repeat capture after writers settle.
Without the helper or Git, compare the same facts manually against the actual
source version and changed inputs. A missing comparison remains unverified.
