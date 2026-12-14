from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime, timedelta
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))

from workspace_budget import BuildBudget, RetentionCandidate, compare_measurements, rank_candidates, retention_order
from workspace_registry import Held, Owner, Process, Registry


class BudgetTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        managed = self.root / 'managed'
        managed.mkdir()
        self.registry = Registry(self.root / 'registry.sqlite', managed)
        self.registry.initialize()
        self.generations = []
        for number in range(3):
            path = managed / str(number)
            path.mkdir()
            self.generations.append(self.registry.register(path, Owner('batch', f'feature-{number}', 'agent', 'build')))
        self.free = Mock(return_value=100)
        self.budget = BuildBudget(self.registry, self.free)
        self.budget.initialize()

    def test_concurrent_admission_and_idempotent_retry(self):
        def admit(index):
            return self.budget.admit(str(index), self.generations[index], 60, 20)
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(admit, range(2)))
        self.assertCountEqual(results, ['reserved', 'queued'])
        winner = results.index('reserved')
        waiting = results.index('queued')
        self.assertEqual(admit(winner), 'reserved')
        with self.registry.connection() as db:
            self.assertEqual(db.execute('SELECT SUM(unwritten_bytes) FROM reservation').fetchone()[0], 60)
        with self.assertRaises(Held):
            self.registry.claim(self.generations[waiting])
        self.budget.finish(str(winner))
        self.assertEqual(admit(waiting), 'reserved')

    def test_verified_materialized_writes_are_not_counted_twice(self):
        first, second, _ = self.generations
        self.assertEqual(self.budget.admit('first', first, 50, 10), 'reserved')
        self.free.return_value = 70
        self.budget.reconcile('first', 20)
        self.assertEqual(self.budget.admit('second', second, 40, 10), 'reserved')
        with self.assertRaisesRegex(ValueError, 'increased'):
            self.budget.reconcile('first', 30)

    def test_existing_registry_reservation_uses_the_same_physical_volume(self):
        first, second, _ = self.generations
        reservation = self.registry.reserve(first, 50)
        self.assertEqual(self.budget.admit('second', second, 45, 10), 'queued')
        self.registry.release_reservation(reservation)
        self.assertEqual(self.budget.admit('second', second, 45, 10), 'reserved')

    def test_pressure_separates_real_bytes_reservations_and_queue_demand(self):
        first, second, _ = self.generations
        self.assertEqual(self.budget.admit('first', first, 60, 0), 'reserved')
        self.assertEqual(self.budget.admit('second', second, 50, 0), 'queued')
        reading = self.budget.pressure(first)
        self.assertEqual(reading['physical_free_bytes'], 100)
        self.assertEqual(reading['unwritten_reserved_bytes'], 60)
        self.assertEqual(reading['unreserved_bytes'], 40)
        self.assertEqual(reading['queued_write_estimate_bytes'], 50)
        self.assertEqual(reading['queued_builds'], 1)

    def test_full_volume_waits_for_real_space_and_warm_reuse_has_no_write_estimate(self):
        first, second, third = self.generations
        self.free.return_value = 0
        self.assertEqual(self.budget.admit('first', first, 10, 0), 'queued')
        self.assertEqual(self.budget.admit('second', second, 1, 0), 'queued')
        self.assertEqual(self.budget.admit('warm', third, 0, 0), 'reserved')
        self.assertEqual(self.budget.pressure(first)['unwritten_reserved_bytes'], 0)
        self.assertEqual(self.budget.pressure(first)['queued_builds'], 2)
        self.free.return_value = 20
        self.assertEqual(self.budget.admit('second', second, 1, 0), 'queued')
        self.assertEqual(self.budget.admit('first', first, 10, 0), 'reserved')
        self.assertEqual(self.budget.admit('second', second, 1, 0), 'reserved')
        self.assertEqual(self.budget.admit('warm', third, 0, 0), 'reserved')

    def test_active_floor_limits_later_builds_until_the_owner_finishes(self):
        first, second, _ = self.generations
        self.assertEqual(self.budget.admit('first', first, 20, 70), 'reserved')
        self.assertEqual(self.budget.admit('second', second, 11, 0), 'queued')
        self.assertEqual(self.budget.pressure(first)['reserve_floor_bytes'], 70)
        self.budget.finish('first')
        self.assertEqual(self.budget.admit('second', second, 11, 0), 'reserved')

    def test_cancelled_head_releases_queue_and_retry_stays_completed(self):
        first, second, _ = self.generations
        self.assertEqual(self.budget.admit('first', first, 110, 0), 'queued')
        self.assertEqual(self.budget.admit('second', second, 30, 0), 'queued')
        self.budget.finish('first')
        self.assertEqual(self.budget.admit('second', second, 30, 0), 'reserved')
        (self.registry.managed_root / '0').rename(self.root / 'original')
        self.assertEqual(self.budget.admit('first', first, 110, 0), 'completed')

    def test_finishing_request_holds_bytes_while_a_writer_is_leased(self):
        first, second, _ = self.generations
        self.assertEqual(self.budget.admit('first', first, 80, 0), 'reserved')
        lease = self.registry.acquire(first, 'write', Process(1, 'fixture'), 1)
        with self.assertRaisesRegex(Held, 'writer'):
            self.budget.finish('first')
        self.assertEqual(self.budget.admit('second', second, 30, 0), 'queued')
        self.registry.release(lease)
        self.budget.finish('first')
        self.assertEqual(self.budget.admit('second', second, 30, 0), 'reserved')

    def test_unknown_free_space_queues_and_protects_the_generation(self):
        first, _, _ = self.generations
        self.free.side_effect = OSError('reading unavailable')
        self.assertEqual(self.budget.admit('first', first, 20, 0), 'queued')
        with self.assertRaises(Held):
            self.registry.claim(first)
        pressure = self.budget.pressure(first)
        self.assertIsNone(pressure['physical_free_bytes'])
        self.assertIsNone(pressure['unreserved_bytes'])
        self.free.side_effect = None
        self.assertEqual(self.budget.admit('first', first, 20, 0), 'reserved')

    def test_pressure_reports_queued_bytes_past_the_sqlite_integer_limit(self):
        first, second, _ = self.generations
        large = (1 << 63) - 1
        self.assertEqual(self.budget.admit('first', first, large, 0), 'queued')
        self.assertEqual(self.budget.admit('second', second, large, 0), 'queued')
        self.assertEqual(self.budget.pressure(first)['queued_write_estimate_bytes'], 2 * large)

    def test_retry_refuses_if_reservation_was_lost(self):
        first, second, _ = self.generations
        self.assertEqual(self.budget.admit('first', first, 20, 0), 'reserved')
        self.registry.release_reservation('budget:first')
        with self.assertRaisesRegex(Held, 'reservation'):
            self.budget.admit('first', first, 20, 0)
        with self.assertRaisesRegex(Held, 'reservation'):
            self.budget.admit('second', second, 90, 0)

    def test_existing_reservation_on_same_generation_holds_budget_admission(self):
        first, _, _ = self.generations
        token = self.registry.reserve(first, 20)
        self.assertEqual(self.budget.admit('first', first, 20, 0), 'held')
        self.assertEqual(self.budget.pressure(first)['unwritten_reserved_bytes'], 20)
        self.registry.release_reservation(token)
        self.assertEqual(self.budget.admit('first', first, 20, 0), 'reserved')

    def test_reconciliation_preserves_reservation_on_replaced_generation(self):
        first, second, _ = self.generations
        self.assertEqual(self.budget.admit('first', first, 20, 0), 'reserved')
        target = self.registry.managed_root / '0'
        target.rename(self.root / 'original')
        target.mkdir()
        with self.assertRaisesRegex(Held, 'replaced'):
            self.budget.reconcile('first', 0)
        self.assertEqual(self.budget.pressure(second)['unwritten_reserved_bytes'], 20)

    def test_wrong_root_cannot_finish_another_roots_reservation_or_queue_entry(self):
        first, second, _ = self.generations
        other_root = self.root / 'other-managed'
        other_root.mkdir()
        other_budget = BuildBudget(Registry(self.root / 'registry.sqlite', other_root), self.free)
        self.assertEqual(self.budget.admit('build-1', first, 60, 0), 'reserved')
        self.assertEqual(self.budget.admit('build-2', second, 50, 0), 'queued')

        for request in ('build-1', 'build-2'):
            with self.assertRaisesRegex(Held, 'root'):
                other_budget.finish(request)

        with self.registry.connection() as db:
            queue = {row['request']: row['state'] for row in db.execute('SELECT request, state FROM build_queue')}
            reservations = {row['token']: row['unwritten_bytes']
                            for row in db.execute('SELECT token, unwritten_bytes FROM reservation')}
        self.assertEqual(queue, {'build-1': 'reserved', 'build-2': 'queued'})
        self.assertEqual(reservations, {'budget:build-1': 60, 'budget:build-2': 0})
        self.assertEqual(self.budget.pressure(first)['unwritten_reserved_bytes'], 60)

        self.budget.finish('build-1')
        with self.assertRaisesRegex(Held, 'root'):
            other_budget.finish('build-1')

    def test_retention_protects_warm_pinned_and_ineligible_candidates(self):
        now = datetime(2026, 1, 1, tzinfo=UTC)
        candidates = [
            RetentionCandidate('slow', 100, 20, now, False),
            RetentionCandidate('cheap', 100, 5, now, False),
            RetentionCandidate('large', 1000, 20, now, False),
            RetentionCandidate('warm', 100, 0, now + timedelta(days=1), False),
            RetentionCandidate('preview', 100, 0, now, True),
            RetentionCandidate('unknown-pin', 100, 0, now, None),
            RetentionCandidate('unknown-warmth', 100, 0, None, False),
            RetentionCandidate('unknown-cost', 100, float('nan'), now, False),
            RetentionCandidate('unknown', 100, 0, now, False),
            RetentionCandidate('inaccessible', 100, 0, now, False),
        ]

        def probe(generation):
            if generation == 'inaccessible':
                raise OSError('eligibility check unavailable')
            return None if generation == 'unknown' else True

        eligible = Mock(side_effect=probe)
        for unverified in (False, None, 'unverified'):
            self.assertEqual(
                retention_order(candidates, now, approved=lambda: unverified, eligible=eligible), [],
            )
        eligible.assert_not_called()
        self.assertEqual(retention_order(candidates, now,
                                         approved=Mock(side_effect=OSError('approval unavailable')),
                                         eligible=eligible), [])
        eligible.assert_not_called()
        ranked = rank_candidates(candidates, now, eligible=eligible)
        self.assertEqual([entry.generation for entry in ranked], ['large', 'cheap', 'slow'])
        self.assertEqual({call.args[0] for call in eligible.call_args_list},
                         {'large', 'cheap', 'slow', 'unknown', 'inaccessible'})

    def test_compare_only_matched_measurements(self):
        baseline = {'workload': 'fixture', 'measurement_scope': 'same process tree',
                    'compute_seconds': 10, 'resume_seconds': 12}
        candidate = {**baseline, 'compute_seconds': 8, 'resume_seconds': 15}
        self.assertEqual(compare_measurements(baseline, candidate),
                         {'compute_seconds': -2, 'resume_seconds': 3})
        with self.assertRaisesRegex(ValueError, 'not comparable'):
            compare_measurements(baseline, {**candidate, 'workload': 'different'})


if __name__ == '__main__':
    unittest.main()
