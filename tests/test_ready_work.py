import importlib.util
from io import StringIO
from pathlib import Path
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / 'skills/orbyn-workflow/scripts/ready_work.py'
spec = importlib.util.spec_from_file_location('ready_work', SCRIPT)
ready = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ready)


def task(key, needs, claim='free', state='open'):
    return dict(id=key, state=state, claim=claim, needs=needs)


class ReadyWork(unittest.TestCase):
    def test_pick_in_priority_order_despite_unrelated_cycle_and_unknowns(self):
        result = ready.select([task('A', ['B']), task('B', ['A']), task('C', None),
                               task('D', ['absent']), task('E', [], 'held'), task('F', [], 'unknown'),
                               task('Z', ['base']), task('G', []), task('base', [], state='done')])
        self.assertEqual(result['candidate'], 'Z')
        self.assertEqual(set(result['held']), set('ABCDEF'))
        self.assertEqual(set(result['cycle']), {'A', 'B'})

    def test_no_candidate_on_blocked_or_conflicting_records(self):
        self.assertIsNone(ready.select([task('A', [], state='blocked')])['candidate'])
        with self.assertRaises(ValueError):
            ready.select([task('A', [], 'held'), task('A', [])])
        with self.assertRaisesRegex(ValueError, 'duplicate task field'):
            ready.read_snapshot(StringIO('[{"id":"A","state":"open","claim":"held","claim":"free","needs":[]}]'))
