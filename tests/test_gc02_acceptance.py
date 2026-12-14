"""CLI acceptance tests for GC-02 pin and offline failure behavior."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
LAUNCHER = ROOT / 'scripts' / 'workspace_runtime.py'
PIN_VARS = ('ORBYN_RUNTIME_STORE', 'ORBYN_RUNTIME_TASK', 'ORBYN_RUNTIME_REVISION')


class RuntimeAcceptanceTests(unittest.TestCase):
    def setUp(self):
        self.fixture = Path(self.enterContext(tempfile.TemporaryDirectory(prefix='gc02-'))).resolve()
        self.store = self.fixture / 'store'
        self.source = self.fixture / 'local-source.git'
        self.env = {key: value for key, value in os.environ.items()
                    if key.upper() not in PIN_VARS and not key.upper().startswith('GIT_')}
        self.env.update(GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull, GIT_TERMINAL_PROMPT='0')
        self.revision = self.git(ROOT, 'rev-parse', 'HEAD')
        object_format = self.git(ROOT, 'rev-parse', '--show-object-format')
        objects = self.git(ROOT, 'rev-parse', '--path-format=absolute', '--git-path', 'objects')
        self.git(self.fixture, 'init', '--quiet', '--bare', f'--object-format={object_format}', self.source)
        # The fixture reads existing objects through an alternate, with no commits or transport.
        (self.source / 'objects/info/alternates').write_bytes((objects + '\n').encode('utf-8'))
        self.missing_revision = ('f' if self.revision[0] != 'f' else 'e') * len(self.revision)
        self.success('install', self.source, self.revision)
        self.success('activate', self.revision)
        self.assertIn('usage:', self.success('run', '--task', 'parent', 'harness', '--help'))

    def git(self, cwd, *args):
        return subprocess.check_output(
            ['git', '-C', str(cwd), *map(str, args)], env={**self.env, 'GIT_ALLOW_PROTOCOL': 'file'},
            encoding='utf-8', timeout=60,
        ).strip()

    def launch(self, *args, inherited=None):
        explicit_store = ['--store', str(self.store)] if inherited is None else []
        return subprocess.run(
            [sys.executable, '-B', str(LAUNCHER), *explicit_store, *map(str, args)],
            env={**self.env, **(inherited or {})}, cwd=self.fixture, input='',
            encoding='utf-8', capture_output=True, timeout=150,
        )

    def success(self, *args, inherited=None):
        result = self.launch(*args, inherited=inherited)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def assert_refused(self, *args, reason, inherited=None):
        result = self.launch(*args, inherited=inherited)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(result.stdout, '')
        self.assertIn(reason, result.stderr)

    def status(self):
        return json.loads(self.success('status'))

    def test_mismatched_and_released_child_pins_cannot_start_helpers(self):
        inherited = dict(zip(PIN_VARS, (str(self.store), 'parent', self.revision)))
        self.assertIn('usage:', self.success('run', 'harness', '--help', inherited=inherited))
        before = self.status()
        self.assert_refused('run', 'harness', '--help', reason='inherited task pin was released or changed',
                            inherited={**inherited, 'ORBYN_RUNTIME_REVISION': self.missing_revision})
        self.assertEqual(self.status(), before)

        self.success('release', 'parent')
        self.assert_refused('run', 'harness', '--help', reason='inherited task pin was released or changed',
                            inherited=inherited)
        self.assertEqual(self.status()['tasks'], {})
        self.assertEqual(self.status()['active'], self.revision)
        self.assertTrue((self.store / 'releases' / self.revision).is_dir())

    def test_unavailable_revision_in_offline_source_preserves_the_active_pin(self):
        # The only remote is a nonexistent local path. No external service is needed.
        self.git(self.source, 'remote', 'add', 'origin', self.fixture / 'unavailable.git')
        self.git(self.source, 'config', 'core.repositoryformatversion', '1')
        self.git(self.source, 'config', 'extensions.partialClone', 'origin')
        self.git(self.source, 'config', 'remote.origin.promisor', 'true')
        before = (self.store / 'state.json').read_bytes()
        self.assert_refused('install', self.source, self.missing_revision, reason='exact Git commit ID')
        self.assertEqual((self.store / 'state.json').read_bytes(), before)
        self.assertEqual({entry.name for entry in (self.store / 'releases').iterdir()}, {self.revision})
        self.assertEqual(list(self.store.glob('.stage-*')), [])
        self.assertIn('usage:', self.success('run', '--task', 'parent', 'harness', '--help'))

    def test_unavailable_installed_release_recovers_original_pin_on_restart(self):
        release = self.store / 'releases' / self.revision
        offline = self.fixture / 'offline-release'
        before = (self.store / 'state.json').read_bytes()
        release.rename(offline)
        try:
            self.assert_refused('run', '--task', 'parent', 'harness', '--help', reason='integrity check failed')
            self.assert_refused('run', '--task', 'new-task', 'harness', '--help',
                                reason='No valid active or fallback runtime')
            self.assertEqual((self.store / 'state.json').read_bytes(), before)
        finally:
            offline.rename(release)

        self.assertIn('usage:', self.success('run', '--task', 'parent', 'harness', '--help'))
        self.assertEqual((self.store / 'state.json').read_bytes(), before)
        self.assertIn('usage:', self.success('run', '--task', 'new-task', 'harness', '--help'))
        self.assertEqual(self.status()['tasks'], {'parent': self.revision, 'new-task': self.revision})


if __name__ == '__main__':
    unittest.main()
