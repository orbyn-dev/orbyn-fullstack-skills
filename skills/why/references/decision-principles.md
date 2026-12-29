# Learn product principles from decisions

Use this when asked to find a recurring trade-off in project history. For a
single "why", explain that decision and stop. A team's choices do not establish
an individual's preferences.

## Select evidence before drawing conclusions

Bound the question by product surface, decision owner, time window and authorized
sources. Use the requested sample when available. Report gaps in access or
coverage. If testing later predictions, have a custodian reserve independent
cases and their outcomes **before** extraction. Keep related commits, reviews,
reverts and follow-ups together on one side of the split. If outcomes were
already visible, call the exercise retrospective.

For each distinct decision, record a stable source ID and revision, alternatives,
final disposition, relevant constraint and any explicit reason. Count a thread
and its implementation once. A closed proposal could be a duplicate. A merged
patch proves a change landed. Neither alone proves a preference.

## Propose a principle the owner can challenge

Compare independent decisions under similar conditions. Look for rejected
alternatives, reversals and counterexamples. Narrow the claim when an exception
has a documented reason. Leave unexplained conflicts open and isolated examples
as observations. Return no principle if the evidence is too thin.

For each candidate, give the scope, preferred choice, reason, exceptions,
supporting and conflicting IDs, uncertainty and a future choice it would
change. Distinguish inference from recorded intent. Use only references safe
for the intended audience.

Keep proposals in the response until the project owner explicitly approves the
wording, scope and destination. When authorized, record approved principles in
the project's existing decision record with an ID, owner, approval date and
evidence links. Link the applicable revision from future plans. Recheck scope
and current policy before relying on a principle. If new evidence conflicts,
propose a revision and, on approval, link the superseded version to its
replacement. Preserve history. [Reflect](../../reflect/SKILL.md) handles
separate memory requests. No principle grants permission to act.

## Synthetic example

In the export editor, review R12 rejected a confirmation for a reversible
rename and R19 replaced a confirmation with undo for moving a draft. Both
cited interruptions. R23 kept confirmation for permanent deletion because
recovery was impossible. A candidate for the editor is to offer undo for
recoverable edits and retain safeguards for irreversible ones. Applying this
to moving a folder depends on whether its contents can also be restored.
