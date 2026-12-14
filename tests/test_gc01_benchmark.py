"""Focused contracts for the disposable GC-01 measurement runner."""
import contextlib
import importlib.util
import io
import json
import os
import tempfile
from pathlib import Path
import shutil
import subprocess
import sys
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
spec = importlib.util.spec_from_file_location('gc01_benchmark', ROOT / 'scripts/gc01_benchmark.py')
benchmark = importlib.util.module_from_spec(spec)
spec.loader.exec_module(benchmark)


class BenchmarkTests(unittest.TestCase):
    def test_measure_counts_and_restores_after_failure(self):
        def operation():
            with open(__file__, encoding='utf-8') as source:
                source.read()
            subprocess.run([sys.executable, '-c', 'pass'], check=True)
        _, metrics = benchmark.measure(operation)
        self.assertGreaterEqual(metrics['python_file_audit_events'], 1)
        self.assertEqual(metrics['python_direct_subprocesses'], 1)
        self.assertGreater(metrics['peak_python_bytes'], 0)
        self.assertGreater(metrics['elapsed_wall_seconds'], 0)
        with self.assertRaisesRegex(ValueError, 'failure'):
            benchmark.measure(lambda: (_ for _ in ()).throw(ValueError('failure')))
        self.assertIsNone(benchmark._active)

    def test_cli_report_dirty_and_clean_control(self):
        with mock.patch.dict(os.environ, benchmark.git_environment(), clear=True), \
             benchmark.workspace_fixture(1) as case:
            control = case.agents[0].parent / 'clean-control'
            benchmark_git = sys.modules['gc01_fixture']._git
            benchmark_git(case.repository, 'worktree', 'add', '-q', '-b', 'feature/clean', str(control), 'HEAD')
            which = shutil.which
            with mock.patch.object(benchmark.retire, 'open_paths', return_value=set()), \
                 mock.patch.object(benchmark.retire, 'usage_reason', return_value=None), \
                 mock.patch.object(benchmark.retire, 'open_prs', return_value=[]), \
                 mock.patch.object(shutil, 'which', side_effect=lambda cmd, *a, **kw: None if cmd == 'gh' else which(cmd, *a, **kw)):
                with contextlib.redirect_stdout(io.StringIO()) as output:
                    code = benchmark.retire.main(['--base', 'origin/main', 'report', '--workspace', str(case.root), '--json'])
                actual = json.loads(output.getvalue())
                with contextlib.redirect_stdout(io.StringIO()) as text_output:
                    text_code = benchmark.retire.main(['report', '--workspace', str(case.root)])
            self.assertEqual((code, text_code), (0, 0))
            self.assertEqual(set(actual), {'workspace', 'base', 'untrusted', 'disk', 'sizes_estimate',
                                           'items', 'faults', 'expired_holds'})
            self.assertEqual(actual['workspace'], str(case.root))
            self.assertEqual(actual['base'], 'origin/main')
            self.assertEqual(actual['faults'], [])
            self.assertEqual(actual['expired_holds'], [])
            self.assertEqual(set(actual['disk']), {'free_percent', 'low'})
            self.assertIsInstance(actual['sizes_estimate'], bool)
            rows = {item['path']: item for item in actual['items']}
            dirty = rows[str(case.agents[0])]
            clean = rows[str(control)]
            for row, branch in ((dirty, 'feature/agent-00'), (clean, 'feature/clean')):
                self.assertEqual(row['class'], 'worktree')
                self.assertEqual(row['status'], 'held')
                self.assertEqual(row['branch'], branch)
                self.assertIn('landing not proven', row['reason'])
                self.assertIsInstance(row['kb'], int)
            self.assertIn('uncommitted or untracked changes', dirty['reason'])
            self.assertNotIn('uncommitted or untracked changes', clean['reason'])
            text = text_output.getvalue()
            self.assertTrue(text.startswith(f'Cleanup report for {case.root}'))
            self.assertIn('worktree\n', text)
            self.assertIn('uncommitted or untracked changes', text)
            self.assertIn('Eligible:', text)
            self.assertIn('would go to the Trash.', text)

    def test_git_environment_and_sentinel(self):
        with tempfile.TemporaryDirectory() as directory:
            sentinel = Path(directory) / 'sentinel'
            sentinel.mkdir()
            fixture = sys.modules['gc01_fixture']
            fixture._git(sentinel, 'init', '-q', '-b', 'main')
            marker = sentinel / 'marker'
            marker.write_text('untouched', encoding='utf-8')
            before = fixture._git(sentinel, 'status', '--porcelain')
            hostile = {'GIT_DIR': str(sentinel / '.git'), 'GIT_WORK_TREE': str(sentinel),
                       'GIT_INDEX_FILE': str(sentinel / '.git' / 'index'),
                       'GIT_CONFIG_COUNT': '1', 'GIT_CONFIG_KEY_0': 'core.bare', 'GIT_CONFIG_VALUE_0': 'true'}
            with mock.patch.dict(os.environ, hostile):
                result = benchmark.run(1)
            self.assertEqual(result['agents'], 1)
            self.assertEqual(marker.read_text(encoding='utf-8'), 'untouched')
            self.assertEqual(fixture._git(sentinel, 'status', '--porcelain'), before)
            self.assertFalse((sentinel / '.git' / 'HEAD').read_text().strip() != 'ref: refs/heads/main')

    def test_disabled_report_without_sqlite_or_service_launch(self):
        # Exercise the real CLI in a fresh interpreter with only local Git available.
        offline_report = """
import os
from pathlib import Path
import runpy
import shlex
import shutil
import sys

def audit(event, args):
    if event in ('sqlite3.connect', 'socket.connect', 'socket.bind', 'os.system', 'os.spawn', 'os.posix_spawn'):
        raise AssertionError(f'disabled report attempted {event}')
    if event == 'subprocess.Popen':
        executable, command, *_ = args
        if executable is None:
            # Windows can supply only the rendered command line.
            executable = shlex.split(command, posix=False)[0].strip('"') if isinstance(command, str) else command[0]
        executable = Path(os.fsdecode(executable)).name.lower()
        if executable not in ('git', 'git.exe'):
            raise AssertionError(f'disabled report launched {executable}')

sys.addaudithook(audit)
which = shutil.which
shutil.which = lambda name, *args, **kwargs: None if name in ('gh', 'lsof') else which(name, *args, **kwargs)
del sys.argv[0]
runpy.run_path(sys.argv[0], run_name='__main__')
"""
        with benchmark.workspace_fixture(1) as case:
            (case.root / '.orbyn/harness.json').write_text('{"schema_version":1,"cleanup":{"enabled":false}}', encoding='utf-8')
            result = subprocess.run(
                [sys.executable, '-IB', '-c', offline_report, benchmark.retire.__file__,
                 'report', '--workspace', str(case.root), '--json'],
                env=benchmark.git_environment(), cwd=case.root, capture_output=True, text=True, timeout=120,
            )
            self.assertEqual(result.returncode, 0, result.stderr)
            report = json.loads(result.stdout)
            self.assertEqual(report['faults'], [])
            row = next(item for item in report['items'] if item['path'] == str(case.agents[0]))
            self.assertEqual(row['status'], 'held')
            self.assertIn('switched off', row['reason'])

    def test_pickup_recovers_context_and_rejects_mismatch(self):
        with mock.patch.dict(os.environ, benchmark.git_environment(), clear=True), \
             benchmark.workspace_fixture(1) as case:
            benchmark.pickup(case)
            tree = case.agents[0]
            handoff = case.root / 'output' / tree.name / 'handoff.txt'
            original = handoff.read_text(encoding='utf-8')
            handoff.write_text('wrong task', encoding='utf-8')
            with self.assertRaisesRegex(RuntimeError, 'handoff mismatch'):
                benchmark.pickup(case)
            handoff.write_text(original, encoding='utf-8')
            handoff.write_text('x' * 4097, encoding='utf-8')
            with self.assertRaisesRegex(ValueError, 'exceeds'):
                benchmark.pickup(case)
            handoff.write_text(original, encoding='utf-8')
            sys.modules['gc01_fixture']._git(tree, 'add', 'source.txt')
            with self.assertRaisesRegex(RuntimeError, 'not resumable'):
                benchmark.pickup(case)

    def test_allocated_size_and_hardlink(self):
        with tempfile.TemporaryDirectory() as root:
            file = Path(root) / 'one-byte'
            file.write_bytes(b'x')
            expected = (benchmark.windows_allocation(file) if os.name == 'nt'
                        else file.stat().st_blocks * 512)
            self.assertGreater(expected, 1)
            self.assertEqual(benchmark.allocated_bytes(root), expected)
            os.link(file, Path(root) / 'hardlink')
            self.assertEqual(benchmark.allocated_bytes(root), expected)

    def test_allocated_size_excludes_linked_directories(self):
        with tempfile.TemporaryDirectory() as root:
            measured, outside = Path(root) / 'measured', Path(root) / 'outside'
            measured.mkdir()
            outside.mkdir()
            (outside / 'sentinel').write_bytes(b'x' * 4096)
            link = measured / 'linked'
            if os.name == 'nt':
                junction = subprocess.run(
                    ['cmd.exe', '/d', '/c', 'mklink', '/J', str(link), str(outside)],
                    capture_output=True, text=True, timeout=30,
                )
                self.assertEqual(junction.returncode, 0, junction.stderr)
            else:
                link.symlink_to(outside, target_is_directory=True)
            self.assertEqual(benchmark.allocated_bytes(measured), 0)
            with self.assertRaisesRegex(ValueError, 'linked'):
                benchmark.allocated_bytes(link)
            self.assertTrue((outside / 'sentinel').is_file())

    def test_invalid_count(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            benchmark.main(['--counts', '2'])


if __name__ == '__main__':
    unittest.main()
