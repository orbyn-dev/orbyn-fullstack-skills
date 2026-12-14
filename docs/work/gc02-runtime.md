# Pin workspace helpers to a runtime revision

The workspace launcher is opt-in. Existing harness files, Git roots and
absolute helper paths stay in place. Keep the runtime store on a local disk
in a directory owned by the operator, outside worktrees and existing cleanup
roots. Use Python 3.11 or later and an already fetched, reviewed Git commit.

```sh
python scripts/workspace_runtime.py --store <store> install <library-checkout> <full-commit>
python scripts/workspace_runtime.py --store <store> activate <full-commit>
python scripts/workspace_runtime.py --store <store> run --task <stable-task-id> harness resolve --target <target> --workspace <library-checkout> --host codex
python scripts/workspace_runtime.py --store <store> run --task <stable-task-id> workspace --library <library-checkout> check --target <target>
python scripts/workspace_runtime.py --store <store> run --task <stable-task-id> retirement report --workspace <library-checkout>
```

The launcher exports tracked runtime files from the exact commit into a staging
directory, probes the three helper entry points with `--help`, and publishes it
under `releases/<full-commit>`. Activation verifies its SHA-256 inventory and
probes the helpers before committing the new selection in `state.json`. Use a
trusted local checkout and a full commit ID. The local inventory detects damage
in the operator-owned store.
Pass the real checkout explicitly for options that select the workspace.

For a controller-managed launch, pass the same local preference files used by
[guided setup](gc03-preferences.md) and [rollout eligibility](gc04-staged-rollout.md).
Put the preference options before the helper name. `--shared` and `--repository`
are optional and require `--host-dir`.

```sh
python scripts/workspace_runtime.py --store <store> run --task <stable-task-id> --host-dir <private-directory> --shared <owner-choices> --repository <repository-restrictions> harness resolve --target <target> --workspace <library-checkout> --host codex
```

Before persisting a new pin, the launcher previews `pinned-runtime` using the
verified release it would pin, including a verified fallback. A disabled or
incompatible preview stops the launch and leaves the task unpinned. A controller
can keep using the existing legacy helper paths on hosts that have not opted in.
An explicit manual `run` with only the store and task keeps the direct-launch
behavior shown above.

Activation changes the default for new task IDs. To resume, run the launcher
against the same store with the same task ID. Existing pins continue to use
their recorded revision when the host preference changes. A child can invoke
`python <launcher> run <helper> ...` with its inherited environment. The launcher
checks the inherited store, task ID and revision before starting the helper.
Existing task pins fail if their revision becomes unreadable or damaged. New
task IDs can use the verified previous revision if the active copy fails
integrity checks. Use `status` to inspect state and `rollback` to probe and restore
the previous revision for future tasks.

Run `release <stable-task-id>` after the parent and its descendants have exited
and the task no longer needs resumption. This releases the task's recorded
reference. All installed revisions and the original legacy path are retained.
A controller that still launches a legacy absolute path can continue doing so
during the first upgrade. Keep that path available while such clients use it.
Store updates use the library's nonblocking file lock. If another writer holds
it, retry the command once that operation finishes.

Run `python -m unittest discover -s tests -p 'test_workspace_runtime.py' -v`.
The tests reuse the GC-01 fixture and exercise the installed helpers against a
disposable workspace, including report-only cleanup. GC-04 uses the same
`RuntimeStore` activation and rollback interfaces.
