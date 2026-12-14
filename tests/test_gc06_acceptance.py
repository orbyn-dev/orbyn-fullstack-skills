"""Exercise GC-06 recovery after losing the build runner before checkpoint publication."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from uuid import uuid4


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

from workspace_build import BuildWorkspace
from workspace_registry import Held, Owner, Process, ProcessState, Registry


INTERRUPTED = 23
ARTIFACT = 'app.bin'
COMPILER = '''from pathlib import Path
import os
import sys

output_variable, store_variable = sys.argv[1:]
payload = Path('source.txt').read_bytes()
store = Path(os.environ[store_variable])
assert (store / 'cached-package').read_bytes() == b'existing shared package'
(Path(os.environ[output_variable]) / 'app.bin').write_bytes(payload)
'''


def abort_build(database, managed, generation, source, adapter, start, arguments):
    runner = Process(os.getpid(), start)
    workspace = BuildWorkspace(Registry(database, managed), generation, source, adapter, runner, clock=lambda: 1)

    def compile_then_exit(command, **kwargs):
        subprocess.run(command, check=True, timeout=20, **kwargs)
        # A hard exit models losing the runner after compilation. Its lease and build marker survive.
        os._exit(INTERRUPTED)

    workspace.build(*json.loads(arguments), execute=compile_then_exit)


def git(path, *args):
    environment = {key: value for key, value in os.environ.items() if not key.upper().startswith('GIT_')}
    environment.update(GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull, GIT_TERMINAL_PROMPT='0')
    return subprocess.check_output(['git', '-C', str(path), *args], env=environment,
                                   encoding='utf-8', timeout=30).strip()


class BuildRecoveryAcceptanceTests(unittest.TestCase):
    def setUp(self):
        self.fixture = Path(self.enterContext(tempfile.TemporaryDirectory(prefix='gc06-'))).resolve()
        self.source = self.fixture / 'feature'
        self.source.mkdir()
        object_format = git(ROOT, 'rev-parse', '--show-object-format')
        git(self.source, 'init', '-q', f'--object-format={object_format}')
        objects = git(ROOT, 'rev-parse', '--path-format=absolute', '--git-path', 'objects')
        (self.source / '.git/objects/info/alternates').write_bytes((objects + '\n').encode('utf-8'))
        git(self.source, 'update-ref', 'HEAD', git(ROOT, 'rev-parse', 'HEAD'))

        self.payload = b'feature build output\n'
        (self.source / 'source.txt').write_bytes(self.payload)
        (self.source / 'fixture_compiler.py').write_text(COMPILER, encoding='utf-8')
        (self.source / 'Cargo.toml').write_text('[workspace]\n', encoding='utf-8')
        (self.source / 'Cargo.lock').write_text('version = 3\n', encoding='utf-8')
        (self.source / 'package.json').write_text('{}\n', encoding='utf-8')
        (self.source / 'package-lock.json').write_text('{}\n', encoding='utf-8')
        git(self.source, 'add', '.')

        self.package_store = self.fixture / 'existing package store'
        self.package_store.mkdir()
        (self.package_store / 'cached-package').write_bytes(b'existing shared package')
        self.managed = self.fixture / 'managed'
        self.managed.mkdir()
        self.database = self.fixture / 'registry.sqlite'
        self.registry = Registry(self.database, self.managed)
        self.registry.initialize()
        self.process = Process(os.getpid(), 'acceptance-recovery')

    def register(self, name, adapter):
        path = self.managed / name
        path.mkdir()
        return path, self.registry.register(path, Owner('batch', 'feature', 'acceptance-agent', adapter))

    def interrupt(self, generation, adapter, arguments):
        start = uuid4().hex
        entry = 'import sys; from test_gc06_acceptance import abort_build; abort_build(*sys.argv[1:])'
        with subprocess.Popen(
            [sys.executable, '-EB', '-c', entry, str(self.database), str(self.managed), generation,
             str(self.source), adapter, start, json.dumps(arguments)],
            cwd=Path(__file__).resolve().parent, stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding='utf-8',
        ) as runner:
            try:
                _, errors = runner.communicate(timeout=45)
            except subprocess.TimeoutExpired:
                runner.kill()
                runner.communicate()
                raise
            self.assertEqual(runner.returncode, INTERRUPTED, errors)
            return Process(runner.pid, start)

    @staticmethod
    def snapshot(directory):
        return {path.name: (path.stat().st_mtime_ns, path.read_bytes()) if path.is_file() else 'directory'
                for path in directory.iterdir() if path.name != '.git'}

    def check_recovery(self, adapter, output_variable, store_variable):
        prior_output, generation = self.register('interrupted', adapter)
        arguments = ('fixture compiler', [sys.executable, '-B', 'fixture_compiler.py', output_variable, store_variable],
                     {store_variable: str(self.package_store)}, [ARTIFACT])
        original_source = self.snapshot(self.source)
        original_store = self.snapshot(self.package_store)
        initial = BuildWorkspace(self.registry, generation, self.source, adapter, self.process)
        self.assertEqual(initial.build(*arguments), 'cold')
        with initial.resume(*arguments) as directory:
            self.assertEqual((directory / ARTIFACT).read_bytes(), self.payload)

        exited = self.interrupt(generation, adapter, arguments)
        self.assertEqual((prior_output / ARTIFACT).read_bytes(), self.payload)
        interrupted_files = self.snapshot(prior_output)
        reopened_registry = Registry(self.database, self.managed)
        reopened = BuildWorkspace(reopened_registry, generation, self.source, adapter, self.process)
        with self.assertRaisesRegex(Held, 'Conflicting resource lease'), reopened.resume(*arguments):
            self.fail('An unreconciled writer must block pickup')
        removed = reopened_registry.reconcile(2, lambda process: (
            ProcessState.GONE if process == exited else ProcessState.UNKNOWN))
        self.assertEqual(removed, 1)
        with self.assertRaisesRegex(Held, 'incompatible'), reopened.resume(*arguments):
            self.fail('An interrupted build must stay held even when artifact bytes match')
        with self.assertRaisesRegex(Held, 'fresh output generation'):
            reopened.build(*arguments)

        fresh_output, fresh_generation = self.register('recovered', adapter)
        recovered = BuildWorkspace(reopened_registry, fresh_generation, self.source, adapter, self.process)
        self.assertEqual(recovered.build(*arguments), 'cold')
        with recovered.resume(*arguments) as directory:
            self.assertEqual(directory, fresh_output)
            self.assertEqual((directory / ARTIFACT).read_bytes(), self.payload)
        self.assertEqual(self.snapshot(prior_output), interrupted_files)
        self.assertEqual(self.snapshot(self.source), original_source)
        self.assertEqual(self.snapshot(self.package_store), original_store)

    def test_rust_requires_a_fresh_generation_after_interruption(self):
        self.check_recovery('rust', 'CARGO_TARGET_DIR', 'CARGO_HOME')

    def test_node_requires_a_fresh_generation_after_interruption(self):
        self.check_recovery('node', 'ORBYN_BUILD_OUTPUT', 'npm_config_cache')


if __name__ == '__main__':
    unittest.main()
