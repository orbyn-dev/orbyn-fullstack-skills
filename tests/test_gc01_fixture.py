"""GC-01 fixtures exercise real discovery and non-destructive preview."""
import importlib.util
import subprocess
import os
import shutil
import sys
import unittest
from unittest import mock

from test_tools import ROOT, module

spec = importlib.util.spec_from_file_location('gc01_fixture', ROOT / 'scripts/gc01_fixture.py')
fixture = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = fixture
spec.loader.exec_module(fixture)
retire = module('gc01_retire', ROOT / 'skills/orbyn-worktree/scripts/worktree_retire.py')


class FixtureTests(unittest.TestCase):
    def test_invalid_counts(self):
        for count in (0, 2, 51, True, '10'):
            with self.subTest(count=count), self.assertRaises(ValueError):
                with fixture.workspace_fixture(count):
                    pass

    def test_discovery_preview_and_resumption(self):
        for count in (1, 10, 50):
            with self.subTest(count=count), mock.patch.dict(os.environ, fixture.git_environment(), clear=True), fixture.workspace_fixture(count) as case:
                which = shutil.which
                with mock.patch.object(retire, 'open_paths', return_value=set()), mock.patch.object(retire, 'usage_reason', return_value=None), mock.patch.object(retire, 'open_prs', return_value=[]), mock.patch.object(shutil, 'which', side_effect=lambda cmd, *a, **kw: None if cmd == 'gh' else which(cmd, *a, **kw)):
                    ctx = retire.Context(case.root, 'origin/main')
                    specs = retire.discover(ctx)
                    found = {s['path']: s['branch'] for s in specs if s['class'] == 'worktree'}
                    self.assertEqual(found, case.expected['worktree_branches'])
                    report = retire.report(case.root, 'origin/main')
                self.assertEqual(report['faults'], [])
                rows = {item['path']: item for item in report['items']}
                for tree in case.agents:
                    self.assertEqual(rows[str(tree)]['status'], 'held')
                    self.assertIn('uncommitted or untracked changes', rows[str(tree)]['reason'])
                    self.assertEqual((tree / 'source.txt').read_text(encoding='utf-8'), case.expected['resume_content'][str(tree)])
                    branch = subprocess.check_output(['git', '-C', str(tree), 'branch', '--show-current'], text=True, env=fixture.git_environment(), timeout=120).strip()
                    self.assertEqual(branch, case.expected['worktree_branches'][str(tree)])
                self.assertIn(str(case.shared_cache), rows)
                self.assertTrue(case.shared_cache.exists())
                root = case.root
            self.assertFalse(root.exists())

    def test_cleanup_on_exception(self):
        root = None
        with self.assertRaisesRegex(RuntimeError, 'stop'):
            with fixture.workspace_fixture(1) as case:
                root = case.root
                raise RuntimeError('stop')
        self.assertFalse(root.exists())


if __name__ == '__main__':
    unittest.main()
