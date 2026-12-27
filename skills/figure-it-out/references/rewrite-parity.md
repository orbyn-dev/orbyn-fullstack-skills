# Prove a rewrite against the original

Use when a unit, service or whole app is rewritten, in another language or the same
one, and "done" means "behaves like before". The original's recorded behaviour is the
specification. A rewrite with no recording can only be argued about, never checked.

## Settle the equivalence bar first

Ask the user before recording, and write the answers into the task record:

- What counts as equal: exact bytes, or equal after named normalisation (key order,
  float formatting, whitespace, error text).
- Which edges are contract: exit codes, error messages, log lines, config and wire
  formats, flags, routes and status codes.
- For numeric code, the float tolerance the user picked. A tolerance covers floats
  only: integers and strings compare exactly, and so does the spelling of a number
  (`3` is not `3.0`).
- For each unit, the end state of its glue: `replace` (the new code takes over and the
  original is deleted at cutover), `bindings` (callers keep calling the new code through
  the bindings for good, so that surface becomes public API) or `scaffold` (the bindings
  are temporary and are deleted at cutover). It decides how much to polish the glue.

## Record from the outside

- A CLI: arguments, stdin and environment in; stdout, stderr, exit code and written
  files out. A server: requests in; status, the headers that matter and bodies out. A
  library: calls to the public API with their results and errors.
- Record in an isolated environment: a sandbox database, fake credentials, no outbound
  effects. A recorded workload must never write to production.
- Record side effects too. If the original sends mail, calls webhooks or APIs or writes
  a database, point those at local capture endpoints and a sandbox database, and store what
  arrived as part of the expected output. Reset the database to a known state before each
  recorded run and dump it after; the replay resets, runs and compares the dumps. The reset
  and dump commands depend on the database, so ask the user for them when it is not a local
  file.
- Take inputs from the existing tests, documented examples, real workloads and every
  deliberate failure (`throw`, `raise`, an error return). Add the semantic traps of the
  language pair from [language guidance](../../language-best-practices/SKILL.md), for
  example [porting into Rust](../../language-best-practices/references/rust.md#porting-into-rust).
- Find what varies by itself: run the original at least twice per case, changing the
  clock, random seed and hash seed between runs—separating the passes by more than one
  second when output uses whole-second timestamps so coarse clocks actually advance.
  Whatever differs is not behaviour to preserve: a timestamp or id, lines that arrive in
  another order, a stretch whose length changes. Mask it in the stored expectation; the
  rewrite's code stays untouched. Ask the user whether each ordering or length difference
  is contract, because those are the cases a rewrite can genuinely break.
- Where timestamps, PRNG draws, or generated IDs (including UUIDs created at module load
  time or across worker threads) must match across the boundary instead of being masked,
  pin the clock, PRNG, and ID stream behind a deterministic replay stub during recording
  and verification while keeping the real system generator wired for production. Pass
  unpinned monotonic time sources explicitly as inputs.
- Before porting anything, replay the original against its own recording: it must
  pass every case.
- When the original has no tests, keep the recording: it is now its characterization
  suite.

## Move one unit at a time behind a front door

1. The new entry point owns the edge early and hands everything not yet ported to the
   original: re-run the old CLI with the same input, or proxy unported routes. It must
   replay every case before the first unit moves.
2. Count how many cases still reach the original. That number falls with each unit and
   never rises.
3. Port each unit close to the original's shape and error paths first. Refactor toward
   the new language's idioms in a later step, with replay green before and after.
4. Keep a per-unit switch back to the original until the last fallback is removed.
5. When replay goes red, rerun only the named case, change one thing, get it green,
   then rerun everything.

Units with no dependency on each other can go to children in parallel within the
resolved harness limits; the lead wires and replays them one at a time, and turns each
repeated mistake into a recorded rule or test.

## Keep a port map and a rules record

A port of more than one unit outlasts a session. Keep two short files in the task record
and read both at the start of every session.

- **Map.** The goal, every unit with its state (`open`, `claimed by <session> <date>`,
  `done` with its replay result), open questions and what is out of scope. Before editing,
  a session claims a unit with both the cases it plans to close and the paths it will touch;
  parallel sessions read active claims first and pick work on disjoint paths so edits never
  collide, renewing the timestamp at checkpoints. The map is the plan; at each checkpoint,
  also write the measured state next to it: per unit, what runs in the new code and what
  still falls back, case counts, the last replay result and whether the original changed
  since it was recorded. Where the two disagree, the measured state wins and the map is
  corrected.
- **Rules.** One sentence per behaviour the user has corrected, plus any decision that must
  hold across slices ("keep the config file format"). Read it before each unit and add to
  it the moment the user corrects the port, so the next unit and the next agent keep it.
  Turn each repeated mistake into a rule here or a test.

## Rules that keep the proof honest

- When the rewrite and the recording disagree, fix the rewrite. A recorded case changes
  only with the user's approval and a written reason.
- A failing case is never fixed by loosening a tolerance or adding a mask.
- Every deliberate failure in the original is reached by at least one recorded
  failing case. A crash in the new code never matches a recorded error.
- Never swallow or replace an error on its way out—for example by eating it inside a
  retry loop or collapsing it into a catch-all error enum—unless the original does the
  same.
- For nondeterministic external dependencies, capture approved replies once and replay
  them offline against an independent expected count. Mutate a request to prove the
  replay stub withholds its reply on an unrecorded call; never infer coverage from a
  plan alone.
- Recordings cover only what they exercised. Report the inputs and edges they did not
  reach, next to the replay counts.
- When re-recording a corpus—after an upstream source edit, a pinning update, or newly
  captured stubs—include every prior recording option together with every earlier
  manual, test-derived, and fuzzer-retained input set. Re-recording without accumulated
  inputs silently drops prior regressions and creates false-green gates.
- A hand-translated rewrite or whole-app build (written without generated unit-bridge
  scaffolding) clears its gate only when both static/build hygiene (formatter, lints,
  unit tests, zero unimplemented stubs, and no assertions or tests deleted since the
  last passing gate) and a fresh local black-box replay of every recorded case against
  the current built artifact pass, alongside any migration obligation checklist. Never
  treat an old passing log or a unit-only build as an active gate.
- Once nothing falls back, replay against the new build alone is the gate. Add it to CI
  only if the user wants that; from then on internals may diverge from the original's.

While both builds exist, replay the original and the new build against the same cases
on a schedule if the user wants it in CI. A case that fails on the original means it
changed after recording: record again, then port the change. A case that fails only on the
new build is a port bug.

Report replay counts, how many cases still fall back, speed against the original where
speed was a goal, and every known behaviour difference. The user decides the cutover
and when the original is retired.

## Tools

Use the project's existing recording or snapshot tool first. A project that already
has [rust-anything](https://github.com/erkamyaman/rust-anything) installed for a
port to Rust can use its record, diff, replay and gate steps as this method's evidence.
Its `setup` command registers an MCP server in the user's agent configurations
([README](https://github.com/erkamyaman/rust-anything/blob/94a9f2d012c68cd1ad8067f21037357cdd6bcf5f/README.md)),
so installing it needs the user's approval like any other install.

## Source

Adapted from rust-anything by Erkam Yaman, MIT,
[`skills/rust-anything`](https://github.com/erkamyaman/rust-anything/tree/94a9f2d012c68cd1ad8067f21037357cdd6bcf5f/skills/rust-anything)
at `94a9f2d`, observed 18 November 2026; licence in
[`rust-anything-LICENSE.txt`](rust-anything-LICENSE.txt). Rewritten for any
language pair, with the tool optional. Updated 29 November 2026 from
[`f887e50`](https://github.com/erkamyaman/rust-anything/tree/f887e503a7a2cfb28e186541d337d165a863776b/skills/rust-anything)
(end state, side effects and database comparison, port map, rules record, drift
replay), reviewed 18 December 2026 at
[`e32227075e53`](https://github.com/erkamyaman/rust-anything/tree/e32227075e536cf1075d6e4df92f29334c963ace/skills/rust-anything)
(path-disjoint map claims, preserving outgoing errors, offline replay stub checks),
and reviewed 28 December 2026 at
[`2cf22c7830cb`](https://github.com/erkamyaman/rust-anything/tree/2cf22c7830cb6895a530a72481390dd4a730cfe9/skills/rust-anything)
(deterministic ID/clock pinning, full-corpus re-recording with prior inputs,
replay-gating hand-translated builds).
Upstream is MIT-only (`LICENSE-MIT`, verified at `2cf22c7830cb`; a prior temporary
Apache-2.0 dual-licence was removed), and its text matches the stored licence file.
