"""Measure retirement discovery, report and resume on disposable GC-01 fixtures.

Metrics cover this Python process only: traced Python allocation peak, process CPU,
Python audit events for opens/directory enumeration, and direct subprocess launches.
Child CPU, memory and file operations are excluded. Fixture setup is excluded.
"""
import argparse
import ctypes
import importlib.util
import json
import os
import stat
import shutil
from pathlib import Path
import subprocess
import sys
import time
import tracemalloc
from unittest import mock

from gc01_fixture import git_environment, workspace_fixture

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location(
    'gc01_retire', ROOT / 'skills/orbyn-worktree/scripts/worktree_retire.py')
retire = importlib.util.module_from_spec(spec)
spec.loader.exec_module(retire)

# Audit hooks cannot be removed; an inactive hook has no effect between phases.
_active = None


def _audit(event, args):
    if _active is not None:
        if event in ('open', 'os.listdir', 'os.scandir'):
            _active['python_file_audit_events'] += 1
        elif event == 'subprocess.Popen':
            _active['python_direct_subprocesses'] += 1


sys.addaudithook(_audit)


def windows_allocation(file):
    """Get FILE_STANDARD_INFO.AllocationSize from the opened file handle."""
    import msvcrt

    class FileStandardInfo(ctypes.Structure):
        _fields_ = [('allocation_size', ctypes.c_longlong),
                    ('end_of_file', ctypes.c_longlong),
                    ('number_of_links', ctypes.c_ulong),
                    ('delete_pending', ctypes.c_ubyte),
                    ('directory', ctypes.c_ubyte)]

    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    get_info = kernel.GetFileInformationByHandleEx
    get_info.argtypes = (ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_ulong)
    get_info.restype = ctypes.c_int
    info = FileStandardInfo()
    with file.open('rb') as opened:
        handle = msvcrt.get_osfhandle(opened.fileno())
        if not get_info(handle, 1, ctypes.byref(info), ctypes.sizeof(info)):
            raise ctypes.WinError(ctypes.get_last_error())
    return info.allocation_size


def allocated_bytes(path):
    """Sum regular file allocation once per hardlink; never follow links."""
    total = 0
    seen = set()
    def fail(error):
        raise error
    for directory, dirs, files in os.walk(path, followlinks=False, onerror=fail):
        dirs[:] = [name for name in dirs if not (Path(directory) / name).is_symlink()]
        for name in files:
            file = Path(directory) / name
            if file.is_symlink():
                continue
            info = file.stat()
            if not stat.S_ISREG(info.st_mode):
                continue
            key = (info.st_dev, info.st_ino)
            if key in seen:
                continue
            seen.add(key)
            total += windows_allocation(file) if os.name == 'nt' else info.st_blocks * 512
    return total


def measure(operation):
    """Return result and phase metrics, including instrumentation overhead."""
    global _active
    counts = {'python_file_audit_events': 0, 'python_direct_subprocesses': 0}
    tracemalloc.start()
    try:
        start_memory = tracemalloc.get_traced_memory()[0]
        tracemalloc.reset_peak()
        cpu = time.process_time()
        elapsed = time.perf_counter()
        _active = counts
        result = operation()
        _active = None
        elapsed = time.perf_counter() - elapsed
        cpu = time.process_time() - cpu
        peak = max(0, tracemalloc.get_traced_memory()[1] - start_memory)
    finally:
        _active = None
        tracemalloc.stop()
    return result, {**counts, 'python_process_cpu_seconds': cpu,
                    'elapsed_wall_seconds': elapsed, 'peak_python_bytes': peak}


def read_pickup_record(path):
    """Read bounded synthetic task text; reject truncation and malformed UTF-8."""
    with path.open('rb') as stream:
        value = stream.read(4097)
    if len(value) > 4096:
        raise ValueError('pickup record exceeds 4096 bytes')
    return value.decode('utf-8').replace('\r\n', '\n')


def pickup(case):
    """Recover synthetic task context and verify the current Git worktree state."""
    for tree in case.agents:
        records = case.expected['pickup_records'][str(tree)]
        for kind in ('handoff', 'request'):
            path = case.root / 'output' / tree.name / f'{kind}.txt'
            if read_pickup_record(path) != records[kind]:
                raise RuntimeError(f'pickup {kind} mismatch')
        content = (tree / 'source.txt').read_text(encoding='utf-8')
        def git(*args):
            return subprocess.check_output(
                ['git', '-C', str(tree), *args], env=git_environment(), timeout=120)
        branch = git('branch', '--show-current').decode('utf-8').strip()
        status = git('status', '--porcelain=v1', '-z', '--untracked-files=all')
        if (content != case.expected['resume_content'][str(tree)] or
                branch != case.expected['worktree_branches'][str(tree)] or
                status != b' M source.txt\0'):
            raise RuntimeError('feature worktree is not resumable')


def run(count):
    with mock.patch.dict(os.environ, git_environment(), clear=True), workspace_fixture(count) as case:
        # Suppress host process inspection and all GitHub CLI calls, including landed().
        which = shutil.which
        def offline_which(command, *args, **kwargs):
            return None if command == 'gh' else which(command, *args, **kwargs)
        with mock.patch.object(retire, 'open_paths', return_value=set()), \
             mock.patch.object(retire, 'usage_reason', return_value=None), \
             mock.patch.object(retire, 'open_prs', return_value=[]), \
             mock.patch.object(shutil, 'which', side_effect=offline_which):
            specs, discovery = measure(lambda: retire.discover(retire.Context(case.root, 'origin/main')))
            found = {s['path']: s['branch'] for s in specs if s['class'] == 'worktree'}
            if found != case.expected['worktree_branches']:
                raise RuntimeError('discovery did not find the expected worktrees')
            report, preview = measure(lambda: retire.report(case.root, 'origin/main'))
        rows = {item['path']: item for item in report['items']}
        if report['faults'] or any(
                rows.get(str(tree), {}).get('status') != 'held' or
                'uncommitted or untracked changes' not in rows[str(tree)]['reason']
                for tree in case.agents) or str(case.shared_cache) not in rows:
            raise RuntimeError('preview did not protect the expected fixture paths')

        _, resumption = measure(lambda: pickup(case))
        disk = allocated_bytes(case.root)
        return {'agents': count, 'allocated_file_bytes': disk,
                'phases': {'discovery': discovery, 'cleanup_preview': preview,
                           'feature_resumption': resumption}}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--counts', type=int, nargs='+', choices=(1, 10, 50), default=[1, 10, 50])
    args = parser.parse_args(argv)
    print(json.dumps({'scope': 'Phase CPU and traced allocation peak cover only the Python process; audit events count its opens and directory enumeration, including repeats; subprocess count covers its direct launches. Child CPU, memory and file operations are excluded; wall time includes waiting for children. Disk is allocated regular file bytes, deduplicated by inode; fixture setup is excluded from phases.',
                      'results': [run(count) for count in args.counts]}, indent=2))


if __name__ == '__main__':
    main()
