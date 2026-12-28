"""Exercise pickup against a real disposable worktree, without remote calls."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SKILL = Path(__file__).resolve().parents[1] / 'skills/orbyn-workflow'


class ResumeCheck(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.repo = self.root / 'repo'
        self.repo.mkdir()
        self.git('init', '-b', 'main')
        self.tracked = self.repo / 'a file'
        self.tracked.write_bytes(b'initial')
        self.git('add', '.')
        self.git('-c', 'user.name=Test', '-c', 'user.email=test@example.invalid',
                 'commit', '-m', 'initial')
        self.record = json.loads((SKILL / 'examples/public-only-handoff.json').read_bytes())
        snap = self.capture()
        self.record['checkout'] = snap['checkout']
        self.observed = dict(task_id='demo#1', branch=snap['branch'], owner=self.record['owner'],
                             steering_generation=2, plan_revision='plan@123', issue='demo#1',
                             blockers=[], pr='demo#2', pr_head=snap['checkout']['revision'], pr_state='draft')

    def git(self, *args):
        subprocess.run(['git', '-C', str(self.repo), *args], capture_output=True, check=True)

    def invoke(self, command, *args):
        return subprocess.run([sys.executable, str(SKILL / 'scripts/resume_check.py'), command,
                               '--repo', str(self.repo), *args], capture_output=True, text=True)

    def capture(self):
        result = self.invoke('capture')
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def check(self, **changes):
        args = []
        for key, data in [('handoff', self.record), ('saved', self.observed),
                          ('current', self.observed | changes)]:
            path = self.root / (key + '.json')
            path.write_text(json.dumps(data), encoding='utf-8')
            args.extend(['--' + key, str(path)])
        return self.invoke('check', *args)

    def test_reconcile_scope_before_action(self):
        result = self.check()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(json.loads(result.stdout)['authority'], 'unchecked')
        for changed in [dict(owner='peer'), dict(steering_generation=3), dict(plan_revision=None),
                        dict(pr_state='merged'), dict(pr_head='b' * 40), dict(blockers=['demo#3'])]:
            with self.subTest(changed=changed):
                self.assertEqual(self.check(**changed).returncode, 1)
        self.git('switch', '-c', 'other')
        self.assertEqual(self.check().returncode, 1)

    def test_digest_detects_changes_even_without_head_movement(self):
        def changed():
            self.assertEqual(self.check().returncode, 1)
            self.record['checkout'] = self.capture()['checkout']
            self.assertEqual(self.check().returncode, 0)

        self.assertIsNone(self.record['checkout']['diff_sha256'])
        self.tracked.write_bytes(b'candidate')
        changed()
        self.git('add', '.')
        changed()
        self.tracked.write_bytes(b'working')
        changed()
        untracked = self.repo / 'new file'
        for content in (b'first', b'other'):
            untracked.write_bytes(content)
            changed()
        self.git('-c', 'user.name=Test', '-c', 'user.email=test@example.invalid',
                 'commit', '-m', 'advance')
        self.assertEqual(self.check().returncode, 1)
