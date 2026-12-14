# Resume Rust and Node.js build outputs

Register a dedicated output directory with the [GC-05 registry](gc05-registry.md)
and create a `BuildWorkspace` for that generation and the feature worktree's
Git root. Keep the directory outside the worktree and separate from any package
store, source, shared output, or retained evidence. Rust uses `CARGO_TARGET_DIR`.
Configure the Node.js build command to emit generated files into
`ORBYN_BUILD_OUTPUT`. Invoke trusted commands that honor the adapter directory,
including any tool-specific intermediate-output settings.

Supply the exact argument vector, installed toolchain identity, environment
overrides, and expected output-relative files. The toolchain identity covers
the versions and target of any compiler, runtime, or package manager in use.
Run dependency preparation separately through the project's existing tooling.
The adapter keeps inherited store configuration and makes its overrides in the
child process environment. See [#200's reuse policy](https://github.com/orbyn-dev/orbyn-fullstack-skills/issues/200).

`build` holds a writer lease through process exit and checkpoint publication.
It checks the source and compatibility inputs before and after execution, then
records the expected artifacts' content hashes and execute bits. A compatible
edit can reuse incremental state from the same worktree when the prior
artifacts still verify. Choose a fresh registered generation for an incompatible
configuration, older checkpoint schema, damaged output, or an interrupted build.
Before writing or yielding an output, the adapter checks the whole tree,
including intermediates. Hard links such as Cargo's library aliases are
allowed when there is one distinct entry in the generation for every link
reported by the filesystem. Missing or inconsistent links hold the generation.
The scan refuses symlinks, reparse points and detectable filesystem boundaries.
The adapter rechecks the observed identities and link counts before build,
pickup and checkpoint publication.

In the feature handoff, record the generation ID and a reference to the
project's repeatable build invocation. On pickup, use the same arguments and
keep `resume` open for the entire period in which the outputs are in use.

```python
from workspace_build import BuildWorkspace

workspace = BuildWorkspace(registry, generation, worktree_root, 'rust', process)
build_args = (toolchain_identity, command, environment_overrides, expected_files)
with workspace.resume(*build_args) as output:
    use_output(output)
```

If resume is held, `workspace.build(*build_args)` can rebuild in the same
generation when the previous artifacts and compatibility inputs still verify.
Use a fresh generation otherwise. A dirty edit, tracked deletion, or unignored
source file changes the source fingerprint. Declare build inputs outside that
Git inventory through the explicit environment overrides or toolchain identity.
Keep source edits paused during build and pickup. The registry protects the
output, and its process identity must cover the lifetime of the reader or
supervised build. An injected executor must wait for the child and surface
failure by raising or returning a `CompletedProcess`.

GC-02 packages this Python module with the pinned runtime. The feature caller
imports it from its pinned revision. Budget admission can precede a build or
resume through [GC-10](gc10-build-budgets.md).

Run `python -B -m unittest discover -s tests -p test_workspace_build.py -v`.
