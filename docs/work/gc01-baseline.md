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
open, listdir and scandir events, including repeats),
`python_directory_entries_visited` (entries returned by `os.listdir` or
consumed from `os.scandir`, counting repeats and directories), and
`python_direct_subprocesses` (direct launches). A scan adds one audit event
regardless of how many entries it yields. Pickup may read known paths
without scanning a directory. Run the benchmark alone in a fresh process
because the instrumentation wraps process-wide directory functions.
Instrumentation adds overhead. CPU, memory and file counters cover the
Python process. Wall time includes waits for child processes. The disk
value sums regular fixture file allocation once after the phases, including Git
metadata. It deduplicates hard links and skips symlinks, Windows junctions and
other reparse points. Unix reads `st_blocks` and Windows reads
`FileStandardInfo.AllocationSize`. This measures file allocation alone.
Shared extents can count more than once.

Compatibility checks pin JSON fields, default text output and the hold
reasons for dirty and clean fixtures. The disabled JSON report starts in a fresh
interpreter. It removes optional GitHub and process-listing tools from
discovery, permits direct Git launches, and blocks Python SQLite connections,
socket connections and other process launches. These checks cover the report
process itself. The benchmark stubs external host checks.

The validation workflow runs the benchmark on Windows, Linux and macOS. Its Linux
validation job already discovers the GC and workspace tests. The matrix runs
both groups explicitly on Windows and macOS. Hosted CI results and other host
measurements must be observed separately before claiming cross-platform results.

A local Windows run with Python 3.12.1 recorded these elapsed times and
allocated file sizes before the directory visit counter was added.

| Agents | Discovery (s) | Cleanup preview (s) | Feature pickup (s) | Allocated file bytes |
| --- | ---: | ---: | ---: | ---: |
| 1 | 0.17 | 1.41 | 0.10 | 103,872 |
| 10 | 0.18 | 6.53 | 0.87 | 116,616 |
| 50 | 0.56 | 32.11 | 4.51 | 173,256 |
