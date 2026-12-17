# Dependency upgrade safety

Third-party package bumps bring outside code into the build and deserve the same
verification rigor as authored changes. State the concrete trigger first—a
security advisory, end-of-life schedule, needed capability, or a confirmed
upstream bug fix—and select the smallest version that satisfies it. Never bump a
library blindly to chase an uninvestigated failure; reproduce and isolate the
defect first. New package adoption belongs in
[stack selection](../../orbyn-stack-selection/SKILL.md), and runtime or language
migrations require their own migration plan.

## Discipline: one package, one major step

- **Isolate each upgrade:** move one dependency per change, and step one major
  version at a time so any regression points to a single package. Avoid bundling
  bulk upgrades right before a release.
- **Read every intermediate release note:** review changelogs, release notes,
  and upgrade guides for *every* version between current and target—never skip
  intermediate majors or minors. Check explicitly for removed APIs, renamed
  options, changed defaults, raised runtime minimums, and dropped platform
  support.
- **Baseline before touching files:** run the repository's tests, lint, and
  build before editing manifests, and record any pre-existing failures so
  upgrade regressions stay unmistakable.

## Apply and verify

1. Update the version constraint in the project manifest, then regenerate the
   lockfile using the repository's native package manager (`npm`, `pnpm`,
   `pip`/lock tool, `cargo`, `go`, etc.). Never delete a lockfile to clear a
   merge conflict without auditing everything a fresh resolution moves.
2. Audit the full lockfile diff (see below), not just the single edited manifest
   line.
3. Re-run the exact baseline test, lint, and build suite. Repair only call sites
   broken by the upgrade; never silence, skip, or delete failing tests to make
   CI green. Record any unavoidable behavior change (such as altered defaults or
   timeouts) in the PR summary.

## Transitive lockfile diff audit

Inspect every modified lockfile entry for hidden supply-chain or runtime risks:

- **Unexpected transitive major jumps:** confirm whether project code imports
  the package directly, and verify its parent dependency declares compatibility
  with the new major.
- **Duplicate package versions:** multiple resolved copies increase bundle size
  and can break singleton state or runtime type identity; call them out
  explicitly.
- **Unfamiliar new dependencies:** verify newly introduced packages and their
  maintainers before accepting them.
- **Changed registry URL, source origin, or integrity hash:** any unexpected
  origin or checksum change on an existing version is a supply-chain red
  flag—investigate and confirm before trusting, and never disable integrity
  verification.
- **New install or lifecycle scripts:** read every newly added
  `preinstall`/`install`/`postinstall` (or equivalent build hook) script in
  full.

## Lockfiles, version ranges and pre-1.0 rules

- **Applications:** commit the lockfile so production builds resolve exact
  verified hashes; keep the manifest on the project's standard range syntax.
- **Published libraries:** declare the compatibility range you actually test
  against instead of pinning one exact version that traps downstream consumers.
  Raise the lower bound to the tested minimum, and reject open-ended ranges
  (`*`, `latest`, or unbounded `>=`) that silently admit future breaking majors.
- **Pre-1.0 minor bumps are breaking:** while major is `0`, SemVer permits
  incompatible changes in minor releases (`0.x` -> `0.(x+1)`), so bound ranges
  accordingly and treat `0.x` minors with major-upgrade care.

## Security advisories

Prefer the project's existing advisory job or native audit tool (`npm audit`,
`pip-audit`, `cargo audit`, `govulncheck`) when installed; otherwise verify
manually against the upstream advisory and note that the check was manual.
Prioritize upgrades when the vulnerable version range matches what is installed
and the affected code path is reachable. Urgency justifies acting promptly, not
skipping release notes or tests. When a fix exists only in an unadoptable major
release, check for a backported patch on the current major or document a bounded
mitigation.

## Single-commit rollback note

Keep the manifest edit, lockfile update, and any minimal compatibility fixes in
one focused commit or PR so `git revert` restores both manifest and lockfile
cleanly together. Include a short rollback note in the PR listing the prior
version, the revert-and-reverify steps, and any one-way side effect (such as a
new stored file format or schema written by the upgraded library). When a
one-way format change exists, plain revert is unsafe—plan a migration before
merging.
