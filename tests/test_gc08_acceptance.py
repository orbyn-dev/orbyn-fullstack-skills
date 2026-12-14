"""GC-08 acceptance tests for simulated time boundaries and read-only sampling."""

from datetime import UTC, datetime, timedelta
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from urllib.parse import parse_qs, urlsplit


sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))

from workspace_registry import Owner, Process, Registry
from workspace_shadow import Evidence, Observation, Pilot, sample_page


START = datetime(2026, 1, 1, tzinfo=UTC)
DAY = timedelta(days=1)
TICK = timedelta(microseconds=1)


def audited_sample(database, managed):
    registry = Registry(database, managed)

    def read_only(event, args):
        if event in ('os.remove', 'os.rename', 'os.rmdir', 'os.mkdir', 'os.system', 'subprocess.Popen'):
            raise AssertionError(f'Shadow sampling attempted {event}')
        if event == 'open':
            flags = args[2]
            if flags & (os.O_WRONLY | os.O_RDWR | os.O_CREAT | os.O_TRUNC | os.O_APPEND):
                raise AssertionError('Shadow sampling attempted a file write')
        if event == 'sqlite3.connect':
            connection = urlsplit(args[0])
            if connection.scheme != 'file' or parse_qs(connection.query).get('mode') != ['ro']:
                raise AssertionError('Shadow sampling did not open SQLite read-only')

    def legacy(path):
        if Path(path).name == 'reserved':
            raise PermissionError('fixture legacy comparison unavailable')
        return Path(path).name == 'leased'

    def pickup():
        if (Path(managed) / 'leased' / 'artifact.bin').read_bytes() != b'leased':
            raise AssertionError('Read-only pickup did not find the expected fixture artifact')

    sys.addaudithook(read_only)
    page, observation = sample_page(registry, legacy, at=START, limit=3, sample_limit=3, resume=pickup)
    print(json.dumps({'page': page, 'observation': observation.record()}))


class ShadowAcceptanceTests(unittest.TestCase):
    def setUp(self):
        self.fixture = Path(self.enterContext(tempfile.TemporaryDirectory(prefix='gc08-'))).resolve()

    def test_exact_time_boundaries_after_restart_remain_simulated(self):
        pilot = Pilot('fixture-revision', ('boundary', 'short', 'gap'))
        for day in range(8):
            instant = START + day * DAY
            times = {'boundary': instant, 'short': instant - TICK if day == 7 else instant,
                     'gap': instant + TICK if day == 4 else instant}
            for host, at in times.items():
                pilot.record(host, Observation(at, Evidence.SIMULATED, 0.1, 0.2, 0.3, 1))
        checkpoint = self.fixture / 'pilot.json'
        pilot.save(checkpoint)
        restarted = Pilot.load(checkpoint, revision=pilot.revision, hosts=pilot.hosts)

        deadline = START + 7 * DAY
        before = restarted.report(deadline - TICK)['hosts']
        self.assertIn('future observation timestamps', before['boundary']['simulation']['reasons'])
        hosts = restarted.report(deadline)['hosts']
        self.assertEqual(hosts['boundary']['simulation']['continuous_days'], 7)
        self.assertEqual(hosts['boundary']['simulation']['reasons'], [])
        self.assertEqual(hosts['short']['simulation']['continuous_days'], (7 * DAY - TICK) / DAY)
        self.assertIn('fewer than seven days of continuous comparisons', hosts['short']['simulation']['reasons'])
        self.assertEqual(hosts['gap']['simulation']['continuous_days'], (3 * DAY - TICK) / DAY)
        self.assertEqual(hosts['gap']['simulation']['sampled'], 4)
        for host in hosts.values():
            self.assertFalse(host['ready'])
            self.assertEqual(host['continuous_days'], 0)
            self.assertTrue(all(row['evidence'] == 'simulated' for row in host['measurements']))

        newest_allowed = deadline + DAY
        self.assertEqual(restarted.report(newest_allowed)['hosts']['boundary']['simulation']['reasons'], [])
        stale = restarted.report(newest_allowed + TICK)['hosts']['boundary']
        self.assertIn('recent comparison evidence missing', stale['simulation']['reasons'])
        self.assertFalse(stale['ready'])

    def snapshot(self):
        return {path.relative_to(self.fixture).as_posix():
                (path.stat().st_mtime_ns, path.read_bytes()) if path.is_file() else None
                for path in self.fixture.rglob('*')}

    def test_shadow_sample_cannot_write_and_preserves_database_and_files(self):
        managed = self.fixture / 'managed outputs'
        managed.mkdir()
        registry = Registry(self.fixture / 'registry.sqlite', managed)
        registry.initialize()
        generations = {}
        for name in ('idle', 'leased', 'reserved'):
            directory = managed / name
            directory.mkdir()
            (directory / 'artifact.bin').write_bytes(name.encode('ascii'))
            generations[name] = registry.register(directory, Owner('batch', 'feature', name, 'fixture'))
        (self.fixture / 'source.txt').write_bytes(b'unchanged source')
        (self.fixture / 'evidence.json').write_bytes(b'{"fixture":true}\n')
        reader = registry.acquire(generations['leased'], 'read', Process(17, 'fixture reader'), 1)
        reservation = registry.reserve(generations['reserved'], 0)
        original = self.snapshot()

        entry = 'import sys; from test_gc08_acceptance import audited_sample; audited_sample(*sys.argv[1:])'
        result = subprocess.run(
            [sys.executable, '-EB', '-c', entry, str(registry.database), str(managed)],
            cwd=Path(__file__).resolve().parent, capture_output=True, encoding='utf-8', timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        sample = json.loads(result.stdout)
        decisions = {Path(row['path']).name: row['would_propose'] for row in sample['page']}
        self.assertEqual(decisions, {'idle': True, 'leased': False, 'reserved': False})
        observation = sample['observation']
        self.assertEqual((observation['evidence'], observation['sampled'], observation['unsafe'], observation['unknown']),
                         ('simulated', 3, 1, 1))
        self.assertGreaterEqual(observation['scan_seconds'], 0)
        self.assertGreaterEqual(observation['overhead_seconds'], 0)
        self.assertGreaterEqual(observation['resume_seconds'], 0)
        self.assertEqual(self.snapshot(), original)
        registry.release(reader)
        registry.release_reservation(reservation)


if __name__ == '__main__':
    unittest.main()
