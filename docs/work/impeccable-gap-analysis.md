# Impeccable design guidance review

On 13 December 2026 we compared the [24 command keys](https://github.com/pbakaus/impeccable/blob/6a5c946804d4429fbc04662917b5f1d1cd276be9/skill/scripts/command-metadata.json)
and [supporting references](https://github.com/pbakaus/impeccable/tree/6a5c946804d4429fbc04662917b5f1d1cd276be9/skill/reference)
at commit `6a5c946804d4429fbc04662917b5f1d1cd276be9` (Apache-2.0).
The pin identifies source reviewed, without asserting a release version or
installed runtime. This is a comparison of instructions. No live performance
or design-quality improvement was measured.

The [UI entrypoint](../../skills/orbyn-ui-design/SKILL.md) routes ordinary
requests to existing owners. **Adopted** means an idea was expressed in local
guidance. **Covered** means the local owner already handles the outcome.
**Skipped** identifies behavior deliberately left out. Command names below
correspond to the same-named upstream reference files.

## Plan and change a screen

| Upstream | Decision | Local owner and reason |
| --- | --- | --- |
| `init`, `shape` | Covered | [Visual direction](../../skills/orbyn-ui-design/references/visual-direction.md) identifies the task and audience. [Design intake](../../skills/orbyn-ui-design/references/design-intake.md) pins the target and constraints. We skipped mandatory setup interviews and automatic project file creation. |
| `craft` | Skipped | Deprecated alias with no behavior beyond ordinary new work. |
| New work, world, comp, visualize, operate and mode references | Adopted | [Visual direction](../../skills/orbyn-ui-design/references/visual-direction.md) distinguishes choosing identity from comparing layouts under a fixed identity. Reading, deciding and operating can coexist on one screen. |
| `bolder`, `quieter`, `distill` | Adopted | [Redesign contract](../../skills/orbyn-ui-design/references/redesign-contract.md) changes emphasis while protecting state cues and infrequent recovery paths. |
| `typeset`, `polish` | Adopted | [Redesign contract](../../skills/orbyn-ui-design/references/redesign-contract.md) checks wrapping, fallback fonts and optical alignment with real labels. |
| `layout`, `colorize` | Covered | [Design rules](../../skills/orbyn-ui-design/references/design-rules.md) and [palettes](../../skills/orbyn-ui-design/references/colour-palettes.md) already address hierarchy, spacing and semantic contrast. |
| `onboard` | Adopted | [First use](../../skills/orbyn-ui-design/references/ux-rules.md#first-use) checks the first useful result, skipping optional guidance and returning later. |
| `clarify` | Covered | [Content design](../../skills/orbyn-content-design/SKILL.md) owns action labels, instructions and recovery copy. |
| `adapt`, native adaptation, iOS and Android | Adopted | [Interactive Back](../../skills/orbyn-ui-design/references/ux-rules.md#interactive-back) distinguishes cancellation from completed interactive Back. [Mobile web](../../skills/orbyn-ui-design/references/mobile-web.md) retains browser-specific checks. |
| `harden` | Covered | [Stress fixtures](../../skills/orbyn-ui-design/references/stress-fixtures.md), [async states](../../skills/orbyn-ui-design/references/async-state.md) and [localization](../../skills/orbyn-ui-design/references/localization-rtl.md) cover failure and content extremes. |
| `animate`, `delight` | Covered | [Motion](../../skills/orbyn-ui-design/references/motion.md) ties feedback to user actions and reduced-motion needs. |
| `overdrive` | Skipped | An escalation to advanced effects needs a product reason and feasible [motion budget](../../skills/orbyn-ui-design/references/animation-performance.md). |
| `optimize` | Covered | [Performance investigation](../../skills/orbyn-workflow/playbooks/perf-issue.md) starts from measured behavior. |

## Review, reuse and tooling

| Upstream | Decision | Local owner and reason |
| --- | --- | --- |
| `document`, doctor | Adopted | [Design documentation](../../skills/orbyn-ui-design/references/design-md.md) distinguishes schema validity from a claim contradicted by active tokens or shipped styles. |
| `extract` | Adopted | [Visual direction](../../skills/orbyn-ui-design/references/visual-direction.md) compares behavior and states before merging similar-looking controls. |
| `audit`, native audit, `critique`, critique rubric and craft floor | Adopted | [Visual review](../../skills/orbyn-ui-design/references/visual-review.md) checks capture freshness and records first impressions before reconciling tool warnings. [UX audit](../../skills/orbyn-ui-design/references/ux-audit.md) retains evidence and severity instead of a composite score. |
| Region map and component review | Adopted | [Visual parity](../../skills/orbyn-workflow/playbooks/visual-parity.md) separates moving layers, checks crops and inspects the whole. [Review packages](../../skills/orbyn-ui-design/references/review-packages.md) already bind decisions to specific targets. No mandatory review server. |
| `live`, `generate`, live setup | Skipped | Hot-swapping variants and polling for edits depend on a running integration. [Prototypes](../../skills/orbyn-ui-design/references/prototypes.md) support local comparisons without that dependency. |
| Hooks, automated doctor repairs, routing and [agents](https://github.com/pbakaus/impeccable/tree/6a5c946804d4429fbc04662917b5f1d1cd276be9/skill/agents) | Skipped | Asset production, documentation, finish and motion reviews, and manual edits stay under [local roles](../agents/roles.md). No upstream runtime, sidecars, installers, automatic writes or agent definitions are imported. |

[Development cases](../../skills/orbyn-skill-creator/evals/cases.json) exercise
these decisions with synthetic prompts. Static validation checks their structure.
