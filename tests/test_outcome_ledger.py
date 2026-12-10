import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT/'skills/orbyn-workflow/scripts/outcome_ledger.py'


def run(*args):
    return subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True)


class OutcomeLedger(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.ledger = Path(self.folder.name)/'nested'/'outcomes.json'

    def tearDown(self):
        self.folder.cleanup()

    def add(self, change='a1b2c3d', signal='incident', impact='users affected',
            path='src/app.py', review='missed', **extra):
        argv = ['add', '--ledger', str(self.ledger), '--change', change,
                '--signal', signal, '--impact', impact, '--path', path,
                '--review', review]
        for name, value in extra.items():
            argv.extend((f'--{name}', value))
        return run(*argv)

    def record(self, **fields):
        result = self.add(**fields)
        self.assertEqual(result.returncode, 0, result.stderr)

    def report(self, as_json=False):
        result = run('report', '--ledger', str(self.ledger), *(['--json'] if as_json else []))
        self.assertEqual(result.returncode, 0, result.stderr)
        return json.loads(result.stdout) if as_json else result.stdout

    def entries(self):
        return json.loads(self.ledger.read_text(encoding='utf-8'))

    def test_add_then_report_shows_entry_and_catch_rate(self):
        for number, review in enumerate(('caught', 'caught', 'caught', 'caught', 'missed')):
            self.record(change=f'{number:07x}', review=review, path='src/app.py')

        text = self.report()
        self.assertIn('entries: 5', text)
        self.assertIn('incident=5', text)
        self.assertIn('catch rate: 80.0% (4 caught / 5 decided)', text)

        rows = self.entries()
        self.assertEqual(len(rows), 5)
        first = rows[0]
        self.assertEqual(first['change'], '0000000')
        self.assertEqual(first['signal'], 'incident')
        self.assertEqual(first['impact'], 'users affected')
        self.assertEqual(first['path'], 'src/app.py')
        self.assertEqual(first['review'], 'caught')
        self.assertEqual(first['gate'], '')
        self.assertEqual(first['evidence'], '')
        self.assertEqual(first['notes'], '')
        self.assertRegex(first['date'], r'^\d{4}-\d{2}-\d{2}$')

    def test_insufficient_data_counts_unknown_and_needs_more_decided_outcomes(self):
        for number, review in enumerate(('caught', 'caught', 'missed', 'unknown', 'unknown')):
            self.record(change=f'{number:07x}', review=review)
        self.record(change='f' * 7, signal='safe-blocked', review='unknown', path='src/safe.py')

        data = self.report(as_json=True)
        self.assertEqual(data['status'], 'insufficient-data')
        self.assertEqual(data['decided'], 3)
        self.assertEqual(data['needed'], 2)
        self.assertEqual(data['unknown'], 3)
        self.assertEqual(data['safe_blocked'], 1)
        self.assertAlmostEqual(data['catch_rate'], 0.6667)

        text = self.report()
        self.assertIn('insufficient-data', text)
        self.assertIn('2 more decided outcomes needed', text)

        self.record(change='d' * 7, review='missed')
        self.record(change='e' * 7, review='missed')
        data = self.report(as_json=True)
        self.assertEqual(data['status'], 'ok')
        self.assertEqual(data['decided'], 5)
        self.assertEqual(data['needed'], 0)
        self.assertAlmostEqual(data['catch_rate'], 0.4)
        self.assertIn('catch rate: 40.0% (2 caught / 5 decided)', self.report())

    def test_invalid_inputs_exit_nonzero_and_leave_the_ledger_unchanged(self):
        self.record()
        before = self.ledger.read_bytes()

        for result in (
            self.add(signal='bogus'),
            self.add(change='abc'),
            self.add(change='g' * 7),
            self.add(change='a' * 41),
            self.add(date='2026-02-30'),
            self.add(date='not-a-date'),
            self.add(impact=''),
            self.add(path='   '),
        ):
            self.assertNotEqual(result.returncode, 0, result.stderr)
            self.assertEqual(self.ledger.read_bytes(), before, result.stderr)

    def test_an_invalid_add_does_not_truncate_or_leave_a_partial_file(self):
        self.record()
        before = self.ledger.read_bytes()

        result = self.add(change='not-a-sha')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('SHA', result.stderr)
        self.assertEqual(self.ledger.read_bytes(), before)
        self.assertEqual([path.name for path in self.ledger.parent.iterdir()], ['outcomes.json'])

        self.record(change='b' * 40)
        self.assertEqual(json.loads(self.ledger.read_text())[-1]['change'], 'b' * 40)
        self.assertEqual([path.name for path in self.ledger.parent.iterdir()], ['outcomes.json'])

    def test_a_missing_ledger_reports_insufficient_data(self):
        text = self.report()
        self.assertIn('entries: 0', text)
        self.assertIn('insufficient-data', text)
        self.assertIn('5 more decided outcomes needed', text)

    def test_safe_blocked_is_counted_apart_from_catch_rate(self):
        for number, review in enumerate(('caught', 'caught', 'caught', 'missed', 'missed')):
            self.record(change=f'{number + 1:07x}', review=review)
        for number in range(3):
            self.record(signal='safe-blocked', review='unknown', change=f'{number:040x}')

        data = self.report(as_json=True)
        self.assertEqual(data['decided'], 5)
        self.assertEqual(data['safe_blocked'], 3)
        self.assertAlmostEqual(data['catch_rate'], 0.6)

        text = self.report()
        self.assertIn('catch rate: 60.0% (3 caught / 5 decided)', text)
        self.assertIn('safe-blocked: 3', text)

    def test_report_counts_by_signal_review_and_path(self):
        self.record(change='a' * 7, signal='incident', review='missed', path='src/a.py')
        self.record(change='b' * 7, signal='revert', review='caught', path='src/a.py')
        self.record(change='c' * 7, signal='fix-forward', review='unknown', path='src/b.py')

        data = self.report(as_json=True)
        self.assertEqual(data['counts_by_signal']['incident'], 1)
        self.assertEqual(data['counts_by_signal']['revert'], 1)
        self.assertEqual(data['counts_by_signal']['fix-forward'], 1)
        self.assertEqual(data['counts_by_signal']['canary-block'], 0)
        self.assertEqual(data['counts_by_review'],
                         {'caught': 1, 'missed': 1, 'unknown': 1})
        self.assertEqual(data['per_path'], {'src/a.py': 2, 'src/b.py': 1})

    def test_optional_fields_are_recorded(self):
        self.record(gate='review checklist: tenant filter', evidence='INC-7',
                    notes='short note', date='2026-01-02')
        row = self.entries()[0]
        self.assertEqual(row['gate'], 'review checklist: tenant filter')
        self.assertEqual(row['evidence'], 'INC-7')
        self.assertEqual(row['notes'], 'short note')
        self.assertEqual(row['date'], '2026-01-02')

    def test_a_corrupt_ledger_is_reported_and_not_overwritten(self):
        self.ledger.parent.mkdir(parents=True)
        self.ledger.write_text('{not json', encoding='utf-8')
        before = self.ledger.read_bytes()

        report = run('report', '--ledger', str(self.ledger))
        self.assertEqual(report.returncode, 1)
        self.assertIn('not JSON', report.stderr)

        added = self.add()
        self.assertNotEqual(added.returncode, 0)
        self.assertEqual(self.ledger.read_bytes(), before)

    def test_a_non_array_ledger_is_reported(self):
        self.ledger.parent.mkdir(parents=True)
        self.ledger.write_text('{}', encoding='utf-8')
        result = run('report', '--ledger', str(self.ledger))
        self.assertEqual(result.returncode, 1)
        self.assertIn('JSON array', result.stderr)

    def test_short_and_full_length_hex_shas_are_accepted(self):
        self.record(change='a' * 7)
        self.record(change='B' * 40)
        self.assertEqual(len(self.entries()), 2)

    def test_control_characters_in_text_fields_are_rejected_without_writing(self):
        self.record()
        before = self.ledger.read_bytes()

        for field in ('path', 'impact', 'gate', 'evidence', 'notes'):
            result = self.add(**{field: 'forged\nline'})
            self.assertNotEqual(result.returncode, 0, result.stderr)
            self.assertIn('control characters', result.stderr)
            self.assertEqual(self.ledger.read_bytes(), before, result.stderr)

    def test_a_duplicate_change_is_rejected_without_writing(self):
        self.record(change='a1b2c3d')
        before = self.ledger.read_bytes()

        result = self.add(change='a1b2c3d', signal='revert', path='src/other.py')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('same change', result.stderr)
        self.assertEqual(self.ledger.read_bytes(), before)

    def test_a_case_insensitive_duplicate_change_is_rejected(self):
        self.record(change='a1b2c3d')
        before = self.ledger.read_bytes()

        result = self.add(change='A1B2C3D', signal='revert')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('same change', result.stderr)
        self.assertEqual(self.ledger.read_bytes(), before)

    def test_a_short_sha_and_its_full_form_are_the_same_change(self):
        self.record(change='a1b2c3d')
        before = self.ledger.read_bytes()

        result = self.add(change='a1b2c3d' + '0' * 33, signal='revert')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('same change', result.stderr)
        self.assertEqual(self.ledger.read_bytes(), before)

    def test_a_hand_edited_alias_pair_is_rejected_by_report(self):
        self.ledger.parent.mkdir(parents=True)
        row = {'change': 'a1b2c3d', 'signal': 'incident', 'impact': 'users affected',
               'path': 'src/app.py', 'review': 'missed', 'gate': '', 'evidence': '',
               'date': '2026-01-02', 'notes': ''}
        alias = dict(row, change='a1b2c3d' + '0' * 33)
        self.ledger.write_text(json.dumps([row, alias]), encoding='utf-8')

        result = run('report', '--ledger', str(self.ledger))
        self.assertEqual(result.returncode, 1)
        self.assertIn('entries 1 and 2 name the same change', result.stderr)

    def test_a_unicode_line_separator_in_path_is_rejected_without_writing(self):
        self.record()
        before = self.ledger.read_bytes()

        result = self.add(path='src/app.py\u2028forged')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('control characters', result.stderr)
        self.assertEqual(self.ledger.read_bytes(), before)


if __name__ == '__main__':
    unittest.main()
