"""Structure audit: caps, flat folders, hotspots, baselines and ignored files on temporary git repos."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

TOOL = Path(__file__).resolve().parents[1] / 'skills/architect/scripts/structure-audit.py'


class AuditCase(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.repo = Path(self.temp.name) / 'repo'
        self.repo.mkdir()
        self.git('init', '-q')

    def git(self, *args):
        subprocess.run(['git', '-C', str(self.repo), '-c', 'user.name=t', '-c', 'user.email=t@example.com',
                        '-c', 'commit.gpgsign=false', *args], check=True, capture_output=True)

    def write(self, path, lines=1, text=None):
        target = self.repo / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text if text is not None else ''.join(f'x{i} = {i}\n' for i in range(lines)))

    def commit(self, message='change'):
        self.git('add', '-A')
        self.git('commit', '-q', '-m', message)

    def audit(self, *args, ok=0):
        result = subprocess.run([sys.executable, str(TOOL), '--root', str(self.repo), *args], capture_output=True, text=True)
        self.assertEqual(result.returncode, ok, result.stdout + result.stderr)
        return result

    def report(self, *args):
        return json.loads(self.audit('--json', *args).stdout)


class Findings(AuditCase):
    def test_cap_flags_big_files_and_marks_tests(self):
        self.write('src/big.py', 11)
        self.write('src/small.py', 3)
        self.write('tests/test_big.py', 12)
        self.commit()
        found = {r['path']: r['test'] for r in self.report('--cap', '10')['oversized']}
        self.assertEqual(found, {'src/big.py': False, 'tests/test_big.py': True})

    def test_flat_folder(self):
        for i in range(4):
            self.write(f'flat/m{i}.py')
        self.write('ok/a.py')
        self.commit()
        flat = self.report('--max-flat', '3')['flat']
        self.assertEqual(flat, [{'folder': 'flat', 'files': 4}])

    def test_hotspots_rank_churn_times_size(self):
        self.write('a.py', 50)
        self.write('b.py', 5)
        self.write('c.py', 100)
        self.commit()
        for _ in range(3):
            self.write('b.py', 5, text=(self.repo / 'b.py').read_text() + 'y = 1\n')
            self.commit()
        spots = self.report()['hotspots']
        self.assertEqual([r['path'] for r in spots], ['c.py', 'a.py', 'b.py'])
        self.assertEqual(spots[2]['commits'], 4)

    def test_ignored_generated_lock_and_binary_files_are_skipped(self):
        self.write('.gitignore', text='vendor/\n')
        self.write('vendor/huge.py', 50)
        self.write('app.min.js', 50)
        self.write('types.d.ts', 50)
        self.write('package-lock.json', 50)
        (self.repo / 'blob.py').write_bytes(b'\0' * 200)
        self.write('real.py', 50)
        self.commit()
        report = self.report('--cap', '10')
        self.assertEqual([r['path'] for r in report['oversized']], ['real.py'])
        self.assertEqual(report['source_files'], 1)

    def test_exclude_skips_vendored_code_and_is_kept_in_the_baseline(self):
        self.write('vendor/lib/big.py', 50)
        self.write('app.py', 50)
        self.commit()
        paths = [r['path'] for r in self.report('--cap', '10', '--exclude', 'vendor')['oversized']]
        self.assertEqual(paths, ['app.py'])
        base = Path(self.temp.name) / 'b.json'
        self.audit('--cap', '10', '--exclude', 'vendor', '--write-baseline', str(base))
        self.assertEqual(json.loads(base.read_text())['exclude'], ['vendor'])
        self.audit('--check', str(base))

    def test_hotspots_keep_unusual_names_and_work_from_a_subfolder(self):
        self.write('src/café.py', 5)
        self.write('src/a.py', 5)
        self.commit()
        self.write('src/café.py', 6)
        self.commit()
        result = subprocess.run([sys.executable, str(TOOL), '--json'], cwd=self.repo / 'src', capture_output=True, text=True)
        hot = {r['path']: r['commits'] for r in json.loads(result.stdout)['hotspots']}
        self.assertEqual(hot, {'src/café.py': 2, 'src/a.py': 1})

    def test_default_output_is_a_table(self):
        self.write('big.py', 20)
        self.commit()
        out = self.audit('--cap', '10').stdout
        self.assertIn('Files over 10 lines: 1', out)
        self.assertIn('big.py', out)


class Baseline(AuditCase):
    def setUp(self):
        super().setUp()
        self.write('big.py', 20)
        for i in range(4):
            self.write(f'flat/m{i}.py')
        self.commit()
        self.base = Path(self.temp.name) / 'baseline.json'
        self.audit('--cap', '10', '--max-flat', '3', '--write-baseline', str(self.base))

    def check(self, ok):
        return self.audit('--check', str(self.base), ok=ok)

    def test_baseline_records_files_and_folders(self):
        data = json.loads(self.base.read_text())
        self.assertEqual(data['files'], {'big.py': 20})
        self.assertEqual(data['folders'], {'flat': 4})

    def test_unchanged_repo_passes(self):
        self.assertIn('passed', self.check(0).stdout)

    def test_new_oversized_file_fails(self):
        self.write('other.py', 30)
        self.commit()
        self.assertIn('new file over the cap: other.py', self.check(1).stdout)

    def test_listed_file_growing_fails(self):
        self.write('big.py', 21)
        self.commit()
        self.assertIn('file grew', self.check(1).stdout)

    def test_new_flat_folder_and_folder_growth_fail(self):
        self.write('flat/m9.py')
        self.commit()
        self.assertIn('folder gained files', self.check(1).stdout)
        for i in range(4):
            self.write(f'second/s{i}.py')
        self.commit()
        self.assertIn('new flat folder: second', self.check(1).stdout)

    def test_shrinking_fails_until_the_baseline_is_rewritten(self):
        self.write('big.py', 12)
        self.git('rm', '-q', 'flat/m0.py')
        self.commit()
        out = self.check(1).stdout
        self.assertIn('file shrank or fixed: big.py 20 -> 12', out)
        self.assertIn('folder shrank or fixed: flat 4 -> under limit', out)
        self.assertIn('--write-baseline', out)
        self.audit('--check', str(self.base), '--write-baseline', str(self.base))
        self.assertIn('passed', self.check(0).stdout)

    def test_a_rewrite_never_records_a_regression_without_acceptance(self):
        self.write('big.py', 12)  # an improvement ...
        self.write('other.py', 30)  # ... next to a new violation
        self.commit()
        before = self.base.read_text()
        out = self.audit('--check', str(self.base), '--write-baseline', str(self.base), ok=1).stdout
        self.assertIn('left unchanged', out)
        self.assertNotIn('Lock in the gain', self.check(1).stdout)
        self.audit('--write-baseline', str(self.base), ok=1)
        self.assertEqual(self.base.read_text(), before)
        self.audit('--write-baseline', str(self.base), '--accept-regressions')
        self.assertIn('other.py', json.loads(self.base.read_text())['files'])


class Usage(AuditCase):
    def test_not_a_git_repo_exits_2(self):
        result = subprocess.run([sys.executable, str(TOOL), '--root', self.temp.name], capture_output=True, text=True)
        self.assertEqual(result.returncode, 2)

    def test_malformed_baselines_exit_2(self):
        bad = Path(self.temp.name) / 'bad.json'
        for text in ('[]', '{"files": {"a.py": "20"}, "folders": {}}', '{"files": {}, "folders": {}, "cap": 0}',
                     '{"files": {}, "folders": {}, "exclude": "vendor"}', 'not json'):
            bad.write_text(text)
            self.audit('--check', str(bad), ok=2)

    def test_missing_baseline_and_bad_option_exit_2(self):
        self.audit('--check', str(self.repo / 'nope.json'), ok=2)
        self.audit('--cap', '0', ok=2)
        self.audit('--bogus', ok=2)


if __name__ == '__main__':
    unittest.main()
