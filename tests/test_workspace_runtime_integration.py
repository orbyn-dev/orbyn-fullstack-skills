"""Connect guided setup and staged eligibility to new runtime pins."""

from contextlib import chdir
from datetime import UTC, datetime, timedelta
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'
sys.path.insert(0, str(SCRIPTS))

from workspace_rollout import Candidate, LocalDriver, LocalTarget, Outcome, Risk, Rollout
from workspace_runtime import HELPERS, REVISION_ENV, STORE_ENV, TASK_ENV, RuntimeStore, atomic_json, inventory, read_json


PREVIOUS = '1' * 40
CANDIDATE = '2' * 40
FALLBACK = '3' * 40


class RuntimeIntegrationTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory(prefix='gc-pin-policy-'))).resolve()
        self.store = RuntimeStore(self.root / 'store')
        self.source = self.root / 'source'
        self.source.mkdir()
        self.host = self.root / 'host preferences'
        self.shared = self.root / 'shared.json'
        self.repository = self.root / 'repository.json'
        self.preference_args = (
            '--host-dir', str(self.host), '--shared', str(self.shared), '--repository', str(self.repository),
        )
        self.env = {key: value for key, value in os.environ.items()
                    if key.upper() not in (STORE_ENV, TASK_ENV, REVISION_ENV)}

    def release(self, revision, *, preferences=True):
        root = self.store.releases / revision / 'files'
        for relative in HELPERS.values():
            script = root / relative
            script.parent.mkdir(parents=True, exist_ok=True)
            script.write_text(f'print({revision!r})\n', encoding='utf-8')
        if preferences:
            (root / 'scripts').mkdir()
            for file in ('workspace_runtime.py', 'workspace_preferences.py'):
                shutil.copyfile(SCRIPTS / file, root / 'scripts' / file)
        atomic_json(root.parent / 'manifest.json', {'revision': revision, 'files': inventory(root)})
        return root

    def launch(self, task, arguments=None):
        arguments = self.preference_args if arguments is None else arguments
        return subprocess.run(
            [sys.executable, '-B', str(SCRIPTS / 'workspace_runtime.py'), '--store', str(self.store.root),
             'run', '--task', task, *arguments, 'harness'],
            cwd=self.root, env=self.env, capture_output=True, encoding='utf-8', timeout=30,
        )

    def driver(self, arguments=None):
        arguments = self.preference_args if arguments is None else arguments
        return LocalDriver({'fixture': LocalTarget(self.store, self.source, arguments)},
                           available=lambda _: True, workload=lambda *_: None)

    def preference_command(self, *command, answers=''):
        result = subprocess.run(
            [sys.executable, '-B', str(SCRIPTS / 'workspace_preferences.py'), *self.preference_args, *command],
            cwd=self.root, env=self.env, input=answers, encoding='utf-8', capture_output=True, timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout.rstrip()

    def setup_preferences(self):
        self.assertTrue(self.preference_command('setup', answers='y\ny\n').endswith('saved'))

    def assert_refused(self, task, reason):
        refused = self.launch(task)
        self.assertEqual(refused.returncode, 1, refused.stderr)
        self.assertIn(reason, refused.stderr)
        self.assertEqual(refused.stdout, '')
        self.assertNotIn(task, self.store.state()['tasks'])

    def init_three_releases(self):
        original = self.release(PREVIOUS)
        self.release(FALLBACK)
        self.release(CANDIDATE)
        self.store.activate(FALLBACK)
        self.store.activate(PREVIOUS)
        self.setup_preferences()
        return original

    def test_revised_opt_out_rolls_back_on_restart_and_restores_the_older_fallback(self):
        original = self.init_three_releases()
        atomic_json(self.shared, {'schema_version': 1, 'capabilities': {'pinned-runtime': True}})
        relative = ('--host-dir', self.host.name, '--shared=' + self.shared.name,
                    '--repository', self.repository.name)
        with chdir(self.root):
            driver = self.driver(relative)
        first = self.launch('before', relative)
        self.assertEqual((first.returncode, first.stdout.strip()), (0, PREVIOUS), first.stderr)
        rollout = Rollout((('fixture',),), timedelta(hours=1))
        rollout.offer(Candidate(CANDIDATE, Risk.HELPER))
        start = datetime(2026, 1, 1, tzinfo=UTC)
        checkpoint = self.root / 'scheduler.json'
        rollout.tick(start, driver, persist=lambda state: atomic_json(checkpoint, state))
        switched = self.launch('during', relative)
        self.assertEqual((switched.returncode, switched.stdout.strip()), (0, CANDIDATE), switched.stderr)

        self.assertEqual(self.preference_command('setup', answers='n\ny\n'), 'unchanged')
        revise = ('setup', '--revise', 'pinned-runtime')
        self.assertTrue(self.preference_command(*revise, answers='n\nn\n').endswith('unchanged'))
        self.assertTrue(self.preference_command(*revise, answers='n\ny\n').endswith('saved'))
        self.assertEqual(read_json(self.host / 'preferences.json')['capabilities'], {'pinned-runtime': False})
        self.assertEqual(read_json(self.shared)['capabilities'], {'pinned-runtime': True})
        self.assert_refused('disabled-new-task', 'disabled')

        self.store = RuntimeStore(self.store.root)
        restored = Rollout.from_checkpoint(read_json(checkpoint))
        restored.tick(start + timedelta(hours=1), self.driver())
        self.assertIn('runtime disabled', restored.held)
        self.assertEqual(self.store.state(), {'schema': 1, 'active': PREVIOUS, 'fallback': FALLBACK,
                                             'tasks': {'before': PREVIOUS, 'during': CANDIDATE}})
        self.preference_command('restore')
        (original / HELPERS['harness']).write_text('# damaged disposable active release\n', encoding='utf-8')
        fallback = self.launch('new-fallback-task', relative)
        self.assertEqual((fallback.returncode, fallback.stdout.strip()), (0, FALLBACK), fallback.stderr)
        damaged = self.launch('before')
        self.assertEqual(damaged.returncode, 1)
        self.assertIn('integrity check failed', damaged.stderr)
        self.assertEqual(self.store.state()['tasks'],
                         {'before': PREVIOUS, 'during': CANDIDATE, 'new-fallback-task': FALLBACK})

    def test_legacy_receipt_captures_the_fallback_before_resuming_activation(self):
        self.init_three_releases()
        driver = self.driver()
        candidate = Candidate(CANDIDATE, Risk.HELPER)
        self.assertIs(driver.prepare('fixture', candidate), Outcome.READY)
        receipt_path = driver.receipt(driver.targets['fixture'], CANDIDATE)
        receipt = read_json(receipt_path)
        del receipt['previous_fallback']
        atomic_json(receipt_path, receipt)
        restarted = self.driver()
        self.assertTrue(restarted.activate('fixture', candidate).passed)
        self.assertEqual(read_json(receipt_path)['previous_fallback'], FALLBACK)
        self.assertTrue(self.driver().rollback('fixture', candidate).passed)
        self.assertEqual(self.store.state()['active'], PREVIOUS)
        self.assertEqual(self.store.state()['fallback'], FALLBACK)

    def test_legacy_receipt_with_candidate_already_active_does_not_guess_a_fallback(self):
        self.init_three_releases()
        driver = self.driver()
        candidate = Candidate(CANDIDATE, Risk.HELPER)
        self.assertIs(driver.prepare('fixture', candidate), Outcome.READY)
        self.store.activate(CANDIDATE)
        receipt_path = driver.receipt(driver.targets['fixture'], CANDIDATE)
        receipt = read_json(receipt_path)
        del receipt['previous_fallback']
        atomic_json(receipt_path, receipt)
        self.assertTrue(self.driver().rollback('fixture', candidate).passed)
        self.assertEqual(self.store.state()['active'], PREVIOUS)
        self.assertIsNone(self.store.state()['fallback'])
        self.store.verify(FALLBACK)

    def test_rollback_omits_a_recorded_fallback_that_failed_verification(self):
        self.init_three_releases()
        driver = self.driver()
        candidate = Candidate(CANDIDATE, Risk.HELPER)
        self.assertIs(driver.prepare('fixture', candidate), Outcome.READY)
        self.assertTrue(driver.activate('fixture', candidate).passed)
        damaged = self.store.releases / FALLBACK / 'files' / HELPERS['harness']
        damaged.write_text('# damaged disposable fallback\n', encoding='utf-8')
        self.assertTrue(self.driver().rollback('fixture', candidate).passed)
        self.assertEqual(self.store.state()['active'], PREVIOUS)
        self.assertIsNone(self.store.state()['fallback'])

    def test_setup_and_rollout_share_policy_for_new_pins_without_repinning_existing_tasks(self):
        self.release(PREVIOUS)
        self.release(CANDIDATE)
        self.store.activate(PREVIOUS)
        driver = self.driver()
        candidate = Candidate(CANDIDATE, Risk.HELPER)
        self.assertIs(driver.prepare('fixture', candidate), Outcome.DISABLED)
        self.assert_refused('before-setup', 'disabled')
        self.assertFalse(self.host.exists())

        self.setup_preferences()
        old = self.launch('old-task')
        self.assertEqual(old.returncode, 0, old.stderr)
        self.assertEqual(old.stdout.strip(), PREVIOUS)
        self.assertIs(driver.prepare('fixture', candidate), Outcome.READY)
        self.assertTrue(driver.activate('fixture', candidate).passed)
        switched = self.launch('new-task')
        self.assertEqual(switched.returncode, 0, switched.stderr)
        self.assertEqual(switched.stdout.strip(), CANDIDATE)

        atomic_json(self.repository, {'schema_version': 1, 'disable': ['pinned-runtime']})
        self.assertIs(driver.observe('fixture', candidate).outcome, Outcome.DISABLED)
        self.assert_refused('restricted-task', 'disabled')
        for task, revision in (('old-task', PREVIOUS), ('new-task', CANDIDATE)):
            resumed = self.launch(task)
            self.assertEqual(resumed.returncode, 0, resumed.stderr)
            self.assertEqual(resumed.stdout.strip(), revision)
        self.assertEqual(self.store.state()['tasks'], {'old-task': PREVIOUS, 'new-task': CANDIDATE})

    def test_fallback_needs_preferences_support_in_the_revision_it_would_pin(self):
        self.release(PREVIOUS, preferences=False)
        candidate = self.release(CANDIDATE)
        self.store.activate(PREVIOUS)
        self.store.activate(CANDIDATE)
        self.setup_preferences()
        (candidate / HELPERS['harness']).write_text('# damaged disposable release\n', encoding='utf-8')

        self.assert_refused('fallback-task', 'Incompatible runtime preferences')
        self.assertEqual(self.store.state()['fallback'], PREVIOUS)

    def test_verified_fallback_can_pin_with_shared_owner_preferences(self):
        self.release(PREVIOUS)
        candidate = self.release(CANDIDATE)
        self.store.activate(PREVIOUS)
        self.store.activate(CANDIDATE)
        atomic_json(self.shared, {'schema_version': 1, 'capabilities': {'pinned-runtime': True}})
        (candidate / HELPERS['harness']).write_text('# damaged disposable release\n', encoding='utf-8')

        launched = self.launch('fallback-task')
        self.assertEqual(launched.returncode, 0, launched.stderr)
        self.assertEqual(launched.stdout.strip(), PREVIOUS)
        self.assertEqual(self.store.state()['tasks'], {'fallback-task': PREVIOUS})
        self.assertFalse(self.host.exists())


if __name__ == '__main__':
    unittest.main()
