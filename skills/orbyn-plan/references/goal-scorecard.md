# Project goal scorecard

Use this when a team needs to track success across decisions or releases.
For one task with a clear acceptance check, use that check directly.

## Agree on what counts

Find the project's existing plan, decision record or metrics dashboard. Link to
one canonical scorecard from relevant plans and handoffs. When authorized, update
it there. Otherwise return a draft. Keep project values and private evidence out
of shared skills. On resume, check the current revision and approval status.

1. Name the user outcome and one primary measure for the project. For each
   relevant subsystem, choose a measure the team can influence and explain how
   it might affect that outcome. If no useful measure exists, record the gap.
   A local improvement alone cannot establish project impact.
2. For each row record an owner, metric definition (unit, direction, denominator,
   exclusions), cohort or workload, baseline with date and revision, target and
   deadline, plus a guardrail that must hold. Distinguish proposals from targets
   approved by the decision owner. Cite the approval before treating a target
   as binding. Never invent numbers or lower a target to turn a miss into a pass.
3. Give the exact command or saved query, input revision, environment and window
   needed to repeat each measurement. Use authorized data only. Run the baseline
   when in scope. Report unknown for missing access, empty samples or invalid
   inputs, with the next measurement and owner. Preserve old results as stale
   if definitions, workload or collection change. Rebaseline before comparing.

## Use the result

When a decision depends on a measure, rerun only affected rows and guardrails
on comparable inputs. Retain required checks. Record the candidate revision,
observation date, sample size, evidence link, delta and remaining gap. Flag
regressions even if the primary target passes. If results are noisy or too early,
state what remains uncertain and when to revisit. Stop when the decision is
supported or the agreed budget runs out. This adds no recurring CI job.

## Measure shipping and coordination

Use this comparison for a process decision. A routine task needs no extra
report. Use approved team aggregates from existing records. Keep message
contents and individual identities out. Never rank contributors, set activity
quotas or add tracking or CI jobs for this exercise.

Compare tasks started before and after one change. Match work type, risk,
size and review policy. Fix a follow-up window per start, time zone, sources,
sampling rules and exclusions before comparing. Report sample sizes and
coverage. Missing records mean unknown, never zero.

- **Time to review.** Measure elapsed hours from first active work to the
  first linked PR with a complete reviewable slice, required pre-review
  evidence and ready status. Opening a draft alone does not count. Use the
  equivalent event on other systems. Report the median among observed
  completions alongside the fraction ready within the window. Count unfinished
  tasks as censored and flag cancellations and missing timestamps separately.
- **Coordination cost.** Per observed task, count handoffs or delegations
  adding no distinct decision, evidence or necessary ownership transfer,
  investigations repeated despite usable evidence, and optional duplicate CI
  runs on equivalent inputs. Exclude required work, changed inputs and valid
  retries. Use the same classification rules for both samples. Leave uncertain
  cases unclassified. Report coordination messages per task separately when
  aggregate counts exist. Fewer messages alone prove little.
- **Quality.** Compare confirmed production defects per 100 shipped tasks with
  equal post-release observation time. Count each incident once, show severity
  and flag immature releases. Investigate worse quality before recommending
  wider adoption.

These synthetic groups of similar fixes have a 24-hour window. Each pair gives
hours from start to draft and to readiness. A missing readiness time here
means still in progress at cutoff.

```sh
python3 - <<'END'
from statistics import median
for group, tasks in [('before', [(1, 8), (2, 10), (1, 12)]),
                     ('after', [(1, 4), (2, 8), (1, None)])]:
    ready = [r for _, r in tasks if r is not None and r <= 24]
    print(group, median(ready) if ready else 'unknown', len(ready), '/', len(tasks))
END
```

The median falls from 10 to 6 hours while coverage falls from 3/3 to 2/3.
Inspect the unfinished task and wait for defect data before claiming a gain.

## Synthetic example

The import team wants more files ready within a minute. The fictional owner
approved these targets for the next release. Both rows use all four valid files
in fixture v1, one serial run per file on the same runner, with no exclusions.
Baseline A was measured on 2026-01-10. Any lost rows fail the guardrail.

| Scope and owner | Measure | A | Target |
| --- | --- | --- | --- |
| Import team | Files ready in ≤60 seconds | 50% | ≥75% |
| Parser team | Files parsed in ≤20 seconds | 75% | 100% |

Replay the calculation offline. Columns are total seconds, parser seconds and
lost rows. For a candidate, substitute its measured output for the same files.

```sh
awk 'NF!=3 || $1!~/^[0-9]+$/ || $2!~/^[0-9]+$/ || $3!~/^[0-9]+$/ || $2>$1 {bad=1}
     {ready+=($1<=60); parsed+=($2<=20); lost+=$3}
     END {if (bad || NR!=4) exit 1; print 100*ready/NR, 100*parsed/NR, lost}' <<'DATA'
40 12 0
56 18 0
70 19 0
85 27 0
DATA
```

The output is `50 75 0`. Reducing the last parser time to 17 seconds while
saving ten seconds overall on that file gives `50 100 0`. Parsing meets its
target, but timely imports still miss by 25 percentage points. Inspect the
remaining wait before investing in further parser changes.
