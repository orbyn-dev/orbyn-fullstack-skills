"""Behavioral acceptance tests for the GC-03 preferences CLI."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest


ROOT = Path(__file__).resolve().parents[1]
PREFERENCES = ROOT / 'scripts' / 'workspace_preferences.py'
HARNESS = ROOT / 'skills' / 'orbyn-workflow' / 'scripts' / 'harness.py'
RUNTIME = 'pinned-runtime'
FUTURE = 'acceptance-unknown-capability'


def write_preferences(path, choices):
    path.write_text(json.dumps({'schema_version': 1, 'capabilities': choices}), encoding='utf-8')


class PreferencesAcceptanceTests(unittest.TestCase):
    def setUp(self):
        self.fixture = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.first_host = self.fixture / 'host one'
        self.second_host = self.fixture / 'host two'
        self.shared = self.fixture / 'shared.json'
        self.policy = self.fixture / 'repository.json'

    def run_preferences(self, host, command, answers=''):
        return subprocess.run(
            [sys.executable, '-B', str(PREFERENCES), '--host-dir', str(host),
             '--shared', str(self.shared), '--repository', str(self.policy), command],
            input=answers, encoding='utf-8', capture_output=True, cwd=self.fixture, timeout=30,
        )

    def successful(self, host, command, answers=''):
        result = self.run_preferences(host, command, answers)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result.stdout

    def assert_preview(self, host, *, enabled, pending):
        preview = json.loads(self.successful(host, 'preview'))
        self.assertIs(preview['before'][RUNTIME], enabled)
        self.assertIs(preview['after'][RUNTIME], enabled)
        self.assertEqual(RUNTIME in preview['pending'], pending)
        self.assertNotIn(FUTURE, preview['before'])

    def host_snapshot(self):
        return {path.name: (path.stat().st_mtime_ns, path.read_bytes())
                for path in self.first_host.iterdir()}

    def validate_legacy_harness(self, settings):
        result = subprocess.run(
            [sys.executable, '-B', str(HARNESS), 'validate', str(settings)],
            env={**os.environ, 'ORBYN_HARNESS_PRIMARY': '1'}, input='', encoding='utf-8',
            capture_output=True, cwd=self.fixture, timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_decline_persists_per_host_and_restore_applies_current_policy(self):
        legacy = self.fixture / 'harness.json'
        legacy.write_text('{"schema_version":1,"cleanup":{"enabled":false}}\n', encoding='utf-8')
        original_legacy = legacy.read_bytes()
        self.validate_legacy_harness(legacy)
        self.assert_preview(self.first_host, enabled=False, pending=True)
        self.assertFalse(self.first_host.exists())

        write_preferences(self.shared, {RUNTIME: True})
        shared_bytes = self.shared.read_bytes()
        self.first_host.mkdir()
        saved = self.first_host / 'preferences.json'
        write_preferences(saved, {FUTURE: True})
        self.assert_preview(self.first_host, enabled=True, pending=True)
        # Persist the disabled choice only. No capability or runtime is activated.
        self.assertTrue(self.successful(self.first_host, 'setup', 'n\ny\n').rstrip().endswith('saved'))
        self.assert_preview(self.first_host, enabled=False, pending=False)
        self.assert_preview(self.second_host, enabled=True, pending=True)
        self.assertFalse(self.second_host.exists())
        self.assertEqual(json.loads(saved.read_text(encoding='utf-8'))['capabilities'],
                         {RUNTIME: False, FUTURE: True})

        self.policy.write_text('{"schema_version":1,"disable":["pinned-runtime"]}', encoding='utf-8')
        policy_bytes = self.policy.read_bytes()
        saved_files = self.host_snapshot()
        self.assertEqual(self.successful(self.first_host, 'setup').strip(), 'unchanged')
        self.assertEqual(self.host_snapshot(), saved_files)
        self.successful(self.first_host, 'restore')
        self.assert_preview(self.first_host, enabled=False, pending=True)
        self.assertEqual(json.loads(saved.read_text(encoding='utf-8'))['capabilities'], {FUTURE: True})
        self.assertEqual(self.shared.read_bytes(), shared_bytes)
        self.assertEqual(self.policy.read_bytes(), policy_bytes)

        self.policy.write_text('{"schema_version":1,"disable":[]}', encoding='utf-8')
        self.assert_preview(self.first_host, enabled=True, pending=True)
        self.assertEqual(legacy.read_bytes(), original_legacy)
        self.validate_legacy_harness(legacy)

    def test_cancel_after_preview_preserves_existing_preferences_and_backup(self):
        self.first_host.mkdir()
        write_preferences(self.first_host / 'preferences.json', {FUTURE: True})
        write_preferences(self.first_host / 'preferences.backup.json', {FUTURE: False})
        original = self.host_snapshot()
        for answers in ('n\n', 'n\nn\n'):
            with self.subTest(answers=answers):
                output = self.successful(self.first_host, 'setup', answers)
                self.assertIn('"proposed_host_choices"', output)
                self.assertTrue(output.rstrip().endswith('unchanged'))
                self.assertEqual(self.host_snapshot(), original)
                self.assert_preview(self.first_host, enabled=False, pending=True)

    def test_newer_repository_schema_blocks_setup_before_prompt(self):
        self.first_host.mkdir()
        write_preferences(self.first_host / 'preferences.json', {FUTURE: True})
        write_preferences(self.first_host / 'preferences.backup.json', {FUTURE: False})
        self.policy.write_text('{"schema_version":2,"disable":[]}', encoding='utf-8')
        original = self.host_snapshot()

        result = self.run_preferences(self.first_host, 'setup', 'n\ny\n')
        self.assertNotEqual(result.returncode, 0)
        self.assertIn('Incompatible repository preferences', result.stderr)
        self.assertEqual(result.stdout, '')
        self.assertEqual(self.host_snapshot(), original)


if __name__ == '__main__':
    unittest.main()
