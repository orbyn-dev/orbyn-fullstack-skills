"""Incident timeline validator checks: UTC offsets, lifecycle order, durations, comms gaps and postmortem scaffold."""
from contextlib import redirect_stderr, redirect_stdout
import importlib.util
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


def load_timeline():
    path = ROOT / 'skills/orbyn-ci-design/scripts/timeline.py'
    spec = importlib.util.spec_from_file_location('ci_timeline', path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


timeline = load_timeline()


def write_jsonl(path: Path, records: list[dict]) -> Path:
    path.write_text('\n'.join(json.dumps(r) for r in records) + '\n', encoding='utf-8')
    return path


def run_cli(args: list[str]) -> tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = timeline.main(args)
    return code, out.getvalue(), err.getvalue()


CLOSED_INCIDENT = [
    {'ts': '2026-12-09T05:00:00+02:00', 'kind': 'impact_start', 'text': 'Checkout 5xx spike begins'},
    {'ts': '2026-12-09T03:05:00Z', 'kind': 'detected', 'text': 'Alert paged on-call', 'who': 'alert'},
    {'ts': '2026-12-09T03:10:00+00:00', 'kind': 'declared', 'text': 'Sev-2 declared', 'who': 'on-call'},
    {'ts': '2026-12-09T03:30:00Z', 'kind': 'comms', 'text': 'Status page updated', 'who': 'comms'},
    {'ts': '2026-12-09T03:45:00Z', 'kind': 'mitigated', 'text': 'Traffic shifted off bad pool', 'who': 'on-call'},
    {'ts': '2026-12-09T03:55:00Z', 'kind': 'resolved', 'text': 'Error rate returned to baseline', 'who': 'on-call'},
]


class IncidentTimelineTests(unittest.TestCase):
    def test_valid_closed_log_computes_utc_durations_and_writes_out(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = write_jsonl(Path(tmp)/'events.jsonl', CLOSED_INCIDENT)
            out_file = Path(tmp)/'report.json'
            code, stdout, stderr = run_cli([str(log), '--phase', 'closed', '--cadence', '30', '--json', '--out', str(out_file)])
            self.assertEqual((code, stderr), (0, ''))
            payload = json.loads(stdout)
            self.assertTrue(payload['valid'])
            self.assertEqual(payload['events'][0]['ts'], '2026-12-09T03:00:00Z')
            self.assertEqual(payload['durations'], {
                'time_to_detect_s': 300,
                'time_to_declare_s': 300,
                'time_to_mitigate_s': 2700,
                'time_to_resolve_s': 3300,
            })
            self.assertEqual(payload['comms_gaps'], [])
            self.assertEqual(out_file.read_text(encoding='utf-8'), stdout)

    def test_naive_timestamp_without_utc_offset_is_rejected(self):
        records = [
            {'ts': '2026-12-09T03:00:00', 'kind': 'declared', 'text': 'Missing timezone offset'},
        ]
        with tempfile.TemporaryDirectory() as tmp:
            log = write_jsonl(Path(tmp)/'naive.jsonl', records)
            code, _, stderr = run_cli([str(log)])
            self.assertEqual(code, 1)
            self.assertIn('UTC offset', stderr)

    def test_out_of_order_lifecycle_is_rejected(self):
        cases = [
            ('detected before impact_start', [
                {'ts': '2026-12-09T03:10:00Z', 'kind': 'impact_start', 'text': 'Impact started'},
                {'ts': '2026-12-09T03:05:00Z', 'kind': 'detected', 'text': 'Detected early'},
                {'ts': '2026-12-09T03:15:00Z', 'kind': 'declared', 'text': 'Declared'},
            ], "'detected' is earlier than 'impact_start'"),
            ('mitigated after resolved', [
                {'ts': '2026-12-09T03:00:00Z', 'kind': 'declared', 'text': 'Declared'},
                {'ts': '2026-12-09T03:20:00Z', 'kind': 'resolved', 'text': 'Resolved'},
                {'ts': '2026-12-09T03:25:00Z', 'kind': 'mitigated', 'text': 'Mitigated late'},
            ], "'mitigated' is later than 'resolved'"),
        ]
        with tempfile.TemporaryDirectory() as tmp:
            for label, records, expected in cases:
                with self.subTest(label=label):
                    log = write_jsonl(Path(tmp)/f"{label.replace(' ', '_')}.jsonl", records)
                    code, _, stderr = run_cli([str(log)])
                    self.assertEqual(code, 1)
                    self.assertIn(expected, stderr)

    def test_comms_gap_exceeding_cadence_is_flagged(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = write_jsonl(Path(tmp)/'gaps.jsonl', CLOSED_INCIDENT)
            code, stdout, _ = run_cli([str(log), '--phase', 'closed', '--cadence', '15', '--json'])
            self.assertEqual(code, 0)
            gaps = json.loads(stdout)['comms_gaps']
            self.assertEqual(gaps, [
                {'from': '2026-12-09T03:10:00Z', 'to': '2026-12-09T03:30:00Z', 'minutes': 20.0},
                {'from': '2026-12-09T03:30:00Z', 'to': '2026-12-09T03:55:00Z', 'minutes': 25.0},
            ])

    def test_postmortem_scaffold_and_out_oserror_handling(self):
        with tempfile.TemporaryDirectory() as tmp:
            log = write_jsonl(Path(tmp)/'events.jsonl', CLOSED_INCIDENT)
            code, stdout, stderr = run_cli([str(log), '--phase', 'closed', '--postmortem'])
            self.assertEqual((code, stderr), (0, ''))
            for snippet in (
                '# Postmortem: <incident title>',
                'Blameless:',
                '- Impact start: 2026-12-09T03:00:00Z',
                '- Resolved: 2026-12-09T03:55:00Z',
                '| Time to detect (impact start to detected) | 0:05:00 |',
                '| Time to resolve (impact start to resolved) | 0:55:00 |',
                '## Contributing factors',
                '## Action items',
            ):
                self.assertIn(snippet, stdout)
            missing_dir_out = Path(tmp)/'no-such-dir'/'out.md'
            err_code, _, err_text = run_cli([str(log), '--out', str(missing_dir_out)])
            self.assertEqual(err_code, 2)
            self.assertIn('could not write', err_text)


if __name__ == '__main__':
    unittest.main()
