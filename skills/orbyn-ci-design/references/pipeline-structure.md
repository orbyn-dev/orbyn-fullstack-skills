# Pipeline structure for many services and environments

Use when one repository builds or deploys several services, or deploys to more than
one environment. Platform-neutral; GitHub Actions is the worked case.

## One manifest owns the routing

Keep one checked-in manifest that says, for each service: the paths that belong to it,
the checks it needs, and per environment its deploy target and whether a person must
approve. Rules shared by every service (build, unit tests, security scan) are written
once; per-service and per-environment rules live in the manifest, not in branches of a
script. Two entries never claim the same path for the same environment.

```json
{
  "schema_version": 1,
  "shared_paths": ["packages/shared/**"],
  "ignored_paths": ["docs/**", "*.md"],
  "services": {
    "api": {"paths": ["services/api/**"], "checks": ["unit", "contract"],
            "deploy": {"staging": {"target": "api-staging"},
                       "production": {"target": "api-prod", "approval": "required"}}},
    "web": {"paths": ["apps/web/**"], "checks": ["unit", "e2e"],
            "deploy": {"staging": {"target": "web-staging"},
                       "production": {"target": "web-prod", "approval": "required"}}}
  }
}
```

## A selector decides, the platform runs

1. A selector reads the manifest and the complete change set and prints the matrix:
   `ci_scope.py services --manifest services.json --base <sha> --head <sha> --event pull_request --environment production`
   ([`ci_scope.py`](../scripts/ci_scope.py)) prints `{"include": [...]}` with each
   affected service, its checks, its target and approval for that environment, and the
   reason it was picked; `--github-output` writes it for the next job. A shared path, a
   path no service owns, or incomplete evidence selects every service, as
   [change scope](change-scope.md#encode-a-conservative-fast-path) requires. Where the
   build system has its own [affected targets](affected-targets.md) query, use that.
2. The workflow fans out one job per matrix entry. Each job gets its own status, runs
   in parallel, retries alone and keeps its own record of what went where.
3. Each job calls small step scripts (build, migrate, deploy, smoke test) that also run
   on a laptop with the same arguments, so a failure can be reproduced without CI.

Do not run every deploy from one long orchestrator script: a failure halfway leaves a
partial deploy with no per-service record, nothing runs in parallel, and the
platform's approvals and environment secrets cannot apply to each step.

Share pipeline rules as reusable workflows or shared actions with inputs (service,
environment), one owner each, instead of copying job definitions.

## Environments are enforced by the platform

Give each environment its own secrets and protection rules in the CI platform:
production requires an approval and accepts deploys only from the protected branch.
A selector or script never grants that approval, and a pull request's code never runs
with deploy secrets. Promotion stays the deliberate decision in
[keep CD separate](change-scope.md#keep-cd-separate).

- **Unit-test workflow credentials and permissions.** Add a lightweight static test
  over CI workflow files asserting that every job declares explicit `permissions:`, no
  job that installs or executes untrusted project code (`npm`, `pnpm`, or build steps)
  holds `contents: write` or `secrets.*`, and deploy tokens are scoped to the single
  deploy step after `--ignore-scripts`.

## Make it fast

Measure first: the slowest step, and how long a PR waits to turn green. Then:

- **Cut the suite before buying speed.** A suite grown from many unit tests of helpers
  is usually the slowest part. Audit it, and with the person's approval move its
  behaviour to black-box cases and delete the redundant tests
  ([suite audit](../../tdd/references/suite-audit.md)), before tuning caches,
  splitting jobs or paying for faster runners. Required checks stay unless their
  owner agrees.
- **Scope PR lanes by impact.** Keep every required check. Start with the
  production runtime and add affected platforms, including indirect consumers
  of shared code, generators and build inputs. A shared path resolver may need
  Windows and Linux checks even when no platform directory changed. Run full
  regression before merge for high-risk or unbounded changes. Run the full
  suite on trunk and the wider compatibility matrix nightly or before release.
- **Cheap checks first.** Format, lint, types and static checks run before the test
  suite, so a typo fails in seconds rather than after it.
- **Select conservatively.** Resolve the complete comparison against the actual
  PR base. Fetch missing history when authorized. If history, ownership or
  dependency evidence remains incomplete, run everything. If selection fails
  without a verified full fallback, block the gate.
- **Keep one required result.** Always evaluate the rollup, even after upstream
  failure. Compare the expected jobs with their actual results. Missing,
  cancelled, failed or skipped selected jobs block success. Accept an omission
  only when the selector established that the job was outside scope. A filter
  matching zero tests does not prove the selected behavior.
- **Sharded parallel test jobs under the `changes` + `Check` rollup:** For
  large test suites, shard affected test jobs in parallel (`Test 1..N`) while
  skipping unaffected platform jobs (for example mobile, native, or relay),
  rolling every shard and skipped job into the single required `Check` gate.
- **Shared local/CI `check:changed` graph.** Share one dependency-graph mapper
  between local development and CI so engineers and agents run format, lint,
  typecheck, affected tests, and dead-code checks in parallel bounded by CPU cores
  and available memory (for example `min(cores/2, availMem/6GiB)`), kill hung steps
  by process group on timeout. Matching paths can hide changed contents. Reuse
  a passing summary only for the same candidate, base, selected checks and
  effective inputs, including dependencies, toolchain, environment and policy.
  Retain required checks on the exact head even when a local cache hits.
- **Content-hashed test cache with hit sampling.** Cache test results by input
  content hash so unchanged tests skip in milliseconds, paired with random hit
  verification (for example `--verify-hits N`) that re-runs a sample of cache hits
  to catch hidden nondeterminism or incomplete cache keys.
- **Make slow tests cheaper before splitting them.** Build an expensive fixture once
  per class and copy it per test; fake a slow side effect (the system Trash, the
  network, a browser launch) and keep one real end-to-end test for it; inject a clock
  instead of sleeping. Then split the slowest module into parallel units and start
  the slowest first: the run is never shorter than its longest unit.
- **Size worker counts to the work:** subprocess-heavy tests wait on I/O and can use
  more workers than cores.
- **Cache dependencies** by lockfile hash, and build once and reuse the artifact
  downstream.
- **Cancel superseded runs with run-level concurrency.** For PR workflows, place
  `concurrency:` at the workflow root rather than inside a job so a newer push always
  cancels an older run; job-level concurrency can let an older slow job cancel the newer
  head's run and post stale labels or checks. Stop a job early only when nothing after it
  is useful.
- **Keep a time budget.** Give the PR lane a target, such as five minutes. A run that
  goes over it is a defect: find and fix the slowest step instead of accepting drift.
  Report an overrun as a warning with the slowest jobs named. Do not make time a
  required check: runner speed varies by a minute or two, so it would fail PRs at
  random, and a failing job also turns the run red for every workflow that reacts to it.
- **Alternating A/B benchmarks with noise-floor guards.** Never trust isolated
  single-run benchmarks on a shared or loaded machine. Compare two refs on the
  same host by alternating rounds (`A B`, then `B A`) so thermal or CPU drift
  lands equally on both sides, warn when competing background processes skew the
  run, and refuse to compare `--quick` runs against full runs.
- **Isolated-snapshot 2-tier verification:** when verifying a busy worktree locally
  or offloading heavy builds/tests to a remote build box while editing continues,
  snapshot the tree into a clean temp directory (`mktemp -d` with a cleanup `trap`)
  before running checks so live edits never corrupt an in-flight build; split runs
  into a **fast per-slice loop** (format + lint + targeted tests) and a **full
  milestone gate** (full workspace `--no-fail-fast` + doc/integration tests).
- **Make manual verification selective.** Where supported, offer affected and
  full modes using the same selector as automatic runs. Keep mandatory jobs
  in both modes and widen on uncertain impact. Show the resolved candidate,
  selected jobs and reason so operators can [avoid duplicate dispatches](../../orbyn-workflow/playbooks/pr-iteration.md#before-manual-ci-dispatch).
  Compare queue time, time to first actionable result and runner minutes per
  candidate, including superseded and repeated runs. Investigate expensive
  repeats without imposing a fixed run quota.
- **Never retry a failure into green.** A rerun is only for a named infrastructure
  failure outside the code (a download or registry 5xx, a network timeout), after the
  run finishes, with the cause in the PR. A crash or timeout inside a real test is a
  flaky test, not infrastructure. A proven flaky test is quarantined, with an
  issue and an owner, so it neither blocks PRs nor hides real failures; fix it or
  delete it. An automatic rerun workflow is a retry policy too: limit it to named
  infrastructure jobs, record every rerun, and alert if the rerun fails as well, or the
  flake count stays invisible. See the [bulk method](bulk-failures.md) for many failures at once.
- **Going further:** sharding, required aggregates, cache warming, CI-only build
  profiles, job selection and merge watchers are in [making CI faster](ci-speed.md).
- **Use a merge queue** when several PRs land a day and main breaks from combinations
  that passed alone. It tests each PR on the latest main, so PRs need not re-run after
  every merge.

## Keep regression selection current

For a growing suite, assign existing checks to the decisions they inform.
Preserve required checks and the project's escalation rules for uncertain
impact. A proposed rotation grants no scheduling, spending or release authority.

- **Per change:** select affected consumers, including persisted state and
  background effects. Bring a rotating case forward when its risk changes.
- **Rotation:** use an existing authorized budget for less frequent interruption,
  ordering and long-session cases. Prefer consequential gaps with the oldest
  matching evidence. Report missed coverage and the next candidate.
- **Release:** check the actual package and relevant upgrade or recovery paths.
  Keep simulated results separate from native or live evidence.

For example, a change to reconnect handling pulls a long-session retry case
into the affected checks. If two cases now appear redundant, demonstrate which
remaining assertion catches the original failure before proposing retirement.
Keep distinct platform or order risks. Revisit the selection after an escaped
regression and preserve the original failure when triaging a flaky result.

## Keep main green and visible

A PR lane that runs less than the main branch lets main go red without blocking anyone.
Nobody is waiting on that run, so nobody looks. In one project the browser suite stayed
red on main for 11 pushes, about 20 hours, because nothing said so.

- **Alert on a red main run.** A small workflow on the completed CI run, for the main
  branch only, opens one issue ("CI is red on main") with the run, the commit, the failed
  jobs and the merged PR. Further red runs add one comment each, keyed on the run id so a
  rerun event cannot duplicate it. A green run closes the issue. Ignore cancelled and
  skipped runs.
- **Keep it quiet.** Wait for a retry the pipeline will make itself instead of alerting
  on the first attempt. Do not let an older run that finished green close the issue while
  a newer run on main is red.
- **Treat the workflow as untrusted-input code.** It runs from the default branch and
  checks out only its own scripts. Commit and PR titles are data: pass them as
  environment or JSON, never into a shell string, and show them as inert code.
- **A lost event is possible** (a platform outage can drop the push event). A nightly
  run on main covers it.
- **A merge queue is the stronger fix, with a cost.** It runs the checks on every entry,
  so the full suite per merge is minutes the PR lane never paid (about 29 against about 6
  in one project). Decide it with the open-PR volume and the suite's flake rate in
  hand: a flaky shard blocks everyone.

## Lint code whose build needs staged files

A package left out of CI because its build script requires generated binaries or
resource folders can still be linted. First confirm the build script only checks
that those files exist. Then, in the lint job, create empty stand-ins with the expected names, then
run the formatter and linter. Trigger the job on changes to the package and to the
shared inputs it is linted against (root lint config, toolchain file, lockfile), and
prove it on a fresh checkout with nothing staged. Stand-ins prove lint
only, not a working build. Where the linter does not type-check, add the language's
type check, with minimal valid stand-ins for any file it reads (for example JSON a
module imports).

## Gate formatting on the whole-workspace check

Run the formatter's whole-project check in CI, such as `cargo fmt --all --check` or
`prettier --check .`. Where the tool only lists unformatted files, keep its own exit
status too: `out=$(gofmt -l .) && test -z "$out"`, since `test -z "$(gofmt -l .)"`
passes when gofmt fails on a syntax error. A job that formats only the changed files
depends on its file filter: a filter or glob that misses new paths or folders skips
those files and still exits 0. Format locally with the same whole-project command
before the commit.

## Hold size and structure limits

Where a repository caps file or module size, or dependency direction, against a
checked-in baseline, run that check before every PR and again after the last review
fix, since fixes grow files too. When a change pushes a file over its limit, move the
growth into a sibling module in the same PR instead of raising the limit. Only lower
a baseline yourself; raising one needs the repository owner or its documented
process. To add tests to a file at its limit, put them in a new test module. If those
tests need a private helper, widening its visibility on its existing line (in Rust,
`fn` to `pub(crate) fn`) keeps the file within its limit but exposes the helper more
widely; name that trade-off in the PR.

- Never leave a guardrail workflow disabled because of pre-existing violations;
  baseline exact current debt in a shrinking-only manifest so CI stays green on
  `main` and blocks new regressions on every PR.
- **Agent context-budget CI ratchet.** Store a tiny checked-in JSON snapshot of
  always-loaded agent context (`AGENTS.md`, system prompts, skill headers), enforce via
  unit test that the JSON matches measured sizes, and fail CI when a PR grows any value
  above its `main` merge parent (`HEAD^1`) unless a maintainer adds an explicit opt-in
  label (for example, `agent-context-increase`); see
  [prune instructions](../../orbyn-setup/references/prune-instructions.md).
- **One sticky, self-updating PR report comment:** When CI posts metrics,
  payload budgets, or test-delta reports on a PR, tag the comment with a stable
  HTML marker + head SHA (for example `<!-- pr-report -->` /
  `<!-- pr-report-sha:<sha> -->`) and update that single comment in-place on
  every push (or delete it when nothing triggers) rather than spamming new
  comments. Put the top-line `Baseline | This PR | Delta | Ceiling | Status`
  table at the top and collapse detailed rows inside `<details>`.
- **Reject committed PR-only media in CI:** add a fast lint/CI check (such as
  `git ls-files` on PR-asset paths) that fails immediately if temporary review
  screenshots or recordings were committed instead of uploaded to the PR host.

## Catch case-only path collisions

macOS and Windows file systems ignore letter case by default; Linux does not. Two
tracked paths that differ only in case, such as `Banner.tsx` beside `banner.tsx` or
folders `Foo/` beside `foo/`, build on a Linux runner and break a checkout elsewhere.
Check every tracked path and folder, not only the PR's diff, since a new file can
collide with an old one. This fails when it finds a collision:

```sh
cd "$(git rev-parse --show-toplevel)" || exit 1
export LC_ALL=C
dir=$(mktemp -d) || exit 1
git ls-files -z > "$dir/z" &&
  tr '\0' '\n' < "$dir/z" > "$dir/paths" &&
  awk -F/ '{p=""; for (i=1;i<=NF;i++) {p=p (i>1?"/":"") $i; print p}}' "$dir/paths" > "$dir/all" &&
  sort -u -o "$dir/uniq" "$dir/all" &&
  tr '[:upper:]' '[:lower:]' < "$dir/uniq" > "$dir/lower" &&
  sort -o "$dir/sorted" "$dir/lower" &&
  uniq -d "$dir/sorted" > "$dir/dupes" &&
  dupes=$(cat "$dir/dupes")
status=$?
rm -rf "$dir"
test "$status" -eq 0 || { echo 'collision check failed to run'; exit 1; }
test -z "$dupes" || { printf 'Case-only collisions:\n%s\n' "$dupes"; exit 1; }
```

`-z` keeps paths unquoted. Each step writes a file, and the next runs only if it
succeeded. No pipeline hides a failure, so a failed or missing tool fails the check
instead of passing it. It does not
handle paths that contain a newline, and with `LC_ALL=C` `tr` folds ASCII letters only; for
non-ASCII names, compare with a script that applies Unicode case folding. Run it as
a cheap required step when no macOS or Windows job builds the change. Names that differ only by extension (`Banner.tsx` beside `banner.ts`) pass this
check but can still break an extensionless import such as `./Banner` on those
systems; give a logic file a name that differs from its component by more than case.

## Fewer runs per PR

Every push is a full run, so the cheapest run is the one that never happens:

- Push one batch of fixes, not one commit per comment.
- Keep review rounds converging ([make review rounds converge](../../orbyn-workflow/references/engineering-scope.md#make-review-rounds-converge)).
- Let a standing user instruction cover a low-risk class of PR, such as docs-only PRs
  when every check is green ([merge only on the user's instruction](../../orbyn-workflow/playbooks/opening-a-pr.md#merge-only-on-the-users-instruction)).

A pre-push hook catches cheap failures before they cost a run. Instruction lines get
skipped by agents and people; a hook does not. Make it opt-in, mirror the cheap-checks job
exactly, run only the checks for the changed paths, never build or test, and print a
line when it skips a check it cannot run instead of passing silently.

Track time to green per PR, rounds per PR and the flaky-test rate, not only run
length. Waiting usually costs more than running.
