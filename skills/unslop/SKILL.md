---
name: unslop
description: "Edit agent prose, chat replies, PR and issue text and documentation for short, clear factual communication while preserving the requested voice and evidence. Use orbyn-content-design for interface copy and social-content for posts."
---

# Unslop

Chat replies, PR descriptions, issues and checklists are short by default: answer
first, plain 5-year-old-simple wording, only what the reader needs to act.
Prefer a compact Markdown table for 2+ items, proposals, gaps, PRs, or status
updates, keep single-fact replies to 1–2 plain lines, and keep strict-format
requests (raw JSON, one command) raw. Follow
[short by default](references/short-by-default.md) for the rules and word
targets.

## Edit the passage

1. Identify the reader, the requested outcome and the statements whose wording
   carries technical or evidential meaning.
2. Before shortening anything, mark what must survive: exact names, measured
   quantities, release state, caveats, attribution, uncertainty and the user's
   writing style or intended voice.
3. For a tutorial, how-to, reference or explanation, apply the conditional
   [document purpose method](../orbyn-workflow/references/explanation-and-recaps.md#technical-documents)
   before polishing sentences.
4. Edit one passage around its main point. Lead with the concrete result or
   action. Use familiar words and verbs, one main idea per paragraph and paragraph
   breaks that follow the reasoning. Add headings only when they help navigation.
   Keep terminology consistent with the owning product or API contract.
   In issues and pull requests, [use familiar domain terms](../language-best-practices/references/code-quality.md#name-for-the-reader) and keep exact identifiers searchable.
5. Replace vague claims with supported actions or outcomes. Remove filler,
   repetition, duplicated setup, inflated claims, forced contrasts and decorative
   formatting. Do not manufacture metrics or a numerical benefit, and do not remove
   evidence to make prose sound stronger. [Sentence patterns](references/sentence-patterns.md)
   lists the common ones, as a reading aid.
6. Read the opening as a skeptical reader and check the complete result for meaning:
   swap the weakest broad claim for a concrete detail from the source notes, and
   delete any assertion that cannot be supported without inventing facts. A
   checklist of forbidden words cannot prove clear writing, and word-count
   reduction alone is not a quality measure.
7. Return the requested edited copy, adding an evidence note only where a factual
   gap affects publication.
   - **Strict output formats:** When the user requests a strict format (JSON, a
     single command, a table or an exact template), emit only that format with
     no surrounding commentary; otherwise lead with the finished copy and keep
     any key correction or remaining uncertainty to at most two short lines.

Two cases to watch:

- “The export is ready” may be shorter but false if only HTML source was generated;
  retain the missing PDF inspection.
- A user's intentional humor or informal phrasing is not automatically filler.

## Scope and owners

Follow the consuming project's instructions and requested scope; use the
[portable defaults](../orbyn-workflow/references/project-policy.md) only where
guidance is missing.

- Product copy and labels: use [content design](../orbyn-content-design/SKILL.md).
  Do not rewrite user-authored product content as a side effect of UI simplification.
- Social posts: use [social-content](../social-content/SKILL.md) for post strategy,
  author voice, platform adaptation and carousel copy; this skill supplies the
  prose pass.
- Visuals: use [social-preview](../social-preview/SKILL.md) for rendered feed
  mockups, attached visuals and visual composition. Editing a caption does not
  require generating visual assets.
- Source comments: they explain non-obvious constraints and leave the next line to
  the code. When writing or reviewing them, read
  [source comments](references/source-comments.md).
- Agent-facing instructions (`AGENTS.md`, rules, skill docs): to replace enforceable
  rules with checks and prune surviving prose by blinded ablation, use
  [prune instructions](../orbyn-setup/references/prune-instructions.md).
