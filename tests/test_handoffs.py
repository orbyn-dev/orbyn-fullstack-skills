"""Continuation records reject stale candidates and unsupported completion claims."""
import copy
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from test_tools import ROOT, module

checker = module('handoff_checker', ROOT/'skills/orbyn-workflow/scripts/check_handoff.py')
EXAMPLE = ROOT/'skills/orbyn-workflow/examples/public-only-handoff.json'


class HandoffTests(unittest.TestCase):
    def setUp(self):
        self.record = json.loads(EXAMPLE.read_text())

    def test_unfinished_and_blocked_records_keep_continuation_and_exclusions(self):
        checker.validate(self.record, self.record['checkout']['revision'])
        self.record.update(status='blocked', decisions=['Need target ownership decision'])
        checker.validate(self.record)
        self.assertIn('Consumer pin updates', self.record['excluded'])

    def test_stale_revision_and_dirty_snapshot_are_refused(self):
        with self.assertRaisesRegex(ValueError, 'Stale handoff'):
            checker.validate(self.record, 'f'*40)
        self.record['checkout']['diff_sha256'] = 'a'*64
        checker.validate(self.record, diff_sha256='a'*64)
        with self.assertRaisesRegex(ValueError, 'dirty diff changed'):
            checker.validate(self.record, diff_sha256='b'*64)

    def test_complete_requires_finished_work_and_passed_required_checks(self):
        self.record.update(status='complete', next_action=None)
        with self.assertRaisesRegex(ValueError, 'passed required checks'):
            checker.validate(self.record)
        check = self.record['verification'][0]
        check.update(state='passed', evidence=['checks.log: exit 0'])
        checker.validate(self.record)  # Local delivery can complete a local-only task.
        for field, value in [('decisions', ['Unresolved scope']), ('next_action', 'Still working'), ('completed', [])]:
            record = copy.deepcopy(self.record)
            record[field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                checker.validate(record)

    def test_evidence_and_delivery_cannot_be_silently_omitted(self):
        for change in ['passed', 'failed', 'merged', 'completed']:
            record = copy.deepcopy(self.record)
            if change in ['passed', 'failed']:
                record['verification'][0]['state'] = change
            elif change == 'merged':
                record['delivery']['state'] = change
            else:
                record['completed'][0]['evidence'] = []
            with self.subTest(change=change), self.assertRaises(ValueError):
                checker.validate(record)

    def test_bad_types_unknown_fields_and_missing_next_action_are_refused(self):
        for field, value in [('schema_version', True), ('extra', 'Unknown'),
                             ('allowed_actions', 'merge'), ('verification', None),
                             ('status', 'accepted'), ('next_action', None)]:
            record = copy.deepcopy(self.record)
            record[field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                checker.validate(record)

    def add_run(self):
        self.record.update(schema_version=2, run={
            'original_goal': 'Prepare the public update.',
            'deadline': '2099-01-01T09:00:00+11:00',
            'steering': ['Keep the product pin held.'],
            'remaining': ['Validate the revised scope.'],
            'invalidated_evidence': ['old.log'],
        })
        return self.record['run']

    def test_steered_run_preserves_unaffected_work_and_rechecks_stale_proof(self):
        run = self.add_run()
        checker.validate(self.record)
        check = self.record['verification'][0]
        check.update(state='passed', evidence=['old.log'])
        with self.assertRaisesRegex(ValueError, 'Invalidated'):
            checker.validate(self.record)
        check.update(evidence=['fresh.log'])
        self.record.update(status='complete', next_action=None)
        with self.assertRaisesRegex(ValueError, 'remaining'):
            checker.validate(self.record)
        run['remaining'] = []
        checker.validate(self.record)
        for item in [self.record['completed'][0], self.record['delivery']]:
            item['evidence'].append('old.log')
            with self.assertRaisesRegex(ValueError, 'Invalidated'):
                checker.validate(self.record)
            item['evidence'].pop()

    def test_run_requires_versioned_fields_and_an_absolute_deadline(self):
        run = self.add_run()
        for field, value in [('deadline', 'tomorrow'), ('deadline', '2099-01-01T12:00:00'),
                             ('deadline', '2099-02-30T12:00:00Z'), ('deadline', 123),
                             ('steering', []), ('remaining', 'work'), ('unknown', True)]:
            candidate = copy.deepcopy(self.record)
            candidate['run'][field] = value
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                checker.validate(candidate)
        run['deadline'] = None
        checker.validate(self.record)
        self.record['schema_version'] = 1
        with self.assertRaises(ValueError):
            checker.validate(self.record)

    def test_expired_run_stops_pickup_but_completed_history_remains_readable(self):
        run = self.add_run()
        run['deadline'] = '2000-01-01T00:00:00Z'
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'run.json'
            cli = [sys.executable, str(ROOT/'skills/orbyn-workflow/scripts/check_handoff.py'), str(path)]
            path.write_text(json.dumps(self.record))
            stopped = subprocess.run(cli, capture_output=True, text=True)
            self.assertEqual(stopped.returncode, 1)
            self.assertIn('Deadline elapsed', stopped.stderr)
            self.record.update(status='complete', next_action=None)
            self.record['verification'][0].update(state='passed', evidence=['fresh.log'])
            run['remaining'] = []
            path.write_text(json.dumps(self.record))
            self.assertEqual(subprocess.run(cli, capture_output=True).returncode, 0)

    def test_draft_correction_limits_the_structured_step(self):
        example = json.loads(EXAMPLE.with_name('contract-handoff.json').read_text())
        checker.validate(example)
        for kind in ('ready', 'merge', 'deploy', 'release'):
            record = copy.deepcopy(example)
            contract = record['contract']
            contract['next']['kind'] = kind
            with self.subTest(kind=kind), self.assertRaisesRegex(ValueError, 'outside recorded scope'):
                checker.validate(record)
            contract['prohibited'] = []
            contract['permitted'].append(kind)
            with self.assertRaisesRegex(ValueError, 'delivery limit'):
                checker.validate(record)
        example['contract']['prohibited'].append('test')
        with self.assertRaisesRegex(ValueError, 'prohibitions'):
            checker.validate(example)

    def test_contract_keeps_history_and_candidate_consistent(self):
        example = json.loads(EXAMPLE.with_name('contract-handoff.json').read_text())
        for field, value in [('generation', True), ('generation', 0), ('delivery_limit', 'unknown'),
                             ('corrections', []), ('permitted', ['anything']), ('next', None)]:
            record = copy.deepcopy(example)
            record['contract'][field] = value
            with self.subTest(field=field), self.assertRaises(ValueError):
                checker.validate(record)
        for key, value in [('deadline', '2000-01-01T00:00:00Z'), ('steering', ['New goal']),
                           ('invalidated_evidence', ['checks/repro.log'])]:
            record = copy.deepcopy(example)
            record['run'][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                checker.validate(record)
        example['contract']['next']['revision'] = 'f' * 40
        with self.assertRaisesRegex(ValueError, 'different checkout revision'):
            checker.validate(example)
        example.update(status='complete', next_action=None)
        example['run']['remaining'] = []
        example['verification'][0].update(state='passed', evidence=['mobile.log'])
        with self.assertRaisesRegex(ValueError, 'null contract.next'):
            checker.validate(example)
        example['contract']['next'] = None
        checker.validate(example)

    def test_cli_works_offline_and_refuses_stale_or_oversized_input(self):
        cli = [sys.executable, str(ROOT/'skills/orbyn-workflow/scripts/check_handoff.py')]
        self.assertEqual(subprocess.run(cli+[str(EXAMPLE)], capture_output=True).returncode, 0)
        stale = subprocess.run(cli+[str(EXAMPLE), '--revision', 'f'*40], capture_output=True, text=True)
        self.assertEqual(stale.returncode, 1)
        self.assertIn('Stale handoff', stale.stderr)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder)/'huge.json'
            path.write_text(' '*65537)
            result = subprocess.run(cli+[str(path)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 1)
            self.assertIn('64 KiB', result.stderr)
