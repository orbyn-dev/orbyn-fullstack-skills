"""Read-only integration of shadow evidence and build budget reporting."""

from datetime import UTC, datetime, timedelta
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


SCRIPTS = Path(__file__).resolve().parents[1] / 'scripts'
sys.path.insert(0, str(SCRIPTS))

from workspace_budget import BuildBudget
from workspace_pilot_summary import summarize
from workspace_registry import Owner, Registry
from workspace_shadow import Evidence, Observation, Pilot


NOW = datetime(2026, 1, 8, tzinfo=UTC)


class PilotSummaryTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory(prefix='gc-review-'))).resolve()
        managed = self.root / 'managed'
        artifact = managed / 'build'
        artifact.mkdir(parents=True)
        (artifact / 'fixture.txt').write_text('keep fixture data', encoding='utf-8')
        self.registry = Registry(self.root / 'registry.sqlite', managed)
        self.registry.initialize()
        self.generation = self.registry.register(artifact, Owner('batch', 'feature', 'fixture', 'build'))
        self.budget = BuildBudget(self.registry, free_bytes=lambda _: 90)
        self.budget.initialize()
        self.assertEqual(self.budget.admit('fixture-build', self.generation, 20, 10), 'reserved')

    def test_summary_keeps_the_gate_report_and_preserves_host_specific_pressure(self):
        pilot = Pilot('fixture-revision', ('observed-fixture', 'simulated-fixture', 'missing-fixture'))
        # In-memory input records model provenance. They are neither pilot evidence nor owner decisions.
        for days_ago in range(7, -1, -1):
            at = NOW - timedelta(days=days_ago)
            pilot.record('observed-fixture', Observation(at, Evidence.OBSERVED, 1, 2, 3, 1))
            pilot.record('simulated-fixture', Observation(at, Evidence.SIMULATED, 1, 2, 3, 1))
        pressure = self.budget.pressure(self.generation)
        unknown_free = BuildBudget(self.registry, free_bytes=lambda _: None).pressure(self.generation)
        summary = summarize(pilot, NOW, {'observed-fixture': [unknown_free], 'simulated-fixture': [pressure]})

        self.assertEqual(summary['shadow_report'], pilot.report(NOW))
        self.assertTrue(summary['shadow_report']['hosts']['observed-fixture']['ready'])
        self.assertFalse(summary['shadow_report']['hosts']['simulated-fixture']['ready'])
        self.assertFalse(summary['shadow_report']['hosts']['missing-fixture']['ready'])
        self.assertEqual(summary['budget_pressure'], {
            'observed-fixture': [unknown_free], 'simulated-fixture': [pressure], 'missing-fixture': [],
        })
        self.assertIsNone(summary['budget_pressure']['observed-fixture'][0]['physical_free_bytes'])
        self.assertEqual(summary['budget_pressure']['simulated-fixture'][0]['unwritten_reserved_bytes'], 20)

    def test_refuses_unscoped_duplicate_or_inconsistent_pressure(self):
        pilot = Pilot('fixture-revision', ('fixture',))
        pressure = self.budget.pressure(self.generation)
        for data, reason in (
            ({'outside': [pressure]}, 'selected pilot hosts'),
            ({'fixture': [pressure, pressure]}, 'Duplicate volume'),
            ({'fixture': [{**pressure, 'unreserved_bytes': 90}]}, 'inconsistent free space'),
            ({'fixture': [{**pressure, 'physical_free_bytes': True}]}, 'invalid byte or count'),
        ):
            with self.subTest(reason=reason), self.assertRaisesRegex(ValueError, reason):
                summarize(pilot, NOW, data)

    def test_cli_reads_checkpoint_and_pressure_without_writing_files(self):
        checkpoint = self.root / 'pilot.json'
        pressure_file = self.root / 'pressure.json'
        pilot = Pilot('fixture-revision', ('fixture',))
        pilot.record('fixture', Observation(NOW, Evidence.SIMULATED, 1, 2, 3, 1))
        pilot.save(checkpoint)
        pressure = self.budget.pressure(self.generation)
        pressure_file.write_text(json.dumps({'fixture': [pressure]}), encoding='utf-8')

        def snapshot():
            return {path.relative_to(self.root): (path.stat().st_mtime_ns, path.read_bytes())
                    for path in self.root.rglob('*') if path.is_file()}

        before = snapshot()
        result = subprocess.run(
            [sys.executable, '-B', str(SCRIPTS / 'workspace_pilot_summary.py'), '--checkpoint', str(checkpoint),
             '--revision', 'fixture-revision', '--host', 'fixture', '--budget-pressure', str(pressure_file)],
            cwd=self.root, capture_output=True, encoding='utf-8', timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        summary = json.loads(result.stdout)
        self.assertEqual(summary['budget_pressure'], {'fixture': [pressure]})
        self.assertFalse(summary['shadow_report']['hosts']['fixture']['ready'])
        self.assertEqual(snapshot(), before)


if __name__ == '__main__':
    unittest.main()
