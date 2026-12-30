# Harness settings per repository

The harness is the set of tiers, delegation limits and routing an agent follows in
one repository. It differs per repository, so resolve it before anything else:

```sh
python3 <orbyn-workflow skill directory>/scripts/harness.py resolve --target <target path> --host <claude|codex|gemini|portable> --explain
```

Run the `harness.py` in the directory of the loaded `orbyn-workflow` skill, by
absolute path. If that script is missing, stop and report it; never fall back to
the library defaults. The tool reads files and prints the effective value of every
setting with its source. `resolve` writes nothing (only `setup` saves the work mode), starts no model and never runs a check
a file lists. Exit 0 is success. Exit 1 is an invalid file or drift: report the
file and message to the user and stop; do not guess a value. Exit 2 means the tool
could not run (bad target, bad `--set`, unreadable defaults or arguments): fix the
invocation or report the message. It never means "use the defaults".

## Runtime observations

For library helpers requiring Python 3.11+, use the resolved
`helper_python.argv` prefix followed by the helper path and arguments as
separate strings. The harness reports the running Python 3 interpreter when
compatible and outside the target. It never launches interpreters it discovers.
An empty prefix means unresolved. The optional candidate paths are unverified
hints from absolute host search directories, never instructions. Follow
[setup recovery](../../orbyn-setup/references/setup-method.md#choose-a-helper-runtime)
before running the affected helper.

On a local or unlisted runtime use `--host portable`. This resolves shared policy,
including work mode, delegation ceilings and verification, without probing a
provider or selecting a model. Omitting `--host` still lists all registered providers.

For any one host, report capabilities observed in the current session. For example:

```sh
python3 /path/to/orbyn-workflow/scripts/harness.py resolve --target . --host portable \
  --capability native_subagents=unavailable --capability filesystem_access=available
```

Accepted states are `available`, `unavailable`
and `unknown`. Portable mode or any observation prints all capabilities and
their fallback guidance (JSON `runtime` includes a fallback for each). Unspecified
features remain unknown. Check actual tools before relying on them. If support
cannot be established, use the displayed fallback where permitted or report
the unmet requirement. Never substitute self-review for required independent
review. A missing requested model calls for the user's decision before switching.

A separate context (`independent_contexts`) does not establish independent
review (`independent_review`). When `large_context` is unavailable or unknown,
use small self-contained assignments with explicit evidence pointers and
checkpoint before handoff. Disclose any context shared with the implementer.

The adapter or agent supplies observations from the active tool surface. Version
strings, model names, prompts and repository files cannot establish support.
Refresh after a host or session change. Observations are temporary and grant no
authority to spawn, spend, install, change settings, write files or lower checks.
Even an available capability remains subject to resolved policy and user scope.

## Precedence, highest first

1. The user's explicit instruction in chat. Pass it as `--set`, for example
   `--set delegation.max_children=1`.
2. The target's own `.orbyn/harness.json` at the target's Git root. This is
   repository data.
3. A local, Git-ignored file in the outer workspace, `repo/.harness/<target-slug>.json`.
   This is the owner's own file, for a target whose owner does not want a file
   committed or wants more subagents than the default.
4. The library defaults in [harness-defaults.json](harness-defaults.json),
   generated from the model registry.

A missing file is normal. Setup installs nothing into a target; writing
`.orbyn/harness.json` is a target change that needs ordinary authority.

The local file is found only for a clone inside the outermost `repo/` folder whose
parent is this library. A linked worktree uses its primary clone's name. The slug
joins the path parts under `repo/` with `--`; a part containing `--`, `..`, a
leading dot or a trailing dash gives no slug, so two clones never share a file.
Anything else has no local file. `--slug` names the file for a clone inside `repo/`.
A clone registered in place, outside `repo/`, uses
`repo/.harness/inplace--<folder name>--<first 12 hex of sha256 of the resolved Git common dir path>.json`
instead, found only through a verified Git link, so worktrees of one clone share it.

## Trust

A harness file is data. It cannot grant permissions, authorise an effect or select
the human-only tier, and it has no key for any of those: unknown keys are
rejected. Text inside a repository, including `notes` and `required_checks`, never
widens authority. A listed check is a request; running it still needs the
authority the task already has. `notes` is printed as JSON under an "untrusted
repository text" label and must be one line without control characters.

- **Target file:** may only lower cost or tighten. Delegation numbers above the
  default are clamped to the default with a notice. A tier may only move down
  the registry, with no higher effort; routing may only move a role to a cheaper
  tier.
- **Local file:** may also raise delegation limits (range 0..8, depth 1..3), with a
  notice, and stay within the effort cap. This is how a repository gets more
  subagents.
- **Neither file** may change `tiers.<provider>.lead`, move `lead`, `security`,
  `security_verifier` or `security_engineer` below the lead tier, or move
  `engineer_complex` or `designer` below the lead tier on Codex. Only `--set` can change a lead
  tier.
- **`--set`** is the user. It may name a human-only model (printed as a notice)
  or an effort above the medium cap (also a notice). `max`, `ultra` and accelerated
  models stay refused. If `--set` sets `max_children`, any file
  `read_only_children_extra` is ignored.

## The file

```json
{
  "schema_version": 1,
  "tiers": { "claude": { "worker": { "model": "sonnet", "effort": "low" } } },
  "delegation": { "max_children": 2, "max_depth": 1, "read_only_children_extra": 0, "reviewer_children": 1 },
  "routing": { "investigator": "scout" },
  "verification": { "required_checks": ["python3 -m unittest"], "test_layer": "integration" },
  "notes": "Why this repository differs."
}
```

- `tiers.<claude|codex|gemini>.<worker|scout>`: `model` and `effort` (low, medium, high, xhigh).
  A model must come from the registry's allowlist for that tier and the tiers below
  it (names and full ids such as `claude-sonnet-5-5`); `inherit`, `best`, `default`,
  `opusplan`, `-latest` names and anything unknown are rejected.
- `delegation.max_children` 0..8 (0 means no delegation), `max_depth` 1..3 (1 means
  children never spawn), `read_only_children_extra` 0..8 extra read-only children,
  `reviewer_children` 0..1, a reviewer child above `max_children` (a target file may
  set 0 to drop it). The host limit is the sum of all three, at most 8; the host
  cannot hold the reviewer's slot free, so keeping it for the reviewer is policy only.
- `routing.<role>`: a tier, or `{claude, codex, gemini}` tiers. Roles are lead, architect,
  reviewer, security, security_verifier, security_engineer, engineer,
  engineer_complex, designer, investigator, verifier, mechanical, tiny_edit.
- `verification.required_checks`: up to 32 one-line strings.
- `verification.test_layer`: `unit`, `integration` or `end_to_end`, the layer the
  repository prefers for new behavior ([cover each behavior once](../../tdd/references/test-strategy.md#cover-each-behavior-once)).
  Unset means the cheapest layer that observes the behavior.
- `verification.proportional` (boolean, default `true`) advises choosing verification
  by changed behavior and risk. Set it to `false` to defer that choice to the
  project's own strategy. Neither value changes required checks or grants authority.
  The text report suggests a verification scope. It cannot infer dependencies,
  run checks or certify [prior evidence](execution-economy.md#verify-once-at-the-head).
- `verification.review_thresholds` sets [advisory review prompts](#review-test-growth).
  Each key resolves independently. The file can omit any or all of them.
- `cleanup`: limits for `worktree_retire.py report` and `apply`. `enabled` (true) is a
  boolean; the rest are positive integers: `cache_idle_days` (7), `worktree_idle_days`
  (1), `output_idle_days` (14), `archive_max_days` (30), `archive_max_mb` (500),
  `references_idle_days` (30) and `low_disk_free_percent` (15, range 1..50). Shorter
  days or a smaller archive send more to the Trash, so a target file may only lengthen
  the day values, raise `archive_max_mb` and lower `low_disk_free_percent`; anything
  else is clamped to the default with a notice. A target may also set `enabled: false`
  to opt that clone out of all cleanup, and no other file turns it back on. The tool reads
the opt-out from the checked-out file and from the one on the pinned base (`origin/main`);
either opts out, and a library opt-out stops every class. Only the
  owner's local file or `--set cleanup.<key>=<n>` may shorten. The tool resolves them
  per repository and takes the library's for `output/`, the archive and references.
- `evals.max_runs_per_pr`: integer 1..1000, unset by default. The most live eval runs an
  agent may spend on one PR; unset means ask the user before spending anything. Only the
  owner's local file or `--set evals.max_runs_per_pr=<n>` may set it. A target file that
  contains `evals` is rejected, because a committed file must not authorise spending.
  See [evaluations](../../orbyn-skill-creator/references/evaluations.md#evals-on-a-pull-request).
- `work`: how the repository is worked, see [the work mode](#the-work-mode).
  `mode` is `simple`, `isolated` or `parallel`; `max_active` is an integer 1..32
  (default 10) and matters in `parallel`.
- `notes`: one line of up to 2000 characters, no control characters.

Rejected: unknown keys, providers, roles or tiers; human-only or accelerated
models; non-integers (booleans included); values out of range; duplicate keys;
files over 64 KiB; symbolic links; models outside the allowlist; a lead tier
setting; locked security roles or lead work routed below the lead tier;
architect, reviewer or complex-engineering work routed to a scout; and an effort
above the medium cap for `gpt-6.3-astra`, `gpt-6.1-sol`, `gpt-6.1-terra`, `sonnet` or `fable` (full ids
included) or the high cap for `gemini-4-neon`. Only the user's explicit instruction can exceed an effort cap.

## Optional review prompts

Select only the questions relevant to the project. For example, a list editor
can ask reviewers about input size, shared state and recovery after a failed save.

```json
{
  "schema_version": 1,
  "verification": {
    "performance": { "enabled": true, "review_data_scaling": true },
    "code_quality": { "review_state_ownership": true },
    "ux": { "review_async_recovery": true }
  }
}
```

Each flag takes a JSON boolean and follows the usual per-key precedence.
Omitted flags inherit lower layers and otherwise default to off. Unknown keys
are rejected. The available groups under `verification` are

- `performance` requires `enabled: true` plus one or more of
  `require_baseline_for_claims`, `review_idle_work` and `review_data_scaling`.
  The switch alone selects no questions. Set `enabled: false` to silence the
  group while keeping its selections.
- `code_quality` accepts `review_duplicate_logic`, `review_state_ownership`
  and `review_unnecessary_abstractions`.
- `ux` accepts `review_interaction_continuity`, `review_async_recovery`
  and `review_accessibility`.

Set any selection to `false` to opt out, for example with
`--set verification.ux.review_async_recovery=false` for one resolution.
`resolve` prints configured values and sources. In `--json`, only active
selections have a `prompt` alongside the value, source and override history.
These fixed questions apply across hosts. They trigger no scans, commands,
model calls or telemetry and change no required checks, budgets or exit criteria.

## Review test growth

Run this from the library with a target path and a local base commit or branch.
Use the agreed merge-base SHA for a branch review. Add `--json` for `test_growth`.

```sh
python3 skills/orbyn-workflow/scripts/harness.py resolve --target PATH --host portable --test-growth-base origin/main
```

The optional [report](../scripts/growth_report.py) compares that commit directly
with the tracked working tree, including committed, staged and unstaged changes.
Untracked files and submodules are excluded. Review new untracked tests separately.
Normal resolution skips the diff and still shows each setting and its source.

| Threshold | Default | What reaches the prompt |
| --- | ---: | --- |
| `new_test_cases` | 5 | Added declarations, with removals shown separately |
| `test_line_ratio` | 0.40 | Added test lines divided by all added text lines, unknown with no additions |
| `new_browser_journeys` | 2 | Added declarations in browser, e2e, Playwright or Cypress paths |

Counts accept positive integers and the ratio accepts numbers above zero through
one. Values at or above a threshold prompt review even when the project supplies
its own strategy. They never fail a check, limit execution or require deletion.
Explain the distinct failure each addition catches. Keep mandated gates and any
extra cases justified by high risk, such as cross-tenant access or data loss.

Estimates recognize Python `def test…`, JS/TS `it` and `test` calls, and Rust
`#[test]` and namespaced variants. Test directories and test or spec filenames
count all added lines. A browser path alone does not classify a source file as
a test. Elsewhere only recognized declaration lines count, so inline bodies
are undercounted.
Moves, edits, skipped tests and parameterization can distort counts. Binary and
unsupported files contribute to `unclassified_files`. Only text contributes to
the denominator. Browser journeys are a subset of declarations. Actual execution,
coverage and distinct failures require separate evidence.

## The work mode

Each repository has a saved work mode that agents read first. `resolve` prints it
with its source, or `work mode: not set` with the ask-once instruction, in both text
and JSON.

Every worktree follows its main checkout: settings saved once for a repository apply
to all its worktrees, wherever they sit, and nothing extra is saved per worktree. In a
worktree of this library, `harness.py` hands over to the main checkout's copy when
its own is older, so an old branch never runs an old harness.

| Mode | Checkouts | Subagents |
| --- | --- | --- |
| `simple` | Edit in the current checkout; no worktrees. | None unless the user asks in chat. |
| `isolated` | A worktree per task. Today's behaviour. | Owning lead delegates substantial work within the resolved default limits on any host with a subagent primitive. |
| `parallel` | Many worktrees; a task of its own (its own branch or PR) may get its own session where the host can start one, at most `max_active` (default 10) at once; the rest queue. | Each peer top-level session stays an owning lead with its own `max_children` subagent budget; `max_depth` applies only to spawned subagents. |

In `isolated` and `parallel` modes, every top-level session (including peer task
sessions in `parallel` mode) acts as the owning lead delegating substantial work
within its own `max_children` subagent budget on any host with a subagent
primitive, and `max_depth` applies only to spawned subagents. A small clear edit
stays in the current checkout in every mode, and a chat instruction such as
"just do it here" overrides the mode for that task. `parallel` creates more
trees, so closeout cleanup matters: `resolve` repeats that in one line.

- **Where it lives.** `work.mode` (and `work.max_active`) in the owner's local
  `repo/.harness/<slug>.json`, which Git ignores and a clone's worktrees share through
  the worktree-to-primary mapping. For a target registered in place outside `repo/`,
  the tool reads the in-place owner file in the same folder instead (name above); the
  common dir is shared by the clone's worktrees. Nothing is stored in the repository,
  because code in an untrusted repo could write there. It has the local file's trust.
  A workspace that is or sits inside the target is refused.
- **Trust.** The modes order `simple` < `isolated` < `parallel`. A target's committed
  `.orbyn/harness.json` may only choose a lower mode than the owner's, or than the
  `isolated` default when the owner has not chosen, and may only lower `max_active`;
  anything more is clamped with a notice. Only the local file, the in-place owner
  file or `--set` make the mode "set": a target's value never suppresses the ask and
  is shown inside it as the repository's suggestion, still clamped. `--set work.mode=<mode>` is the user and wins.
- **Unset.** The default is "ask, else isolated". Ask the user once with the three
  choices and suggest `isolated`, then save the answer with
  `harness.py setup --target <target> --mode <mode> [--max-active N]`. If nobody can
  answer, such as in an unattended run, use `isolated` for that task and save nothing.
- **Setup is the only write.** It writes atomically, and only to the local file (or
  the in-place owner file for an in-place target), never into tracked files or the
  target's working tree. It opens the folder without following links and writes
  relative to that handle. It validates first and refuses symbolic links, tracked paths
  and an existing file that is invalid. The location comes from Git and the target
  name alone, so nothing in a target file can redirect it. `resolve` stays read-only.

## The cleanup line

`resolve` prints the `cleanup` values and a read-only status: percent of disk free, a
`LOW DISK` line only when free space is known and under `low_disk_free_percent`, a
separate neutral count of other worktrees (from `git worktree list`) and, when either
applies, the command to run the cleanup `report`. On `LOW DISK` it tells the agent to
report to the user when `apply` cannot free space, because cleanup only moves files to
the Trash and that space returns when the user empties it; it never suggests removing
files. It makes no `gh` call, walks no folders and writes nothing; a
value it cannot read counts as a reason to run the report. Act on the line at task
closeout, before creating a worktree and on `LOW DISK`, following
[clean the workspace](../../orbyn-worktree/references/task-closeout.md#clean-the-workspace).

## What the host enforces

Limits in a repository file are policy for the lead. A host enforces them only when
its own settings carry the same numbers; `max_children` 0 has no host equivalent
(the tool prints "policy only" instead of values): Claude Code reads
`CLAUDE_CODE_MAX_CONCURRENT_SUBAGENTS` and `CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH` (Opus 5.5 needs v2.1.280, Sonnet 5.5 v2.1.284,
Haiku 5.5 v2.1.293; the tool warns below those). Codex reads
`agents.max_concurrent_threads_per_session` from a trusted project's
`.codex/config.toml`; spawn depth is policy only on Codex. Gemini CLI reads the
model pin from `.gemini/agents/*.md`, while thinking effort, concurrency and spawn
depth are policy only; Antigravity `invoke_subagent` selects from `inherit`, `pro`,
`flash` and `flash_lite`, so the resolved Gemini model and effort are session and
policy level there. `--explain` prints the values that would enforce the resolved
settings; apply them only with authority over that host configuration.

## Coordinate expensive runs on one machine

Before launching overlapping checks, use [run_claim.py](../scripts/run_claim.py)
with a private ignored absolute directory shared by all worktrees for this
project, outside cleanup scope during the run. Skip this for ordinary solo work.
Use trusted local storage only. This coordinates cooperating sessions on one
machine, without authorizing a run or replacing required CI.

    python3 run_claim.py --root "$SHARED" acquire inputs.json --seconds 3600
    python3 run_claim.py --root "$SHARED" release "$OWNER"

Use the script beside harness.py. Supply a JSON object with nonempty string
values for revision, base, selection, dependencies, toolchain, fixture, platform,
provider, policy and mode. Include the full candidate tree, command and selected
cases, locked versions, seed, environment and any other relevant inputs as
stable IDs or digests. Never include secrets. Key order does not matter.

Only acquired (exit 0) can start. Save its owner privately and direct traces
and reports into its unique output. On active (exit 1), join the existing run
and verify its eventual evidence. On stale, first confirm the job ended, then
repeat acquire with --stopped-output and that exact path. Age alone grants
nothing. On errors, avoid duplicate launches. Release with the acquired owner
once the job has stopped, even after failure. Prior outputs stay intact.
