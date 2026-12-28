"""Real offline checkpoint CLI with a disposable private store."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import unittest


SKILL = Path(__file__).resolve().parents[1] / 'skills/orbyn-workflow'


class CheckpointTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.store = self.root / 'store'
        self.source = self.root / 'task.json'
        record = json.loads((SKILL / 'examples/public-only-handoff.json').read_bytes())
        record.update(schema_version=2, run=dict(original_goal=record['goal'], deadline=None,
                      steering=[], remaining=['Verify'], invalidated_evidence=[]))
        self.source.write_bytes(json.dumps(record, indent=2).encode() + b'\n')

    def cli(self, *args, task='demo-82'):
        return subprocess.run([sys.executable, SKILL / 'scripts/checkpoint.py',
                               '--store', self.store, '--task', task, *args], capture_output=True)

    def save(self, event, expected):
        return self.cli('save', event, self.source, '--expected', str(expected))

    def test_concurrent_writers_and_task_identity(self):
        self.assertEqual(self.save('milestone', 0).returncode, 0)
        original = self.source.read_bytes()
        self.source.write_bytes(original + b'\n')
        with ThreadPoolExecutor(2) as pool:
            results = list(pool.map(self.save, ('steering', 'pause'), (1, 1)))
        self.assertEqual(sorted(r.returncode for r in results), [0, 1])
        self.assertEqual(json.loads(self.cli('status').stdout)['generation'], 2)
        self.assertEqual(self.cli('read').stdout, self.source.read_bytes())
        self.assertEqual(self.cli('read', '--previous').stdout, original)
        self.assertNotEqual(self.cli('read', task='another').returncode, 0)
        self.assertNotEqual(self.cli('save', 'failure', self.source, '--expected', '2',
                                     task='another').returncode, 0)

    def test_failed_rotation_preserves_pending_action_and_previous_record(self):
        self.assertEqual(self.save('decision', 0).returncode, 0)
        original = self.source.read_bytes()
        self.source.write_bytes(original + b'\n')
        self.assertEqual(self.save('action-start', 1).returncode, 0)
        with closing(sqlite3.connect(self.store / 'checkpoints.sqlite3')) as db:
            db.execute("CREATE TRIGGER interrupt BEFORE DELETE ON snapshots "
                       "BEGIN SELECT RAISE(ABORT, 'interrupted rotation'); END")
        self.assertNotEqual(self.cli('save', 'action-result', self.source, '--expected', '2', '--started', '2').returncode, 0)
        self.assertEqual(json.loads(self.cli('status').stdout),
                         {'generation': 2, 'event': 'action-start', 'pending_start': 2})
        self.assertEqual(self.cli('read').stdout, self.source.read_bytes())
        self.assertEqual(self.cli('read', '--previous').stdout, original)
        self.source.write_bytes(b'{"secret": "sensitive example"}')
        failed = self.save('pause', 2)
        self.assertNotEqual(failed.returncode, 0)
        self.assertNotIn(b'sensitive example', failed.stdout + failed.stderr)

    def test_pending_start_survives_rotation_until_matching_readback(self):
        original = self.source.read_bytes()
        self.assertEqual(self.save('action-start', 0).returncode, 0)
        self.source.write_bytes(original + b'\n')
        for generation, event in enumerate(['precompact', 'pause', 'steering'], 1):
            self.assertEqual(self.save(event, generation).returncode, 0)
        self.assertEqual(self.cli('read', '--pending').stdout, original)
        self.assertNotEqual(self.save('action-start', 4).returncode, 0)
        result = ('save', 'action-result', self.source, '--expected', '4', '--started')
        self.assertNotEqual(self.cli(*result, '2').returncode, 0)
        self.assertEqual(self.cli(*result, '1').returncode, 0)
        self.assertIsNone(json.loads(self.cli('status').stdout)['pending_start'])
