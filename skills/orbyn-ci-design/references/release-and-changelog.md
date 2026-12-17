# Releases, SemVer bumps and changelogs

Use when choosing a semantic version, drafting changelog sections, writing
release notes, or preparing a release tag. Drafting release text or calculating
a version never grants authority to tag, push, publish a package, or deploy;
wait for explicit maintainer confirmation before any external release action.
Follow the consuming repository's release policy when it sets stricter rules.

## Pick the version from the diff

Inspect the full range since the previous release tag rather than guessing from
commit volume: locate the latest tag with `git describe --tags --abbrev=0`, then
review the commit list and changed files between that tag and `HEAD`. When no
prior tag exists, confirm the baseline commit with the maintainer first.

Evaluate every change visible on the public contract: exported symbols, CLI
subcommands and options, config schema, environment variables, wire or storage
formats, exit/error contracts, default behavior, and supported runtime or OS
floors. The single highest observable impact decides the release number—one
breaking change overrides any number of bug fixes.

| Observable change in diff | `>= 1.0.0` bump | `0.x` policy (document once) | Notes |
| --- | --- | --- | --- |
| Incompatible public API, CLI, config, format, or default change; removal of deprecated feature; higher minimum runtime/OS | `MAJOR` | `MINOR` (lead with breaking notice) | Callers must adjust before upgrading. |
| Backward-compatible capability or new deprecation warning | `MINOR` | `MINOR` | Warn for at least one cycle before removing. |
| Backward-compatible bug fix, behavior-preserving security patch, or API-neutral speedup | `PATCH` | `PATCH` | If a security fix alters behavior or adds flags, apply the higher row. |
| Internal cleanup, docs-only edits, or invisible dependency bump | None alone | None alone | Leave out of user-facing changelog entries. |

Pick one pre-1.0 rule per repository (usually `MINOR` for breaking edits on
`0.x`, marked clearly) and document it so contributors do not guess differently.
Never hide a breaking change inside a `PATCH` because it feels small or corrects
buggy behavior that callers relied on.

## Write changelogs for upgraders

Follow Keep a Changelog structure: keep an empty `## [Unreleased]` section at
the top, date each release with ISO `YYYY-MM-DD`, and group bullets in fixed
order—`Added`, `Changed`, `Deprecated`, `Removed`, `Fixed`, `Security`—dropping
empty headings.

- **Describe user effects, not internal refactors.** State what callers observe
  ("Reject duplicate invoice IDs during import") rather than code mechanics
  ("Split validation helper").
- **One change per bullet, verb first.** Start with `Add`, `Change`,
  `Deprecate`, `Remove`, or `Fix`, and put exact flags, settings, or commands in
  inline code so upgraders can search for them.
- **Make breaking changes actionable.** Put them first or prefix with
  `**Breaking:**`, state prior behavior, new behavior, and the exact migration
  command or edit. Name the planned removal version on every deprecation.
- **Keep security entries safe.** Report affected versions, practical impact,
  and the patched version without publishing exploit recipes; follow the repo's
  disclosure process.
- **Keep release notes scannable.** Lead with required migration actions, follow
  with key highlights, and link to the full changelog.

## Pre-tag checklist

Run these checks in order before cutting a tag:

1. **Clean tree and remote sync:** confirm `git status --porcelain` is empty,
   run `git fetch`, and verify the branch is neither ahead nor behind the
   intended upstream ref.
2. **Verified candidate commit:** run the repository's test, lint, and build
   commands on the exact commit being tagged and record the outcomes.
3. **Changelog and version strings aligned:** move `Unreleased` entries under
   the new version heading (keeping an empty `Unreleased` heading above and
   updating compare links if present), then grep the codebase for the prior
   version string to catch missed manifests, constants, or docs.
4. **Annotated tag matching convention:** inspect `git tag --list` for the
   project's prefix (`v1.2.3` vs `1.2.3`), create an annotated tag
   (`git tag -a <tag> -m "Release <tag>"`, adding `-s` when signing is
   required), and verify tagger/message via `git cat-file -p <tag>`. Never
   force-move or reuse a published tag; cut a follow-up patch instead.
5. **Explicit single-tag push after approval:** show the tag name, target commit
   SHA, and remote to the maintainer and wait for explicit confirmation, then
   push only that tag (`git push origin <tag>`). Never run `git push --tags`,
   which leaks unrelated local tags.
6. **Maintenance patches on older lines:** to ship a hotfix for an earlier
   release after incompatible changes have already landed on `main`, start a
   maintenance branch directly from that older tag, port only the fix, and cut
   the patch tag from that branch.

## Contributor attribution

Check the project's credit rules before listing names in release notes. Gather
candidates from Git log and PR records as a private working list (never publish
raw emails), then verify each handle belongs to a real human—automated bots and
coding-agent trailers can resolve to ordinary user-typed accounts. Exclude bots
and agents from thanks, leave genuinely unresolvable authors unguessed, never
substitute the merger for a missing author (check PR commits after squash
merges), and never include agent attribution in tags, changelogs, or release
notes.
