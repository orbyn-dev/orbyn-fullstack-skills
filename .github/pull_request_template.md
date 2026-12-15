<!-- Short by default: bullets and fragments, under about 150 words outside the
fields below. See skills/unslop/references/short-by-default.md. -->

## Problem and resulting behavior

- <!-- what was wrong or missing, one line -->
- <!-- what changes for a user of the skill, one line -->
- How to test, risk (low/medium/high) and how to undo: <!-- one line; usually "revert the squash commit" -->
- Decision: <!-- none, reversible, or owner decision; see skills/orbyn-workflow/references/approval-policy.md#expedited-paths -->

<!-- Remove these two lines for small PRs. Split at 500 changed lines, 25 files or
10 commits. For inseparable changes only, give distinct answers
of at least three words each. At 2,000 lines, 100 files or 25 commits, always split. -->
- Atomic reason: <!-- What would break if split? -->
- Review plan: <!-- Which files should a reviewer read first, and why? -->

## Agent disclosure

<!-- Required and checked. From what actually ran. -->

- Tools: <!-- Claude Code, Codex, Cursor... with version if known -->
- Models: <!-- exact IDs and role, such as claude-opus-5-5 (lead) -->
- Effort: <!-- low, medium, high -->
- Human role: <!-- what a person decided or reviewed -->
- Requested by: <!-- "human" (a person asked in chat) or "agent: <which session, subagent or bot>". Agent-requested PRs need a human's review and merge -->
- External sources: <!-- URL, exact commit (or "observed YYYY-MM-DD" for a web page reviewed only), licence, copied or reviewed; or "none" -->

## Evidence

<!-- Only what CI does not show. -->

- Static/helper checks: <!-- local checks run and their result -->
- Recorded host trials: <!-- model and result, or "not run" -->
- Tests kept: <!-- name the permanent regression test(s) added, or write "none" when an ephemeral proof sufficed -->
- Not tested: <!-- or "none" -->

## Attribution and publication boundary

- [ ] MIT-compatible; notices kept; `provenance.json` has a new `authoring` entry per changed skill.
- [ ] No private content, credentials or consumer-only files.
- [ ] Catalog, discovery and manifest are current; no target installation step.

Co-authored with [Orbyn Engineering](https://orbyn.dev/) (@OrbynEngineering)
