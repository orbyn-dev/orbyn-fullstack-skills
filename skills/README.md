# Orbyn skills

Start with [orbyn-workflow](orbyn-workflow/SKILL.md) and the
[skill system](orbyn-workflow/references/project-policy.md#routing). Use
[orbyn-skill-creator](orbyn-skill-creator/SKILL.md) to maintain this catalog,
[orbyn-plan](orbyn-plan/SKILL.md) for planning and
[orbyn-setup](orbyn-setup/SKILL.md) for host configuration.

Library folders are linked into the agent hosts' skill directories at this workspace root
(`.agents`, `.claude`, `.kiro`, `.junie`).
Targets live in ignored `repo/` and retain their own instructions and skills.
Read their guidance in place under the [ownership guide](orbyn-setup/references/project-skills.md).
No shared skills are installed or synchronized into target repositories.
Load only the relevant
skill body and references. Consumer instructions own roles, stack boundaries and
model/session policy; use the portable defaults only where guidance is missing.
This index is generated in the full library from `catalog.json` and frontmatter by
`python3 scripts/sync-agent-skills.py --write`.

## Workflow and planning

- [automate-me](automate-me/SKILL.md) — Capture a working preference the user explicitly asks to keep in a reusable local skill, using the current conversation or user-selected examples. Use reflect for lessons from task evidence and orbyn-skill-creator for shared library skills.
- [figure-it-out](figure-it-out/SKILL.md) — Execute an authorized large migration or cross-cutting change through to its measurable end state, tracking every unit. Use orbyn-plan when the deliverable is only a plan.
- [orbyn-plan](orbyn-plan/SKILL.md) — Refine an engineering request or scope and sequence a change, migration or investigation. Use for prompt rewriting, restating the user's goal, naming a problem in expert terms, plans and complex changes; keep the execution boundary. Use figure-it-out to carry out an authorized large migration.
- [orbyn-research](orbyn-research/SKILL.md) — Resolve a specific product-evidence, architectural, dependency, platform or design uncertainty using local evidence and authoritative external sources before choosing an implementation.
- [orbyn-setup](orbyn-setup/SKILL.md) — Prepare the nested Orbyn Engineering workspace, inspect target instructions and skills in place, verify isolation without installing shared skills, and lay out or prune a project's agent-facing instructions into checks and blinded ablation.
- [orbyn-skill-creator](orbyn-skill-creator/SKILL.md) — Create, refine, merge or retire Orbyn repository skills while keeping task routing, technology boundaries, host discovery and documentation consistent.
- [orbyn-upstream-review](orbyn-upstream-review/SKILL.md) — Review freshness and changes in external skills, source code or research references; keep downloads in ignored orbyn-references, compare pinned revisions and selectively adapt existing owners.
- [orbyn-workflow](orbyn-workflow/SKILL.md) — Route engineering work through investigation, design, implementation and verification, including open-source contribution intake, PR summaries and bounded PR feedback/CI iteration. Follow the consuming project's instructions.
- [orbyn-worktree](orbyn-worktree/SKILL.md) — Manage local task branches, private contribution storage when supported and Git worktree isolation; use sibling <repo>-wt directories, purpose-based names and preservation before cleanup.
- [reflect](reflect/SKILL.md) — Remember, find, classify, correct or forget explicitly authorized local engineering memory; reflect on current-task evidence and propose bounded improvements to existing skill owners.
- [show-me-your-work](show-me-your-work/SKILL.md) — Keep a compact decision and evidence trail for substantial migrations or unattended work that the user will review later; not for routine tasks already explained by Git, PR and CI.
- [orbyn-planner](orbyn-planner/SKILL.md) — Work with a person's Orbyn Planner through its local MCP server: set up a project, handle tasks, reminders and events, or review progress. Use when asked to read or change their Planner. For an engineering plan in chat or files use orbyn-plan; to change the server itself use orbyn-mcp-builder.

## Engineering practice

- [architect](architect/SKILL.md) — Design data shapes, interfaces, ownership, statecharts and module boundaries for substantive features or refactors; use for lifecycle rules, code organization, vertical modules, shared-code extraction, design review before code and design-versus-code drift checks.
- [arena](arena/SKILL.md) — Build and compare competing design or implementation sketches when a consequential choice cannot be resolved cheaply from existing evidence. Use architect for a single design.
- [how](how/SKILL.md) — Trace source behavior, data flow and dependency impact across code, build and runtime boundaries; reproduce and reduce defects before explaining or changing an unfamiliar subsystem; bootstrap source-anchored docs for an undocumented codebase.
- [interrogate](interrogate/SKILL.md) — Challenge a specified design, patch or claim for concrete correctness, ownership and evidence gaps, or review a diff, PR or commit file by file with full coverage and fact-checked findings. Use for adversarial and code review, not every routine edit.
- [language-best-practices](language-best-practices/SKILL.md) — Implement or review TypeScript, JavaScript, Python, Go, Rust, Java, Kotlin, C#, Swift, C, C++, SQL or shell code using its actual runtime, ownership and error contracts. Select only the affected local guide, including TypeScript schemas and lifecycle contracts.
- [rust-migration](rust-migration/SKILL.md) — Port C, C++, Fortran, Java, Python or shell code to Rust with a recorded baseline, parity-first slices and measured optimization. Use orbyn-plan for plan-only requests, figure-it-out for generic migrations, language-best-practices for Rust edits, and orbyn-stack-selection when Rust is unchosen.
- [orbyn-stack-selection](orbyn-stack-selection/SKILL.md) — Choose or reassess a language, framework, database, runtime, hosting or build-versus-buy option from project constraints and current primary evidence. Produce a decision with operating and migration costs; ordinary implementation keeps the established stack.
- [tdd](tdd/SKILL.md) — Design black-box tests at the program's edge by default, rare unit tests, failing-before regressions and verification of critical properties; use for test design, TDD, pruning suites, model checking and verification drift, with explicit evidence limits.
- [unslop](unslop/SKILL.md) — Edit agent prose, chat replies, PR and issue text and documentation for short, clear factual communication while preserving the requested voice and evidence. Use orbyn-content-design for interface copy and social-content for posts.
- [why](why/SKILL.md) — Investigate design rationale, regressions and trade-offs using Git history and relevant authorized records; distinguish documented intent from inference.
- [orbyn-webapp-testing](orbyn-webapp-testing/SKILL.md) — Drive a local web app with Playwright scripts to check behavior, capture screenshots and read console logs, using Anthropic's bundled helper. Use on hosts without a built-in browser, or for a repeatable scripted check; product UI design and review rules stay with orbyn-ui-design.

## Fullstack contracts and delivery

- [orbyn-ai-application](orbyn-ai-application/SKILL.md) — Design, implement or evaluate model-powered application behavior: grounded answers, retrieval, structured generation, tool workflows and quality/cost operation. Not model training, generic AI-assisted coding or host/provider setup.
- [orbyn-backend-design](orbyn-backend-design/SKILL.md) — Design and implement API/service behavior across validation, authorization, persistence, concurrency and client errors using the consuming project's stack. Use architect first for unsettled ownership; use orbyn-data-migration for stored-format changes.
- [orbyn-ci-design](orbyn-ci-design/SKILL.md) — Design or repair CI, select affected checks, analyze bulk failures, verify release evidence and plan rollout or incident recovery. Keep artifact readiness and deployed health distinct; no implicit deployment authority.
- [orbyn-data-migration](orbyn-data-migration/SKILL.md) — Plan and implement stored-data, schema and writer migrations with compatibility, cutover, retry and recovery evidence. Use for durable format changes; not a routine in-memory type refactor or permission to run production migrations.
- [orbyn-security-audit](orbyn-security-audit/SKILL.md) — Threat-model a design or sensitive feature, privacy included, or run an explicitly requested local source audit, read-only, with path:line evidence and independent validation; also verify a patched finding. Use orbyn-security-remediation to fix saved findings, architect for non-security design.
- [orbyn-security-remediation](orbyn-security-remediation/SKILL.md) — Resolve existing security findings from a threat model, audit or scanner record: classify, fix at the owning boundary, add a preventive check and hand back for verification, without starting a scan. Use orbyn-security-audit to find new ones.
- [orbyn-mcp-builder](orbyn-mcp-builder/SKILL.md) — Design, build and evaluate a Model Context Protocol (MCP) server in TypeScript or Python with Anthropic's bundled guide and evaluation harness. Use when creating or reworking an MCP server or its tools; for model-powered app behavior use orbyn-ai-application.
- [orbyn-chrome-extensions](orbyn-chrome-extensions/SKILL.md) — Build, debug and prepare Manifest V3 Chrome extensions: manifest and permissions, service workers, content scripts, side panels, popups, chrome.* APIs, Web Store listings and rejections, from Chrome's bundled guide. Use orbyn-modern-web for ordinary web pages.
- [orbyn-seo](orbyn-seo/SKILL.md) — Make a site findable in search and AI answers: audit crawl and index blockers, internal links, URL migrations with checked redirects, answer-ready page structure, honest comparison pages and crawler policy. Use orbyn-ui-design for head tags, orbyn-content-design for copy.
- [orbyn-opengrep](orbyn-opengrep/SKILL.md) — Search code by structure and run static-analysis rules with Opengrep: structural queries, taint rules, rule tests, a CI gate and a build from pinned source. Findings are leads for orbyn-security-audit; not threat modelling or fixing; no scan without a request.

## Product design

- [motion-match](motion-match/SKILL.md) — Copy, clone or match how something moves: measure timing and easing, write a spec, build, film ours the same way and compare until the numbers pass; third-party references stay at motion level. Use orbyn-ui-design to design motion, technical-illustration for films, product-illustration for faux UI.
- [orbyn-content-design](orbyn-content-design/SKILL.md) — Write and arrange concise product content, labels, status, errors and help across web, desktop and mobile. Use for visible interface copy and content hierarchy; preserve user-authored documents and messages.
- [orbyn-ui-design](orbyn-ui-design/SKILL.md) — Design, implement, review or audit product UI and UX across web, desktop, and mobile: task flows, concise copy, responsive layouts, overlays, AI interactions, and reference taste canvases. Use for visible product flows; not backend-only work.
- [product-illustration](product-illustration/SKILL.md) — Build faux product UI as stills or animated cursor demos: heroes, feature cards, bento grids, cursor walkthroughs. Use orbyn-ui-design for real product screens, technical-illustration for films and model-driven figures, social-preview for posters.
- [stack-diagram](stack-diagram/SKILL.md) — Turn a stack or codebase into an architecture diagram as HTML, PNG, TSX or draw.io, with grouped nodes and three edge kinds. Use architect for system design and state or lifecycle diagrams, technical-illustration for model-driven figures and motion, product-illustration for faux product UI.
- [technical-illustration](technical-illustration/SKILL.md) — Create or repair deterministic code-only motion films, music and lyric videos, character animation, 3D worlds and model-driven technical illustrations, with accessible interaction and inspected SVG, React, print or conditional WebGL/beta3D outputs.
- [orbyn-astryx](orbyn-astryx/SKILL.md) — Build, theme and review React UI with Meta's Astryx design system (@astryxdesign): pages from its templates, its components and tokens, a house style as an Astryx theme. Versions change only via Dependabot, never by hand. Use when a project uses or adopts Astryx.
- [orbyn-modern-web](orbyn-modern-web/SKILL.md) — Look up the current platform way to build web UI in HTML, CSS and client JS (dialogs, popovers, forms, tables, dark mode, view transitions, Core Web Vitals, passkeys, sanitizing, Temporal) from Chrome's bundled Modern Web Guidance. orbyn-ui-design owns what to build.
- [orbyn-affectui](orbyn-affectui/SKILL.md) — Build agent UI in React from affectUI's free one-file components: tool-call cards, a decision inbox, a thinking loader, change summaries, message actions, comment threads, inputs and motion. Bundled and pinned; restyle to project tokens. Use when a React 19 app needs these pieces.
- [orbyn-scripted-motion](orbyn-scripted-motion/SKILL.md) — Write scripted web motion: timelines, scroll-linked scrub and pin scenes, Flip layout transitions, split text, drag with inertia, framework cleanup and reduced motion. Targets the GSAP engine. Use when the project ships it or CSS cannot meet the need. Not for deciding what moves.

## Social content and visuals

- [social-content](social-content/SKILL.md) — Draft and revise LinkedIn and other social posts, product announcements, threads and carousel copy from supplied evidence in the author's voice. Use social-preview for visual assets and feed mockups.
- [social-preview](social-preview/SKILL.md) — Create and inspect local social post previews, announcement graphics and carousels for LinkedIn and other platforms. Use for feed mockups and exportable social visuals, not product UI changes or publishing.

## Artifact investigation and REA maintenance

- [rea-analysis-optimization](rea-analysis-optimization/SKILL.md) — Optimize a measured REA analysis bottleneck while preserving evidence and resource ownership; scoped to REA.
- [rea-changelog-update](rea-changelog-update/SKILL.md) — Prepare REA release notes from pinned upstream history when requested; does not publish or infer REA history from Orbyn Git.
- [rea-ci-tests-audit](rea-ci-tests-audit/SKILL.md) — Audit REA test and CI quality when specifically requested; does not run REA qualification for unrelated Orbyn changes.
- [rea-tool-design](rea-tool-design/SKILL.md) — Audit, design or change REA tools or CLI/MCP contracts when working on the REA project; not ordinary Orbyn API work.
- [reverse-engineer-anything](reverse-engineer-anything/SKILL.md) — Investigate shipped binaries, packages and captured application artifacts with available local tools or a REA engine; preserve evidence, hand off deeper analysis, build an environment bundle on request. Ordinary source questions use how.

## Documents and files

- [orbyn-documents](orbyn-documents/SKILL.md) — Read, create or edit Word, PowerPoint, Excel and PDF files with Anthropic's bundled document methods and scripts, on hosts without their own document skills. Not for Markdown, HTML pages or Google Docs.

## Scope and attribution

These are Orbyn Engineering workflows, usable with a consuming project's own
stack and policies. REA maintenance skills apply only to that optional tooling.
Each skill carries its license and any incorporated source records. See
[attribution](orbyn-workflow/references/project-policy.md#documentation-and-attribution)
for the optional full-library indexes.
Old standalone skill files have been retired; use the canonical folders above.
