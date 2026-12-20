# Multi phase plan

Use [orbyn-plan](../../orbyn-plan/SKILL.md). Sequence by outcome, dependency and recovery risk, without fixed file/phase limits. Preserve plan-only versus implementation scope.

## Verify interactions after independent changes

When multiple slices touch the same journey, identify the transition that
connects them. Link existing evidence to each slice and retain one acceptance
question for the combined behavior. Reuse a matching integrated run when it
covers that transition. Keep required checks intact.

For example, one change restores an unsaved form and another changes account
switching. Each can pass alone. On the integrated revision, switch accounts
during a pending save and check which account receives it and where the draft
reappears. Reuse the existing journey before adding a case.

Record the tested revision, environment and result. A temporary combined build
can expose conflicts early. Keep its verdict separate from the landed revision
and from packaged release checks. If an interaction fails, retain the order
and inputs, reopen only affected acceptance claims and retest after the fix.
When integrated verification falls outside scope, hand off the remaining
question with its evidence. This creates no merge, release or live-run authority.
