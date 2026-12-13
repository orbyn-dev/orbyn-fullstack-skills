# Feature

The lead owns the outcome and design, delegates substantial implementation and
reviews and verifies the result under the parent [workflow](../SKILL.md).

1. State the user outcome, inputs, data ownership and failure states. Trace
   existing behavior with `how` and use `architect` for consequential contracts.
   For consequential unresolved protocol/lifecycle/platform/performance assumptions,
   use [comparative research](../../orbyn-research/references/comparable-implementations.md)
   before fixing the contract. Reuse sufficient local precedent; routine known work
   does not require browsing.
   Before writing code, name the folder it belongs in: a feature or capability folder,
   never a catch-all. Split a file before it crosses the project's size cap, not
   after. A new project starts with capability folders and a front door per folder
   ([target rules](../../architect/references/folder-refactor.md#2-write-the-target-rules),
   [vertical codebase](../../architect/references/vertical-codebase.md)).
2. Write the throughput checkpoint before dispatch. Resolve blocking facts and
   choose disjoint owned paths or one owner for coupled code. Designate the
   [worktree’s gates](../../orbyn-ci-design/references/change-scope.md#designate-gates-for-the-feature-worktree):
   named affected checks, exclusions and widening triggers; refresh them as the
   diff changes. Do not assign a whole-repository suite to every delegate.
3. Delegate implementation with the chosen data shape, file scope, authorized
   checks and completion condition. Preserve permission and recovery behavior.
   Order an API and its UI so the routes come first; a UI child working before
   then uses fixture or sample data and writes no guessed client
   ([architect design rules](../../architect/SKILL.md#design-rules)).
4. Inspect the diff and affected callers. If the design remains contested, use
   `interrogate` for a bounded challenge within the same model/child limits. Route corrections to the same child.
5. Perform authorized checks proportional to the changed contract and inspect
   the requested flow. Compare the new behavior with existing black-box cases at
   its edge. Extend a case where possible and [choose a new test](../../tdd/SKILL.md#choose-the-test-black-box-first)
   for uncovered behavior. Report missing surface/runtime evidence explicitly.

Only a [small clear edit](../references/lead-contract.md#small-clear-edit) stays
direct; implementation goes to a worker once the design is chosen. A child completes its owned implementation
without further delegation. Delivery remains within the user's requested scope.

For user-facing work, deliver the actual review route/artifact and relevant
interaction evidence using the [preview method](../../orbyn-ui-design/references/prototypes.md).
A mock is a design aid; complete the real API/state/frontend connection for an
implementation request. State demo versus integrated behavior explicitly.
