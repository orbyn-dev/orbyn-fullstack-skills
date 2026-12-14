# Maintainable modules across languages

Use this when a change exposes repeated caller decisions, unclear ownership or
unstable public boundaries. Read the actual import/build graph, representative
callers and supported versions first. Directory names and function length do not
establish a useful module boundary.

## Put a responsibility behind the interface

Write one ordinary call and one failed/interrupted call. Identify the knowledge
the caller must supply: ordering, validation, identity, transactions, cleanup,
error interpretation and compatibility. A useful owner absorbs a coherent subset
of that burden. A pass-through that changes names alone often adds navigation
without hiding complexity; a small adapter enforcing authority can be valuable.

When caller burden or shallow wrappers motivate a refactor, list everything a
caller must know: inputs, invariants, ordering, failures and lifecycle. Compare
that burden with the behavior the module hides. Remove a pass-through that adds
no useful boundary; keep an owner whose removal would spread complexity across
callers. Place seams around actual variation and effects, then verify behavior
through that interface when authorized. Use the project's vocabulary; create a
glossary or durable rationale only for a real recurring ambiguity.

Separate pure domain decisions from effect wiring where the project benefits.
Do not create interfaces for every class or copy one architecture into every
language. Go packages, Rust modules/crates, Python packages, JVM/.NET assemblies
and JavaScript modules enforce different visibility and compatibility rules.
Use the relevant local language reference before selecting an enforcement tool.

## Preserve change boundaries

- Keep one authoritative representation of a lifecycle. Derive presentation
  state; do not synchronize independent copies of the same domain status.
- Put public schema/error meanings at the actual interface. Keep framework and
  vendor details behind the effect adapter when callers should not depend on them.
- Introduce a seam for a demonstrated variation, effect or ownership boundary.
  Avoid a generic strategy/plugin framework for one concrete implementation.
  The same holds for an option or a compatibility path: each needs a current
  consumer, or it goes.
- For a dependency cycle, trace the shared decision before adding a barrel file
  or service locator. Move that decision to its real owner, then migrate callers.
- Record compatibility for published packages, released clients and stored data.
  A monorepo search cannot inventory consumers outside the repository.

## Package conventions

Language-neutral; TypeScript shown. Where the language lacks the feature, keep
the intent.

- **One public entry point.** In TypeScript, `index.ts` re-exports the supported
  surface and `package.json` `exports` allows nothing deeper.
- **A types-only file** (`types.ts`) holds the contract with no runtime code, so
  consumers import it without pulling in an implementation.
- **Tests at package level** in `tests/`, not mixed into `src/`.
- **A README per package** stating its contract, its consumers and "Known
  limitations". Update it in the same commit as the behavior.
- **No new module-level globals or singletons** for shared state. Hang state on a
  service or instance that the caller creates and passes in.

## Operation rules

- **Publish at the commit point.** Emit state changes and notifications only
  after the operation commits. A failed or rolled-back attempt tells no one.
- **Enforce where the decision is made.** A rule lives in the operation that
  performs the action, not in a prompt filter, a wrapper or the UI. Those can
  stay as hints; none of them is the check.
- **Limit the complete result.** Apply byte, token, item and time limits to the
  final assembled result, not to each part. Parts that fit can still add up to
  too much.
- **Enforce `Required<Contract>` payload budgets and on-demand bulky output.**
  Verify byte and row payload budgets in integration tests whose opt-in/config
  objects are typed `Required<Contract>` (or an equivalent exhaustive struct
  check) so any new field added to a wire or API contract must be budgeted and
  tested; keep bulky raw output (command logs, inline file diffs, full tool
  bodies) off default snapshots and fetch it on demand.

## Multi-surface and adapter completeness

When a capability spans multiple client surfaces, adapters/providers, or
connection modes (local/remote):

- **Define the shared contract once.** Put the schema, operations, and error
  meanings in one owning contract rather than duplicating interpretations across
  clients or transports.
- **Account for every adapter and provider.** Every implementation of that
  contract must handle the capability or provide an explicit `"not supported"`
  branch—never leave an adapter silently ignoring or dropping the operation.
- **Expose capabilities as shared service methods.** Keep user-triggered
  operations in service methods reachable by UI, CLI, and tools rather than
  embedding domain logic inside inline UI event handlers.
- **One shared UI primitive layer and agent-addressable states.** Keep controls
  in one shared, token-backed primitive layer with clean landmarks, zero hidden
  duplicate DOM controls, and deterministic addressable routes/modals rather
  than duplicating surface-specific controls.

## A small review table

| Question                       | Useful evidence                           | Warning sign                                      |
| ------------------------------ | ----------------------------------------- | ------------------------------------------------- |
| What does the module own?      | One invariant and real callers            | Callers repeat hidden ordering rules              |
| What may depend on it?         | Public entrypoint and import direction    | UI/vendor code imported into the domain           |
| How does it fail?              | Stable error meaning and cleanup owner    | Catch-all success or silent partial effect        |
| What can change independently? | A real variation or deployment boundary   | One package per directory with no independent use |
| How will migration finish?     | Caller inventory and retirement condition | Permanent duplicate internal models               |

Return the selected boundary, representative usage, trade-off and migration
order. Check source dependencies and authorized behavior at that boundary; a
clean dependency graph alone does not prove runtime behavior. Small clear edits
retain their scope rather than triggering a redesign.

[The polyglot example](../examples/polyglot-contract.md) connects Python, Go and
SQL without turning a language style preference into an architecture mandate.

## Evidence basis

Reviewed 24 October 2026. The [Go module guide](https://go.dev/doc/modules/layout)
and [Rust API guidelines](https://rust-lang.github.io/api-guidelines/checklist.html)
illustrate language-specific visibility and public API concerns. This local
method and its examples are independently authored; the links are update pointers.
