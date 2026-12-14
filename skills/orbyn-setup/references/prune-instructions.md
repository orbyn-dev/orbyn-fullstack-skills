# Prune a project's agent text

Use when a project asks to shrink, audit or justify its agent-facing text, as its
own authorized task. More text is not free. One study found a bloated `AGENTS.md`
raised cost by over 20% with no gain
([Gloaguen et al.](https://arxiv.org/abs/2602.11988)). Idea observed
2026-12-05 from a third-party field note; wording is ours. Layout of the files
themselves is in [agent instructions](agent-instructions.md).

## 1. Inventory

List every agent-facing file with its byte size: `AGENTS.md` at any depth,
`CLAUDE.md`, rules folders, skills, architecture and spec docs. Sort by size.
Count source comments that give orders ("do not call X here").

## 2. Classify each claim

| Claim | Action |
| --- | --- |
| Restates the code or its types | Delete it. |
| A lint, type, test or hook could enforce it | Build the check. Plant a violation and see it fail. Then delete the prose. |
| A judgment call no check can express | Keep it, short. |

A comment that bans something follows
[comment or check](../../unslop/references/source-comments.md#comment-or-check).
Permission, safety and legal rules stay until a check enforces them; sample tasks
may never exercise them ([why](agent-instructions.md#write-each-file)).

- Guardrails require real enforcement first: never drop a security, runtime, or
  operations safeguard based on an unverified sketch or unedited files you only
  skimmed. Leave it intact until actual checks live in the repository and catch a
  planted breach.
- Keep always-loaded root instructions (`AGENTS.md`, `CLAUDE.md`) brief, holding
  only irreducible rules checks cannot express. Route specialized, task-bound
  judgment into path-scoped rules or skills loaded on demand rather than
  swelling root context.

Exit early when ablation adds no signal: if nothing remains after pruning, or a
single brief file keeps only terse safety or policy constraints that no check
can verify, finish with a tight summary and skip byte tables or ablation blocks.
For audit-only requests spanning several documents, finish with a short link to
Step 3 covering whatever prose stayed instead of drafting an unexecuted eval
plan.

## 3. Prove what remains earns its place

Choose 1-2 real tasks from the project's history. Build each as an executable case
with [`harvest.py`](../../orbyn-skill-creator/scripts/harvest.py) and run them with
`eval_run.py`; commands and caps are in
[evaluations](../../orbyn-skill-creator/references/evaluations.md). Use three
text sets, each its own copy of the fixture:

- **A:** the full current text.
- **B:** domain-only text (nested files and docs for the touched area).
- **C:** a minimal root file.

Before any run, write the score and the prune rule down. `eval_run.py` records only
pass, fail or infra error, so define the score yourself. Example: a blind grader
scores each trial 0-10 against the task's rubric; a failed trial scores 0; rerun
infra errors. Rule: "if A passes at least 2 of 3 trials on every task, keep the
smallest set that does the same and is within 2 points of the best median on every
task. If A fails that baseline or no set qualifies, keep A and report the
evaluation as inconclusive." Then:

- 3 fresh trials per set, same model and effort: 9 runs per task. If the run cap
  cannot cover them, ask the owner for a larger cap or report that the
  evaluation could not be completed. Never cut trials to fit.
- Audit each raw transcript for real file reads and leaks: separate documents
  the candidate explicitly opened from files injected passively via the system
  prompt, and flag any cross-arm contamination (inspecting Git history,
  sibling branches, or another condition's workspace or run outputs).
- Grade blind: remove set labels, branch names, commit hashes, and candidate
  notes before scoring diffs or artifacts. When a judge from another vendor
  compares two arms head-to-head, run two passes with swapped order and score
  flip-flops as ties to remove order effects, and verify winners are not just
  longer (verbosity bias). If trials abort or ignore the condition, publish
  intention-to-treat totals across every assigned run ahead of any per-protocol
  breakdown.
- Apply the rule as written. Do not adjust it after seeing scores.

## 4. Report

One scorecard, in the PR or the task reply:

- Docs never opened in any trial, plus any transcript leaks, blinding flaws, or
  non-adherent runs.
- Where extra text helped, where it hurt, by median score, replicate spread, and
  cost.
- What was deleted under the rule, with byte sizes before and after.
- Failures that recurred: turn each into a check, not new prose.

Scores from 1-2 tasks are a lead, not proof
([explain the number](../../orbyn-workflow/references/principles/explain-the-number.md)).
Keep what the rule keeps. Revisit when the project or model changes.

## 5. Budget

Live runs cost money. Read `evals.max_runs_per_pr` from `harness.py resolve`. With
no cap set, ask the owner before spending anything. Three sets x 3 trials x 2 tasks
is 18 runs; plan the count first.

## 6. Ratchet always-loaded context in CI

Once pruned, prevent silent regrowth with an **agent context-budget CI ratchet**
(see [hold size and structure limits](../../orbyn-ci-design/references/pipeline-structure.md#hold-size-and-structure-limits)):

- Check in a small JSON snapshot of always-loaded agent context (`AGENTS.md`,
  system prompts, skill headers).
- Assert in a unit test that the checked-in JSON matches the measured sizes of
  the current files so edits cannot drift from the snapshot.
- Fail CI whenever a pull request grows any value above its `main` merge parent
  (`HEAD^1`), unless a maintainer adds an explicit opt-in label (for example,
  `agent-context-increase`).
