import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
GUIDE = ROOT / 'skills/language-best-practices/references/shell.md'


@unittest.skipIf(os.name == 'nt' or not shutil.which('sh'), 'POSIX shell fixture')
class ShellOwnershipTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.base = Path(self.temp.name).resolve()
        self.owned = self.base / 'owned workspace'
        self.owned.mkdir()
        (self.owned / 'build').mkdir()
        self.external = self.base / 'external'
        self.external.mkdir()
        self.sentinel = self.external / 'sentinel'
        self.sentinel.write_text('keep', encoding='utf8')
        self.record = self.base / 'record'
        text = GUIDE.read_text(encoding='utf8')
        section = text.split('## Check an owned build location', 1)[1].split('## Worked failure', 1)[0]
        self.script = section.split('```sh\n', 1)[1].split('\n```', 1)[0]

    def invoke(self, root, requested, extra_env=None):
        env = dict(os.environ, trusted_root=str(root), requested_parent=str(requested),
                   record_path=str(self.record))
        if extra_env:
            env.update(extra_env)
        preamble = 'inspect_owned_build() { printf "%s" "$1" > "$record_path"; }\n'
        result = subprocess.run(['sh', '-c', preamble + self.script], cwd=self.base,
                                env=env, text=True, capture_output=True)
        self.assertEqual(self.sentinel.read_text(encoding='utf8'), 'keep')
        return result

    def test_valid_owned_direct_child_is_passed_to_inspector(self):
        result = self.invoke(self.owned, self.owned)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.record.read_text(encoding='utf8'), str(self.owned / 'build'))

    def test_empty_root_current_directory_and_wrong_parent_rejected(self):
        for root, requested in [('', ''), ('/', '/'), ('.', '.'), (self.owned, self.external)]:
            with self.subTest(root=root, requested=requested):
                result = self.invoke(root, requested)
                self.assertNotEqual(result.returncode, 0)
                self.assertFalse(self.record.exists())

    def test_missing_root_and_child_are_rejected(self):
        self.assertNotEqual(self.invoke(self.base / 'missing', self.base / 'missing').returncode, 0)
        (self.owned / 'build').rmdir()
        self.assertNotEqual(self.invoke(self.owned, self.owned).returncode, 0)
        self.assertFalse(self.record.exists())

    def test_symlink_root_intermediate_and_child_are_rejected(self):
        linked_root = self.base / 'linked'
        linked_root.symlink_to(self.owned, target_is_directory=True)
        self.assertNotEqual(self.invoke(linked_root, linked_root).returncode, 0)
        intermediate = self.base / 'alias'
        intermediate.symlink_to(self.base, target_is_directory=True)
        path_through_link = intermediate / self.owned.name
        self.assertNotEqual(self.invoke(path_through_link, path_through_link).returncode, 0)
        (self.owned / 'build').rmdir()
        (self.owned / 'build').symlink_to(self.external, target_is_directory=True)
        self.assertNotEqual(self.invoke(self.owned, self.owned).returncode, 0)
        self.assertFalse(self.record.exists())

    def test_cdpath_does_not_hijack_or_pollute_stdout(self):
        other_parent = self.base / 'other_parent'
        (other_parent / 'build').mkdir(parents=True)
        for cdpath in (f'{other_parent}:.', '.'):
            with self.subTest(cdpath=cdpath):
                self.record.unlink(missing_ok=True)
                result = self.invoke(self.owned, self.owned, extra_env={'CDPATH': cdpath})
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout, '')
                self.assertEqual(self.record.read_text(encoding='utf8'), str(self.owned / 'build'))


if __name__ == '__main__':
    unittest.main()
