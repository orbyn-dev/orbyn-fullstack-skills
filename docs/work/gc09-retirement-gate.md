# Require host approval before managed output retirement

The controller passes the GC-08 shadow report, current host and active runtime
revision to `workspace_retirement.retire`. At the time of the request, the
report must still show seven continuous days of observed comparisons, with its
last qualifying comparison at most one day old. Later idle measurements do
not refresh the window. An `Approval` binds the owner decision to that host, revision, report
digest and expiry. The controller supplies `verify_owner` to authenticate that
decision and a live `enabled()` switch to check host policy. Unapproved,
disabled or unverifiable hosts stay in shadow mode.

Use the existing workspace `output` directory as `lock_dir` so the gate shares
the legacy `.cleanup.lock`. Keep the GC-05 registry and receipt directory
outside the managed output root. An exclusive registry claim protects the
candidate against readers, writers and reservations. Supply the legacy
eligibility and usage checks for the exact directory, plus a
`retention_candidate(path)` callback that reads current warm and preview-pin
metadata as a GC-10 `RetentionCandidate` for the registered generation.
Missing or unverifiable retention metadata holds the candidate. The gate holds replaced
paths, links, mounted or shared entries, credentials and protected source or
evidence. Source worktrees use the existing worktree retirement workflow.

Windows uses the existing
[Recycle Bin safeguards](../../skills/orbyn-worktree/references/task-closeout.md#windows-retirement).
The adapter checks the registered identity, enable switch, approval, current
retention, legacy eligibility and usage again in the Shell's final move
callback. Approval expiries and warm deadlines are compared in UTC. The
adapter requires complete Shell and Bin proof
plus verified source absence. Keep POSIX hosts in shadow mode until an adapter
can provide equivalent safeguards and proof.

The controller keeps the claim receipt, which binds the managed root, candidate
generation and directory identity. On cancellation, a partial move or an
interruption, use `reconcile` with independent platform inspection for that
claim. The gate holds ambiguous outcomes. It records cancellation before
releasing a claim, and requires proof that the original directory is untouched.
A verified recycle retains the claim as a fence for the retired generation.
If a claim survives a crash before its receipt is written, hold it for operator
inspection. Physical free-space change is a separate signed measurement in
bytes. It may be zero, negative or unavailable.

Run `python -m unittest discover -s tests -p 'test_workspace_retirement.py' -v`.
The tests use an unapproved host and disposable recovery fixtures. For Windows
adapter checks with stubbed Shell effects, run
`python -m unittest discover -s tests -p 'test_worktree_retire_windows.py' -v`
with `ORBYN_TEST_RECYCLE=0`.
