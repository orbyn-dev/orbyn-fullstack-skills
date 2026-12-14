import json
from pathlib import Path
import os
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))

from workspace_import import Inventory, merge_observations
from workspace_registry import Held
from workspace_runtime import RuntimeRefused, read_json


class ImportTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.source = self.root / 'selected'
        self.project = self.source / 'feature'
        self.project.mkdir(parents=True)
        (self.project / '.git').write_text('gitdir: fixture', encoding='utf-8')
        self.output = self.project / 'dist'
        self.output.mkdir()
        (self.output / 'build.bin').write_text('build', encoding='utf-8')
        self.evidence = self.source / 'output'
        self.evidence.mkdir()
        self.checkpoint = self.root / 'checkpoint.json'
        self.catalog = self.root / 'catalog.json'

    def cli(self, *args, checkpoint=None):
        script = Path(__file__).resolve().parents[1] / 'scripts' / 'workspace_import.py'
        return subprocess.run(
            [sys.executable, '-B', str(script), '--root', str(self.source), '--checkpoint',
             str(checkpoint or self.checkpoint), *args],
            text=True, capture_output=True, timeout=30,
        )

    def test_cli_resumes_a_scan_and_requires_explicit_path_selection(self):
        first = self.cli('scan', '--visits', '1')
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertFalse(json.loads(first.stdout)['complete'])
        final = self.cli('scan', '--visits', '20')
        self.assertEqual(final.returncode, 0, final.stderr)
        self.assertTrue(json.loads(final.stdout)['complete'])
        result = self.cli('import', '--catalog', str(self.catalog))
        self.assertEqual(result.returncode, 2)
        self.assertIn('--approve', result.stderr)
        self.assertFalse(self.catalog.exists())

    def test_resume_small_budget_preserves_source_and_evidence(self):
        inventory = Inventory.begin([self.source])
        self.assertFalse(inventory.scan(1))
        inventory.checkpoint(self.checkpoint)
        with self.assertRaisesRegex(Held, 'selected roots'):
            Inventory.resume(self.checkpoint, [self.project])
        resumed = Inventory.resume(self.checkpoint, [self.source])
        self.assertTrue(resumed.scan(20))
        self.assertEqual(resumed.groups(), {'build-output': [str(self.output)], 'source': [str(self.project)],
                                            'evidence': [str(self.evidence)]})
        self.assertEqual(resumed.import_reviewed(self.catalog, []), 0)
        self.assertFalse(self.catalog.exists())
        self.assertEqual((self.output / 'build.bin').read_text(encoding='utf-8'), 'build')
        self.assertTrue(self.evidence.exists())

    def test_resumed_scan_holds_a_replaced_pending_directory(self):
        inventory = Inventory.begin([self.source])
        self.assertFalse(inventory.scan(1))
        inventory.checkpoint(self.checkpoint)
        self.project.rename(self.source / 'original')
        self.project.mkdir()
        (self.project / 'target').mkdir()
        resumed = Inventory.resume(self.checkpoint, [self.source])
        self.assertTrue(resumed.scan(20))
        self.assertIn('changed', resumed.faults[str(self.project)])
        self.assertNotIn(str(self.project / 'target'), resumed.findings)

    def test_resumed_scan_holds_when_the_selected_root_is_replaced(self):
        inventory = Inventory.begin([self.source])
        inventory.scan(1)
        inventory.checkpoint(self.checkpoint)
        self.source.rename(self.root / 'original-source')
        self.project.mkdir(parents=True)
        resumed = Inventory.resume(self.checkpoint, [self.source])
        self.assertTrue(resumed.scan(20))
        self.assertTrue(any('root identity changed' in fault for fault in resumed.faults.values()))
        self.assertEqual(resumed.findings, {})

    def test_checkpoint_rejects_out_of_scope_faults_and_old_unbound_paths(self):
        inventory = Inventory.begin([self.source])
        inventory.checkpoint(self.checkpoint)
        checkpoint = read_json(self.checkpoint)
        checkpoint['faults'][str(self.root / 'outside')] = 'fixture'
        self.checkpoint.write_text(json.dumps(checkpoint), encoding='utf-8')
        with self.assertRaisesRegex(Held, 'outside selected roots'):
            Inventory.resume(self.checkpoint, [self.source])
        checkpoint['schema_version'] = 1
        self.checkpoint.write_text(json.dumps(checkpoint), encoding='utf-8')
        with self.assertRaisesRegex(Held, 'rescan'):
            Inventory.resume(self.checkpoint, [self.source])

    def test_cli_refuses_a_checkpoint_inside_selected_sources_before_scanning(self):
        checkpoint = self.source / 'checkpoint.json'
        result = self.cli('scan', '--visits', '1', checkpoint=checkpoint)
        self.assertEqual(result.returncode, 1)
        self.assertIn('outside every selected source root', result.stderr)
        self.assertFalse(checkpoint.exists())
        self.assertFalse((self.source / '.cleanup.lock').exists())

    def test_denied_directory_and_entry_limit_are_reported(self):
        denied = self.source / 'denied'
        denied.mkdir()
        scan = os.scandir

        def restricted(path):
            if path == denied:
                raise PermissionError('synthetic access denied')
            return scan(path)

        with patch('workspace_import.os.scandir', side_effect=restricted):
            inventory = Inventory.begin([self.source])
            self.assertTrue(inventory.scan(20))
        self.assertIn('synthetic access denied', inventory.faults[str(denied)])
        bounded = Inventory.begin([self.source])
        self.assertTrue(bounded.scan(1, max_entries=1))
        self.assertIn('entry limit', bounded.faults[str(self.source)])

    def test_links_and_junction_attributes_are_reported(self):
        # The reparse test runs on hosts without privileges to create links.
        linked = self.source / 'link'
        linked.mkdir()
        lstat = Path.lstat

        def reparse(path):
            if path == linked:
                return type('Link', (), {'st_mode': 0o040000, 'st_file_attributes': 0x400})()
            return lstat(path)

        with patch.object(Path, 'lstat', reparse):
            inventory = Inventory.begin([self.source])
            self.assertTrue(inventory.scan(20))
        self.assertIn('reparse point', inventory.faults[str(linked)])
        self.assertNotIn(str(linked), inventory.findings)

    def assert_unvisited_link(self, alias, outside):
        inventory = Inventory.begin([self.source])
        self.assertTrue(inventory.scan(20))
        self.assertIn(str(alias), inventory.faults)
        self.assertNotIn(str(alias / 'target'), inventory.findings)
        self.assertTrue((outside / 'target').is_dir())

    def test_scan_does_not_follow_a_directory_symlink(self):
        outside = self.root / 'outside'
        (outside / 'target').mkdir(parents=True)
        alias = self.source / 'linked'
        try:
            alias.symlink_to(outside, target_is_directory=True)
        except OSError as error:
            if getattr(error, 'winerror', None) == 1314:
                self.skipTest('Windows account cannot create symlinks')
            raise
        self.assert_unvisited_link(alias, outside)

    @unittest.skipUnless(os.name == 'nt', 'Windows junction fixture')
    def test_scan_does_not_follow_a_directory_junction(self):
        outside = self.root / 'outside'
        (outside / 'target').mkdir(parents=True)
        alias = self.source / 'junction'
        result = subprocess.run(['cmd.exe', '/d', '/c', 'mklink', '/J', str(alias), str(outside)],
                                text=True, capture_output=True, timeout=30)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assert_unvisited_link(alias, outside)

    def test_replaced_path_fails_read_only_review(self):
        inventory = Inventory.begin([self.source])
        self.assertTrue(inventory.scan(20))
        self.output.rename(self.project / 'original')
        self.output.mkdir()
        with self.assertRaisesRegex(Held, 'identity changed'):
            inventory.reviewed_observation(str(self.output))
        self.assertFalse(self.catalog.exists())

    def test_changed_category_fails_read_only_review(self):
        inventory = Inventory.begin([self.source])
        self.assertTrue(inventory.scan(20))
        (self.output / '.git').write_text('gitdir: fixture', encoding='utf-8')
        with self.assertRaisesRegex(Held, 'category changed'):
            inventory.reviewed_observation(str(self.output))

    def test_catalog_merge_is_partial_idempotent_and_report_only(self):
        inventory = Inventory.begin([self.source])
        self.assertTrue(inventory.scan(20))
        output = str(self.output)
        selected = {output: inventory.reviewed_observation(output)}
        empty = {'schema_version': 1, 'observations': {}}
        catalog, inserted = merge_observations(empty, selected)
        self.assertEqual(inserted, 1)
        self.assertEqual(catalog['observations'], selected)
        self.assertEqual(selected[output]['disposition'], 'report-only')
        self.assertEqual(merge_observations(catalog, selected), (catalog, 0))
        with self.assertRaisesRegex(Held, 'differs'):
            merge_observations(catalog, {output: {**selected[output], 'identity': 'changed'}})
        with self.assertRaisesRegex(Held, 'report-only'):
            merge_observations(empty, {output: {**selected[output], 'disposition': 'managed'}})
        self.assertEqual(empty['observations'], {})
        self.assertEqual(catalog['observations'], selected)
        self.assertFalse(self.catalog.exists())

    def test_import_rejects_duplicate_key_catalog_without_modifying_disk(self):
        inventory = Inventory.begin([self.source])
        self.assertTrue(inventory.scan(20))
        inventory.checkpoint(self.checkpoint)
        output = str(self.output)
        selected = json.dumps({output: inventory.reviewed_observation(output)})
        ambiguous = f'{{"schema_version": 1, "observations": {selected}, "observations": {{}}}}'
        self.catalog.write_text(ambiguous, encoding='utf-8')
        with self.assertRaisesRegex(RuntimeRefused, 'Duplicate JSON key'):
            inventory.import_reviewed(self.catalog, [output])
        self.assertEqual(self.catalog.read_text(encoding='utf-8'), ambiguous)

        result = self.cli('import', '--catalog', str(self.catalog), '--approve', output)
        self.assertEqual(result.returncode, 1)
        self.assertIn('Duplicate JSON key', result.stderr)
        self.assertEqual(self.catalog.read_text(encoding='utf-8'), ambiguous)


if __name__ == '__main__':
    unittest.main()
