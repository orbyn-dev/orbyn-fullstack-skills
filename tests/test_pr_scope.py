"""Exercise the shared PR policy and its local Git command."""
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest

TOOL = Path(__file__).resolve().parents[1] / 'skills/orbyn-workflow/scripts/pr_scope.py'
assess = runpy.run_path(str(TOOL))['assess']


class ScopePolicy(unittest.TestCase):
    def test_inclusive_limits_and_strict_counts(self):
        for counts, decision in [
            ((250, 249, 24, 9), 'ok'), ((250, 250, 1, 1), 'split'),
            ((0, 0, 25, 1), 'split'), ((0, 0, 0, 10), 'split'),
            ((1, 1999, 25, 10), 'oversize'), ((0, 0, 100, 0), 'oversize'),
            ((0, 0, 0, 25), 'oversize'),
        ]:
            result = assess(*counts)
            self.assertEqual(result['decision'], decision, counts)
            self.assertEqual(bool(result['reasons']), decision != 'ok')
        for bad in (True, -1, 0.5, '2', None):
            with self.assertRaises(ValueError):
                assess(0, bad, 0, 0)


class GitScope(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.repo = Path(tmp.name)
        self.env = dict(os.environ, GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_SYSTEM=os.devnull)
        self.git('init', '-q', '-b', 'main')
        self.git('config', 'user.name', 'Test')
        self.git('config', 'user.email', 'test@example.com')
        (self.repo / 'old').write_bytes(b'original\n')
        self.git('add', '.')
        self.git('commit', '-qm', 'base')
        self.git('checkout', '-qb', 'topic')

    def git(self, *args):
        subprocess.run(['git', *args], cwd=self.repo, env=self.env, check=True, capture_output=True)

    def scope(self, status, base='main', *args):
        result = subprocess.run([sys.executable, TOOL, '--target', self.repo, '--json',
                                 '--base', base, *args], env=self.env, capture_output=True)
        self.assertEqual(result.returncode, status, result)
        return json.loads(result.stdout)

    def test_stack_counts_only_its_layer(self):
        (self.repo / 'generated').write_bytes(b'x\n' * 500)
        self.git('add', '.')
        self.git('commit', '-qm', 'parent')
        self.git('mv', 'old', 'new name' if os.name == 'nt' else 'new\tname\n')
        (self.repo / 'binary').write_bytes(b'\0data')
        self.git('add', '.')
        self.git('commit', '-qm', 'child')
        self.assertEqual(self.scope(1)['decision'], 'split')
        layer = self.scope(0, 'HEAD^', '--head', 'topic')
        self.assertEqual(layer['totals'], dict(additions=0, deletions=0, lines=0, files=2, commits=1))

    def test_worktree_and_committed_snapshot(self):
        (self.repo / 'test.py').write_bytes(b'x\n' * 499)
        self.git('add', '.')
        (self.repo / 'old').unlink()
        self.assertEqual(self.scope(1)['totals']['lines'], 500)
        (self.repo / 'untracked').touch()
        self.assertEqual(self.scope(2)['untracked'], 1)
        self.assertEqual(self.scope(0, 'main', '--head', 'HEAD')['totals']['files'], 0)

    def test_unusable_comparisons(self):
        for ref in ('', 'missing', '--all'):
            self.assertEqual(self.scope(2, 'main', '--head=' + ref)['decision'], 'incomplete')
        self.git('checkout', '--orphan', 'unrelated')
        self.git('commit', '-qm', 'other root')
        self.assertEqual(self.scope(2)['decision'], 'incomplete')


if __name__ == '__main__':
    unittest.main()
