"""Verify the report-only legacy catalog handoff to managed build resume."""

import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

from workspace_build import BuildWorkspace
from workspace_import import Inventory, merge_observations
from workspace_legacy_build import register_imported_output, resume_imported_build
from workspace_registry import Held, Owner, Process, Registry
from workspace_runtime import atomic_json


def git(path, *args):
    env = {key: value for key, value in os.environ.items() if not key.upper().startswith('GIT_')}
    env.update(GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull)
    return subprocess.check_output(['git', '-C', str(path), *args], env=env, encoding='utf-8', timeout=30).strip()


class LegacyBuildTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory(prefix='gc-legacy-build-'))).resolve()
        self.source = self.root / 'legacy' / 'feature'
        self.source.mkdir(parents=True)
        object_format = git(ROOT, 'rev-parse', '--show-object-format')
        git(self.source, 'init', '-q', f'--object-format={object_format}')
        objects = git(ROOT, 'rev-parse', '--path-format=absolute', '--git-path', 'objects')
        (self.source / '.git/objects/info/alternates').write_bytes((objects + '\n').encode('utf-8'))
        git(self.source, 'update-ref', 'HEAD', git(ROOT, 'rev-parse', 'HEAD'))
        for name, contents in (('Cargo.lock', 'version = 3\n'), ('Cargo.toml', '[workspace]\n'),
                               ('package-lock.json', '{}'), ('package.json', '{}'), ('feature.txt', 'legacy source')):
            (self.source / name).write_text(contents, encoding='utf-8')
        git(self.source, 'add', '.')

        self.legacy_outputs = self.root / 'legacy outputs'
        self.legacy_build = self.legacy_outputs / 'dist'
        self.legacy_build.mkdir(parents=True)
        (self.legacy_build / 'old.bin').write_bytes(b'legacy artifact')
        self.evidence = self.legacy_outputs / 'output'
        self.evidence.mkdir()
        self.sentinel = self.evidence / 'keep.txt'
        self.sentinel.write_bytes(b'legacy source')
        self.empty_outputs = {}
        for adapter in ('rust', 'node'):
            path = self.legacy_outputs / adapter / 'dist'
            path.mkdir(parents=True)
            self.empty_outputs[adapter] = path
        inventory = Inventory.begin([self.source, self.legacy_outputs])
        self.assertTrue(inventory.scan(20))
        legacy_paths = (self.source, self.legacy_build, self.evidence, *self.empty_outputs.values())
        observed = {str(path): inventory.reviewed_observation(str(path)) for path in legacy_paths}
        catalog, _ = merge_observations({'schema_version': 1, 'observations': {}}, observed)
        self.catalog = self.root / 'catalog-fixture.json'
        atomic_json(self.catalog, catalog)

        self.managed = self.root / 'managed'
        self.managed.mkdir()
        self.registry = Registry(self.root / 'registry.sqlite', self.managed)
        self.registry.initialize()
        self.process = Process(os.getpid(), 'fixture-process')

    def workspace(self, adapter, label=None):
        output = self.managed / (label or adapter)
        output.mkdir()
        generation = register_imported_output(
            self.catalog, self.registry, self.source, output, Owner('batch', 'feature', 'fixture', adapter))
        return BuildWorkspace(self.registry, generation, self.source, adapter, self.process)

    @staticmethod
    def arguments(adapter):
        variable = {'rust': 'CARGO_TARGET_DIR', 'node': 'ORBYN_BUILD_OUTPUT'}[adapter]
        command = [sys.executable, '-B', '-c',
                   'from pathlib import Path; import os, sys; '
                   'Path(os.environ[sys.argv[1]], "app.bin").write_bytes(Path("feature.txt").read_bytes())',
                   variable]
        return 'fixture toolchain', command, {}, ['app.bin']

    def test_catalog_source_resumes_each_adapter_under_an_existing_managed_lease(self):
        original_catalog = self.catalog.read_bytes()
        for adapter in ('rust', 'node'):
            with self.subTest(adapter=adapter):
                workspace = self.workspace(adapter)
                arguments = self.arguments(adapter)
                self.assertEqual(workspace.build(*arguments), 'cold')
                with resume_imported_build(self.catalog, workspace, *arguments) as output:
                    self.assertEqual(output, self.managed / adapter)
                    self.assertEqual((output / 'app.bin').read_bytes(), b'legacy source')
                    with self.assertRaisesRegex(Held, 'Conflicting resource lease'):
                        self.registry.acquire(workspace.generation, 'write', self.process, 2)
                self.registry.release(self.registry.acquire(workspace.generation, 'write', self.process, 3))
        self.assertEqual(self.catalog.read_bytes(), original_catalog)
        self.assertEqual((self.legacy_build / 'old.bin').read_bytes(), b'legacy artifact')
        self.assertEqual((self.source / 'feature.txt').read_bytes(), b'legacy source')

    def test_replacement_at_the_catalog_source_path_is_held(self):
        workspace = self.workspace('rust')
        arguments = self.arguments('rust')
        workspace.build(*arguments)
        original = self.root / 'original feature'
        self.source.rename(original)
        shutil.copytree(original, self.source)
        with self.assertRaisesRegex(Held, 'Imported source identity changed'), \
             resume_imported_build(self.catalog, workspace, *arguments):
            self.fail('A replacement worktree must require a new catalog observation')

    def test_catalog_observation_cannot_supply_a_missing_managed_build(self):
        workspace = self.workspace('node')
        with self.assertRaisesRegex(Held, 'Build output is missing'), \
             resume_imported_build(self.catalog, workspace, *self.arguments('node')):
            self.fail('A report-only artifact cannot replace a missing managed build')
        self.assertEqual(list((self.managed / 'node').iterdir()), [])
        self.assertEqual((self.legacy_build / 'old.bin').read_bytes(), b'legacy artifact')

    def test_independent_registry_entry_does_not_make_legacy_catalog_output_resumable(self):
        registry = Registry(self.root / 'registry.sqlite', self.legacy_outputs)
        generation = registry.register(self.legacy_build, Owner('batch', 'feature', 'fixture', 'node'))
        workspace = BuildWorkspace(registry, generation, self.source, 'node', self.process)
        with self.assertRaisesRegex(Held, 'overlaps a report-only legacy observation'), \
             resume_imported_build(self.catalog, workspace, *self.arguments('node')):
            self.fail('Catalogued legacy output cannot substitute for a managed build checkpoint')
        self.assertEqual({path.name for path in self.legacy_build.iterdir()}, {'old.bin'})
        self.assertEqual((self.legacy_build / 'old.bin').read_bytes(), b'legacy artifact')

    def test_empty_report_only_outputs_are_held_at_registration_and_before_build(self):
        old_generations = {}
        for adapter, path in self.empty_outputs.items():
            # Models resource rows written before the catalog policy was enrolled.
            prior = Registry(self.registry.database, path.parent)
            old_generations[adapter] = prior.register(path, Owner('batch', 'feature', 'fixture', adapter))

        for adapter, path in self.empty_outputs.items():
            with self.subTest(adapter=adapter):
                owner = Owner('batch', 'feature', 'fixture', adapter)
                registry = Registry(self.registry.database, path.parent)
                with self.assertRaisesRegex(Held, 'overlaps a report-only'):
                    register_imported_output(self.catalog, registry, self.source, path, owner)
                # Reopen without passing the catalog. Registration and builds still see the policy.
                registry = Registry(self.registry.database, path.parent)
                with self.assertRaisesRegex(Held, 'overlaps a report-only'):
                    registry.register(path, owner)
                workspace = BuildWorkspace(registry, old_generations[adapter], self.source, adapter, self.process)
                execute = Mock()
                with self.assertRaisesRegex(Held, 'overlaps a report-only'):
                    workspace.build(*self.arguments(adapter), execute=execute)
                execute.assert_not_called()
                self.assertEqual(list(path.iterdir()), [])
        self.assertEqual(self.sentinel.read_bytes(), b'legacy source')

    def test_catalogue_overlap_does_not_create_a_generation(self):
        registry = Registry(self.registry.database, self.legacy_build.parent)
        with self.assertRaisesRegex(Held, 'overlaps a report-only'):
            register_imported_output(self.catalog, registry, self.source, self.legacy_build,
                                     Owner('batch', 'feature', 'fixture', 'node'))
        with registry.connection() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM resource').fetchone()[0], 0)
        self.assertEqual((self.legacy_build / 'old.bin').read_bytes(), b'legacy artifact')

    def test_artifact_and_nested_intermediate_hardlinks_hold_pickup_and_warm_build(self):
        for adapter in ('rust', 'node'):
            for relative in ('app.bin', 'incremental/shared.bin'):
                with self.subTest(adapter=adapter, relative=relative):
                    arguments = self.arguments(adapter)
                    workspace = self.workspace(adapter, f'{adapter}-{Path(relative).stem}')
                    self.assertEqual(workspace.build(*arguments), 'cold')
                    with resume_imported_build(self.catalog, workspace, *arguments) as output:
                        path = output / relative
                    if path.is_file():
                        path.unlink()
                    path.parent.mkdir(exist_ok=True)
                    os.link(self.sentinel, path)
                    checkpoint = output / '.orbyn-build.json'
                    original = checkpoint.read_bytes()
                    with self.assertRaisesRegex(Held, 'shared'), \
                         resume_imported_build(self.catalog, workspace, *arguments):
                        self.fail('A file shared with legacy evidence must hold pickup')
                    execute = Mock()
                    with self.assertRaisesRegex(Held, 'shared'):
                        workspace.build(*arguments, execute=execute)
                    execute.assert_not_called()
                    self.assertEqual(checkpoint.read_bytes(), original)
                    self.assertTrue(path.samefile(self.sentinel))
                    self.assertEqual(self.sentinel.read_bytes(), b'legacy source')


if __name__ == '__main__':
    unittest.main()
