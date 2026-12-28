"""Exercise planning checkout isolation using disposable local repositories."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / 'skills/orbyn-plan/scripts/plan_branch.py'


class PlanBranchTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.repo = self.root / 'project'
        self.repo.mkdir()
        self.git('init', '-b', 'main')
        self.git('-c', 'user.name=Test', '-c', 'user.email=test@example.invalid',
                 'commit', '--allow-empty', '-m', 'base')

    def git(self, *args):
        return subprocess.check_output(['git', '-C', str(self.repo), *args], text=True).strip()

    def prepare(self, path, *args):
        return subprocess.run([sys.executable, str(SCRIPT), '42-inbox', '--repo', str(self.repo),
                               '--tree', str(path), *args], capture_output=True, text=True)

    def test_init_keeps_dirty_source_and_rejects_duplicate(self):
        dirty = self.repo / 'draft'
        dirty.write_text('mine', encoding='utf-8')
        target = self.root / 'plan'
        result = self.prepare(target, '--base', 'main')
        self.assertEqual(result.returncode, 0, result.stderr)
        plan = target / 'docs/work/42-inbox/plan.md'
        self.assertIn('plan/42-inbox', plan.read_text(encoding='utf-8'))
        self.assertEqual(self.git('branch', '--show-current'), 'main')
        self.assertEqual(dirty.read_text(encoding='utf-8'), 'mine')
        self.assertFalse((target / 'draft').exists())
        plan.write_text('owner edits', encoding='utf-8')
        self.assertNotEqual(self.prepare(self.root / 'duplicate', '--base', 'main').returncode, 0)
        self.assertEqual(plan.read_text(encoding='utf-8'), 'owner edits')

    def test_cached_recovery_uses_published_tip_without_scaffolding(self):
        self.git('update-ref', 'refs/remotes/team/plan/42-inbox', 'HEAD')
        published = self.git('rev-parse', 'HEAD')
        self.git('-c', 'user.name=Test', '-c', 'user.email=test@example.invalid',
                 'commit', '--allow-empty', '-m', 'new main')
        target = self.root / 'recovered'
        self.assertNotEqual(self.prepare(target, '--base', 'main').returncode, 0)
        result = self.prepare(target, '--remote', 'team')
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.git('-C', str(target), 'rev-parse', 'HEAD'), published)
        self.assertEqual(self.git('-C', str(target), 'status', '--porcelain'), '')
        self.assertEqual(self.git('-C', str(target), 'branch', '--show-current'), 'plan/42-inbox')
