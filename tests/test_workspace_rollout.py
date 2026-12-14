from datetime import UTC, datetime, timedelta
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))

from gc01_fixture import git_environment
from workspace_rollout import Candidate, Health, HostDriver, LocalDriver, LocalTarget, Outcome, Risk, Rollout
from workspace_runtime import HELPERS, RuntimeStore


START = datetime(2026, 1, 1, tzinfo=UTC)
PASS = Health(Outcome.READY, synthetic_pass=True)


class RolloutTests(unittest.TestCase):
    def setUp(self):
        self.driver = Mock(spec=HostDriver)
        self.driver.prepare.return_value = Outcome.READY
        self.driver.activate.return_value = PASS
        self.driver.observe.return_value = PASS
        self.driver.rollback.return_value = PASS
        self.rollout = Rollout((('canary',), ('second', 'third')), timedelta(hours=2))

    def tick(self, hours):
        self.rollout.tick(START + timedelta(hours=hours), self.driver)

    def test_windows_per_stage_for_each_risk(self):
        for risk, window in ((Risk.DOCUMENTATION, 0), (Risk.HELPER, 24),
                             (Risk.RUNTIME, 48), (Risk.UNKNOWN, 48)):
            with self.subTest(risk=risk):
                self.rollout = Rollout((('canary',), ('later',)), timedelta(hours=1))
                candidate = Candidate('a', risk)
                self.rollout.offer(candidate)
                self.tick(0)
                if window:
                    self.tick(window - 1)
                    self.assertEqual(self.rollout.stage, 0)
                    self.tick(window)
                self.assertEqual(self.rollout.stage, 1)
                self.tick(window)
                if window:
                    self.tick(2 * window - 1)
                    self.assertIsNone(self.rollout.completed)
                    self.tick(2 * window)
                self.assertEqual(self.rollout.completed, 'a')
                self.assertIsNone(self.rollout.candidate)

    def test_candidate_fixed_and_pending_keeps_highest_risk(self):
        chosen = Candidate('first', Risk.HELPER)
        self.rollout.offer(chosen)
        self.tick(0)
        self.rollout.offer(Candidate('second', Risk.RUNTIME))
        self.rollout.offer(Candidate('latest', Risk.DOCUMENTATION))
        self.assertEqual(self.rollout.candidate, chosen)
        self.assertEqual(self.rollout.pending, Candidate('latest', Risk.RUNTIME))
        self.tick(24)
        self.tick(24)
        self.tick(48)
        self.assertEqual(self.rollout.completed, 'first')
        self.assertEqual(self.rollout.candidate, Candidate('latest', Risk.RUNTIME))
        self.assertEqual(self.rollout.hosts, {})

    def test_three_scheduled_offline_retries_and_hold(self):
        self.rollout.offer(Candidate('first', Risk.RUNTIME))
        self.driver.prepare.return_value = Outcome.OFFLINE
        for hour in (0, 1, 2, 3, 4, 5):
            self.tick(hour)
        self.assertIsNone(self.rollout.held)
        self.tick(6)
        self.assertIn('three scheduled retries', self.rollout.held)
        self.tick(9)
        self.assertEqual(self.driver.prepare.call_count, 4)
        self.driver.activate.assert_not_called()

    def test_offline_observation_does_not_count_toward_window(self):
        self.rollout.offer(Candidate('first', Risk.HELPER))
        self.tick(0)
        self.driver.observe.return_value = Health(Outcome.OFFLINE)
        self.tick(24)
        self.driver.observe.return_value = PASS
        self.tick(26)
        self.assertEqual(self.rollout.stage, 0)
        self.tick(50)
        self.assertEqual(self.rollout.stage, 1)

    def test_failed_activation_or_workload_rolls_back_and_verifies(self):
        for health in (Health(Outcome.FAILED), Health(Outcome.READY, synthetic_pass=False),
                       Health(Outcome.READY, synthetic_pass=True, workload_available=True)):
            with self.subTest(health=health):
                self.rollout = Rollout((('canary',),), timedelta(hours=1))
                candidate = Candidate('first', Risk.RUNTIME)
                self.rollout.offer(candidate)
                self.driver.activate.return_value = health
                self.driver.rollback.return_value = Health(Outcome.FAILED)
                self.tick(0)
                self.driver.rollback.assert_called_with('canary', candidate)
                self.assertIn('rollback unverified', self.rollout.held)
                self.assertIsNone(self.rollout.completed)

    def test_compatible_preferences_required_before_activation(self):
        self.rollout.offer(Candidate('first', Risk.HELPER))
        self.driver.prepare.return_value = Outcome.INCOMPATIBLE
        self.tick(0)
        self.driver.activate.assert_not_called()
        self.assertIn('incompatible preferences', self.rollout.held)

    def test_critical_replacement_requires_explicit_owner_authority(self):
        chosen = Candidate('first', Risk.RUNTIME)
        critical = Candidate('critical', Risk.RUNTIME)
        self.rollout.offer(chosen)
        self.tick(0)
        for authority in (False, None, 'unverified'):
            with self.assertRaisesRegex(ValueError, 'authorization'):
                self.rollout.replace_critical(critical, self.driver, owner_authorized=authority)
        self.assertEqual(self.rollout.candidate, chosen)
        self.driver.rollback.assert_not_called()

    def test_offline_activation_retries_after_checkpoint_without_advancing(self):
        self.rollout.offer(Candidate('first', Risk.HELPER))
        self.rollout.offer(Candidate('pending', Risk.RUNTIME))
        self.driver.activate.side_effect = [Health(Outcome.OFFLINE), PASS]
        self.tick(0)
        self.rollout = Rollout.from_checkpoint(json.loads(json.dumps(self.rollout.checkpoint())))
        self.tick(1)
        self.assertEqual(self.driver.activate.call_count, 1)
        self.tick(2)
        self.assertEqual(self.driver.activate.call_count, 2)
        self.driver.observe.assert_not_called()
        self.tick(25)
        self.assertEqual(self.rollout.stage, 0)
        self.tick(26)
        self.assertEqual(self.rollout.stage, 1)
        self.assertEqual(self.rollout.pending.revision, 'pending')

    def test_rollback_failure_on_one_host_preserves_attempt_for_recovery(self):
        self.rollout = Rollout((('first', 'second'), ('blocked',)), timedelta(hours=1))
        self.rollout.offer(Candidate('chosen', Risk.HELPER))
        self.driver.activate.side_effect = [PASS, Health(Outcome.FAILED)]
        self.driver.rollback.side_effect = [OSError('transport unavailable'), PASS, PASS]
        self.tick(0)
        self.assertIn('rollback unverified', self.rollout.held)
        self.assertEqual([call.args[0] for call in self.driver.rollback.call_args_list], ['first', 'second'])
        restarted = Rollout.from_checkpoint(self.rollout.checkpoint())
        self.assertTrue(restarted.rollback_activated(self.driver))
        self.assertIsNotNone(restarted.held)
        self.assertNotIn('rollback unverified', restarted.held)
        self.assertEqual(self.driver.rollback.call_args.args[0], 'first')

    def test_checkpoint_precedes_activation_and_rollback_effects(self):
        self.rollout.offer(Candidate('chosen', Risk.HELPER))
        checkpoints = []

        def activation(host, candidate):
            checkpoint = Rollout.from_checkpoint(checkpoints[-1])
            self.assertEqual(checkpoint.candidate.attempt, candidate.attempt)
            self.assertIsNotNone(checkpoint.hosts[host].activated_at)
            self.assertIsNone(checkpoint.held)
            return Health(Outcome.FAILED)

        def rollback(host, candidate):
            checkpoint = Rollout.from_checkpoint(checkpoints[-1])
            self.assertIn('activation or health check failed', checkpoint.held)
            self.assertIsNotNone(checkpoint.hosts[host].activated_at)
            return PASS

        self.driver.activate.side_effect = activation
        self.driver.rollback.side_effect = rollback
        self.rollout.tick(START, self.driver, persist=checkpoints.append)
        self.assertIsNone(Rollout.from_checkpoint(checkpoints[-1]).hosts['canary'].activated_at)

    def test_failed_checkpoint_write_prevents_activation_until_retried(self):
        self.rollout.offer(Candidate('chosen', Risk.HELPER))
        unavailable = Mock(side_effect=OSError('scheduler storage unavailable'))
        with self.assertRaisesRegex(OSError, 'scheduler storage'):
            self.rollout.tick(START, self.driver, persist=unavailable)
        self.driver.activate.assert_not_called()
        checkpoints = []

        def activate(*_):
            self.assertIsNotNone(checkpoints[-1]['hosts']['canary']['activated_at'])
            return PASS

        self.driver.activate.side_effect = activate
        self.rollout.tick(START, self.driver, persist=checkpoints.append)
        self.assertTrue(checkpoints[-1]['hosts']['canary']['activation_verified'])

    def test_completed_revision_offer_is_idempotent(self):
        self.rollout = Rollout((('canary',),), timedelta(hours=1))
        candidate = Candidate('first', Risk.DOCUMENTATION)
        self.rollout.offer(candidate)
        self.tick(0)
        self.rollout.offer(candidate)
        self.tick(1)
        self.assertIsNone(self.rollout.candidate)
        self.assertEqual(self.driver.activate.call_count, 1)

    def test_critical_replacement_invalidates_queued_pending_offer(self):
        first = Candidate('first', Risk.RUNTIME)
        queued = Candidate('queued', Risk.DOCUMENTATION)
        critical = Candidate('critical', Risk.HELPER)
        self.rollout.offer(first)
        self.tick(0)
        self.rollout.offer(queued)
        self.assertEqual(self.rollout.pending, queued)
        self.assertTrue(self.rollout.replace_critical(critical, self.driver, owner_authorized=True))
        self.assertIsNone(self.rollout.pending)
        self.assertEqual(self.rollout.candidate.revision, 'critical')
        self.driver.rollback.assert_called_once_with('canary', first)
        self.rollout = Rollout.from_checkpoint(self.rollout.checkpoint())
        self.tick(1)
        self.tick(25)
        self.tick(25)
        self.tick(49)
        self.assertEqual(self.rollout.completed, 'critical')
        self.assertIsNone(self.rollout.candidate)
        self.assertIsNone(self.rollout.pending)
        self.assertNotIn('queued', [call.args[1].revision for call in self.driver.activate.call_args_list])

    def test_probe_runtime_error_after_activation_holds_and_preserves_unverified_rollback(self):
        for phase in ('activate', 'observe'):
            for rollback_result in (PASS, RuntimeError('rollback transport failed')):
                with self.subTest(phase=phase, rollback=rollback_result):
                    self.setUp()
                    self.rollout = Rollout((('canary',), ('later',)), timedelta(hours=1))
                    candidate = Candidate('first', Risk.HELPER)
                    self.rollout.offer(candidate)
                    if phase == 'activate':
                        self.driver.activate.side_effect = RuntimeError('probe crashed during activation')
                    else:
                        self.driver.observe.side_effect = RuntimeError('probe crashed during observation')
                    self.driver.rollback.side_effect = (
                        [rollback_result] if isinstance(rollback_result, BaseException) else None
                    )
                    if not isinstance(rollback_result, BaseException):
                        self.driver.rollback.return_value = rollback_result
                    self.tick(0)
                    if phase == 'observe':
                        self.assertIsNone(self.rollout.held)
                        self.tick(1)
                    self.driver.rollback.assert_called_once_with('canary', candidate)
                    self.assertIn('activation or health check failed', self.rollout.held)
                    if isinstance(rollback_result, BaseException):
                        self.assertIn('rollback unverified', self.rollout.held)
                        self.assertIsNotNone(self.rollout.hosts['canary'].activated_at)
                    else:
                        self.assertNotIn('rollback unverified', self.rollout.held)
                        self.assertIsNone(self.rollout.hosts['canary'].activated_at)
                    self.assertIsNone(self.rollout.completed)


class LocalDriverTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.store = RuntimeStore(self.root / 'store')
        self.source = self.root / 'source'
        self.source.mkdir()

    def git(self, *args):
        return subprocess.check_output(
            ['git', '-C', str(self.source), '-c', 'user.name=Fixture', '-c',
             'user.email=fixture@example.invalid', '-c', 'core.hooksPath=', *args],
            env=git_environment(), text=True, timeout=30,
        ).strip()

    def revision(self, name):
        for relative in HELPERS.values():
            helper = self.source / relative
            helper.parent.mkdir(parents=True, exist_ok=True)
            helper.write_text(f'print({name!r})\n', encoding='utf-8')
        self.git('add', '.')
        self.git('commit', '-qm', name)
        return self.git('rev-parse', 'HEAD')

    def test_absent_host_preferences_keeps_store_disabled(self):
        driver = LocalDriver({'host': LocalTarget(self.store, self.source)},
                             available=lambda _: True, workload=lambda *_: None)
        self.assertIs(driver.prepare('host', Candidate('f' * 40, Risk.HELPER)), Outcome.DISABLED)
        self.assertFalse(self.store.root.exists())

    def test_local_preference_change_vetoes_activation_and_rollback_is_verified(self):
        self.git('init', '-q')
        runtime = self.source / 'scripts'
        runtime.mkdir()
        library_scripts = Path(__file__).resolve().parents[1] / 'scripts'
        for name in ('workspace_preferences.py', 'workspace_runtime.py'):
            shutil.copyfile(library_scripts / name, runtime / name)
        for relative in ('skills/orbyn-workflow/references/harness-defaults.json',
                         'skills/reflect/scripts/fixture.py'):
            path = self.source / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text('{}\n', encoding='utf-8')
        previous, next_revision, later = (self.revision(name) for name in ('previous', 'next', 'later'))
        self.store.install(self.source, previous)
        self.store.activate(previous)
        host = self.root / 'host'
        host.mkdir()
        prefs = host / 'preferences.json'
        shared = self.root / 'shared.json'
        enabled = '{"schema_version":1,"capabilities":{"pinned-runtime":true}}'
        prefs.write_text(enabled, encoding='utf-8')
        args = ('--host-dir', str(host), '--shared', str(shared))
        driver = LocalDriver({'host': LocalTarget(self.store, self.source, args)},
                             available=lambda _: True, workload=lambda *_: False)
        rollout = Rollout((('host',),), timedelta(hours=1))
        rollout.offer(Candidate(next_revision, Risk.HELPER))
        candidate = rollout.candidate
        self.assertIs(driver.prepare('host', candidate), Outcome.READY)
        prefs.write_text(enabled.replace('true', 'false'), encoding='utf-8')
        self.assertIs(driver.activate('host', candidate).outcome, Outcome.DISABLED)
        self.assertEqual(self.store.state()['active'], previous)
        prefs.write_text(enabled, encoding='utf-8')
        shared.write_text(enabled.replace('true', 'false'), encoding='utf-8')
        self.assertIs(driver.activate('host', candidate).outcome, Outcome.INCOMPATIBLE)
        self.assertEqual(self.store.state()['active'], previous)
        shared.write_text('{"schema_version":1,"capabilities":{}}', encoding='utf-8')
        rollout.tick(START, driver)
        self.assertIn('activation or health check failed', rollout.held)
        self.assertEqual(self.store.state()['active'], previous)
        self.assertEqual(prefs.read_text(encoding='utf-8'), enabled)
        self.store.install(self.source, later)
        self.store.activate(later)
        retry = Rollout((('host',),), timedelta(hours=1))
        retry.offer(Candidate(next_revision, Risk.HELPER))
        self.assertNotEqual(retry.candidate.attempt, candidate.attempt)
        retry.tick(START, driver)
        self.assertIsNotNone(retry.held)
        self.assertEqual(self.store.state()['active'], later)

    def test_workload_runtime_error_triggers_hold_and_preserves_unverified_rollback(self):
        self.git('init', '-q')
        runtime = self.source / 'scripts'
        runtime.mkdir()
        library_scripts = Path(__file__).resolve().parents[1] / 'scripts'
        for name in ('workspace_preferences.py', 'workspace_runtime.py'):
            shutil.copyfile(library_scripts / name, runtime / name)
        for relative in ('skills/orbyn-workflow/references/harness-defaults.json',
                         'skills/reflect/scripts/fixture.py'):
            path = self.source / relative
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text('{}\n', encoding='utf-8')
        previous, next_revision = (self.revision(name) for name in ('previous', 'next'))
        self.store.install(self.source, previous)
        self.store.activate(previous)
        host = self.root / 'host'
        host.mkdir()
        (host / 'preferences.json').write_text('{"schema_version":1,"capabilities":{"pinned-runtime":true}}',
                                              encoding='utf-8')
        args = ('--host-dir', str(host))

        def crashing_workload(*_):
            raise RuntimeError('workload probe crashed')

        driver = LocalDriver({'host': LocalTarget(self.store, self.source, args)},
                             available=lambda _: True, workload=crashing_workload)
        rollout = Rollout((('host',),), timedelta(hours=1))
        rollout.offer(Candidate(next_revision, Risk.HELPER))
        rollout.tick(START, driver)
        self.assertIn('activation or health check failed', rollout.held)
        self.assertNotIn('rollback unverified', rollout.held)
        self.assertEqual(self.store.state()['active'], previous)

        prior_helper = self.store.releases / previous / 'files' / HELPERS['harness']

        def damage_and_crash(*_):
            prior_helper.write_text('# damaged prior runtime\n', encoding='utf-8')
            raise RuntimeError('workload probe crashed')

        unverified_driver = LocalDriver({'host': LocalTarget(self.store, self.source, args)},
                                        available=lambda _: True, workload=damage_and_crash)
        unverified = Rollout((('host',),), timedelta(hours=1))
        unverified.offer(Candidate(next_revision, Risk.HELPER))
        unverified.tick(START, unverified_driver)
        self.assertIn('activation or health check failed', unverified.held)
        self.assertIn('rollback unverified', unverified.held)
        self.assertEqual(self.store.state()['active'], next_revision)


if __name__ == '__main__':
    unittest.main()
