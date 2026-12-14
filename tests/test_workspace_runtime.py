import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))

from gc01_fixture import git_environment, workspace_fixture
import workspace_runtime as runtime


def clean_environment():
    env = git_environment()
    for key in (runtime.STORE_ENV, runtime.TASK_ENV, runtime.REVISION_ENV):
        env.pop(key, None)
    return env


class RuntimeTests(unittest.TestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.root = Path(directory).resolve()
        self.source = self.root / 'legacy'
        self.source.mkdir()
        self.git('init', '-q')
        defaults = self.source / 'skills/orbyn-workflow/references/harness-defaults.json'
        defaults.parent.mkdir(parents=True)
        defaults.write_text('{}\n', encoding='utf-8')
        memory = self.source / 'skills/reflect/scripts/memory.py'
        memory.parent.mkdir(parents=True)
        memory.write_text('# support module\n', encoding='utf-8')
        self.store = runtime.RuntimeStore(self.root / 'store')
        self.first = self.revision('first')
        self.second = self.revision('second')
        self.store.install(self.source, self.first)
        self.store.activate(self.first)

    def git(self, *args):
        return subprocess.check_output(
            ['git', '-C', str(self.source), '-c', 'user.name=Fixture',
             '-c', 'user.email=fixture@example.invalid', '-c', 'core.hooksPath=', *args],
            env=git_environment(), text=True, timeout=30).strip()

    def revision(self, label, *, broken=False):
        for helper, relative in runtime.HELPERS.items():
            path = self.source / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            if broken:
                body = 'raise SystemExit(3)\n'
            elif helper == 'harness':
                body = f'print({label!r}, flush=True)\n'
                body += '''if len(sys.argv) == 5:
    Path(sys.argv[2]).touch()
    deadline = time.monotonic() + 45
    while not Path(sys.argv[3]).exists() and time.monotonic() < deadline:
        time.sleep(0.02)
    if not Path(sys.argv[3]).exists():
        raise SystemExit(2)
    subprocess.run([sys.executable, sys.argv[4], 'run', 'workspace'], check=True)
'''
            else:
                body = f'print({label!r}, flush=True)\n'
            path.write_text('import subprocess, sys, time\nfrom pathlib import Path\n' + body,
                            encoding='utf-8')
        self.git('add', '.')
        self.git('commit', '-qm', label)
        return self.git('rev-parse', 'HEAD')

    def command(self, *args):
        launcher = runtime.LIBRARY / 'scripts/workspace_runtime.py'
        return [sys.executable, str(launcher), '--store', str(self.store.root), *map(str, args)]

    def test_upgrade_during_build_and_child_started_after_activation(self):
        ready, proceed = self.root / 'ready', self.root / 'proceed'
        launcher = runtime.LIBRARY / 'scripts/workspace_runtime.py'
        legacy = self.source / runtime.HELPERS['harness']
        legacy_bytes = legacy.read_bytes()
        env = clean_environment()
        with subprocess.Popen(
            self.command('run', '--task', 'old-build', 'harness', 'build', ready, proceed, launcher),
            env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        ) as build:
            try:
                self.assertEqual(build.stdout.readline().strip(), 'first')
                self.store.install(self.source, self.second)
                self.store.activate(self.second)
                self.assertEqual(self.store.state()['tasks']['old-build'], self.first)
                output = subprocess.check_output(
                    self.command('run', '--task', 'new-build', 'workspace'), env=env, text=True, timeout=30)
                self.assertEqual(output.strip(), 'second')
            finally:
                proceed.touch()
                output, errors = build.communicate(timeout=60)
            self.assertEqual(build.returncode, 0, errors)
            self.assertEqual(output.strip(), 'first')
        self.assertEqual(legacy.read_bytes(), legacy_bytes)
        restarted = runtime.RuntimeStore(self.store.root)
        self.assertEqual(restarted.pin('old-build').parent.name, self.first)
        self.assertEqual(restarted.pin('new-build').parent.name, self.second)
        resumed = subprocess.check_output(self.command('run', '--task', 'old-build', 'workspace'),
                                          env=env, text=True, timeout=30)
        self.assertEqual(resumed.strip(), 'first')
        restarted.release('old-build')
        self.assertTrue(restarted.verify(self.first).is_dir())
        with self.assertRaisesRegex(runtime.RuntimeRefused, 'released or changed'):
            restarted.pin('old-build', expected=self.first)

    def test_activation_error_and_failed_install_preserve_active_state(self):
        broken = self.revision('broken', broken=True)
        with self.assertRaises(subprocess.CalledProcessError):
            self.store.install(self.source, broken)
        self.assertFalse((self.store.releases / broken).exists())
        self.store.install(self.source, self.second)
        with mock.patch('os.replace', side_effect=OSError('disk error')):
            with self.assertRaisesRegex(runtime.RuntimeRefused, 'disk error'):
                self.store.activate(self.second)
        self.assertEqual(self.store.state()['active'], self.first)
        self.assertEqual(self.store.pin('next-build').parent.name, self.first)

    def test_probe_that_changes_staged_files_prevents_publish(self):
        helper = self.source / runtime.HELPERS['harness']
        helper.write_text(
            "from pathlib import Path\nPath('probe.cache').write_text('unexpected', encoding='utf-8')\n",
            encoding='utf-8',
        )
        self.git('commit', '-qam', 'probe writes into its working directory')
        revision = self.git('rev-parse', 'HEAD')
        with self.assertRaisesRegex(runtime.RuntimeRefused, 'changed during'):
            self.store.install(self.source, revision)
        self.assertFalse((self.store.releases / revision).exists())
        self.assertEqual(self.store.state()['active'], self.first)

    def test_corrupted_active_uses_verified_fallback_for_new_tasks_only(self):
        self.store.install(self.source, self.second)
        self.store.activate(self.second)
        pinned = self.store.pin('second-task')
        (pinned / runtime.HELPERS['workspace']).write_text('changed', encoding='utf-8')
        self.assertEqual(self.store.pin('fallback-task').parent.name, self.first)
        with self.assertRaisesRegex(runtime.RuntimeRefused, 'integrity'):
            self.store.pin('second-task')
        self.store.rollback()
        self.assertEqual(self.store.state()['active'], self.first)
        self.assertTrue(pinned.is_dir())

    def test_first_activation_keeps_legacy_build_and_path(self):
        store = runtime.RuntimeStore(self.root / 'first-install')
        legacy = self.source / runtime.HELPERS['harness']
        # A legacy build and its child still read the absolute checkout paths.
        workspace = self.source / runtime.HELPERS['workspace']
        legacy_bytes, workspace_bytes = legacy.read_bytes(), workspace.read_bytes()
        controller = self.root / 'legacy-build.py'
        controller.write_text(
            'import subprocess, sys\n'
            'subprocess.run([sys.executable, sys.argv[1]], check=True)\n'
            'input()\n'
            'subprocess.run([sys.executable, sys.argv[2]], check=True)\n',
            encoding='utf-8',
        )
        with subprocess.Popen(
            [sys.executable, str(controller), str(legacy), str(workspace)],
            env=clean_environment(), stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, text=True,
        ) as build:
            try:
                self.assertEqual(build.stdout.readline().strip(), 'second')
                store.install(self.source, self.first)
                store.activate(self.first)
                self.assertEqual(store.pin('new-build').parent.name, self.first)
            finally:
                output, errors = build.communicate('\n', timeout=30)
            self.assertEqual(build.returncode, 0, errors)
            self.assertEqual(output.strip(), 'second')
        self.assertEqual(legacy.read_bytes(), legacy_bytes)
        self.assertEqual(workspace.read_bytes(), workspace_bytes)
        store.restore_active(None, candidate=self.first, legacy=self.source)
        self.assertIsNone(store.state()['active'])
        self.assertEqual(store.pin('new-build').parent.name, self.first)

    def test_corrupted_manifest_uses_verified_fallback(self):
        self.store.install(self.source, self.second)
        self.store.activate(self.second)
        pinned = self.store.pin('second-task')
        (pinned.parent / 'manifest.json').write_bytes(b'\xff')
        self.assertEqual(self.store.pin('fallback-task').parent.name, self.first)
        with self.assertRaisesRegex(runtime.RuntimeRefused, 'integrity'):
            self.store.pin('second-task')

    def test_child_cannot_switch_store_or_task_through_run_api(self):
        other = runtime.RuntimeStore(self.root / 'other-store')
        other.install(self.source, self.second)
        other.activate(self.second)
        self.store.pin('parent')
        inherited = {runtime.STORE_ENV: str(self.store.root), runtime.TASK_ENV: 'parent',
                     runtime.REVISION_ENV: self.first}
        with mock.patch.dict('os.environ', inherited):
            with self.assertRaisesRegex(runtime.RuntimeRefused, 'inherit'):
                other.run('parent', 'workspace', [])
            with self.assertRaisesRegex(runtime.RuntimeRefused, 'inherit'):
                self.store.run('other-task', 'workspace', [])
        self.assertEqual(other.state()['tasks'], {})
        self.assertEqual(self.store.state()['tasks'], {'parent': self.first})

    def test_full_length_ref_cannot_substitute_a_different_commit(self):
        alias = 'f' * len(self.first)
        self.git('branch', alias, self.first)
        fresh = runtime.RuntimeStore(self.root / 'fresh')
        with self.assertRaisesRegex(runtime.RuntimeRefused, 'exact Git commit'):
            fresh.install(self.source, alias)
        self.assertEqual(list(fresh.releases.iterdir()), [])
        self.assertIsNone(fresh.state()['active'])

    def test_status_does_not_create_a_store(self):
        store = runtime.RuntimeStore(self.root / 'disabled')
        self.assertEqual(store.state()['tasks'], {})
        self.assertFalse(store.root.exists())

    def test_rejects_a_ref_and_an_unsafe_task_id(self):
        with self.assertRaisesRegex(runtime.RuntimeRefused, 'full Git commit'):
            self.store.install(self.source, 'HEAD')
        with self.assertRaisesRegex(runtime.RuntimeRefused, 'task ID'):
            self.store.pin('../another')


class RuntimeHelperTests(unittest.TestCase):
    def test_real_entry_points_on_disposable_workspace(self):
        env = clean_environment()
        env.update(ORBYN_MEMORY='off')
        library = runtime.LIBRARY
        revision = subprocess.check_output(
            ['git', '-C', str(library), 'rev-parse', 'HEAD'], env=env, text=True, timeout=30,
        ).strip()
        with workspace_fixture(1) as fixture:
            (fixture.root / 'AGENTS.md').write_text('# Disposable test library\n', encoding='utf-8')
            (fixture.root / 'skills/catalog.json').write_text(
                '{"schema_version":1,"skills":[{"name":"fixture"}]}', encoding='utf-8',
            )
            store = runtime.RuntimeStore(fixture.root.parent / 'runtime')
            store.install(library, revision)
            store.activate(revision)
            launcher = [sys.executable, '-B', str(library / 'scripts/workspace_runtime.py'),
                        '--store', str(store.root), 'run', '--task', 'fixture']

            def run(helper, *args):
                return json.loads(subprocess.check_output(
                    [*launcher, helper, *map(str, args)], env=env, text=True, timeout=60,
                ))

            harness = run('harness', 'resolve', '--target', fixture.repository, '--workspace',
                          fixture.root, '--host', 'codex', '--no-probe', '--json')
            self.assertEqual(harness['slug'], 'widget')
            workspace = run('workspace', '--library', fixture.root, 'check', '--target',
                            fixture.repository, '--no-memory')
            self.assertEqual(Path(workspace['target']), fixture.repository)
            report = run('retirement', 'report', '--workspace', fixture.root, '--json')
            self.assertEqual(Path(report['workspace']), fixture.root)
            self.assertIn(fixture.agents[0], {Path(item['path']) for item in report['items']})
            self.assertTrue(fixture.agents[0].is_dir())
            self.assertEqual(store.state()['tasks'], {'fixture': revision})


if __name__ == '__main__':
    unittest.main()
