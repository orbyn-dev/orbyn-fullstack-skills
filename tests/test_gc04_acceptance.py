"""Scheduler acceptance tests with disposable GC-02 stores and GC-03 preferences."""

from datetime import UTC, datetime, timedelta
from pathlib import Path
import shutil
import sys
import tempfile
import unittest


SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'
sys.path.insert(0, str(SCRIPTS))

from workspace_rollout import Candidate, LocalDriver, LocalTarget, Risk, Rollout
from workspace_runtime import HELPERS, RuntimeStore, atomic_json, inventory, read_json


START = datetime(2026, 1, 1, tzinfo=UTC)
PREVIOUS = '1' * 40
CANDIDATE = '2' * 40
QUEUED = '3' * 40
CRITICAL = '4' * 40


class RolloutAcceptanceTests(unittest.TestCase):
    def setUp(self):
        self.fixture = Path(self.enterContext(tempfile.TemporaryDirectory(prefix='gc04-'))).resolve()
        self.legacy = self.fixture / 'legacy'
        for relative in HELPERS.values():
            helper = self.legacy / relative
            helper.parent.mkdir(parents=True, exist_ok=True)
            helper.write_text('print("disposable helper")\n', encoding='utf-8')
        modules = self.legacy / 'scripts'
        modules.mkdir()
        for name in ('workspace_preferences.py', 'workspace_runtime.py'):
            shutil.copyfile(SCRIPTS / name, modules / name)

        self.shared = self.fixture / 'shared.json'
        atomic_json(self.shared, {'schema_version': 1, 'capabilities': {'pinned-runtime': True}})
        self.scheduler = self.fixture / 'scheduler.json'
        self.targets = {}
        self.workloads = {}
        self.observed_hosts = []

    def add_host(self, name, *, opted_out=False, revisions=(PREVIOUS, CANDIDATE)):
        store = RuntimeStore(self.fixture / name / 'store')
        # Supply already-installed fixture releases so the scheduler uses its real probe and rollback paths.
        for revision in revisions:
            release = store.releases / revision
            files = release / 'files'
            shutil.copytree(self.legacy, files)
            atomic_json(release / 'manifest.json', {'revision': revision, 'files': inventory(files)})
        store.activate(PREVIOUS)
        preferences = self.fixture / name / 'host settings'
        preferences.mkdir()
        if opted_out:
            atomic_json(preferences / 'preferences.json',
                        {'schema_version': 1, 'capabilities': {'pinned-runtime': False}})
        args = ('--host-dir', str(preferences), '--shared', str(self.shared))
        self.targets[name] = LocalTarget(store, self.legacy, args)
        return store

    def driver(self):
        def workload(host, _candidate):
            self.observed_hosts.append(host)
            return self.workloads.get(host)

        return LocalDriver(self.targets, available=lambda _: True, workload=workload)

    def begin(self, stages, risk):
        rollout = Rollout(stages, timedelta(hours=1))
        rollout.offer(Candidate(CANDIDATE, risk))
        self.persist(rollout.checkpoint())
        return rollout

    def persist(self, checkpoint):
        atomic_json(self.scheduler, checkpoint)

    def restart(self):
        return Rollout.from_checkpoint(read_json(self.scheduler))

    def test_later_host_opt_out_rolls_back_canary_after_scheduler_restart(self):
        canary = self.add_host('canary')
        later = self.add_host('later', opted_out=True)
        downstream = self.add_host('downstream')
        later_state = later.state_path.read_bytes()
        downstream_state = downstream.state_path.read_bytes()
        host_choices = self.fixture / 'later' / 'host settings' / 'preferences.json'
        original_choices = host_choices.read_bytes()
        self.workloads['canary'] = True
        original_pin = canary.pin('running-before-rollout')

        rollout = self.begin((('canary',), ('later',), ('downstream',)), Risk.HELPER)
        rollout.tick(START, self.driver(), persist=self.persist)
        self.assertEqual(canary.state()['active'], CANDIDATE)
        candidate_pin = canary.pin('started-on-canary')
        eligible_at = START + timedelta(hours=24)
        rollout.tick(eligible_at, self.driver(), persist=self.persist)
        self.assertEqual(self.restart().stage, 1)
        self.assertEqual(later.state_path.read_bytes(), later_state)

        restarted = self.restart()
        restarted.tick(eligible_at, self.driver(), persist=self.persist)
        recovered = self.restart()
        self.assertIn('later: runtime disabled', recovered.held)
        self.assertIsNone(recovered.completed)
        self.assertEqual(canary.state()['active'], PREVIOUS)
        self.assertEqual(canary.pin('running-before-rollout'), original_pin)
        self.assertEqual(canary.pin('started-on-canary'), candidate_pin)
        self.assertEqual(canary.pin('started-after-rollback').parent.name, PREVIOUS)
        self.assertEqual(later.state_path.read_bytes(), later_state)
        self.assertEqual(downstream.state_path.read_bytes(), downstream_state)
        self.assertEqual(host_choices.read_bytes(), original_choices)
        self.assertEqual(self.observed_hosts, ['canary', 'canary'])

    def test_late_workload_failure_holds_next_stage_until_rollback_can_be_verified(self):
        canary = self.add_host('canary')
        later = self.add_host('later')
        later_state = later.state_path.read_bytes()
        rollout = self.begin((('canary',), ('later',)), Risk.RUNTIME)
        rollout.tick(START, self.driver(), persist=self.persist)
        self.assertEqual(canary.state()['active'], CANDIDATE)
        rollout.offer(Candidate(QUEUED, Risk.DOCUMENTATION))
        self.persist(rollout.checkpoint())

        prior_helper = canary.releases / PREVIOUS / 'files' / HELPERS['harness']
        original_helper = prior_helper.read_bytes()
        prior_helper.write_bytes(original_helper + b'# damaged fixture runtime\n')
        self.workloads['canary'] = False
        deadline = START + timedelta(hours=48)
        self.restart().tick(deadline, self.driver(), persist=self.persist)
        held = self.restart()
        self.assertIn('activation or health check failed', held.held)
        self.assertIn('rollback unverified', held.held)
        self.assertEqual(canary.state()['active'], CANDIDATE)
        self.assertEqual(later.state_path.read_bytes(), later_state)
        self.assertEqual(held.pending.revision, QUEUED)

        prior_helper.write_bytes(original_helper)
        self.assertTrue(held.rollback_activated(self.driver()))
        self.persist(held.checkpoint())
        recovered = self.restart()
        recovered.tick(deadline + timedelta(hours=1), self.driver(), persist=self.persist)
        self.assertEqual(canary.state()['active'], PREVIOUS)
        self.assertIn('activation or health check failed', recovered.held)
        self.assertNotIn('rollback unverified', recovered.held)
        self.assertIsNone(recovered.completed)
        self.assertEqual(recovered.pending.revision, QUEUED)
        self.assertEqual(later.state_path.read_bytes(), later_state)
        self.assertEqual(self.observed_hosts, ['canary', 'canary'])

    def test_critical_replacement_invalidates_queued_offer_across_stages(self):
        canary = self.add_host('canary', revisions=(PREVIOUS, CANDIDATE, QUEUED, CRITICAL))
        later = self.add_host('later', revisions=(PREVIOUS, CANDIDATE, QUEUED, CRITICAL))
        rollout = self.begin((('canary',), ('later',)), Risk.RUNTIME)
        rollout.tick(START, self.driver(), persist=self.persist)
        self.assertEqual(canary.state()['active'], CANDIDATE)
        rollout.offer(Candidate(QUEUED, Risk.HELPER))
        self.persist(rollout.checkpoint())

        restarted = self.restart()
        self.assertTrue(restarted.replace_critical(Candidate(CRITICAL, Risk.DOCUMENTATION), self.driver(),
                                                 owner_authorized=True, persist=self.persist))
        self.assertEqual(canary.state()['active'], PREVIOUS)
        self.assertIsNone(restarted.pending)

        resumed = self.restart()
        self.assertIsNone(resumed.pending)
        resumed.tick(START + timedelta(hours=1), self.driver(), persist=self.persist)
        resumed.tick(START + timedelta(hours=2), self.driver(), persist=self.persist)
        finished = self.restart()
        self.assertEqual(finished.completed, CRITICAL)
        self.assertIsNone(finished.candidate)
        self.assertIsNone(finished.pending)
        self.assertEqual(canary.state()['active'], CRITICAL)
        self.assertEqual(later.state()['active'], CRITICAL)

    def test_workload_runtime_error_after_activation_holds_and_recovers_rollback(self):
        canary = self.add_host('canary')
        later = self.add_host('later')
        later_state = later.state_path.read_bytes()
        self.workloads['canary'] = True
        rollout = self.begin((('canary',), ('later',)), Risk.RUNTIME)
        rollout.tick(START, self.driver(), persist=self.persist)
        self.assertEqual(canary.state()['active'], CANDIDATE)

        prior_helper = canary.releases / PREVIOUS / 'files' / HELPERS['harness']
        original_helper = prior_helper.read_bytes()
        prior_helper.write_bytes(original_helper + b'# damaged fixture runtime\n')

        def failing_workload(host, _candidate):
            self.observed_hosts.append(host)
            raise RuntimeError('workload probe crashed')

        failing_driver = LocalDriver(self.targets, available=lambda _: True, workload=failing_workload)
        deadline = START + timedelta(hours=48)
        self.restart().tick(deadline, failing_driver, persist=self.persist)
        held = self.restart()
        self.assertIn('activation or health check failed', held.held)
        self.assertIn('rollback unverified', held.held)
        self.assertEqual(canary.state()['active'], CANDIDATE)
        self.assertEqual(later.state_path.read_bytes(), later_state)

        prior_helper.write_bytes(original_helper)
        self.assertTrue(held.rollback_activated(failing_driver))
        self.persist(held.checkpoint())
        recovered = self.restart()
        self.assertEqual(canary.state()['active'], PREVIOUS)
        self.assertIn('activation or health check failed', recovered.held)
        self.assertNotIn('rollback unverified', recovered.held)
        self.assertIsNone(recovered.completed)
        self.assertEqual(later.state_path.read_bytes(), later_state)


if __name__ == '__main__':
    unittest.main()
