import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))

from workspace_build import BuildWorkspace, OUTPUT_VARIABLE
from workspace_registry import Held, Owner, Process, Registry


class BuildTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(tempfile.TemporaryDirectory())).resolve()
        self.source = self.root / 'feature'
        self.source.mkdir()
        self.git('init', '-q')
        for name, contents in (('Cargo.lock', 'one\n'), ('Cargo.toml', '[workspace]\n'),
                               ('package-lock.json', '{}'), ('package.json', '{}'), ('source.txt', 'first')):
            (self.source / name).write_text(contents, encoding='utf-8')
        library = Path(__file__).resolve().parents[1]
        head = self.git_at(library, 'rev-parse', 'HEAD').strip()
        objects = self.git_at(library, 'rev-parse', '--path-format=absolute', '--git-path', 'objects').strip()
        (self.source / '.git/objects/info/alternates').write_bytes((objects + '\n').encode('utf-8'))
        self.git('update-ref', 'HEAD', head)
        self.git('add', '.')
        self.output = self.root / 'builds'
        self.output.mkdir()
        self.registry = Registry(self.root / 'registry.sqlite', self.output)
        self.registry.initialize()
        self.arguments = ('test toolchain', ['compile', '--release'], {}, ['app.bin'])
        self.process = Process(os.getpid(), 'test process instance')

    def git(self, *args):
        return self.git_at(self.source, *args)

    @staticmethod
    def git_at(path, *args):
        env = {key: value for key, value in os.environ.items() if not key.upper().startswith('GIT_')}
        env.update(GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull)
        return subprocess.check_output(['git', '-C', str(path), *args], env=env, encoding='utf-8', timeout=30)

    def build_workspace(self, adapter):
        path = self.output / adapter
        path.mkdir()
        generation = self.registry.register(path, Owner('batch', 'feature', 'agent', adapter))
        return BuildWorkspace(self.registry, generation, self.source, adapter, self.process)

    def executor(self, adapter):
        def execute(command, *, cwd, env):
            self.assertEqual(cwd, self.source)
            self.assertEqual(command, self.arguments[1])
            output = Path(env[OUTPUT_VARIABLE[adapter]])
            self.assertEqual(output, self.output / adapter)
            (output / 'app.bin').write_text((cwd / 'source.txt').read_text(encoding='utf-8'), encoding='utf-8')
        return execute

    def test_warm_edit_require_rebuild_then_resume_for_both_adapters(self):
        for adapter in ('rust', 'node'):
            with self.subTest(adapter=adapter):
                (self.source / 'source.txt').write_text('first', encoding='utf-8')
                builder = self.build_workspace(adapter)
                self.assertEqual(builder.build(*self.arguments, execute=self.executor(adapter)), 'cold')
                with builder.resume(*self.arguments) as output:
                    self.assertEqual((output / 'app.bin').read_text(encoding='utf-8'), 'first')
                (self.source / 'source.txt').write_text('dirty edit', encoding='utf-8')
                with self.assertRaisesRegex(Held, 'incompatible'), builder.resume(*self.arguments):
                    self.fail('An edited source must rebuild')
                self.assertEqual(builder.build(*self.arguments, execute=self.executor(adapter)), 'warm')
                with builder.resume(*self.arguments) as output:
                    self.assertEqual((output / 'app.bin').read_text(encoding='utf-8'), 'dirty edit')

    def test_internal_hardlinks_are_reusable_and_an_external_name_holds_both_adapters(self):
        for adapter in ('rust', 'node'):
            with self.subTest(adapter=adapter):
                builder = self.build_workspace(adapter)
                output = self.output / adapter
                artifact = output / 'app.bin'
                cache = output / 'incremental' / 'cache.bin'
                artifact_alias = output / 'linked-app.bin'
                cache_alias = output / 'linked-cache.bin'
                evidence = self.root / f'{adapter}-evidence.bin'

                def execute(args, *, cwd, env):
                    self.executor(adapter)(args, cwd=cwd, env=env)
                    if not artifact_alias.exists():
                        cache.parent.mkdir()
                        cache.write_bytes(b'preserved intermediate')
                        os.link(artifact, artifact_alias)
                        os.link(cache, cache_alias)

                self.assertEqual(builder.build(*self.arguments, execute=execute), 'cold')
                self.assertEqual(builder.build(*self.arguments, execute=execute), 'warm')
                with builder.resume(*self.arguments) as resumed:
                    self.assertTrue((resumed / artifact.name).samefile(artifact_alias))
                    self.assertTrue(cache.samefile(cache_alias))
                os.link(cache, evidence)
                checkpoint = (output / '.orbyn-build.json').read_bytes()
                with self.assertRaisesRegex(Held, 'shared file'), builder.resume(*self.arguments):
                    self.fail('Pickup must hold when an intermediate has an external name')
                with self.assertRaisesRegex(Held, 'shared file'):
                    builder.build(*self.arguments, execute=lambda *a, **kw: self.fail('Must hold before launch'))
                self.assertEqual(evidence.read_bytes(), b'preserved intermediate')
                self.assertEqual((output / '.orbyn-build.json').read_bytes(), checkpoint)

    def test_links_added_during_checkpoint_validation_hold_before_effects(self):
        for adapter, operation in (('rust', 'build'), ('node', 'resume')):
            with self.subTest(operation=operation):
                builder = self.build_workspace(adapter)
                builder.build(*self.arguments, execute=self.executor(adapter))
                output = self.output / adapter
                intermediate = output / 'cache.bin'
                intermediate.write_bytes(b'untouched')
                evidence = self.root / f'{adapter}-external.bin'
                original_checkpoint = builder.checkpoint

                def checkpoint(path):
                    os.link(intermediate, evidence)
                    return original_checkpoint(path)

                with patch.object(builder, 'checkpoint', side_effect=checkpoint):
                    with self.assertRaisesRegex(Held, 'changed since its link check'):
                        if operation == 'build':
                            builder.build(*self.arguments,
                                          execute=lambda *a, **kw: self.fail('Must hold before launch'))
                        else:
                            with builder.resume(*self.arguments):
                                self.fail('Must hold before yielding output')
                self.assertEqual(evidence.read_bytes(), b'untouched')
                self.assertIn('artifacts', original_checkpoint(output))

    def test_missing_output_changed_toolchain_and_changed_lockfile(self):
        builder = self.build_workspace('node')
        builder.build(*self.arguments, execute=self.executor('node'))
        with self.assertRaisesRegex(Held, 'incompatible'), builder.resume('new Node version', *self.arguments[1:]):
            self.fail('A changed toolchain must rebuild')
        (self.source / 'package-lock.json').write_text('{"changed":true}', encoding='utf-8')
        with self.assertRaisesRegex(Held, 'fresh output generation'):
            builder.build(*self.arguments, execute=self.executor('node'))
        (self.output / 'node/app.bin').unlink()
        with self.assertRaisesRegex(Held, 'missing'), builder.resume(*self.arguments):
            self.fail('Missing output must rebuild')

    def test_competing_writer_and_changed_source_mid_build(self):
        builder = self.build_workspace('rust')
        def execute(command, *, cwd, env):
            with self.assertRaisesRegex(Held, 'Conflicting'):
                builder.build(*self.arguments, execute=self.executor('rust'))
            self.executor('rust')(command, cwd=cwd, env=env)
            (cwd / 'source.txt').write_text('edited during build', encoding='utf-8')
        with self.assertRaisesRegex(Held, 'changed during execution'):
            builder.build(*self.arguments, execute=execute)
        with self.assertRaisesRegex(Held, 'incompatible'), builder.resume(*self.arguments):
            self.fail('A build affected by edits must not publish outputs')

    def test_same_revision_and_bytes_in_another_worktree_cannot_share_checkpoint(self):
        builder = self.build_workspace('rust')
        builder.build(*self.arguments, execute=self.executor('rust'))
        other_source = self.root / 'other-feature'
        shutil.copytree(self.source, other_source)
        other = BuildWorkspace(self.registry, builder.generation, other_source, 'rust', self.process)
        with self.assertRaisesRegex(Held, 'incompatible'), other.resume(*self.arguments):
            self.fail('A matching copy can use different absolute paths at runtime')
        with self.assertRaisesRegex(Held, 'fresh output generation'):
            other.build(*self.arguments, execute=lambda *a, **kw: self.fail('Must hold before launch'))

    def test_warm_build_holds_changed_artifact_and_manifest(self):
        builder = self.build_workspace('node')
        builder.build(*self.arguments, execute=self.executor('node'))
        def blocked(*args, **kwargs):
            self.fail('Must hold before launch')

        artifact = self.output / 'node/app.bin'
        artifact.write_text('corrupt', encoding='utf-8')
        with self.assertRaisesRegex(Held, 'fresh output generation'):
            builder.build(*self.arguments, execute=blocked)
        artifact.write_text('first', encoding='utf-8')
        with self.assertRaisesRegex(Held, 'fresh output generation'):
            builder.build(*self.arguments[:3], ['other.bin'], execute=blocked)

    def test_duplicate_case_output_override_cannot_escape_generation(self):
        builder = self.build_workspace('rust')
        toolchain, command, _, files = self.arguments
        override = str(self.root / 'elsewhere')
        variables = {'CARGO_TARGET_DIR': override, 'cargo_target_dir': override}

        def execute(args, *, cwd, env):
            output_variables = [name for name in env if name.upper() == 'CARGO_TARGET_DIR']
            self.assertEqual(output_variables, ['CARGO_TARGET_DIR'])
            self.assertEqual(Path(env['CARGO_TARGET_DIR']), self.output / 'rust')
            self.executor('rust')(args, cwd=cwd, env=env)

        builder.build(toolchain, command, variables, files, execute=execute)
        with builder.resume(*self.arguments):
            pass

    def test_invalid_artifact_name_holds_before_launch_or_checkpoint_write(self):
        builder = self.build_workspace('node')
        with self.assertRaisesRegex(ValueError, 'output-relative'):
            builder.build(*self.arguments[:3], ['../outside'],
                          execute=lambda *a, **kw: self.fail('Must validate artifact paths first'))
        self.assertEqual(list((self.output / 'node').iterdir()), [])

    def test_environment_changes_invalidate_resume_and_are_kept_out_of_checkpoint(self):
        builder = self.build_workspace('node')
        with patch.dict(os.environ, {'NODE_OPTIONS': '--stack-trace-limit=20', 'NPM_CONFIG_STORE_DIR': 'local-store'}):
            builder.build(*self.arguments, execute=self.executor('node'))
            with builder.resume(*self.arguments):
                pass
            with patch.dict(os.environ, {'NODE_OPTIONS': '--stack-trace-limit=50'}):
                with self.assertRaisesRegex(Held, 'incompatible'), builder.resume(*self.arguments):
                    self.fail('Build environment changed')
        checkpoint = (self.output / 'node/.orbyn-build.json').read_text(encoding='utf-8')
        self.assertNotIn('local-store', checkpoint)

    def test_nonzero_child_exit_leaves_output_unusable_and_releases_writer(self):
        builder = self.build_workspace('node')
        toolchain = 'fixture Python'
        command = [sys.executable, '-c', 'import os, pathlib, sys; '
                   'pathlib.Path(os.environ["ORBYN_BUILD_OUTPUT"], "app.bin").write_bytes(b"partial"); sys.exit(8)']
        with self.assertRaises(subprocess.CalledProcessError) as error:
            builder.build(toolchain, command, {}, ['app.bin'], execute=subprocess.run)
        self.assertEqual(error.exception.returncode, 8)
        with self.assertRaisesRegex(Held, 'incompatible'), builder.resume(toolchain, command, {}, ['app.bin']):
            self.fail('A failed process must never publish resumable output')

    def test_reader_lease_excludes_writer_until_context_exits(self):
        builder = self.build_workspace('rust')
        builder.build(*self.arguments, execute=self.executor('rust'))
        with builder.resume(*self.arguments):
            with self.assertRaisesRegex(Held, 'Conflicting'):
                builder.build(*self.arguments, execute=self.executor('rust'))
        self.assertEqual(builder.build(*self.arguments, execute=self.executor('rust')), 'warm')


if __name__ == '__main__':
    unittest.main()
