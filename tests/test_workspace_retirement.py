from dataclasses import replace
from datetime import UTC, datetime, timedelta, tzinfo
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))

from workspace_budget import RetentionCandidate, rank_candidates
from workspace_registry import Held, Owner, Process, Registry, directory_identity
from workspace_retirement import Approval, MoveProof, allowed, guard_tree, reconcile, retire
from workspace_runtime import atomic_json
from workspace_shadow import Evidence, Observation, Pilot


HOST = 'fixture-host'
REVISION = 'fixture'
NOW = datetime(2026, 1, 8, tzinfo=UTC)


class RepeatedHour(tzinfo):
    def utcoffset(self, value):
        return timedelta(hours=-5 if value.fold else -4)


def report_pilot(last_comparison):
    pilot = Pilot(REVISION, (HOST,))
    for days_ago in range(7, -1, -1):
        pilot.record(HOST, Observation(last_comparison - timedelta(days=days_ago),
                                       Evidence.OBSERVED, 0, 0, 0, 1))
    return pilot


class RetirementTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.build = self.root / 'managed/build'
        self.build.mkdir(parents=True)
        self.receipts = self.root / 'receipts'
        self.receipts.mkdir()
        self.lock_dir = self.root / 'output'
        self.lock_dir.mkdir()
        self.registry = Registry(self.root / 'registry.sqlite', self.build.parent)
        self.registry.initialize()
        self.generation = self.registry.register(self.build, Owner('fixture', 'feature', 'agent', 'build'))
        self.reader = Process(1, 'fixture')

    def pending_receipt(self, outcome='claimed'):
        # Seed the recovery boundary directly without calling retirement or approving a host.
        token = self.registry.claim(self.generation)
        with self.registry.connection() as database:
            row = self.registry.lookup(database, self.generation)
        receipt = self.receipts / f'{token}.json'
        receipt.write_text(json.dumps({
            'schema_version': 1, 'claim': token, 'generation': self.generation,
            'host': 'fixture-host', 'revision': 'fixture', 'path': row['path'],
            'identity': row['identity'], 'managed_root_identity': directory_identity(self.build.parent),
            'outcome': outcome, 'physical_free_delta': None,
        }), encoding='utf-8')
        return receipt

    def recover(self, receipt, inspect):
        return reconcile(self.registry, receipt, lock_dir=self.lock_dir, inspect=inspect)

    def assert_claim_held(self):
        with self.assertRaisesRegex(Held, 'retirement claim'):
            self.registry.acquire(self.generation, 'read', self.reader, 1)

    def test_idle_rows_do_not_extend_the_approval_comparison_window(self):
        pilot = report_pilot(NOW)
        published = NOW + timedelta(hours=23)
        pilot.record(HOST, Observation(published, Evidence.OBSERVED, 0, 0, None, 0))
        report = pilot.report(published)
        approval = Approval(HOST, REVISION, report['digest'], NOW + timedelta(days=3))
        self.assertTrue(report['hosts'][HOST]['ready'])
        verify = Mock(return_value=True)
        self.assertTrue(allowed(HOST, REVISION, report, approval, NOW + timedelta(days=1), verify,
                                enabled=True))
        verify.reset_mock()
        stale = NOW + timedelta(days=1, seconds=1)
        self.assertFalse(allowed(HOST, REVISION, report, approval, stale, verify, enabled=True))
        verify.assert_not_called()

    def test_invalid_measurement_holds_even_with_matching_report_digest(self):
        report = report_pilot(NOW).report(NOW)
        report['hosts'][HOST]['measurements'][-1]['sampled'] = 'unavailable'
        del report['digest']
        report['digest'] = hashlib.sha256(json.dumps(report, sort_keys=True).encode('utf-8')).hexdigest()
        approval = Approval(HOST, REVISION, report['digest'], NOW + timedelta(days=1))
        verify = Mock(return_value=True)
        self.assertFalse(allowed(HOST, REVISION, report, approval, NOW, verify, enabled=True))
        verify.assert_not_called()

    def test_repeated_hour_orders_warm_deadlines_and_approval_expiry_in_utc(self):
        zone = RepeatedHour()
        first = datetime(2026, 11, 1, 1, 45, tzinfo=zone, fold=0)
        second = datetime(2026, 11, 1, 1, 15, tzinfo=zone, fold=1)
        self.assertEqual(second.astimezone(UTC) - first.astimezone(UTC), timedelta(minutes=30))
        candidate = RetentionCandidate(self.generation, 100, 1, second, False)
        self.assertEqual(rank_candidates([candidate], first, eligible=lambda _: True), [])
        self.assertEqual(rank_candidates([candidate], second, eligible=lambda _: True), [candidate])

        published = first.astimezone(UTC) - timedelta(minutes=10)
        report = report_pilot(published).report(published)
        approval = Approval(HOST, REVISION, report['digest'], first)
        verify = Mock(return_value=True)
        self.assertTrue(allowed(HOST, REVISION, report, approval, published, verify, enabled=True))
        verify.reset_mock()
        self.assertFalse(allowed(HOST, REVISION, report, approval, second, verify, enabled=True))
        verify.assert_not_called()

    def test_final_fake_driver_guard_rechecks_live_retention_eligibility_and_usage(self):
        report = report_pilot(NOW).report(NOW)
        approval = Approval(HOST, REVISION, report['digest'], NOW + timedelta(days=2))
        for changed, reason in (('warm', 'retention policy'), ('pin', 'retention policy'),
                                ('eligibility', 'eligibility'), ('usage', 'usage'),
                                ('approval', 'approval'), ('freshness', 'approval')):
            with self.subTest(changed=changed):
                path = self.build.parent / changed
                path.mkdir()
                sentinel = path / 'artifact.bin'
                sentinel.write_bytes(b'held fixture artifact')
                generation = self.registry.register(path, Owner('fixture', 'feature', 'agent', changed))
                original = RetentionCandidate(generation, 100, 1, NOW, False)
                live = {'candidate': original, 'eligibility': True, 'usage': True, 'approval': True, 'now': NOW}
                policy = Mock(side_effect=lambda _: live['candidate'])
                legacy = Mock(side_effect=lambda _: live['eligibility'])
                usage = Mock(side_effect=lambda _: live['usage'])

                def move(_path, before_move):
                    if changed == 'warm':
                        live['candidate'] = replace(original, warm_until=NOW + timedelta(minutes=1))
                    elif changed == 'pin':
                        live['candidate'] = replace(original, preview_pinned=True)
                    elif changed == 'freshness':
                        live['now'] = NOW + timedelta(days=1, seconds=1)
                    else:
                        live[changed] = False
                    before_move()
                    self.fail('Final guard allowed the fake driver to proceed')

                driver = Mock(move=Mock(side_effect=move))
                free = Mock(return_value=123)
                receipt = retire(
                    self.registry, generation, host=HOST, revision=REVISION, report=report,
                    approval=approval, verify_owner=Mock(return_value=True), enabled=lambda: live['approval'],
                    legacy_eligible=legacy, check_usage=usage, driver=driver, lock_dir=self.lock_dir,
                    receipts=self.receipts, clock=lambda: live['now'], retention_candidate=policy,
                    free_bytes=free,
                )
                driver.move.assert_called_once()
                self.assertEqual(receipt['outcome'], 'held')
                self.assertIn(reason, receipt['reason'])
                self.assertIsNone(receipt['physical_free_delta'])
                free.assert_called_once()
                self.assertEqual(sentinel.read_bytes(), b'held fixture artifact')
                if changed == 'usage':
                    self.assertEqual(usage.call_count, 2)
                if changed in ('warm', 'pin'):
                    self.assertEqual(policy.call_count, 2)

    def test_final_driver_guard_rechecks_live_legacy_catalog_exclusions(self):
        catalog = self.root / 'legacy-catalog.json'
        atomic_json(catalog, {'schema_version': 1, 'observations': {}})
        self.registry.protect_legacy_catalog(catalog)

        path = self.build.parent / 'newly-protected'
        path.mkdir()
        sentinel = path / 'artifact.bin'
        sentinel.write_bytes(b'protected fixture artifact')
        generation = self.registry.register(path, Owner('fixture', 'feature', 'agent', 'legacy-update'))
        report = report_pilot(NOW).report(NOW)
        approval = Approval(HOST, REVISION, report['digest'], NOW + timedelta(days=2))
        candidate = RetentionCandidate(generation, 100, 1, NOW, False)

        def move(_path, before_move):
            atomic_json(catalog, {
                'schema_version': 1,
                'observations': {
                    str(path): {'category': 'build-output', 'identity': directory_identity(path),
                                'disposition': 'report-only'},
                },
            })
            before_move()
            self.fail('Final guard allowed the driver to move a newly protected legacy output')

        driver = Mock(move=Mock(side_effect=move))
        receipt = retire(
            self.registry, generation, host=HOST, revision=REVISION, report=report,
            approval=approval, verify_owner=Mock(return_value=True), enabled=lambda: True,
            legacy_eligible=Mock(return_value=True), check_usage=Mock(return_value=True),
            driver=driver, lock_dir=self.lock_dir, receipts=self.receipts, clock=lambda: NOW,
            retention_candidate=Mock(return_value=candidate), free_bytes=Mock(return_value=123),
        )
        driver.move.assert_called_once()
        self.assertEqual(receipt['outcome'], 'held')
        self.assertIn('report-only legacy observation', receipt['reason'])
        self.assertIsNone(receipt['physical_free_delta'])
        self.assertEqual(sentinel.read_bytes(), b'protected fixture artifact')

    def test_missing_current_retention_policy_holds_before_calling_any_driver(self):
        report = report_pilot(NOW).report(NOW)
        approval = Approval(HOST, REVISION, report['digest'], NOW + timedelta(hours=1))
        driver = Mock()
        result = retire(
            self.registry, self.generation, host=HOST, revision=REVISION, report=report,
            approval=approval, verify_owner=Mock(return_value=True), enabled=lambda: True,
            legacy_eligible=Mock(return_value=True), check_usage=Mock(return_value=True), driver=driver,
            lock_dir=self.lock_dir, receipts=self.receipts, clock=lambda: NOW,
        )
        self.assertEqual(result['outcome'], 'held')
        self.assertIn('retention policy', result['reason'])
        driver.move.assert_not_called()
        self.registry.release(self.registry.acquire(self.generation, 'read', self.reader, 1))

    def test_unapproved_host_stays_in_shadow_without_claim_or_driver(self):
        now = datetime(2026, 1, 1, tzinfo=UTC)
        report = Pilot('fixture', ('fixture-host',)).report(now)
        driver, verify_owner = Mock(), Mock()
        for enabled in (lambda: True, lambda: False, Mock(side_effect=OSError('unavailable'))):
            result = retire(
                self.registry, self.generation, host='fixture-host', revision='fixture',
                report=report, approval=None, verify_owner=verify_owner, enabled=enabled,
                legacy_eligible=Mock(), check_usage=Mock(), driver=driver, lock_dir=self.lock_dir,
                receipts=self.receipts, clock=lambda: now,
            )
            self.assertEqual(result, {'outcome': 'shadow', 'physical_free_delta': None})
        verify_owner.assert_not_called()
        driver.move.assert_not_called()
        self.assertEqual(list(self.receipts.iterdir()), [])
        self.assertEqual(list(self.lock_dir.iterdir()), [])
        self.assertTrue(self.registry.acquire(self.generation, 'read', self.reader, 1))

    def test_active_reader_prevents_any_retirement_claim(self):
        lease = self.registry.acquire(self.generation, 'read', self.reader, 1)
        with self.assertRaisesRegex(Held, 'lease'):
            self.registry.claim(self.generation)
        self.registry.release(lease)
        self.assertTrue(self.registry.claim(self.generation))

    def test_protected_root_and_nested_credentials_are_held(self):
        protected = self.build.parent / '.git'
        protected.mkdir()
        with self.assertRaisesRegex(Held, 'protected'):
            guard_tree(protected)
        (self.build / 'credentials.json').write_text('synthetic', encoding='utf-8')
        with self.assertRaisesRegex(Held, 'protected'):
            guard_tree(self.build)

    def test_hard_link_is_held(self):
        original = self.root / 'original'
        original.write_text('retained fixture', encoding='utf-8')
        link = self.build / 'artifact'
        try:
            link.hardlink_to(original)
        except OSError as error:
            self.skipTest(f'Hard links unavailable: {error}')
        with self.assertRaisesRegex(Held, 'shared'):
            guard_tree(self.build)

    def test_partial_invalid_or_failed_inspection_retains_claim(self):
        receipt = self.pending_receipt()
        for proof in (None, MoveProof(False, True, 'partial'), MoveProof(1, True, 'invalid'),
                      MoveProof(True, True, '  '), MoveProof(True, True, 'source still present')):
            with self.subTest(proof=proof):
                self.assertEqual(self.recover(receipt, lambda *_: proof)['outcome'], 'held')
                self.assert_claim_held()
        recovery = self.recover(receipt, Mock(side_effect=OSError('inspection unavailable')))
        self.assertEqual(recovery['outcome'], 'held')
        self.assert_claim_held()

    def test_cancellation_is_persisted_before_claim_is_released(self):
        receipt = self.pending_receipt()
        with patch('os.replace', side_effect=OSError('receipt write failed')):
            with self.assertRaisesRegex(ValueError, 'receipt write failed'):
                self.recover(receipt, lambda *_: 'untouched')
        self.assert_claim_held()
        self.assertEqual(json.loads(receipt.read_text(encoding='utf-8'))['outcome'], 'claimed')
        self.assertEqual(self.recover(receipt, lambda *_: 'untouched')['outcome'], 'cancelled')
        self.assertEqual(self.recover(receipt, Mock(side_effect=AssertionError))['outcome'], 'cancelled')
        self.assertTrue(self.registry.acquire(self.generation, 'read', self.reader, 1))

    def test_retries_cancellation_if_receipt_outlived_claim_release(self):
        receipt = self.pending_receipt(outcome='cancelled')
        self.recover(receipt, lambda *_: None)
        self.assert_claim_held()
        self.assertEqual(self.recover(receipt, lambda *_: 'untouched')['outcome'], 'cancelled')
        self.assertTrue(self.registry.acquire(self.generation, 'read', self.reader, 1))

    def test_replaced_source_cannot_be_confirmed_untouched(self):
        receipt = self.pending_receipt()
        self.build.rename(self.root / 'original-fixture')
        self.build.mkdir()
        self.assertEqual(self.recover(receipt, lambda *_: 'untouched')['outcome'], 'held')
        self.assertEqual(json.loads(receipt.read_text(encoding='utf-8'))['outcome'], 'held')
        self.assertTrue(self.build.is_dir())

    def test_replaced_managed_root_blocks_reconciliation_before_inspection(self):
        receipt = self.pending_receipt()
        self.build.parent.rename(self.root / 'original-managed-root')
        self.build.parent.mkdir()
        inspect = Mock()
        with self.assertRaisesRegex(Held, 'root identity'):
            self.recover(receipt, inspect)
        inspect.assert_not_called()

    def test_receipt_for_another_directory_keeps_claim(self):
        receipt = self.pending_receipt()
        data = json.loads(receipt.read_text(encoding='utf-8'))
        data['path'] = str(self.build.parent / 'another')
        receipt.write_text(json.dumps(data), encoding='utf-8')
        inspect = Mock()
        with self.assertRaisesRegex(Held, 'registered candidate'):
            self.recover(receipt, inspect)
        inspect.assert_not_called()
        self.assert_claim_held()

    def test_recovery_verifies_source_absence_without_inventing_disk_measurement(self):
        receipt = self.pending_receipt()
        retained = self.root / 'retained-fixture'
        self.build.rename(retained)
        result = self.recover(receipt, lambda *_: MoveProof(True, True, 'fixture proof'))
        self.assertEqual(result['outcome'], 'recycled')
        self.assertEqual(result['trash_receipt'], 'fixture proof')
        self.assertIsNone(result['physical_free_delta'])
        self.assertTrue(retained.is_dir())


if __name__ == '__main__':
    unittest.main()
