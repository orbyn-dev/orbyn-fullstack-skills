# Disposable workspace baseline

Run from the library root with Python 3.11+ and Git on PATH:

```sh
python scripts/gc01_benchmark.py > gc01-results.json
python -m unittest discover -s tests -p "test_gc01_*.py" -v
```

The default run uses fresh synthetic fixtures with 1, 10 and 50 dirty feature
worktrees. `--counts 1 10` selects a subset. It checks discovery, a report-only
cleanup preview and a bounded synthetic pickup: read each feature handoff and
request (at most 4096 bytes each), then check branch, dirty status and content.
It does not perform a real session pickup or inspect processes; it never invokes cleanup. Open
application usage and PR lookups are stubbed, including merged-PR checks; no live
workspaces are inspected. Synthetic Git commands ignore inherited Git overrides
and global/system Git configuration. The fixture provides an offline
`origin/main` ref and enabled harness settings. Fixture creation and disposal are outside the timed phases. Results
are single observations, not a speedup claim or production qualification.

Each phase reports `python_process_cpu_seconds` (Python process CPU),
`elapsed_wall_seconds` (wall time, including child waits), `peak_python_bytes`
(incremental peak traced Python allocations), `python_file_audit_events` (Python
open, listdir and scandir events, including repeats) and
`python_direct_subprocesses` (direct launches). Instrumentation adds overhead;
child CPU, memory, file activity and their subprocesses are excluded. The disk
value is measured once after the phases for regular fixture files, including Git
metadata, deduplicated by inode and excluding symlinks and directory allocation.
Unix uses `st_blocks`; Windows uses `FileStandardInfo.AllocationSize`. File
allocation excludes directory and filesystem metadata, and shared extents may be
counted more than once. It is not space recovered.
The compatibility test exercises the JSON report CLI with cleanup disabled,
rejects SQLite connections in the test process and records its direct launches.
It does not observe database or service activity inside child processes and does
not prove behavior of other CLI modes. The benchmark stubs external host checks.

The validation workflow runs the benchmark on Windows, Linux and macOS. Its Linux
validation job already runs the fixture and compatibility tests; the matrix runs
those tests explicitly on Windows and macOS. Hosted CI results and other host
measurements must be observed separately before claiming cross-platform results.
