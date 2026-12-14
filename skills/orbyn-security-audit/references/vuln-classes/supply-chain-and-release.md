# Supply chain and release

Use during an explicitly requested local source audit ([audit protocol](../protocol.md)) alongside [CI/CD supply chain](../threat-model/architectures/cicd-supply-chain.md). Each class lists where it lives in code, what proves it at `path:line`, the traps that make a candidate false, and the fix at the owning boundary ([remediation patterns](../../../orbyn-security-remediation/references/finding-patterns.md)).

## Privileged CI triggers and expression injection

- **Where it lives:** workflow triggers (`pull_request_target`, `workflow_run`, issue-comment hooks), `run:` scripts interpolating `${{ github.event.* }}`, and writes to `GITHUB_ENV`, `GITHUB_OUTPUT`, `GITHUB_PATH`, or `GITHUB_STATE`.
- **Proof:** at `path:line`, an external PR or fork checks out untrusted code on a workflow holding secrets or write tokens, untrusted branch/title/comment expressions expand directly into a shell command, or multiline event/artifact data writes into `GITHUB_ENV`/`GITHUB_OUTPUT`/`GITHUB_PATH` without a random heredoc delimiter, injecting variables or path entries.
- **False-positive traps:**
  - `pull_request_target` checks out strictly the base ref and never builds, installs, or executes PR-modified scripts.
  - Untrusted fields pass only through step `env:` variables that are double-quoted inside the shell, never inline `${{ ... }}` or multiline env files.
  - `pull_request` jobs from forks run read-only without repository secrets.
  - Event values written to runner files are validated against strict single-line character allowlists before append.
- **Fix:** isolate untrusted builds from privileged jobs, map expressions into quoted `env:` bindings, use randomized delimiters or reject line breaks on runner files, and set least `permissions`.

## Workflow permissions, credential scoping, and concurrency

- **Where it lives:** `.github/workflows/*.yml` job-level `permissions:`, `secrets.*` references on build/install jobs, and PR workflow `concurrency:` placement.
- **Proof:** at `path:line`, a CI job omits explicit `permissions:` (inheriting broad defaults), a job running `npm`/`pnpm`/build steps over untrusted project code holds `contents: write` or `secrets.*`, deploy tokens span steps outside the deploy step without `--ignore-scripts`, or a PR workflow sets `concurrency:` at the job level rather than the workflow root, letting a slower older job cancel a newer head's run and post stale labels or checks.
- **False-positive traps:**
  - A lightweight static test over CI workflow files asserts every job declares explicit `permissions:` and no job executing untrusted project code holds `contents: write` or `secrets.*`.
  - Deploy credentials are scoped strictly to the single deploy step after `--ignore-scripts`.
  - PR workflows declare `concurrency:` at the workflow root so a newer push always cancels older runs rather than risking stale labels or checks.
- **Fix:** enforce explicit job `permissions:` and credential isolation with a static unit test over CI workflow files, scope deploy tokens to the single deploy step after `--ignore-scripts`, and place `concurrency:` at the workflow root for PR workflows.

## Automated triage and moderation policy loading

- **Where it lives:** PR triage, labeling, and moderation workflows or scripts that load contribution rules, exemption allowlists, or maintainer lists from the repository.
- **Proof:** at `path:line`, a moderation job reads policy or allowlist files from the PR head/fork, mixes files fetched across different revisions, or treats a missing/malformed policy or allowlist file as empty and proceeds with automated closes, labels, or exemptions.
- **False-positive traps:**
  - Every live run resolves `refs/heads/main` (or the default branch) to one exact commit SHA and loads all policy and exemption files from that single SHA.
  - Missing or malformed policy/allowlist files fail closed and halt automated actions.
- **Fix:** resolve the default branch to one exact commit SHA per run, load every policy and exemption file exclusively from that SHA (never from PR or fork content), and fail closed whenever any required file is missing or malformed.

## CI cache poisoning and OIDC federation scope

- **Where it lives:** workflow `actions/cache`, artifact upload/download steps across jobs, reusable-workflow inputs, and cloud IAM OIDC trust policies (`sub`, `aud`, `iss`).
- **Proof:** at `path:line`, a PR or unprivileged job writes to a cache key or artifact restored later by a privileged release job without digest/producer verification, or an OIDC trust condition uses wildcards allowing fork, PR, or unprotected-branch jobs to assume cloud deployment roles.
- **False-positive traps:**
  - Caches are strictly keyed/scoped by branch trust boundary so protected builds never restore PR-populated caches.
  - OIDC conditions lock `iss`, `aud`, repository, protected branch/environment, and workflow ref with zero wildcard subject prefixes.
  - Artifacts transferred from unprivileged jobs contain purely non-executable test reports validated against strict schemas.
- **Fix:** partition CI caches and artifacts across trust boundaries, bind restored artifacts by immutable digest, and pin exact repository, ref, and environment claims in OIDC trust policies.

## Dependency resolution, lockfiles, and install hooks

- **Where it lives:** `.npmrc`, `pip.conf`, `pyproject.toml`, `package.json`, `Cargo.toml`, `go.mod`, CI install commands, and lockfiles (`package-lock.json`, `pnpm-lock.yaml`, `uv.lock`).
- **Proof:** at `path:line`, private package names resolve via public fallback registries (dependency confusion) or look-alike typosquatting, CI/container builds omit `--frozen-lockfile`/hash verification allowing silent manifest drift, or credentialed build workers run `postinstall`/`preinstall` lifecycle scripts on unreviewed dependencies.
- **False-positive traps:**
  - Scoped registries pin explicit private namespaces, and installs run with `--frozen-lockfile` / `--require-hashes` and `--ignore-scripts`.
  - Floating tags appear only in non-executable docs or local sample snippets excluded from release builds.
  - Actions and base tools are pinned by immutable commit SHA or content digest.
  - Transitive dependencies verify against committed lockfile integrity hashes with fallback public registries disabled.
- **Fix:** bind private scopes to explicit registries, enforce frozen lockfile and hash checks in every build, pin actions by full SHA, and disable lifecycle install hooks on credentialed runners.

## Container layers and build-context secret retention

- **Where it lives:** `Dockerfile`/`Containerfile`, `.dockerignore`, multi-stage copy rules, and bundler/archive packaging scripts.
- **Proof:** at `path:line`, secrets pass via Docker `ARG` or `ENV`, get copied into an earlier layer and deleted later (remaining readable in image history), whole-stage copies pull `.env`/`.git`/credentials because `.dockerignore` omits them, or release bundles ship internal paths or source maps publicly.
- **False-positive traps:**
  - Build secrets arrive solely via `RUN --mount=type=secret` in a single run step and never enter `ENV`, `ARG`, or filesystem layers.
  - `.dockerignore` excludes `.git`, `.env*`, keys, and local configs, and final stages copy an explicit allowlist of built binaries.
  - Source maps upload strictly to a private error-tracking store and are blocked by static hosting rules.
- **Fix:** use ephemeral secret mounts during builds, exclude sensitive files in `.dockerignore`, assemble release artifacts from explicit allowlists, and strip source maps from public bundles.

## Promotion digest substitution and updater rollback

- **Where it lives:** build-to-release promotion pipelines, SLSA/Sigstore/cosign attestation gates, and desktop/service auto-updaters or installers.
- **Proof:** at `path:line`, testing, signing, or promotion references mutable tags or filenames rather than one immutable digest, attestation verification checks only a valid signature without matching subject digest, builder, source ref, and predicate type, or an updater verifies payload bytes while accepting downgraded versions, mismatched channels, or unsigned metadata.
- **False-positive traps:**
  - Every build, scan, attestation, and promotion handoff resolves and verifies the exact SHA-256 artifact digest.
  - Policy verification confirms signer identity, source repository/branch, predicate schema, and artifact digest atomically.
  - Updaters sign an authoritative manifest binding version, target platform, channel, and monotonic rollback floor before staging.
  - Any signature, predicate, or rollback verification error aborts staging atomically before modifying active binaries.
- **Fix:** promote strictly by immutable digest, verify SLSA/provenance claims against expected builder and subject digest, and enforce signed monotonic version manifests in updaters.

## Codegen drift, unpinned vendoring, and ecosystem versioning

- **Where it lives:** committed codegen outputs, vendored `third_party/` trees, base-image package installs, and advisory/allowlist version-comparison logic.
- **Proof:** at `path:line`, released tarballs or generated code diverge from tagged reviewed source (e.g., hidden fixture/base64 decoding during build), vendored libraries or base-image packages carry reachable CVEs outside lockfile scanners, or version comparators misread ecosystem prerelease, epoch, or alias semantics when gating security decisions.
- **False-positive traps:**
  - CI checks deterministic regeneration of codegen outputs against tagged source with zero hidden binary/base64 build payloads.
  - Vendored trees and container base images are tracked in SBOMs and verified outside affected vulnerability ranges or unreachable.
  - Version checks delegate to the target ecosystem's native canonical comparator (PEP 440, SemVer, dpkg/RPM epoch rules).
  - Advisory matching normalizes canonical package URLs (PURLs) so alias spellings never mask affected releases.
- **Fix:** verify reproducible codegen and release tarballs against tagged source, inventory vendored and base-image dependencies, and use ecosystem-native canonical version comparison.

## Plugin capability grants and removal lifecycle

- **Where it lives:** plugin/extension loaders, capability grant stores, reload/update handlers, and uninstall cleanup routines.
- **Proof:** at `path:line`, plugin updates expand requested permissions without re-prompting or allow silent downgrade to older vulnerable releases, disabled or uninstalled plugins retain active host callbacks, hooks, or stored credentials, or host APIs skip checking current active grants at call time.
- **False-positive traps:**
  - Permission deltas on plugin updates trigger explicit re-consent, and version floors reject downgrades.
  - Disable and uninstall paths atomically revoke hooks, tokens, and cached host capabilities.
  - Host bridges verify the plugin's current active grant on every invocation.
- **Fix:** enforce monotonic version checks and re-consent on capability growth, check active grants at every host sink, and revoke hooks, tokens, and handles on disable or removal.

## Source

Independently authored for read-only source review; reviewed for ideas from [cloudflare/security-audit-skill](https://github.com/cloudflare/security-audit-skill) (MIT).
