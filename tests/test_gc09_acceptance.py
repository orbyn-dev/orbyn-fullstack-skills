"""Acceptance tests for the GC-09 shadow boundary and data preservation."""

from datetime import UTC, datetime, timedelta
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))

from workspace_registry import Owner, Process, Registry
from workspace_retirement import Approval, retire
from workspace_shadow import Evidence, Observation, Pilot


HOST = 'disposable-gc09-host'
REVISION = 'disposable-gc09-revision'
NOW = datetime(2026, 1, 8, tzinfo=UTC)


class RetirementAcceptanceTests(unittest.TestCase):
    def setUp(self):
        self.fixture = Path(self.enterContext(tempfile.TemporaryDirectory(prefix='gc09-'))).resolve()
        self.candidate = self.fixture / 'managed' / 'build'
        self.candidate.mkdir(parents=True)
        self.lock_dir = self.fixture / 'output'
        self.lock_dir.mkdir()
        self.receipts = self.fixture / 'receipts'
        self.receipts.mkdir()
        for name, contents in (
            ('managed/build/artifact.bin', b'disposable build'),
            ('managed/build/nested/KEEP.txt', b'candidate-local evidence'),
            ('source/.git/HEAD', b'ref: refs/heads/feature\n'),
            ('source/feature.txt', b'feature data'),
            ('output/evidence.txt', b'retained evidence'),
            ('shared-packages/index.bin', b'retained shared package store'),
        ):
            resource = self.fixture / name
            resource.parent.mkdir(parents=True, exist_ok=True)
            resource.write_bytes(contents)

        self.database = self.fixture / 'registry.sqlite'
        self.registry = Registry(self.database, self.candidate.parent)
        self.registry.initialize()
        self.generation = self.registry.register(self.candidate, Owner('batch', 'feature', 'fixture', 'build'))
        self.process = Process(123, 'fixture reader')
        self.verify_owner = Mock(return_value=False)
        self.driver = Mock()
        self.driver.move.side_effect = AssertionError('A shadow-only request reached the move adapter')
        self.legacy_eligible = Mock(side_effect=AssertionError('A shadow-only request probed legacy eligibility'))
        self.check_usage = Mock(side_effect=AssertionError('A shadow-only request probed usage'))
        self.free_bytes = Mock(side_effect=AssertionError('A shadow-only request measured disk space'))

    def snapshot(self):
        return {path.relative_to(self.fixture).as_posix():
                (path.stat().st_mtime_ns, path.read_bytes()) if path.is_file() else None
                for path in self.fixture.rglob('*')}

    def assert_shadow(self, report, approval, now=NOW):
        original = self.snapshot()
        result = retire(
            self.registry, self.generation, host=HOST, revision=REVISION, report=report, approval=approval,
            verify_owner=self.verify_owner, enabled=lambda: True, legacy_eligible=self.legacy_eligible,
            check_usage=self.check_usage, driver=self.driver, lock_dir=self.lock_dir, receipts=self.receipts,
            clock=lambda: now, free_bytes=self.free_bytes,
        )
        self.assertEqual(result, {'outcome': 'shadow', 'physical_free_delta': None})
        self.assertEqual(self.snapshot(), original)
        self.driver.move.assert_not_called()
        self.legacy_eligible.assert_not_called()
        self.check_usage.assert_not_called()
        self.free_bytes.assert_not_called()

    def report_fixture(self):
        # Exercise approval checks with an in-memory, ready-shaped fixture. It supplies no real evidence or authority.
        pilot = Pilot(REVISION, (HOST,))
        for days_ago in range(7, -1, -1):
            pilot.record(HOST, Observation(NOW - timedelta(days=days_ago), Evidence.OBSERVED, 0, 0, 0, 1))
        self.assertTrue(pilot.report(NOW)['hosts'][HOST]['ready'])
        return pilot

    def test_unapproved_candidate_keeps_active_reader_source_and_evidence(self):
        reader = self.registry.acquire(self.generation, 'read', self.process, 1)
        self.assert_shadow(self.report_fixture().report(NOW), None)
        self.verify_owner.assert_not_called()
        self.registry.heartbeat(reader, 2)
        self.registry.release(reader)
        self.registry.release(self.registry.acquire(self.generation, 'write', self.process, 3))

    def test_expiry_and_changed_report_refuse_before_owner_verification(self):
        pilot = self.report_fixture()
        report = pilot.report(NOW)
        expires = NOW + timedelta(hours=1)
        unverified = Approval(HOST, REVISION, report['digest'], expires)
        # The control reaches a verifier that explicitly denies. No test authenticates an owner decision.
        self.assert_shadow(report, unverified)
        self.verify_owner.assert_called_once_with(unverified, report)
        self.verify_owner.reset_mock()

        self.assert_shadow(report, unverified, now=expires)
        self.verify_owner.assert_not_called()

        refreshed_at = NOW + timedelta(minutes=30)
        refreshed_report = pilot.report(refreshed_at)
        self.assertNotEqual(refreshed_report['digest'], report['digest'])
        self.assert_shadow(refreshed_report, unverified, now=refreshed_at)
        self.verify_owner.assert_not_called()

    def test_matching_unexpired_record_cannot_use_stale_evidence(self):
        report = self.report_fixture().report(NOW)
        unverified = Approval(HOST, REVISION, report['digest'], NOW + timedelta(days=2))
        last_fresh_check = NOW + timedelta(days=1)
        self.assert_shadow(report, unverified, now=last_fresh_check)
        self.verify_owner.assert_called_once_with(unverified, report)
        self.verify_owner.reset_mock()

        self.assert_shadow(report, unverified, now=last_fresh_check + timedelta(seconds=1))
        self.verify_owner.assert_not_called()


if __name__ == '__main__':
    unittest.main()
