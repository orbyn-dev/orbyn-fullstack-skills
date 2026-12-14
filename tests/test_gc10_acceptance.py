"""Acceptance tests for shared-volume admission and read-only retention."""

from datetime import UTC, datetime, timedelta
from pathlib import Path
import sys
import tempfile
import unittest


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))

from workspace_budget import BuildBudget, RetentionCandidate, rank_candidates, retention_order
from workspace_registry import Held, Owner, Process, Registry
from workspace_shadow import proposals


NOW = datetime(2026, 1, 1, tzinfo=UTC)


class BuildBudgetAcceptanceTests(unittest.TestCase):
    def setUp(self):
        self.fixture = Path(self.enterContext(tempfile.TemporaryDirectory(prefix='gc10-'))).resolve()
        self.database = self.fixture / 'registry.sqlite'
        self.physical_free = 129
        self.registry, self.budget = self.client('first root')
        self.process = Process(123, 'fixture process')

    def client(self, name):
        root = self.fixture / name
        root.mkdir()
        registry = Registry(self.database, root)
        registry.initialize()
        budget = BuildBudget(registry, lambda _: self.physical_free)
        budget.initialize()
        return registry, budget

    @staticmethod
    def register(registry, name):
        path = registry.managed_root / name
        path.mkdir()
        (path / 'artifact.bin').write_text(name, encoding='utf-8')
        return registry.register(path, Owner('batch', name, 'fixture worker', 'build'))

    def test_exact_fit_counts_outstanding_bytes_and_active_floor_across_roots(self):
        other_registry, other_budget = self.client('second root')
        legacy = self.register(self.registry, 'legacy')
        active = self.register(self.registry, 'active')
        queued = self.register(other_registry, 'queued')
        warm = self.register(other_registry, 'warm')
        reservation = self.registry.reserve(legacy, 20)
        self.assertEqual(self.budget.admit('active', active, 30, 40), 'reserved')

        # A shared reservation and the active floor leave one byte too little for this request.
        self.assertEqual(other_budget.admit('queued', queued, 40, 0), 'queued')
        self.assertEqual(other_budget.admit('warm', warm, 0, 0), 'reserved')
        reader = other_registry.acquire(warm, 'read', self.process, 1)
        self.assertEqual((other_registry.managed_root / 'warm' / 'artifact.bin').read_text(encoding='utf-8'), 'warm')
        other_registry.release(reader)
        self.assertEqual(other_budget.pressure(queued), {
            'volume': self.budget.pressure(active)['volume'], 'physical_free_bytes': 129,
            'unwritten_reserved_bytes': 50, 'unreserved_bytes': 79, 'reserve_floor_bytes': 40,
            'queued_builds': 1, 'queued_write_estimate_bytes': 40,
        })

        self.physical_free = 130
        self.assertEqual(other_budget.admit('queued', queued, 40, 0), 'reserved')
        self.assertEqual(other_budget.admit('queued', queued, 40, 0), 'reserved')
        exact_fit = self.budget.pressure(active)
        self.assertEqual(exact_fit['unwritten_reserved_bytes'], 90)
        self.assertEqual(exact_fit['unreserved_bytes'], 40)
        self.assertEqual(exact_fit['queued_builds'], 0)

        self.physical_free = 120
        other_budget.reconcile('queued', 30)
        after_write = self.budget.pressure(active)
        self.assertEqual(after_write['physical_free_bytes'], 120)
        self.assertEqual(after_write['unwritten_reserved_bytes'], 80)
        self.assertEqual(after_write['unreserved_bytes'], 40)
        other_budget.finish('warm')
        other_budget.finish('queued')
        self.budget.finish('active')
        self.registry.release_reservation(reservation)
        self.assertEqual(self.budget.pressure(active)['physical_free_bytes'], 120)

    def test_retention_respects_pins_warmth_readers_and_queued_builds(self):
        names = ('cold cheap', 'cold expensive', 'warm', 'pinned', 'queued', 'reader')
        generations = {name: self.register(self.registry, name) for name in names}
        self.physical_free = 0
        self.assertEqual(self.budget.admit('queued', generations['queued'], 1, 0), 'queued')
        reader = self.registry.acquire(generations['reader'], 'read', self.process, 1)

        candidates = [RetentionCandidate(generations[name], 100, cost, warm_until, pinned)
                      for name, cost, warm_until, pinned in (
                          ('cold cheap', 10, NOW, False), ('cold expensive', 40, NOW, False),
                          ('warm', 0, NOW + timedelta(seconds=1), False), ('pinned', 0, NOW, True),
                          ('queued', 1, NOW, False), ('reader', 2, NOW, False),
                      )]
        files = [self.registry.managed_root / name / 'artifact.bin' for name in names]
        original = {path: (path.stat().st_mtime_ns, path.read_bytes()) for path in files}

        def ranking():
            eligibility = {row['generation']: row['would_propose'] for row in proposals(self.registry, limit=20)}
            return [row.generation for row in rank_candidates(candidates, NOW, eligible=eligibility.get)]

        self.assertEqual(ranking(), [generations['cold cheap'], generations['cold expensive']])
        self.budget.finish('queued')
        self.registry.release(reader)
        self.assertEqual(ranking(), [generations[name] for name in ('queued', 'reader', 'cold cheap', 'cold expensive')])
        self.assertEqual(retention_order(candidates, NOW, approved=lambda: False, eligible=lambda _: True), [])
        self.assertEqual(self.budget.pressure(generations['queued'])['physical_free_bytes'], 0)
        self.assertEqual({path: (path.stat().st_mtime_ns, path.read_bytes()) for path in files}, original)

    def test_wrong_root_cannot_release_another_roots_reservation_before_writer_lease(self):
        other_registry, other_budget = self.client('second root')
        generation = self.register(self.registry, 'build-1')
        self.register(other_registry, 'unrelated')
        self.assertEqual(self.budget.admit('build-1', generation, 50, 0), 'reserved')

        with self.assertRaisesRegex(Held, 'root'):
            other_budget.finish('build-1')

        with self.registry.connection() as db:
            self.assertEqual(
                db.execute("SELECT state FROM build_queue WHERE request = 'build-1'").fetchone()['state'],
                'reserved',
            )
            self.assertEqual(
                db.execute("SELECT unwritten_bytes FROM reservation WHERE token = 'budget:build-1'")
                .fetchone()['unwritten_bytes'],
                50,
            )
        self.assertEqual(self.budget.admit('build-1', generation, 50, 0), 'reserved')
        lease = self.registry.acquire(generation, 'write', self.process, 1)
        self.registry.release(lease)
        self.budget.finish('build-1')
        self.assertEqual(self.budget.pressure(generation)['unwritten_reserved_bytes'], 0)


if __name__ == '__main__':
    unittest.main()
