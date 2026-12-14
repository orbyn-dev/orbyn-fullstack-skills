import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))

import workspace_preferences as preferences


RUNTIME = 'pinned-runtime'


class PreferenceTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.shared = self.root / 'shared.json'
        self.repository = self.root / 'constraints.json'
        self.prefs = preferences.Preferences(self.root / 'host', self.shared, self.repository)

    def save_json(self, path, value):
        path.write_text(json.dumps(value), encoding='utf-8')

    def setup_choices(self, *answers):
        return self.prefs.setup(Mock(side_effect=answers), Mock())

    def test_no_response_does_not_write_or_accept(self):
        for answers in ((EOFError(),), (None,), ('skip',), ('y', EOFError()), ('y', None), ('y', 'n')):
            self.assertEqual(self.setup_choices(*answers), 'unchanged')
            self.assertFalse(self.prefs.host_dir.exists())

    def test_cli_preview_is_json_and_setup_eof_stays_read_only(self):
        command = [sys.executable, '-B', preferences.__file__, '--host-dir', str(self.prefs.host_dir)]
        host = self.prefs.host_dir
        plan = subprocess.check_output([*command, 'preview'], text=True, timeout=30)
        self.assertEqual(json.loads(plan)['before'], {RUNTIME: False})
        result = subprocess.run([*command, 'setup'], input='', text=True, capture_output=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(result.stdout.strip().endswith('unchanged'))
        self.assertFalse(host.exists())

    def test_decline_once_normal_update_and_new_capability(self):
        self.assertEqual(self.setup_choices('n', 'y'), 'saved')
        self.assertEqual(self.prefs.preview()['before'], {RUNTIME: False})
        prompt = Mock(side_effect=AssertionError('already configured'))
        self.assertEqual(self.prefs.setup(prompt, Mock()), 'unchanged')
        with patch.dict(preferences.CAPABILITIES, {'future-fixture': 'A newer release adds this'}):
            self.assertEqual(self.prefs.preview()['pending'], ['future-fixture'])
            self.assertEqual(self.setup_choices('y', 'y'), 'saved')
            self.assertEqual(self.prefs.preview()['before'], {RUNTIME: False, 'future-fixture': True})
            self.prefs.restore()
            self.assertEqual(self.prefs.preview()['pending'], ['future-fixture'])

    def test_precedence_and_legacy_file_remains_readable(self):
        legacy = self.root / 'harness.json'
        legacy.write_text('{"schema_version":1,"cleanup":{"enabled":false}}\n', encoding='utf-8')
        original = legacy.read_bytes()
        self.save_json(self.shared, {'schema_version': 1, 'capabilities': {RUNTIME: False}})
        self.assertEqual(self.setup_choices('y', 'y'), 'saved')
        self.assertEqual(self.prefs.preview()['after'], {RUNTIME: True})
        self.save_json(self.repository, {'schema_version': 1, 'disable': [RUNTIME]})
        self.assertEqual(self.prefs.preview()['after'], {RUNTIME: False})
        self.prefs.restore()
        self.assertEqual(self.prefs.preview()['pending'], [RUNTIME])
        self.assertEqual(legacy.read_bytes(), original)

    def test_incompatible_files_stop_setup_without_writes(self):
        for value in (None, {'schema_version': 2, 'capabilities': {}},
                      {'schema_version': 1, 'capabilities': {RUNTIME: 'yes'}}):
            self.save_json(self.shared, value)
            with self.assertRaisesRegex(ValueError, 'preferences|capabilities'):
                self.setup_choices('y', 'y')
            self.assertFalse(self.prefs.host_dir.exists())

    def test_duplicate_keys_are_incompatible(self):
        self.shared.write_text(
            '{"schema_version":1,"capabilities":{"pinned-runtime":false,"pinned-runtime":true}}',
            encoding='utf-8',
        )
        with self.assertRaisesRegex(ValueError, 'duplicate'):
            self.prefs.preview()

    def test_old_runtime_retains_new_choices_in_the_same_schema(self):
        self.prefs.host_dir.mkdir()
        future = {'future-fixture': False}
        self.save_json(self.prefs.host, {'schema_version': 1, 'capabilities': future})
        self.save_json(self.shared, {'schema_version': 1, 'capabilities': {RUNTIME: True, **future}})
        self.save_json(self.repository, {'schema_version': 1, 'disable': ['future-fixture']})
        self.assertEqual(self.prefs.preview()['before'], {RUNTIME: True})
        self.assertEqual(self.setup_choices('n', 'y'), 'saved')
        self.assertEqual(json.loads(self.prefs.host.read_text(encoding='utf-8'))['capabilities'],
                         {RUNTIME: False, **future})
        self.prefs.restore()
        self.assertEqual(json.loads(self.prefs.host.read_text(encoding='utf-8'))['capabilities'], future)

    def test_save_refuses_new_choices_for_unknown_capabilities(self):
        invalid = {'unknown': True}
        with self.assertRaisesRegex(ValueError, 'capabilities'):
            self.prefs.save(self.prefs.preview(invalid), invalid)
        self.assertFalse(self.prefs.host_dir.exists())

    def test_host_file_cannot_alias_shared_preferences(self):
        self.prefs.host_dir.mkdir()
        self.save_json(self.shared, {'schema_version': 1, 'capabilities': {}})
        try:
            self.prefs.host.hardlink_to(self.shared)
        except OSError as error:
            self.skipTest(f'Hard links unavailable: {error}')
        with self.assertRaisesRegex(ValueError, 'separate'):
            self.prefs.preview()

    def test_concurrent_confirmation_uses_fresh_preview(self):
        def prompt(message):
            if message.startswith('Save'):
                self.save_json(self.repository, {'schema_version': 1, 'disable': [RUNTIME]})
            return 'y'

        with self.assertRaisesRegex(ValueError, 'changed during setup'):
            self.prefs.setup(prompt, Mock())
        self.assertFalse(self.prefs.host.exists())

    def test_restriction_cannot_mask_a_shared_edit_during_confirmation(self):
        self.save_json(self.repository, {'schema_version': 1, 'disable': [RUNTIME]})

        def prompt(message):
            if message.startswith('Save'):
                self.save_json(self.shared, {'schema_version': 1, 'capabilities': {RUNTIME: True}})
            return 'n' if not message.startswith('Save') else 'y'

        with self.assertRaisesRegex(ValueError, 'changed during setup'):
            self.prefs.setup(prompt, Mock())
        self.assertFalse(self.prefs.host.exists())

    def test_failed_host_write_preserves_previous_restore_point(self):
        self.prefs.host_dir.mkdir()
        self.save_json(self.prefs.host, {'schema_version': 1, 'capabilities': {'future-fixture': True}})
        self.save_json(self.prefs.backup, {'schema_version': 1, 'capabilities': {}})
        previous_backup = self.prefs.backup.read_bytes()
        replace = os.replace

        def fail_host(source, target):
            if target == self.prefs.host:
                raise OSError('host write failed')
            return replace(source, target)

        with patch('os.replace', side_effect=fail_host):
            with self.assertRaisesRegex(ValueError, 'host write failed'):
                self.setup_choices('n', 'y')
        self.assertEqual(self.prefs.backup.read_bytes(), previous_backup)
        restarted = preferences.Preferences(self.prefs.host_dir, self.shared, self.repository)
        restarted.restore()
        self.assertEqual(json.loads(restarted.host.read_text(encoding='utf-8'))['capabilities'], {})

    def test_restore_recovers_save_interrupted_after_host_write(self):
        self.prefs.host_dir.mkdir()
        self.save_json(self.prefs.host, {'schema_version': 1, 'capabilities': {'future-fixture': True}})
        self.save_json(self.prefs.backup, {'schema_version': 1, 'capabilities': {}})
        replace = os.replace

        def fail_backup(source, target):
            if target == self.prefs.backup:
                raise OSError('backup write failed')
            return replace(source, target)

        with patch('os.replace', side_effect=fail_backup):
            with self.assertRaisesRegex(ValueError, 'backup write failed'):
                self.setup_choices('n', 'y')
        restarted = preferences.Preferences(self.prefs.host_dir, self.shared, self.repository)
        self.assertEqual(restarted.preview()['pending'], [])
        restarted.restore()
        self.assertEqual(json.loads(restarted.host.read_text(encoding='utf-8'))['capabilities'],
                         {'future-fixture': True})
        restarted.restore()
        self.assertEqual(json.loads(restarted.host.read_text(encoding='utf-8'))['capabilities'],
                         {'future-fixture': True})

    def test_restore_holds_an_interrupted_save_after_an_independent_edit(self):
        self.prefs.host_dir.mkdir()
        self.save_json(self.prefs.pending, {'schema_version': 1, 'before': {}, 'after': {RUNTIME: False}})
        self.save_json(self.prefs.host, {'schema_version': 1, 'capabilities': {RUNTIME: True}})
        present = self.prefs.host.read_bytes()
        with self.assertRaisesRegex(ValueError, 'differ from both states'):
            self.prefs.restore()
        self.assertEqual(self.prefs.host.read_bytes(), present)
        self.assertTrue(self.prefs.pending.is_file())
        self.assertFalse(self.prefs.backup.exists())

    def test_restore_recovers_interrupted_revision_without_losing_future_choices(self):
        self.prefs.host_dir.mkdir()
        original = {RUNTIME: True, 'future-fixture': True}
        self.save_json(self.prefs.host, {'schema_version': 1, 'capabilities': original})
        replace = os.replace

        def fail_backup(source, target):
            if target == self.prefs.backup:
                raise OSError('revision backup failed')
            return replace(source, target)

        with patch('os.replace', side_effect=fail_backup):
            with self.assertRaisesRegex(ValueError, 'revision backup failed'):
                self.prefs.setup(Mock(side_effect=['n', 'y']), Mock(), revise=RUNTIME)
        restarted = preferences.Preferences(self.prefs.host_dir, self.shared, self.repository)
        self.assertFalse(restarted.preview()['before'][RUNTIME])
        self.assertTrue(restarted.pending.is_file())
        restarted.restore()
        self.assertFalse(restarted.pending.exists())
        self.assertEqual(json.loads(restarted.host.read_text(encoding='utf-8'))['capabilities'], original)


if __name__ == '__main__':
    unittest.main()
