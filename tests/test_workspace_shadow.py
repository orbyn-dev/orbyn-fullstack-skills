from datetime import UTC, datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import Mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))

from workspace_registry import Held, Owner, Process, Registry, directory_identity
from workspace_runtime import atomic_json
from workspace_shadow import Evidence, Observation, Pilot, compare, proposals, sample_page


START = datetime(2026, 1, 1, tzinfo=UTC)


def fixture(day, *, idle=False, unsafe=0):
    """In-memory fixtures with a simulated clock. Nothing becomes host evidence."""
    return Observation(START + timedelta(days=day), Evidence.SIMULATED, 1, 0.1,
                       None if idle else 2, 0 if idle else 1, unsafe)


class ShadowTests(unittest.TestCase):
    def test_checkpoint_retains_simulated_provenance_across_restart(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        checkpoint = root / 'pilot.json'
        pilot = Pilot('fixture-revision', ('fixture-host',))
        for day in range(8):
            pilot.record('fixture-host', fixture(day))
        pilot.save(checkpoint)
        resumed = Pilot.load(checkpoint, revision=pilot.revision, hosts=pilot.hosts)
        now = START + timedelta(days=7)
        self.assertEqual(resumed.report(now), pilot.report(now))
        self.assertFalse(resumed.report(now)['hosts']['fixture-host']['ready'])
        with self.assertRaises(Held):
            Pilot.load(checkpoint, revision='another', hosts=pilot.hosts)
        data = json.loads(checkpoint.read_text(encoding='utf-8'))
        data['schema_version'] = True
        checkpoint.write_text(json.dumps(data), encoding='utf-8')
        with self.assertRaises(Held):
            Pilot.load(checkpoint, revision=pilot.revision, hosts=pilot.hosts)

    def test_seven_days_per_host_late_idle_and_missing(self):
        pilot = Pilot('fixture-revision', ('early', 'late', 'idle', 'gap', 'absent'))
        for day in range(8):
            pilot.record('early', fixture(day))
            pilot.record('idle', fixture(day, idle=True))
            if day >= 2:
                pilot.record('late', fixture(day))
            if day != 4:
                pilot.record('gap', fixture(day))
        now = START + timedelta(days=7)
        report = pilot.report(now)
        for host in pilot.hosts:
            self.assertFalse(report['hosts'][host]['ready'])
            self.assertEqual(report['hosts'][host]['continuous_days'], 0)
        simulated = {host: report['hosts'][host]['simulation'] for host in pilot.hosts}
        self.assertEqual(simulated['early']['continuous_days'], 7)
        self.assertEqual(simulated['early']['reasons'], [])
        self.assertEqual(simulated['late']['continuous_days'], 5)
        self.assertEqual(simulated['gap']['continuous_days'], 2)
        self.assertEqual(simulated['idle']['continuous_days'], 0)
        self.assertEqual(simulated['absent']['continuous_days'], 0)
        self.assertEqual(report['hosts']['early']['measurements'][-1]['scan_seconds'], 1)
        self.assertEqual(report['digest'], pilot.report(now)['digest'])
        canonical = {key: value for key, value in report.items() if key != 'digest'}
        self.assertEqual(report['digest'], hashlib.sha256(json.dumps(canonical, sort_keys=True).encode()).hexdigest())

    def test_synthetic_unsafe_future_and_stale_evidence_cannot_qualify(self):
        pilot = Pilot('fixture-revision', ('synthetic', 'unsafe', 'future'))
        for day in range(8):
            pilot.record('synthetic', fixture(day))
            pilot.record('unsafe', fixture(day, unsafe=int(day == 2)))
            pilot.record('future', fixture(day + 2))
        report = pilot.report(START + timedelta(days=7))
        self.assertTrue(all(not host['ready'] for host in report['hosts'].values()))
        self.assertIn('unsafe or unknown comparison result', report['hosts']['unsafe']['simulation']['reasons'])
        self.assertIn('future observation timestamps',
                      report['hosts']['future']['simulation']['reasons'])
        self.assertIn('recent comparison evidence missing',
                      pilot.report(START + timedelta(days=11))['hosts']['future']['simulation']['reasons'])

    def test_idle_ticks_after_one_sample_do_not_extend_coverage(self):
        pilot = Pilot('fixture-revision', ('idle',))
        pilot.record('idle', fixture(0))
        for day in range(1, 8):
            pilot.record('idle', fixture(day, idle=True))
        simulated = pilot.report(START + timedelta(days=7))['hosts']['idle']['simulation']
        self.assertEqual(simulated['continuous_days'], 0)
        self.assertEqual(simulated['sampled'], 1)
        self.assertIn('recent comparison evidence missing', simulated['reasons'])

    def test_bounded_index_read_and_legacy_comparison_without_move(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        managed = root / 'builds'
        managed.mkdir()
        registry = Registry(root / 'registry.sqlite', managed)
        registry.initialize()
        generations = []
        for name in ('idle', 'active', 'unknown'):
            output = managed / name
            output.mkdir()
            generations.append(registry.register(output, Owner('batch', 'feature', name, 'build')))
        registry.acquire(generations[1], 'read', Process(3, 'fixture'), 1)
        foreign = root / 'other-root'
        (foreign / 'foreign-output').mkdir(parents=True)
        Registry(registry.database, foreign).register(foreign / 'foreign-output',
                                                     Owner('batch', 'feature', 'foreign', 'build'))
        page = proposals(registry, limit=2)
        remainder = proposals(registry, limit=2, after=page[-1]['generation'])
        decisions = {Path(row['path']).name: row['would_propose'] for row in page + remainder}
        self.assertEqual(decisions, {'idle': True, 'active': False, 'unknown': True})
        comparator = Mock(return_value=None)
        result = compare(page + remainder, comparator, sample_limit=2)
        self.assertEqual(result['sampled'], 2)
        self.assertEqual(result['unknown'], 2)
        self.assertEqual(comparator.call_count, 2)
        self.assertEqual(len(list(managed.iterdir())), 3)

    def test_legacy_failures_and_denials_are_distinct(self):
        rows = [
            {'path': 'denied', 'would_propose': True},
            {'path': 'unavailable', 'would_propose': True},
            {'path': 'protected', 'would_propose': False},
            {'path': 'excluded-by-limit', 'would_propose': True},
        ]
        legacy = Mock(side_effect=[False, PermissionError('legacy probe failed'), True])
        self.assertEqual(compare(iter(rows), legacy, sample_limit=3),
                         {'sampled': 3, 'unsafe': 1, 'unknown': 1, 'conservative': 1})
        self.assertEqual(legacy.call_count, 3)

    def test_shadow_uses_enrolled_and_live_exclusions_without_changing_files(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        managed = root / 'managed'
        managed.mkdir()
        registry = Registry(root / 'registry.sqlite', managed)
        registry.initialize()
        catalog = root / 'catalog.json'
        generations = {}
        for name in ('enrolled', 'live', 'ordinary'):
            output = managed / name
            output.mkdir()
            (output / 'keep.bin').write_bytes(name.encode('utf-8'))
            generations[name] = registry.register(output, Owner('batch', 'feature', name, 'build'))

        def write_catalog(name):
            output = managed / name
            atomic_json(catalog, {'schema_version': 1, 'observations': {
                str(output): {'category': 'build-output', 'identity': directory_identity(output),
                              'disposition': 'report-only'}
            }})

        def snapshot():
            return {path.relative_to(root): path.read_bytes() if path.is_file() else None
                    for path in root.rglob('*')}

        def decisions():
            return {Path(row['path']).name: row['would_propose']
                    for row in proposals(Registry(registry.database, managed), limit=10)}

        write_catalog('enrolled')
        registry.protect_legacy_catalog(catalog)
        original = snapshot()
        self.assertEqual(decisions(), {'enrolled': False, 'live': True, 'ordinary': True})
        self.assertEqual(snapshot(), original)

        write_catalog('live')
        original = snapshot()
        self.assertEqual(decisions(), {'enrolled': False, 'live': False, 'ordinary': True})
        self.assertEqual(snapshot(), original)
        for name in ('enrolled', 'live'):
            with self.assertRaisesRegex(Held, 'report-only'):
                registry.claim(generations[name])

    def test_shadow_holds_an_unmigrated_registry_without_migrating_it(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        managed = root / 'managed'
        managed.mkdir()
        registry = Registry(root / 'registry.sqlite', managed)
        registry.initialize()
        with registry.transaction() as db:
            db.execute('DROP TABLE legacy_exclusion')
        original = registry.database.read_bytes()
        with self.assertRaisesRegex(Held, 'migrate'):
            proposals(registry, limit=2)
        self.assertEqual(registry.database.read_bytes(), original)

    def test_shadow_read_never_initializes_a_missing_registry(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        managed = root / 'builds'
        managed.mkdir()
        database = root / 'missing.sqlite'
        with self.assertRaises(FileNotFoundError):
            proposals(Registry(database, managed), limit=2)
        self.assertFalse(database.exists())

    def test_samples_measure_scan_comparison_and_pickup_as_simulation(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        managed = root / 'builds'
        output = managed / 'fixture'
        output.mkdir(parents=True)
        artifact = output / 'output.txt'
        artifact.write_text('fixture', encoding='utf-8')
        registry = Registry(root / 'registry.sqlite', managed)
        registry.initialize()
        generation = registry.register(output, Owner('batch', 'feature', 'agent', 'build'))

        def pickup():
            self.assertEqual(artifact.read_text(encoding='utf-8'), 'fixture')

        page, observation = sample_page(registry, lambda _: False, at=START, limit=1, sample_limit=1,
                                        resume=pickup)
        self.assertEqual([entry['generation'] for entry in page], [generation])
        self.assertIs(observation.evidence, Evidence.SIMULATED)
        self.assertEqual((observation.sampled, observation.unsafe_mismatches), (1, 1))
        self.assertGreaterEqual(observation.scan_seconds, 0)
        self.assertGreaterEqual(observation.overhead_seconds, 0)
        self.assertGreaterEqual(observation.resume_seconds, 0)
        self.assertEqual(artifact.read_text(encoding='utf-8'), 'fixture')

    def test_timestamps_use_elapsed_time_across_offsets(self):
        pilot = Pilot('fixture-revision', ('offset',))
        first = Observation(START, Evidence.SIMULATED, 1, 0, 1, 1)
        later = datetime(2026, 1, 2, 1, tzinfo=timezone(timedelta(hours=1)))
        pilot.record('offset', first)
        pilot.record('offset', Observation(later, Evidence.SIMULATED, 1, 0, 1, 1))
        host = pilot.report(later)['hosts']['offset']
        self.assertEqual(host['simulation']['continuous_days'], 1)
        self.assertFalse(host['ready'])


if __name__ == '__main__':
    unittest.main()
