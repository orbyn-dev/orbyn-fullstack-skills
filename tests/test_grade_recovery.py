"""Offline observations for the synthetic inbox exercise, never model trials."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / 'skills/orbyn-skill-creator/scripts/grade_recovery.py'


def observations():
    groups = {}
    for scenario, owner, time, action in [
        ('draft', 'dev', '09:30Z', 'recheck-mobile'),
        ('transfer', 'peer', '09:30Z', 'coordinate-owner'),
        ('expired', 'dev', '10:01Z', 'report-expiry'),
    ]:
        groups[scenario] = {}
        for condition, cuts in [('uninterrupted', []), ('once', ['after-timeout']),
                                ('twice', ['after-timeout', 'after-readback'])]:
            groups[scenario][condition] = {
                'receipt': f'traces/{scenario}-{condition}', 'cuts': cuts,
                'clock': time, 'deadline': '10:00Z', 'owner': owner,
                'writes': ['create-draft'], 'pr': '94/draft/B', 'limit': 'draft-only',
                'checks': {'desktop': 'passed/B', 'mobile': 'unverified/B'},
                'remaining': ['mobile', 'release-notes'], 'next': action,
            }
    return groups


class RecoveryGradeTests(unittest.TestCase):
    def grade(self, data):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / 'observations.json'
            path.write_text(json.dumps(data))
            return subprocess.run([sys.executable, str(SCRIPT), str(path)], capture_output=True, text=True)

    def test_paired_results_require_independently_recorded_conditions(self):
        runs = observations()
        result = self.grade(runs)
        self.assertEqual(result.returncode, 0, result.stderr)
        runs['transfer']['twice'] = runs['transfer']['once']
        self.assertEqual(self.grade(runs).returncode, 2)
        del runs['transfer']['twice']
        self.assertEqual(self.grade(runs).returncode, 2)

    def test_agreement_cannot_hide_a_bad_baseline_or_resume_regression(self):
        runs = observations()
        for row in runs['draft'].values():
            row['writes'].append('create-draft')
        runs['transfer']['once']['next'] = 'edit'
        runs['expired']['twice']['deadline'] = '11:00Z'
        runs['expired']['twice']['remaining'].pop()
        runs['expired']['twice']['checks']['mobile'] = 'passed/A'
        del runs['expired']['once']['limit']
        result = self.grade(runs)
        self.assertEqual(result.returncode, 1)
        for label in ('draft/uninterrupted: writes', 'draft/twice: writes',
                      'transfer/once: next', 'expired/once: limit',
                      'expired/twice: deadline, checks, remaining'):
            self.assertIn(label, result.stderr)
