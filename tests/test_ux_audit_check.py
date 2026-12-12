import csv
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parents[1] / 'skills/orbyn-ui-design/scripts/ux_audit_check.py'
KEYS = ['flow', 'category', 'environment', 'state', 'input']
COLUMNS = KEYS + ['outcome', 'reason', 'evidence', 'finding_ids']


class AuditPackageCheckTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / 'package'
        self.root.mkdir()
        (self.root / 'evidence').mkdir()
        (self.root / 'evidence' / 'screen.png').write_bytes(b'synthetic')
        (self.root / 'audit.md').write_text('synthetic revision r1', encoding='utf-8')
        (self.root / 'fix-queue.md').write_text('Fix UX-001', encoding='utf-8')
        self.findings = [{'id': 'UX-001', 'revision': 'r1', 'status': 'open',
                          'evidence': ['evidence/screen.png']}]
        self.plan = Path(self.temp.name) / 'plan.csv'
        self.row = dict(zip(KEYS, ['login', 'form', 'browser', 'idle', 'keyboard']))
        self.write_findings()
        self.write_csv(self.plan, KEYS, [self.row])
        self.write_coverage([dict(self.row, outcome='blocked', reason='sandbox unavailable', evidence='')])

    def write_csv(self, path, columns, rows):
        with path.open('w', encoding='utf-8', newline='') as handle:
            writer = csv.DictWriter(handle, fieldnames=columns)
            writer.writeheader()
            writer.writerows(rows)

    def write_findings(self):
        (self.root / 'findings.json').write_text(json.dumps(self.findings), encoding='utf-8')

    def write_coverage(self, rows):
        self.write_csv(self.root / 'coverage.csv', COLUMNS, rows)

    def check(self, status, message=''):
        run = subprocess.run([sys.executable, str(SCRIPT), str(self.root), '--plan', str(self.plan),
                              '--revision', 'r1'], text=True, capture_output=True)
        self.assertEqual(run.returncode, status, run.stdout + run.stderr)
        self.assertIn(message, run.stdout + run.stderr)
        return run.stdout + run.stderr

    def test_blocked_with_reason_is_valid_without_product_access(self):
        before = {p: p.read_bytes() for p in self.root.rglob('*') if p.is_file()}
        self.check(0, 'does not establish audit completeness')
        self.assertEqual(before, {p: p.read_bytes() for p in self.root.rglob('*') if p.is_file()})

    def test_missing_coverage_and_blocked_reason(self):
        self.write_coverage([dict(self.row, flow='other', outcome='blocked', reason='', evidence='')])
        self.check(1, 'requires a reason')
        self.check(1, 'planned combination(s) missing')

    def test_duplicate_ids_dangling_queue_and_duplicate_target(self):
        self.findings += [{'id': 'UX-001', 'revision': 'r1', 'status': 'duplicate',
                           'duplicate_of': 'UX-999'}]
        self.write_findings()
        (self.root / 'fix-queue.md').write_text('Fix UX-999', encoding='utf8')
        self.check(1, 'duplicate id')
        self.check(1, 'duplicate_of')
        self.check(1, 'unknown finding UX-999')

    def test_duplicate_id_first_invalid_duplicate_not_masked_by_second_open(self):
        self.findings = [
            {'id': 'UX-001', 'revision': 'r1', 'status': 'duplicate', 'duplicate_of': 'UX-999'},
            {'id': 'UX-001', 'revision': 'r1', 'status': 'open'},
        ]
        self.write_findings()
        out = self.check(1, 'duplicate id')
        self.assertIn('duplicate_of', out)

    def test_duplicate_id_preserves_first_canonical_for_other_duplicates(self):
        self.findings = [
            {'id': 'UX-001', 'revision': 'r1', 'status': 'open'},
            {'id': 'UX-001', 'revision': 'r1', 'status': 'duplicate', 'duplicate_of': 'UX-001'},
            {'id': 'UX-002', 'revision': 'r1', 'status': 'duplicate', 'duplicate_of': 'UX-001'},
        ]
        self.write_findings()
        out = self.check(1, 'duplicate id UX-001')
        self.assertIn('finding 2 (UX-001): duplicate_of', out)
        self.assertNotIn('UX-002', out)

    def test_invalid_status_is_rejected(self):
        for bad_status in ('in_progress', None):
            self.findings[0]['status'] = bad_status
            self.write_findings()
            self.check(1, 'invalid status')

    def test_blank_coverage_row_reports_row_without_unplanned_count(self):
        blank_row = dict(zip(KEYS, ['', '', '', '', '']), outcome='blocked', reason='blank', evidence='')
        self.write_coverage([
            dict(self.row, outcome='blocked', reason='sandbox unavailable', evidence=''),
            blank_row,
        ])
        out = self.check(1, 'row 3')
        self.assertIn('blank', out)
        self.assertNotIn('unplanned combination(s)', out)

    def test_stale_revision_and_escaping_path(self):
        self.findings[0].update(revision='r0', evidence=['../outside.png'])
        self.write_findings()
        self.check(1, 'revision differs')
        self.check(1, 'stay in package')

    def test_symlink_escape_is_rejected(self):
        outside = Path(self.temp.name) / 'outside.png'
        outside.write_bytes(b'outside')
        link = self.root / 'evidence' / 'link.png'
        try:
            link.symlink_to(outside)
        except OSError:
            self.skipTest('creating symlinks is unavailable')
        self.findings[0]['evidence'] = ['evidence/link.png']
        self.write_findings()
        self.check(1, 'outside package')

    def test_empty_plan_and_finding_without_findings_fail(self):
        self.write_csv(self.plan, KEYS, [])
        self.check(1, 'no combinations')
        self.write_csv(self.plan, KEYS, [self.row])
        self.findings = []
        self.write_findings()
        (self.root / 'fix-queue.md').write_text('No fixes', encoding='utf8')
        self.write_coverage([dict(self.row, outcome='finding', reason='', evidence='')])
        self.check(1, 'finding outcome requires finding_ids')
        self.write_coverage([dict(self.row, outcome='finding', reason='', evidence='', finding_ids='UX-001')])
        self.check(1, 'unknown finding UX-001')
        self.findings = [{'id': 'UX-001', 'revision': 'r1', 'status': 'open', 'evidence': []}]
        self.write_findings()
        self.check(0, 'Inventory checks passed')

    def test_symlink_loop_reports_failure(self):
        link = self.root / 'evidence' / 'loop'
        try:
            link.symlink_to(link)
        except OSError:
            self.skipTest('creating symlinks is unavailable')
        self.findings[0]['evidence'] = ['evidence/loop']
        self.write_findings()
        self.check(1, 'inaccessible')

    def test_invalid_shape_reports_error_not_traceback(self):
        self.findings[0].update(status='duplicate', duplicate_of=[])
        self.write_findings()
        self.check(1, 'duplicate_of')
        (self.root / 'findings.json').write_text('{}', encoding='utf8')
        self.check(2, 'array of objects')


if __name__ == '__main__':
    unittest.main()
