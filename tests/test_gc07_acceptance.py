"""GC-07 acceptance tests for repeatability and read-only legacy inventory."""

import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'
sys.path.insert(0, str(SCRIPTS))

from workspace_import import Inventory, merge_observations
from workspace_registry import Held


class LegacyImportAcceptanceTests(unittest.TestCase):
    def setUp(self):
        self.fixture = Path(self.enterContext(tempfile.TemporaryDirectory(prefix='gc07-'))).resolve()
        self.user_data = self.fixture / 'user data'
        self.first = self.user_data / 'legacy one'
        self.second = self.user_data / 'legacy two'
        self.project = self.first / 'feature'
        self.build = self.project / 'dist'
        self.cache = self.second / 'node_modules'
        self.evidence = self.second / 'output'
        for path, content in (
            (self.project / '.git/HEAD', b'ref: refs/heads/feature\n'),
            (self.project / 'feature.txt', b'unfinished source'),
            (self.build / 'app.bin', b'compiled build\x00'),
            (self.cache / 'dependency/build/nested.bin', b'shared dependency'),
            (self.evidence / 'historical/target/measurements.txt', b'prior evidence'),
            (self.user_data / 'unselected/target/unrelated.bin', b'unselected data'),
        ):
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)

        private = self.fixture / 'private state'
        private.mkdir()
        self.checkpoint = private / 'inventory.json'
        self.catalog = private / 'legacy-catalog.json'

    def cli(self, *args, checkpoint=None):
        return subprocess.run(
            [sys.executable, '-B', str(SCRIPTS / 'workspace_import.py'),
             '--root', str(self.first), '--root', str(self.second), '--checkpoint',
             str(checkpoint or self.checkpoint), *args],
            cwd=self.fixture, capture_output=True, encoding='utf-8', timeout=30,
        )

    def scan(self, visits, *, checkpoint=None):
        result = self.cli('scan', '--visits', str(visits), checkpoint=checkpoint)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def source_snapshot(self):
        return {path.relative_to(self.user_data).as_posix():
                (path.stat().st_mtime_ns, path.read_bytes() if path.is_file() else None)
                for path in self.user_data.rglob('*')}

    def test_restarted_two_root_scan_matches_fresh_scan_and_preserves_files(self):
        original = self.source_snapshot()
        self.assertFalse(self.scan(1)['complete'])
        self.assertFalse(self.scan(2)['complete'])
        completed = self.scan(20)
        self.assertEqual(completed, {'complete': True, 'faults': {}, 'groups': {
            'source': [str(self.project)], 'build-output': [str(self.build)],
            'dependency-cache': [str(self.cache)], 'evidence': [str(self.evidence)],
        }})
        checkpoint_bytes = self.checkpoint.read_bytes()
        self.assertEqual(self.scan(1), completed)
        self.assertEqual(self.checkpoint.read_bytes(), checkpoint_bytes)
        self.assertEqual(self.scan(20, checkpoint=self.checkpoint.with_name('fresh.json')), completed)

        seeded_catalog = b'{"schema_version":1,"observations":{}}\n'
        self.catalog.write_bytes(seeded_catalog)
        decline = self.cli('import', '--catalog', str(self.catalog))
        self.assertEqual(decline.returncode, 2)
        self.assertIn('--approve', decline.stderr)
        self.assertEqual(self.catalog.read_bytes(), seeded_catalog)
        self.assertEqual(self.checkpoint.read_bytes(), checkpoint_bytes)
        self.assertEqual(self.source_snapshot(), original)

    def test_overlapping_catalog_batches_replay_without_duplicate_rows_or_file_effects(self):
        original = self.source_snapshot()
        self.assertTrue(self.scan(20)['complete'])
        inventory = Inventory.resume(self.checkpoint, [self.first, self.second])
        build, cache, evidence = (str(path) for path in (self.build, self.cache, self.evidence))
        rows = {path: inventory.reviewed_observation(path) for path in (build, cache, evidence)}
        empty = {'schema_version': 1, 'observations': {}}

        first, count = merge_observations(empty, {build: rows[build]})
        self.assertEqual(count, 1)
        batch = {cache: rows[cache], build: rows[build]}
        combined, count = merge_observations(first, batch)
        self.assertEqual(count, 1)
        self.assertEqual(set(combined['observations']), {build, cache})
        self.assertTrue(all(row['disposition'] == 'report-only' for row in combined['observations'].values()))
        self.assertEqual(merge_observations(combined, {build: rows[build], cache: rows[cache]}), (combined, 0))

        before_conflict = json.dumps(combined, sort_keys=True)
        conflict = {evidence: rows[evidence], build: {**rows[build], 'identity': 'different'}}
        with self.assertRaisesRegex(Held, 'observation differs'):
            merge_observations(combined, conflict)
        self.assertEqual(json.dumps(combined, sort_keys=True), before_conflict)
        self.assertFalse(self.catalog.exists())
        self.assertEqual(self.source_snapshot(), original)


if __name__ == '__main__':
    unittest.main()
