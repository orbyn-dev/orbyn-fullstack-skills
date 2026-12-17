"""Release receipts use the source inventory, never a staged manifest."""
import contextlib
import io
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest

from test_tools import ROOT

sys.path.insert(0, str(ROOT / 'scripts'))
try:
    import check_skill_release as release
    import library_manifest
finally:
    sys.path.pop(0)


class SkillReleaseTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.library = Path(folder.name) / 'library'
        self.stage = Path(folder.name) / 'stage'
        files = {
            'catalog.json': json.dumps({'skills': [{'name': 'one'}, {'name': 'two'}]}),
            'README.md': 'Catalog',
            'one/SKILL.md': '[Guide](references/guide.md) [Demo](examples/demo.md)',
            'one/references/guide.md': '[Shared](../../two/assets/a%20file.txt#section) [Cycle](../SKILL.md)',
            'one/examples/demo.md': 'Example',
            'two/SKILL.md': 'Another skill',
            'two/assets/a file.txt': 'Required',
        }
        for name, text in files.items():
            path = self.library / 'skills' / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding='utf-8')
        library_manifest.save(self.library / library_manifest.MANIFEST, {
            'schema_version': 1, 'repository': library_manifest.REPOSITORY,
            'files': library_manifest.inventory(self.library),
        })
        shutil.copytree(self.library, self.stage)

    def check(self, limit=None):
        with contextlib.redirect_stdout(io.StringIO()):
            return release.check(self.stage, self.library, limit)

    def test_full_counts_and_missing_nested_dependencies(self):
        self.assertEqual(self.check(2), [])
        self.assertEqual(self.check(1), ['one: 2 auxiliary files exceed limit 1'])
        (self.stage / library_manifest.MANIFEST).write_text('{}')
        (self.stage / 'skills/two/assets/a file.txt').unlink()
        (self.stage / 'skills/one/examples/demo.md').unlink()
        failures = self.check()
        self.assertIn('Missing runtime link: skills/one/SKILL.md -> skills/one/references/guide.md'
                      ' -> skills/two/assets/a file.txt', failures)
        self.assertIn('Missing example: skills/one/SKILL.md -> skills/one/examples/demo.md', failures)

    def test_unmanaged_and_changed_bytes(self):
        (self.stage / 'skills/one/.env').write_text('private-fixture')
        (self.stage / 'skills/two/SKILL.md').write_text('changed')
        failures = self.check()
        self.assertIn("Unmanaged release entry: 'skills/one/.env'", failures)
        self.assertIn('Changed runtime link: skills/two/SKILL.md', failures)
        self.assertNotIn('private-fixture', str(failures))

    def test_directory_symlink_cannot_supply_managed_assets(self):
        assets = self.stage / 'skills/two/assets'
        shutil.rmtree(assets)
        try:
            assets.symlink_to(self.library / 'skills/two/assets', target_is_directory=True)
        except OSError as exc:
            self.skipTest(f'Cannot create symlink: {exc}')
        self.assertIn("Symlink in release: 'skills/two/assets'", self.check())
