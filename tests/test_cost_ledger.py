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

    def write_entries(self, entries):
        self.ledger.parent.mkdir(parents=True, exist_ok=True)
        lines = [json.dumps(entry, sort_keys=True) for entry in entries]
        self.ledger.write_text('\n'.join(lines) + '\n', encoding='utf-8')

    def trust_json(self, *extra):
        result = run('trust', '--ledger', str(self.ledger), '--json', *extra)
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout)

    def make_entry(self, outcome, task='t1', date='2026-12-01', slice_name=None):
        entry = {'date': date, 'role': 'engineer', 'tier': 'worker', 'model': 'm',
                 'tokens': 100, 'seconds': 10.0, 'outcome': outcome, 'task': task}
        if slice_name is not None:
            entry['slice'] = slice_name
        return entry

    def test_add_slice_is_optional_and_omitted_when_not_passed(self):
        self.record('engineer', 'worker', 'pass')
        result = run('add', '--role', 'engineer', '--tier', 'worker', '--model', 'm',
                     '--tokens', '100', '--seconds', '10', '--outcome', 'pass',
                     '--task', 't2', '--slice', 'ui', '--ledger', str(self.ledger))
        self.assertEqual(result.returncode, 0, result.stderr)
        rows = [json.loads(line) for line in self.ledger.read_text().splitlines() if line.strip()]
        self.assertNotIn('slice', rows[0])
        self.assertEqual(rows[1]['slice'], 'ui')

    def test_trust_empty_ledger_all_and_week(self):
        for period in ('all', 'week'):
            text = run('trust', '--ledger', str(self.ledger), '--period', period)
            self.assertEqual(text.returncode, 0, text.stderr)
            self.assertEqual(text.stdout.strip(), 'No ledger entries yet.')
        all_json = self.trust_json('--period', 'all', '--min-runs', '7', '--cost', '2.5')
        self.assertEqual(all_json['runs'], 0)
        self.assertIsNone(all_json['attempt_pass_rate'])
        self.assertIsNone(all_json['task_pass_rate'])
        self.assertIsNone(all_json['unit_useful_work'])
        self.assertEqual(all_json['status'], 'insufficient-data')
        self.assertIn('7 runs', all_json['advice'])
        self.assertEqual(all_json['breakeven'], round(2.5 / 3.5, 4))
        self.assertEqual(all_json['scale_threshold'], 0.8)
        self.assertEqual(all_json['shrink_threshold'], 0.6)
        self.assertEqual(all_json['regressed_slices'], [])
        self.assertEqual(self.trust_json('--period', 'week'), [])

    def test_trust_insufficient_data_when_below_min_runs(self):
        self.write_entries([self.make_entry('pass', task=f't{i}') for i in range(4)])
        data = self.trust_json('--min-runs', '5')
        self.assertEqual(data['runs'], 4)
        self.assertEqual(data['status'], 'insufficient-data')
        self.assertIn('5 runs', data['advice'])

    def test_trust_scale_ready_and_strict_breakeven_comparison(self):
        entries = [self.make_entry('pass' if i < 16 else 'failed', task=f't{i}') for i in range(20)]
        self.write_entries(entries)
        ready = self.trust_json('--cost', '3.0')
        self.assertEqual(ready['attempt_pass_rate'], 0.8)
        self.assertEqual(ready['breakeven'], 0.75)
        self.assertEqual(ready['unit_useful_work'], 0.2)
        self.assertEqual(ready['status'], 'scale-ready')
        # Exact breakeven at c=4.0 is 0.8: T == breakeven must hold (strict > required).
        hold_even = self.trust_json('--cost', '4.0')
        self.assertEqual(hold_even['breakeven'], 0.8)
        self.assertEqual(hold_even['unit_useful_work'], 0.0)
        self.assertEqual(hold_even['status'], 'hold')
        # Above 0.8 breakeven at c=5.0 (0.8333): must hold.
        hold_below = self.trust_json('--cost', '5.0')
        self.assertEqual(hold_below['breakeven'], 0.8333)
        self.assertEqual(hold_below['scale_threshold'], 0.8333)
        self.assertEqual(hold_below['status'], 'hold')

    def test_trust_hold_and_shrink_thresholds(self):
        self.write_entries([self.make_entry('pass' if i < 14 else 'fixed', task=f't{i}') for i in range(20)])
        hold = self.trust_json()
        self.assertEqual(hold['attempt_pass_rate'], 0.7)
        self.assertEqual(hold['status'], 'hold')

        self.write_entries([self.make_entry('pass' if i < 11 else 'failed', task=f't{i}') for i in range(20)])
        shrink = self.trust_json()
        self.assertEqual(shrink['attempt_pass_rate'], 0.55)
        self.assertEqual(shrink['status'], 'shrink-and-fix-foundation')

        # Exact boundary 3/5 == 0.6 is hold, not shrink.
        self.write_entries([self.make_entry('pass' if i < 3 else 'failed', task=f't{i}') for i in range(5)])
        boundary = self.trust_json()
        self.assertEqual(boundary['attempt_pass_rate'], 0.6)
        self.assertEqual(boundary['status'], 'hold')

    def test_trust_distinguishes_attempt_pass_rate_from_task_pass_rate(self):
        self.write_entries([
            self.make_entry('failed', task='task-a'),
            self.make_entry('pass', task='task-a'),
            self.make_entry('pass', task='task-b'),
            self.make_entry('fixed', task='task-c'),
            self.make_entry('pass', task='task-d'),
        ])
        data = self.trust_json()
        self.assertEqual(data['runs'], 5)
        self.assertEqual(data['unique_tasks'], 4)
        self.assertEqual(data['attempt_pass_rate'], 0.6)
        self.assertEqual(data['task_pass_rate'], 0.75)

    def test_trust_regressed_slice_holds_scale_ready_and_prints_text(self):
        prev = [
            self.make_entry('pass', task='p1', slice_name='ui'),
            self.make_entry('pass', task='p2', slice_name='ui'),
            self.make_entry('pass', task='p3', slice_name='sync'),
            self.make_entry('pass', task='p4', slice_name='sync'),
            self.make_entry('pass', task='p5', slice_name='sync'),
        ]
        # Current window of 10 has 8/10 = 0.8 overall, but ui dropped from 2/2 (1.0) to 1/3 (0.3333).
        cur = [
            self.make_entry('pass', task='c1', slice_name='ui'),
            self.make_entry('failed', task='c2', slice_name='ui'),
            self.make_entry('failed', task='c3', slice_name='ui'),
        ] + [self.make_entry('pass', task=f's{i}', slice_name='sync') for i in range(7)]
        self.write_entries(prev + cur)
        data = self.trust_json('--window', '10')
        self.assertEqual(data['attempt_pass_rate'], 0.8)
        self.assertEqual(data['status'], 'hold')
        self.assertIn('ui', data['advice'])
        self.assertEqual(data['regressed_slices'], [{
            'slice': 'ui', 'previous_rate': 1.0, 'current_rate': 0.3333,
            'previous_runs': 2, 'current_runs': 3,
        }])
        text = run('trust', '--ledger', str(self.ledger), '--window', '10')
        self.assertEqual(text.returncode, 0, text.stderr)
        self.assertIn('regressed slices: ui', text.stdout)
        self.assertIn('status: hold', text.stdout)

    def test_trust_period_week_grouping_window_and_cross_week_regression(self):
        # Week 1 (before window cutoff of 2 weeks): ui 2/2 (1.0)
        # Week 2: ui 1/1 (ignored as baseline because < 2 runs), sync 4/4
        # Week 3: ui 1/2 (0.5 -> regresses vs Week 1 baseline), sync 3/3
        entries = [
            self.make_entry('pass', task='w1a', date='2026-11-16', slice_name='ui'),
            self.make_entry('pass', task='w1b', date='2026-11-17', slice_name='ui'),
            self.make_entry('pass', task='w1c', date='2026-11-18', slice_name='sync'),
            self.make_entry('pass', task='w2a', date='2026-11-23', slice_name='ui'),
            self.make_entry('pass', task='w2b', date='2026-11-24', slice_name='sync'),
            self.make_entry('pass', task='w2c', date='2026-11-25', slice_name='sync'),
            self.make_entry('pass', task='w2d', date='2026-11-26', slice_name='sync'),
            self.make_entry('pass', task='w2e', date='2026-11-27', slice_name='sync'),
            self.make_entry('pass', task='w3a', date='2026-11-30', slice_name='ui'),
            self.make_entry('failed', task='w3b', date='2026-12-01', slice_name='ui'),
            self.make_entry('pass', task='w3c', date='2026-12-02', slice_name='sync'),
            self.make_entry('pass', task='w3d', date='2026-12-03', slice_name='sync'),
            self.make_entry('pass', task='w3e', date='2026-12-04', slice_name='sync'),
        ]
        self.write_entries(entries)
        weeks = self.trust_json('--period', 'week', '--window', '2')
        self.assertEqual([w['week'] for w in weeks], ['2026-W48', '2026-W49'])
        self.assertEqual(weeks[0]['status'], 'scale-ready')
        self.assertEqual(weeks[1]['attempt_pass_rate'], 0.8)
        self.assertEqual(weeks[1]['status'], 'hold')
        self.assertEqual(weeks[1]['regressed_slices'][0]['slice'], 'ui')
        self.assertEqual(weeks[1]['regressed_slices'][0]['previous_rate'], 1.0)
        self.assertEqual(weeks[1]['regressed_slices'][0]['current_rate'], 0.5)
        text = run('trust', '--ledger', str(self.ledger), '--period', 'week', '--window', '2')
        self.assertEqual(text.returncode, 0, text.stderr)
        self.assertIn('2026-W48', text.stdout)
        self.assertIn('2026-W49', text.stdout)

    def test_trust_and_slice_reject_invalid_args_and_corrupt_entries(self):
        bad_args = [
            ('add', '--role', 'r', '--tier', 't', '--model', 'm', '--tokens', '1',
             '--seconds', '1', '--outcome', 'pass', '--task', 't', '--slice', '   '),
            ('trust', '--window', '0'),
            ('trust', '--min-runs', '0'),
            ('trust', '--cost', '-1'),
            ('trust', '--cost', 'nan'),
            ('trust', '--cost', 'inf'),
        ]
        for argv in bad_args:
            result = run(*argv, '--ledger', str(self.ledger))
            self.assertNotEqual(result.returncode, 0, argv)

        self.write_entries([self.make_entry('bogus')])
        bad_outcome = run('trust', '--ledger', str(self.ledger))
        self.assertEqual(bad_outcome.returncode, 1)
        self.assertIn('cost_ledger:', bad_outcome.stderr)

        self.write_entries([self.make_entry('pass', date='not-a-date')])
        bad_date = run('trust', '--ledger', str(self.ledger), '--period', 'week')
        self.assertEqual(bad_date.returncode, 1)
        self.assertIn('cost_ledger:', bad_date.stderr)

        self.write_entries([self.make_entry('pass', date=20261201)])
        non_str_date = run('trust', '--ledger', str(self.ledger), '--period', 'week')
        self.assertEqual(non_str_date.returncode, 1)
        self.assertIn('cost_ledger:', non_str_date.stderr)


if __name__ == '__main__':
    unittest.main()
