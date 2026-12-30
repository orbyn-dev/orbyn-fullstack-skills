# Execution economy

Use these rules on a long task or an autonomous window. They keep effort proportional
to the work; they never lower a required gate, a human approval or the evidence bar.

When asked whether coordination changes helped, compare
[shipping measures](../../orbyn-plan/references/goal-scorecard.md#measure-shipping-and-coordination)
from existing evidence. Keep required reviews and checks even when they add time.

## Choose checks by impact

Choose [checks by impact](../../orbyn-ci-design/references/change-scope.md)
before running tests. Respect required checks and explicit exclusions.

- During iteration, run the smallest check that can expose the failure. For
  a PR, follow the full diff through direct and transitive consumers. Include
  affected journeys for UI changes and benchmarks for changed hot paths.
- Run the full regression suite before merging high-risk changes such as
  authorization or destructive migrations, or when impact cannot be bounded.
  Include risk-specific checks such as denied access or migration recovery.
  If evidence is unavailable, report the gap before recommending merge.
- Compare each stack layer with its immediate parent. After retargeting or
  changing a parent, reassess the combined candidate against its destination.
  A passing child check alone cannot establish integration.
- On the default branch run the full regression suite. Schedule expensive
  compatibility, endurance and end-to-end coverage overnight when appropriate.
  Bring affected checks forward whenever the PR depends on their results.

## Verify once at the head

Check the finished artifact against the task's completion criteria at the head that
will be delivered. Inspect the command, selected cases and result before reusing
a worker's evidence. A handoff alone does not justify repeating an expensive run.
Repeat when required (including independent verification), when the candidate,
inputs, environment or result changes, or when evidence is missing or incomplete.
For a PR, match the tested head and base (or exact integrated candidate),
command, selection, fixtures, dependencies and environment. A new base can
change behavior even when the feature branch is untouched. Recompute impact
and rerun affected checks after a retarget. Never transfer a required status
between heads or count skipped or empty runs as passing evidence.
During iteration, run affected checks and reserve broad optional runs for integration.
When verifying a busy worktree or offloading heavy checks while edits continue, follow
[isolated-snapshot 2-tier verification](../../orbyn-ci-design/references/pipeline-structure.md#make-it-fast).

## Review at boundaries

Review finished work where a decision is made: before the PR, after a fix round and
before merge. Do not review every tool call or work-in-progress save. The independent
review, the [approval policy](approval-policy.md) and human-only paths are unchanged;
the final [diff review](../../interrogate/references/diff-review.md) still covers every
file in the diff.

## Report decisions, not reasoning

State the decision and the evidence behind it; omit the chain of thought, tool
narration and alternatives that were dropped. Keep any decision record the workflow
requires. The [short-by-default rules](../../unslop/references/short-by-default.md)
and [delivery](lead-contract.md#deliver) own the reporting shape and evidence list.

## Start from the goal

Use the [task brief](task-record.md#task-brief) to size optional work. Skip or
combine playbook steps when no dependency, approval or required check needs them.

## Budget the context

Estimate the token budget before a long task. Save a [private checkpoint](checkpoints.md)
at meaningful transitions, even when the host gives no compaction warning.
Before the limit, update the
[task record](task-record.md) so another context can continue, and continue through a
[permitted handoff](lead-contract.md#delegate-on-any-host) rather than truncating the
deliverable or dropping a required check.

## Pace the run

Use the run's wall-clock budget to size the work. Near the limit, stop starting new
slices, finish or checkpoint the current one and report what remains. Completion is
the requested endpoint, not the last tool call.

## Source

Operating rules supplied as a screenshot on 2026-12-10; no author or licence stated.
Reviewed for ideas only, with no text imported.

## Check a prior result before skipping optional work

When considering an expensive rerun, compare a trusted runner's completed
record with independently measured current inputs. Run the
[proof helper](../scripts/proof_reuse.py) beside harness.py:

    python3 proof_reuse.py expected.json record.json

The expected object and the recorded inputs use the same shape. Example record:

```json
{
  "inputs": {
    "revision": "tree-37", "base": "tree-36", "selection": "search-focus-and-back",
    "dependencies": "lock-8", "toolchain": "runtime-4", "fixture": "seed-52",
    "platform": "linux-arm64", "provider": "simulated", "policy": "checks-3",
    "mode": "browser"
  },
  "status": "passed", "complete": true, "selected": 2,
  "passed": 2, "failed": 0, "skipped": 0
}
```

Use nonempty string IDs or digests for the actual candidate including patches,
base, exact command and case selection, dependencies, environment and policy.
Include additional dimensions such as browser version or worker count when
relevant. Omit secrets. Never substitute a placeholder for unknown facts.
Only exit 0 supports reuse for that exact optional claim. Otherwise rerun if
authorized or mark unverified. A different fixture, provider or selection
invalidates the result. The helper compares declarations, so inspect the
original evidence and its provenance first. Always keep required checks
(`--required` refuses reuse). No result grants authority to start a run.
