# Stacked pull requests

A stack is a chain of PRs in one repository: the bottom PR targets the trunk (usually
the default branch) and each PR above targets the branch below it, so every PR shows
only its own layer's diff. Use one when the next change depends on code that is not
merged yet; independent work goes in its own PR from the trunk instead
([build while waiting](../playbooks/build-while-waiting.md)).

## Design the layers

- Each layer builds and passes its checks independently against its immediate
  parent. Apply the [PR budget](../playbooks/opening-a-pr.md#keep-prs-small-and-open-drafts-early)
  to every layer. There is no default limit on stack depth or open PR count.
- Synthetic Rust example. Move a parser module and preserve its public exports.
  Next add a compatible parsing API, then migrate callers in buildable groups,
  then remove the old API. Change invalid-input behavior separately with its
  regression test and docs. Keep the mechanical move free of behavior changes.
- Stacks are linear. Two pieces that both depend on the same base but not on each
  other are two stacks, or one waits.
- Two PRs that edit the same line or table row of a shared file depend on each other
  even when their code does not. Stack the later one on the earlier, or let it wait.
  Opened side by side, they conflict, and whichever merges second undoes the other's
  wording.

## Map a sub-issue DAG to branches or stacks

When a plan uses GitHub native sub-issues with `blocked by` relationships
([GitHub tracking issues](../../orbyn-plan/references/github-subissues.md)),
match branch topology to the dependency DAG rather than forcing every slice into
one linear stack:

- **Independent sub-issues** (no open `blocked by` dependencies and no shared-file
  conflicts): cut each branch directly from the trunk (`main`) and run parallel PRs
  within host capacity. Unnecessary stacking causes cascading rebases,
  update-branch cycles, and repeated CI runs whenever a lower PR changes.
- **Dependent sub-issues** (`B` is `blocked by` unmerged `A`): wait for `A` to
  merge, or stack `B` on `A` only when `B` genuinely needs `A`'s unmerged code
  and follow the shared-file rules above.

## Choose the mechanism

1. **GitHub native stacks, when available.** GitHub links the PRs as a stack, shows a
   stack map, applies the trunk's required checks and branch rules to every layer,
   and retargets the remaining layers after a lower one merges; sync the local
   branches afterwards. All branches must be in the same repository. Use the
   `gh stack` extension when already installed; never install it implicitly.
   Commands, exit codes and recovery are in the pinned
   [gh-stack skill](upstream/gh-stack/SOURCE.md). Use non-interactive forms; never
   run `modify` or `switch`, which wait for keyboard input. Exit code 9 means stacks
   are not enabled for the repository: tell the person. Do not merge with
   `gh stack merge`: it cannot pin an expected head, and without a method flag it
   reuses the last-used one. Merge as described below.
2. **Plain Git otherwise.** Cut each branch from the one below and open each PR with
   the branch below as its base; name the base PR in the description, since there is
   no stack map. When the trunk moves, run `git rebase --update-refs <trunk>` from the
   top branch (Git 2.38 or later), then `git push --force-with-lease` each changed
   branch. `--update-refs` skips a branch checked out in another worktree: rebase
   that one in its own worktree, bottom-up.
3. **From a fork, neither works,** because a PR's base must be a branch in the
   upstream repository. Keep dependent layers local until their parent lands,
   then replay only the child's changes onto trunk and remeasure before opening.

## Authority

- Run `submit` only once every layer it would open has had its review; it opens a PR
  for every branch, and drafts still count as opened PRs. Opening a stack needs the
  same PR authority as opening one PR.
- **Native stacks: merging a layer merges every unmerged layer below it.** Check that
  authority covers every PR that would land. A request to merge one PR at a time does
  not authorize merging an upper PR together with its lower layers. Apply the
  [library's agent-requested PR rule](../playbooks/opening-a-pr.md#changes-an-agent-asked-for-this-skill-library-only)
  to each affected layer. Require human review, green checks on the current head
  and explicit human instruction in chat. Use a pinned merge without bypass.
- **Plain Git: merging an upper PR merges it into the branch below,** not the trunk;
  that is not delivery.
- Stack merges are asynchronous, and with a merge queue they queue: read back the
  merged state before reporting anything landed.
- `unstack` without `--local` removes the stack on GitHub too; it, and any rewrite of
  someone else's stack, needs that stack owner's agreement.

## Merge a native stack safely

Detect native stack metadata and resolve the actual lowest **open** downstack PR
before each action; its original numeric position may be stale after a merge.
Re-read its exact head, base, checks, reviews and repository rules. Apply the
[current-head CI and review gates](../playbooks/pr-iteration.md#dependent-stacks-and-current-context)
to each layer; do not use ordinary `gh pr merge` or the ordinary REST merge
endpoint as the native stack merge path.

Merge only that lowest open PR, through GitHub's async REST endpoint: `PUT
/repos/{owner}/{repo}/pulls/{number}/merge-async`, with `sha` pinned to its
verified head. The pin covers the targeted PR only; targeting an upper PR would land
the layers below it unpinned. Set `bypass_rules: false`, unless the
[owner bypass](../playbooks/opening-a-pr.md) applies to this exact PR (a review rule
on the user's own PR, never a failing or missing check). For a direct merge, specify the repository's intended
`merge_method` explicitly. Respect a configured merge queue: use its supported
default or queue action, never bypass it to force a direct merge. Recheck the
repository's rules and API support before sending.

A `200` means the PR was already merged or is already queued: read its state, do
not resend. A `202` supplies a pending result UUID; retrieve it with `GET
/repos/{owner}/{repo}/pulls/{number}/merge-async/{uuid}`. A `409` means a merge
request is already pending; its body carries that request's UUID and options. Check
its expected head and options before relying on it, and do not send a duplicate. A pending result is not a merge.
An `enqueued` final async result is also not a landing and will not later change to
`merged`. For every result claiming a merge, including after a queue completes,
independently read the PR's merged state, actual base, landing commit and tree.
Stop on a changed head, unexpected content or an
unverifiable pending operation and reassess before another effect. If a UUID expires
or returns `404`, reconcile current PR state once before any newly authorized retry.

GitHub references, observed 2026-11-14: [async merge](https://docs.github.com/en/rest/pulls/pulls#merge-a-pull-request-asynchronously),
[async result](https://docs.github.com/en/rest/pulls/pulls#get-the-result-of-an-asynchronous-merge),
[stack API](https://docs.github.com/en/rest/pulls/stacks), and
[merging stacked pull requests](https://docs.github.com/en/pull-requests/how-tos/merge-and-close-pull-requests/merging-stacked-pull-requests).

## Keep it current

- Native: wait for GitHub to retarget after a lower layer lands, then refresh source,
  ancestry and context; `gh stack sync` updates the local branches when the extension
  is installed. Native sync or rebase can rewrite branches and update a
  worktree: check authority and branch/worktree ownership first. If the CLI is
  missing, GitHub's **Rebase stack** web action is an option when authorized. Do
  not automatically use plain-Git update-branch or force-push on a native stack.
- Plain Git, after a lower layer was squash-merged: from the top branch,
  `git rebase --update-refs --onto <trunk> <old parent head SHA>` (the SHA recorded
  when the child was cut), push with `--force-with-lease`, then retarget the child
  PR's base to the trunk within your authority.
- After any parent update or retarget, remeasure each affected layer against
  its actual base. If ancestor changes reappear, stop and replay only the
  layer's commits before continuing. Never squash children into the parent
  to clear the queue.
- Either way, require fresh-head CI for every changed head, even when its tree is
  identical; earlier head results cannot gate the new head. Compare contents after
  a rewrite and seek review of unexpected changes. Equal trees do not preserve all
  review or other verdicts. Repeat affected checks ([dependent stacks](../playbooks/pr-iteration.md#dependent-stacks-and-current-context)).
  A fix that belongs to a lower layer goes on that layer.
- Stack branches may live in separate worktrees; never steal another worktree's
  checkout ([orbyn-worktree](../../orbyn-worktree/SKILL.md)).
- Resolve a conflict in a shared table or generated file from the base side: take
  the lower branch's version of the file, reapply only your own change, then run the
  file's own validator (its row counter, schema or generator check) and confirm the
  diff touches only your lines. Never replace a whole conflict hunk with your side; a
  hunk can hold rows that other PRs changed. Synthetic example: a status table has
  one row per method; a rebase conflicts on seven rows of which one is yours; taking
  your side of the hunk deletes six other rows, which the row counter catches
  (713 rows became 707).
- Edit very long lines with a script. A file reader can cut a line (for example at
  2,000 characters) and silently drop its end, such as a trailing status field. Read
  the exact bytes with `git show <ref>:<path>`, change the row in a script, and
  check the row still ends as it did.

## Review

Each layer gets its review before its PR opens, like any PR
([review before the PR](lead-contract.md#review-before-the-pr)); the reviewer reads
that layer's diff against the branch below, not against the trunk. Re-review a layer
whose contents changed in a rebase beyond a clean replay.
