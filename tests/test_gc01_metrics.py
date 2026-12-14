"""Directory-visit instrumentation and allocation boundaries."""
import importlib.util
import os
from pathlib import Path
import stat
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
spec = importlib.util.spec_from_file_location('gc01_metrics_benchmark', ROOT / 'scripts/gc01_benchmark.py')
benchmark = importlib.util.module_from_spec(spec)
spec.loader.exec_module(benchmark)


class DirectoryMetricsTests(unittest.TestCase):
    def test_listdir_and_partial_scandir_count_consumed_entries(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for name in ('a', 'b', 'c'):
                (root / name).write_text('x', encoding='utf-8')

            def operation():
                self.assertEqual(len(os.listdir(root)), 3)
                with os.scandir(root) as entries:
                    next(entries)

            _, metrics = benchmark.measure(operation)
            self.assertEqual(metrics['python_directory_entries_visited'], 4)
            self.assertEqual(metrics['python_file_audit_events'], 2)
            self.assertEqual(metrics['python_direct_subprocesses'], 0)

    def test_walk_and_path_iteration_count_actual_entries(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'nested').mkdir()
            (root / 'nested' / 'file').touch()
            _, metrics = benchmark.measure(lambda: (list(os.walk(root)), list(root.iterdir())))
            self.assertEqual(metrics['python_directory_entries_visited'], 3)

    def test_restore_wrappers_on_exception_and_close_iterator(self):
        original_listdir, original_scandir = os.listdir, os.scandir
        with tempfile.TemporaryDirectory() as directory:
            (Path(directory) / 'entry').touch()
            iterator = None
            def operation():
                nonlocal iterator
                with os.scandir(directory) as iterator:
                    next(iterator)
                    raise ValueError('fixture failure')
            with self.assertRaisesRegex(ValueError, 'fixture failure'):
                benchmark.measure(operation)
            self.assertIs(os.listdir, original_listdir)
            self.assertIs(os.scandir, original_scandir)
            self.assertIsNone(benchmark._active)
            self.assertEqual(list(iterator), [])

    def test_skip_directory_and_file_reparse_points(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / 'normal').write_bytes(b'x')
            (root / 'junction').mkdir()
            (root / 'junction' / 'ignored').write_bytes(b'x' * 8192)
            (root / 'linkfile').write_bytes(b'x' * 8192)
            original = Path.lstat
            def lstat(path, *args, **kwargs):
                info = original(path, *args, **kwargs)
                if path.name not in ('junction', 'linkfile'):
                    return info
                return mock.Mock(st_mode=info.st_mode, st_file_attributes=0x400)
            with mock.patch.object(Path, 'lstat', lstat):
                actual = benchmark.allocated_bytes(root)
            file = root / 'normal'
            expected = (benchmark.windows_allocation(file) if os.name == 'nt'
                        else file.stat().st_blocks * 512)
            self.assertEqual(actual, expected)


if __name__ == '__main__':
    unittest.main()
