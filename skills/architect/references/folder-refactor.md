# Refactor a whole app's folder architecture

Use this when a codebase has outgrown its layout: giant files, cycles between
features, deep imports into other features' internals, duplicated helpers, or
business logic in the transport layer. It turns [capability ownership](vertical-codebase.md)
into a delivery plan. A single misplaced module needs a move, not this.

## Find what to fix first

Agents add code to the nearest file and one flat folder until a person asks for a
refactor. Run the audit before choosing units, and again when a task touches a
large file:

```sh
python3 skills/architect/scripts/structure-audit.py --root <repo> --exclude 'vendor/*'
```

It lists files over the cap, folders with too many source files directly inside,
and hotspots (commits in the last 180 days times lines). Refactor the highest
hotspots first, not the whole tree: a large file nobody edits costs nothing.
Exclude vendored or generated code you do not own.

- When the current task touches a flagged file, propose the split and ask before
  doing it. Do the split as behaviour-neutral units in their own commits, apart
  from the feature change.
- Record `--write-baseline FILE` and run `--check FILE` in CI. A new oversized
  file, a growing listed file or a folder gaining files fails. Shrinking also fails
  until you rewrite the baseline, so it can only shrink. A rewrite refuses to record
  a regression unless a reviewer agreed and you pass `--accept-regressions`.
- Evidence: no controlled study ties file length or layout to agent edit accuracy.
  Where it matters, measure agent navigation cost (tool calls, files read, tokens)
  on the same tasks before and after.

## 1. Map before you move

Measure with the compiler and real tools, never by matching names. A scout can run
the mechanical part; the lead decides the target. Record each number with the base
revision so later units can show progress.

| Measure | How | Shows |
| --- | --- | --- |
| Largest files and sections | Line counts per file; count of top-level types, functions or rules in each | Files that hold several capabilities |
| Import graph | The compiler's or bundler's resolved imports (for example a dependency-graph tool), per feature | Cycles and deep imports into another feature's internals |
| Cycle SCCs | Strongly connected components (SCCs) on the resolved module graph | Bottom infrastructure layers (`store`, `host`, `storage`) importing upward into domain modules so the core collapses into one cycle; break upward edges first via parameter, callback, or trait injection so persistence and runtime layers become acyclic leaves |
| Duplicate helpers | Search by behavior (formatters, key handlers, path lookups, process spawns), then confirm with the call sites; count callers to apply the rule of three | Logic that wants one owner, and its tier |
| Unused exports | The compiler or a dead-export tool that resolves imports; never a text search. Exclude anything a published package or crate exposes | Code that can go before it is moved |
| Layer leaks | Business rules found in route handlers, IPC or transport adapters | Logic to move behind its owner |
| Global styles | Selectors in shared stylesheets that target one feature | Styles to co-locate |

## 2. Write the target rules

Agree a short rule set with the owner before moving anything. These are defaults to
tune to the project, not fixed numbers. A typical set:

- One folder per capability, with sub-folders per topic once it grows.
- One front door per feature (`features/<x>/index.ts`, a Rust module's `mod.rs` or
  `lib.rs`) exporting only its public surface. It is the only import other features
  may use, and it never re-exports everything.
- Dependencies point one way: app → features → product → generic, with the
  [three tiers](vertical-codebase.md#three-tiers-for-shared-code) deciding where shared
  code lives. Shared rendering two features both need is hoisted, which breaks the
  cycle instead of hiding it; features never import each other's helpers.
- Styles, tests and data hooks live beside the component they serve.
- A soft size cap (for example about 600 lines): past it, a file becomes a folder.
- One name, one meaning across the app (for example Page = a route, Panel = a side-
  panel tab, Dialog = a modal).
- Transport layers (HTTP handlers, IPC commands) validate, call the owner and map the
  result; they hold no business rules.
- **Mocks wire only at the bootstrap root.** Feature modules never import mock or
  fixture modules directly; inject mocks only at the app or preview entrypoint and
  enforce that direction in the dependency check.

## 3. Order the units

Split the move into behaviour-neutral units, each its own PR:

1. Delete unused exports and dead files first; they only add work to every later unit.
   Keep anything with external consumers: a published package or crate's exports are
   public API even with no callers in this repository. Dead styles need an independent
   reviewer who proves each class unused across source, tests, mocks, docs and
   dynamically built class names; that proof is the gate, not the first search.
2. Extract shared pieces that break cycles (the shared feature, single helpers for
   each duplicated behavior; helpers that disagree on any input are not duplicates, so
   rename them to say how they differ instead of merging), then move features from the leaves of the import graph
   inward, so each unit's dependencies are already in place. Lock front doors from leaf
   modules inward (`pub mod` → `mod` + explicit `pub use`, or named exports in
   `index.ts`) and remove direct `.store` / persistence field exposure from core
   facades so transport routes cannot bypass domain logic. A giant shared leaf,
   such as a contracts file, can be split early behind re-exports that keep its paths.
3. Split giant files within each feature last, by the sections the map found. When an
   oversized file has large inline tests (such as Rust `#[cfg(test)] mod tests`), extract
   the test module to a sibling file in its own commit first so production boundaries
   are clear before splitting code.
4. Lock by area: one unit owns a folder while it is open, and parallel work avoids it
   or waits. The lead creates one worktree per unit and gives it to that unit's
   worker; workers do not make their own. Rebase each unit on the latest base before
   review. Shared registry files (the blame-ignore list, the refactor log, check
   baselines) conflict between units: merge units one at a time and merge the base
   branch right before each push.

Keep pure moves and renames apart from edits, and list the moves in
`.git-blame-ignore-revs`. List only commits that are renames with no edit at all,
checked with `git diff -M --stat` (a rename that also edits a `mod` line or an import
is not pure) so blame still finds the real author. A squash merge folds
both into one commit, so land a pure move as its own PR (or merge without squashing),
and record the SHA as it exists on the base branch after the merge. Blame-ignore only
follows lines within one path, so after splitting a file into new files, point readers
to `git blame -C -C -C` as well. Keep generated names, public API names and persisted keys unchanged unless
a migration owns the change. Each unit passes the existing build and tests with no
behavior change, and generated outputs (bindings, schemas, types) come out identical,
which is the strongest proof of a neutral move. Pin observable surfaces before a move
that touches them (a route-table test of every path, method and auth result; the set
of string literals in a split file) and show they match afterwards.

Watch for moves that are not neutral:

- **Component identity.** Moving an early-return branch (loading, error, empty) into a
  new component type changes what renders there, so the page remounts and drops focus
  and state. Extract such branches as plain functions, and add a test that fails on
  the component version first.
- **Paths read across languages.** A test or script in one language may read a file
  of another by path, and path-filtered CI skips its job when only the other side
  changed, so it breaks only after merge. Search the whole repository for the old
  path before moving a file.
- **Security alerts.** Moving code can re-fingerprint existing code-scanning alerts so
  they show as new on the PR. Confirm each is the same finding, record it in an issue
  and dismiss it with that reason, with the owner's approval. A local test failure that passes on the
main branch's CI is a local-environment problem: say so in the PR rather than calling
main broken. Where tests are thin, add characterization tests for the area first
([tdd](../../tdd/SKILL.md)); a fix found along the way gets its own PR.

### Cycle-first monolith modularization (Phases 0-4)

When extracting standalone packages or crates from a tangled monolith, break cycles and isolate boundaries inside the existing package before moving code across package boundaries:

- **Phase 0 (Measure & break cycles first):** record exact baselines (Tarjan SCC group count, god-object field/impl counts, oversized files, overcrowded flat folders), break upward SCC edges, and lock a group-level dependency-direction guardrail *before* moving files.
- **Phase 1 (Split in place):** break overcrowded flat folders and giant files into domain folders inside the existing package/crate before cross-package extraction (low risk, fast feedback; within each feature, giant files still split after isolating feature boundaries as in step 3 above).
- **Phase 2 (Decouple the god-object):** hide god-struct fields behind narrow domain service facades/traits.
- **Phase 3 (Extract bottom-up):** extract standalone workspace packages/crates one at a time from the bottom of the dependency DAG up.
- **Phase 4 (Ratchet):** tighten the recorded baseline counts down to the new numbers so bloat cannot creep back.

## 4. Enforce the rules

Add checks for import direction (no deep imports, no forbidden layers), file size and
unused exports. Start each as a warning across the codebase, and turn it into an error
for a unit once that unit is done, so finished areas cannot regress while the rest is
still moving. Report counts per unit against the map's baseline.

- **A baseline may only shrink.** When a known violation is fixed, the check must fail
  until its baseline entry is removed. A check that only prints a notice lets the fixed
  problem come back unseen.
- **Enforce immediately with a shrinking baseline.** Reconcile the baseline to exact
  current violations and enforce the guardrail in CI immediately (`exit 0` when
  matching the baseline; fail on any growth or stale entry until tightened) rather than
  leaving CI disabled or advisory while debt remains.
- **Cover every package and harden the check against bypasses.** Include every
  workspace package, sidecar, and host runtime in both the guardrail script and CI
  path filters; prefer compiler/AST-resolved checks over regexes, and test custom
  guardrail scripts against field-chain bypasses (`facade.store.*`), import aliases
  (`Command as Alias`), and prod-vs-test file separation so test files are not
  miscounted as production leaks.
- **A new guardrail makes every open PR's green check stale.** After it lands, merge
  the base branch into each open PR and rerun its checks before merging.

## Return

The map with its base revision, the target rules, the ordered unit list with owners
and locks, the enforcement plan, and what each finished unit changed in the counts.

In one real refactor of a desktop app, a 4,310-line shared contracts file of 336 types
became a 50-line front door over 21 domain modules (largest 554 lines), with the same
342 tests passing and the generated TypeScript bindings byte-identical. Later units
took import cycles from 8 to 0 and deep cross-feature imports from 69 to 0, then made
both hard errors; split a server's routes into 28 area modules under a test pinning
all 274 routes; and cut files over the size cap from 14 to 3 (TypeScript) and 6 to 3
(Rust). Of eight
duration formatters, none agreed on every input, so they were renamed rather than
merged, and none of about 16 Escape-key listeners could be replaced safely by one
shared helper.

Synthetic example: a web app's shared types file holds hundreds of types in thousands
of lines, an orders feature and a billing feature import each other through a shared
invoice view, and several date formatters exist. The map records all three. The plan
deletes internal unused exports, splits the types file behind re-exports early, extracts
the invoice view and one date formatter into shared features, then moves each feature
behind its front door.
