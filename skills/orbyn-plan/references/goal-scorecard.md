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
