"""End-to-end measurement contracts for the disposable GC-01 benchmark."""

import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


BENCHMARK = Path(__file__).resolve().parents[1] / 'scripts' / 'gc01_benchmark.py'
PHASES = {'discovery', 'cleanup_preview', 'feature_resumption'}
COUNTERS = ('peak_python_bytes', 'python_file_audit_events',
            'python_directory_entries_visited', 'python_direct_subprocesses')
TIMERS = ('python_process_cpu_seconds', 'elapsed_wall_seconds')


def benchmark_run(*args):
    with tempfile.TemporaryDirectory(prefix='gc01-acceptance-') as directory:
        env = {**os.environ, 'TMPDIR': directory, 'TEMP': directory, 'TMP': directory}
        result = subprocess.run(
            [sys.executable, '-B', str(BENCHMARK), *args],
            env=env, cwd=directory, capture_output=True, encoding='utf-8', timeout=300,
        )
        return result, sorted(path.name for path in Path(directory).iterdir())


class BenchmarkAcceptanceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.default_run = benchmark_run()

    def report(self, run, expected_counts):
        process, remaining_paths = run
        self.assertEqual(process.returncode, 0, process.stderr)
        self.assertEqual(remaining_paths, [], 'The CLI must dispose of its benchmark fixtures')
        report = json.loads(process.stdout)
        self.assertTrue(report['scope'].strip())
        results = report['results']
        self.assertEqual([row['agents'] for row in results], expected_counts)
        return results

    def test_default_matrix_records_measurements_for_every_phase(self):
        rows = self.report(self.default_run, [1, 10, 50])
        for row in rows:
            self.assertIs(type(row['allocated_file_bytes']), int)
            self.assertGreater(row['allocated_file_bytes'], 0)
            self.assertEqual(row['phases'].keys(), PHASES)
            for phase, metrics in row['phases'].items():
                with self.subTest(agents=row['agents'], phase=phase):
                    for name in COUNTERS:
                        self.assertIn(name, metrics)
                        self.assertIs(type(metrics[name]), int)
                        self.assertGreaterEqual(metrics[name], 0)
                    for name in TIMERS:
                        seconds = metrics[name]
                        self.assertIn(type(seconds), (int, float))
                        self.assertTrue(math.isfinite(seconds))
                        self.assertGreaterEqual(seconds, 0)
                    self.assertGreater(metrics['elapsed_wall_seconds'], 0)
                    self.assertGreater(metrics['peak_python_bytes'], 0)
                    self.assertGreater(metrics['python_file_audit_events'], 0)
                    if phase == 'cleanup_preview':
                        self.assertGreater(metrics['python_directory_entries_visited'], 0)

    def test_reordered_subset_repeats_pickup_work_counts(self):
        by_count = {row['agents']: row['phases']['feature_resumption']
                    for row in self.report(self.default_run, [1, 10, 50])}
        repeated = self.report(benchmark_run('--counts', '10', '1'), [10, 1])
        # Pickup visits every feature tree. Its direct work is comparable across fresh runs.
        for counter in ('python_file_audit_events', 'python_direct_subprocesses'):
            for row in repeated:
                with self.subTest(agents=row['agents'], counter=counter):
                    self.assertEqual(row['phases']['feature_resumption'][counter], by_count[row['agents']][counter])
            self.assertGreater(by_count[1][counter], 0)
            self.assertLess(by_count[1][counter], by_count[10][counter])
            self.assertLess(by_count[10][counter], by_count[50][counter])
            self.assertLessEqual(by_count[10][counter], 10 * by_count[1][counter])
            self.assertLessEqual(by_count[50][counter], 5 * by_count[10][counter])


if __name__ == '__main__':
    unittest.main()
