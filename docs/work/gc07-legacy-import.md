# Review legacy workspaces

Select source roots you own. Place the checkpoint and catalog in a private
directory that already exists outside those roots. Repeat `--root` to scan
distinct, nonoverlapping roots. The scan reads directory metadata and writes
its checkpoint in the private directory.

```sh
python scripts/workspace_import.py --root <selected-root> --checkpoint <local-checkpoint> scan --visits 100 --max-entries 1000
python scripts/workspace_import.py --root <selected-root> --checkpoint <local-checkpoint> import --catalog <local-catalog> --approve <reviewed-absolute-path>
```

Repeat `scan` with the same ordered roots and checkpoint until `complete` is
true. `--visits` limits directory visits per invocation and `--max-entries`
limits enumeration per directory. Review `faults` before selecting findings.
Unreadable and oversized directories, links, junctions, and detected nested
mounts are held. `complete` means the queue is exhausted, including visits
that ended in a fault. Groups distinguish source, evidence, build outputs,
and dependency caches. Evidence, build outputs, and caches are grouped without
enumerating their contents.

The checkpoint binds each pending path and root to its filesystem identity.
If either has been replaced, the scan holds the affected work. For an older
checkpoint without identities, run a fresh scan with a new checkpoint file.

After the scan completes, pass each owner-approved absolute path exactly as
shown in `groups` using one `--approve` per path. Import rechecks the root,
directory identity, and category for each selection before writing the local
catalog. A changed finding or conflicting catalog entry holds the batch.
Repeating an identical selection adds no new rows. Legacy sources, builds,
and evidence stay in place. The catalog contains report-only observations and
is separate from the managed build registry and retirement claims.

The [GC-02 launcher](gc02-runtime.md) dispatches this helper as `legacy-import`
once the files are packaged together. The scanner uses the directory identity
helper from [GC-05](gc05-registry.md). It does not require the registry's
database or a managed root.

## Register and resume a separately managed build

For a catalogued source worktree, use `register_imported_output` with an
initialized [GC-05 registry](gc05-registry.md) and a dedicated output directory.
It validates the source observation and enrolls the private catalog before
registration. Enrollment adds paths and identities to the registry's
cumulative exclusions. Re-enroll the catalog after adding observations to
make those additions durable. A replacement catalog cannot remove previously
enrolled exclusions. Other callers using that database enforce the same
protection, including on resource rows created before enrollment. Keep the
catalog outside managed outputs.
For an existing [GC-06 generation](gc06-build-resumption.md), enroll its
catalog with `registry.protect_legacy_catalog(catalog)` before scheduling
any build.

```python
from workspace_build import BuildWorkspace
from workspace_legacy_build import register_imported_output, resume_imported_build

generation = register_imported_output(catalog, registry, source, dedicated_output, owner)
workspace = BuildWorkspace(registry, generation, source, adapter, process)
workspace.build(toolchain, command, options, expected_files)

with resume_imported_build(catalog, workspace, toolchain, command, options, expected_files) as output:
    use_output(output)
```

Pickup enrolls the catalog for existing callers and checks that the source
path still identifies the catalogued worktree. GC-06 verifies the managed
checkpoint and holds its reader lease
through the context. Legacy artifacts and package caches stay in place. If
the managed checkpoint is missing or incompatible, use the normal GC-06
build workflow with a suitable registered output. A replaced source needs a
new catalog observation.

Run `python -B -m unittest discover -s tests -p test_workspace_legacy_build.py -v`
to check registration, writer exclusion and pickup with a disposable catalog.
