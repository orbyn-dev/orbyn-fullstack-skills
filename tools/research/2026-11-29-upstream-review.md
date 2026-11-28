# Upstream review, 29 November 2026

Source: `scripts/upstream_watch.py --dry-run` on 2026-11-29, then the actual diffs of
the paths we use, read from blob-less clones in ignored `orbyn-references/`. No
upstream script was run. 15 of 24 pinned sources had moved; 9 had not.

## pstack (cursor/plugins)

Last reviewed `2776ddd`; candidate `b7b93c36be9bcc36a74db438e0fd385d660bc559`
(plugin 0.15.36 to 0.15.48, 7 pstack commits).

| Upstream change | Disposition |
| --- | --- |
| `poteto-mode/worker.md`: owner rules carried into every subagent kickoff | Already covered: lead contract, "carry the owner's standing rules" |
| Shorter `multi-phase-plan` playbook, `check-plan` script removed | Already covered: `orbyn-workflow/playbooks/multi-phase-plan.md` |
| Statechart Windows run and TLC `\r\n` fix | Already covered: statechart snapshot pinned at `d42aff0`, which contains it |
| New `reframe` skill: expert terms, neighbouring fields, checked citations | Adapted (MIT, notice kept) as `orbyn-plan/references/name-the-problem.md` |
| `unslop` rules 26 to 33 and `technical-writing` rewrite | Adapted (MIT) as `unslop/references/sentence-patterns.md`, a reading aid; Diátaxis already lives in the explanation method |
| Opus-first model routing, Fable exception, Gemini panel seat | Not applicable: the harness owns model choice |
| Orchestrate playbook deleted; `why`, `how`, `reflect`, `architect` folded to one file; principles shortened | Not applied: our versions are independently written; no content was lost upstream |

## Other sources

| Source | Candidate | Disposition |
| --- | --- | --- |
| anthropics/skills | `e4bb5d9` | Refresh the byte-pinned document snapshots |
| meta/astryx | `c6ad171` | Refresh the vendored docs snapshot |
| elementalsouls/Claude-BugHunter | `a72c728` | Adapt evidence and regression methods into `orbyn-security-audit`; record code MIT and content CC-BY-4.0 (the watcher's licence alert compared only one) |
| erkamyaman/rust-anything | `f887e50` | Adapt whole-app features and language notes; licence is now MIT or Apache-2.0 |
| morluto/rea | `295bdfa` | Adapt tool-design audit mode and new references into the REA skills |
| emilkowalski/skills, nutlope/hallmark, affaan-m/ECC | `64eb3de`, `04977e1`, `4adeee6` | Adapt motion, gesture, Swift, app-screen, accessibility and RAG review corrections |
| expo/skills | `8f2b6c0` | Adapt release-gate and private-evidence rules; skip exact CLI commands |
| alibaba/open-code-review | `d4f568f` | Adapt exclusion globs and reasons |
| coreyhaines31/marketingskills | `2bf95ed` | Adapt brand-file, listening and teardown methods; skip scraper scripts |
| caru-ini/stack-diagram | `1b37594` | Adapt icon sources and the built-file rule; skip the public gallery upload |

Skipped as out of scope: ECC's gdscript reviewer, `ui-canvas` and `setup-pm`;
hallmark's themes and scripts; Emil's `ask-emil` and `learn-taste`.

Each adaptation lands in its own change with its provenance record. Source
inspection is not runtime evidence; live model behaviour was not evaluated.
