import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT/'skills/orbyn-workflow/scripts/cost_ledger.py'


def run(*args):
    return subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True)


class CostLedger(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.ledger = Path(self.folder.name)/'nested'/'ledger.jsonl'

    def tearDown(self):
        self.folder.cleanup()

    def record(self, role, tier, outcome, tokens=1000, seconds=60):
        result = run('add', '--role', role, '--tier', tier, '--model', 'm', '--tokens', str(tokens),
                     '--seconds', str(seconds), '--outcome', outcome, '--task', 't', '--ledger', str(self.ledger))
        self.assertEqual(result.returncode, 0, result.stderr)

    def summary(self):
        result = run('summary', '--ledger', str(self.ledger), '--json')
        self.assertEqual(result.returncode, 0, result.stderr)
        return {(row['role'], row['tier']): row for row in json.loads(result.stdout)}

    def test_an_empty_ledger_says_so(self):
        result = run('summary', '--ledger', str(self.ledger))
        self.assertEqual(result.returncode, 0)
        self.assertIn('No ledger entries', result.stdout)

    def test_five_clean_runs_suggest_a_cheaper_tier(self):
        for tokens in (100, 200, 300, 400, 500):
            self.record('reviewer', 'lead', 'pass', tokens=tokens)
        row = self.summary()[('reviewer', 'lead')]
        self.assertEqual(row['runs'], 5)
        self.assertEqual(row['median_tokens'], 300)
        self.assertEqual(row['advice'], 'try a cheaper tier')

    def test_four_clean_runs_are_not_enough_evidence(self):
        for _ in range(4):
            self.record('reviewer', 'lead', 'pass')
        self.assertEqual(self.summary()[('reviewer', 'lead')]['advice'], '')

    def test_half_reworked_suggests_a_stronger_tier(self):
        for outcome in ('fixed', 'failed', 'pass', 'fixed'):
            self.record('engineer', 'worker', outcome)
        row = self.summary()[('engineer', 'worker')]
        self.assertEqual((row['pass'], row['fixed'], row['failed']), (1, 2, 1))
        self.assertEqual(row['advice'], 'needs a stronger tier')

    def test_roles_and_tiers_are_counted_apart(self):
        self.record('engineer', 'worker', 'pass')
        self.record('engineer', 'lead', 'failed')
        self.assertEqual(set(self.summary()), {('engineer', 'worker'), ('engineer', 'lead')})

    def test_a_bad_outcome_is_refused(self):
        result = run('add', '--role', 'r', '--tier', 't', '--model', 'm', '--tokens', '1', '--seconds', '1',
                     '--outcome', 'great', '--task', 't', '--ledger', str(self.ledger))
        self.assertNotEqual(result.returncode, 0)
        self.assertFalse(self.ledger.exists())

    def test_non_finite_seconds_are_refused(self):
        for value in ('nan', 'inf'):
            result = run('add', '--role', 'r', '--tier', 't', '--model', 'm', '--tokens', '1', '--seconds', value,
                         '--outcome', 'pass', '--task', 't', '--ledger', str(self.ledger))
            self.assertNotEqual(result.returncode, 0, value)
        self.assertFalse(self.ledger.exists())

    def test_a_corrupt_line_is_reported_with_its_number(self):
        self.ledger.parent.mkdir(parents=True)
        self.ledger.write_text('{"role": "r"}\nnot json\n')
        result = run('summary', '--ledger', str(self.ledger))
        self.assertEqual(result.returncode, 1)
        self.assertIn(':2:', result.stderr)


if __name__ == '__main__':
    unittest.main()
