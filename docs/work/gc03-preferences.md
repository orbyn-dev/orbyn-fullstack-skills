# Set local workspace runtime preferences

Store shared choices, host choices and repository restrictions in separate JSON
files. Choose a private host directory outside worktrees and shared storage.
Existing harness clients continue to read their original files.

```sh
python scripts/workspace_preferences.py --host-dir <private-directory> preview
python scripts/workspace_preferences.py --host-dir <private-directory> setup
python scripts/workspace_preferences.py --host-dir <private-directory> setup --revise pinned-runtime
python scripts/workspace_preferences.py --host-dir <private-directory> restore
```

The optional `--shared <path>` file uses the same portable format as host
preferences, for example
`{"schema_version":1,"capabilities":{"pinned-runtime":true}}`.
The host decision overrides the shared choice. The default is disabled.
The optional `--repository <path>` file can only restrict a capability, for
example `{"schema_version":1,"disable":["pinned-runtime"]}`.

Setup asks about capabilities that have no saved local choice. Select yes or no,
then confirm the preview to record the answer. Skip, an unanswered prompt,
or declining the preview leaves the choice pending. An ordinary runtime
revision update has no new prompt. Setup checks the same shared, host and
repository choices at confirmation, including choices masked by repository
restrictions. Schema version 1 supports additive capability names. Older
runtimes preserve unfamiliar choices and apply only capabilities they support.
Malformed documents and unsupported schema versions stop setup.

To change an existing host choice, use `setup --revise pinned-runtime` and
confirm its preview. Choosing no saves an explicit host opt-out, even when
shared preferences enable the capability. Routine setup continues to skip
saved choices. Include the same shared and repository paths used for preview
and launch.

The host directory stores the saved choices and the previous local choices for
restore. A local pending record lets the next save or restore repair an
interrupted update. If an independent edit makes that update ambiguous, the
tool holds both records for review. Restore changes only host choices. Shared
choices and repository restrictions still determine the effective settings.
Rollout controllers use the read-only `preview` output's `before` values.
Runtime activation is a separate step in the [GC-02 runtime instructions](gc02-runtime.md).

Run `python -m unittest discover -s tests -p 'test_workspace_preferences.py' -v`
to verify precedence, ordinary and repeat updates, older schema-version-1
clients, declined input and save recovery using disposable files.
