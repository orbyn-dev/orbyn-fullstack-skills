#!/usr/bin/env python3
"""Install and run workspace helpers from side-by-side, task-pinned revisions."""
import argparse
from contextlib import contextmanager
import hashlib
import importlib.util
import json
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import re
import stat
import subprocess
import sys
import tempfile
import zipfile


LIBRARY = Path(__file__).resolve().parents[1]
HELPERS = {
    'harness': 'skills/orbyn-workflow/scripts/harness.py',
    'workspace': 'skills/orbyn-setup/scripts/workspace.py',
    'retirement': 'skills/orbyn-worktree/scripts/worktree_retire.py',
}
OPTIONAL_HELPERS = {
    'preferences': 'scripts/workspace_preferences.py',
    'legacy-import': 'scripts/workspace_import.py',
}
RUNTIME_MODULE = re.compile(r'scripts/workspace_[a-z_]+\.py')
RUNTIME_PATHS = (
    'skills/orbyn-workflow/scripts',
    'skills/orbyn-workflow/references/harness-defaults.json',
    'skills/orbyn-setup/scripts',
    'skills/orbyn-worktree/scripts',
    'skills/reflect/scripts',
)
COMMIT = re.compile(r'[0-9a-f]{40}|[0-9a-f]{64}')
TASK = re.compile(r'[a-zA-Z0-9][a-zA-Z0-9_-]{0,127}')
STORE_ENV = 'ORBYN_RUNTIME_STORE'
TASK_ENV = 'ORBYN_RUNTIME_TASK'
REVISION_ENV = 'ORBYN_RUNTIME_REVISION'
UNSPECIFIED = object()


class RuntimeRefused(ValueError):
    """The store could not safely perform the requested transition."""


def reject_link(path, info):
    if stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & 0x400:
        raise RuntimeRefused(f'Link or reparse point in runtime path: {path}')


def checked_path(path, *, missing=False):
    if not path.is_absolute() or '..' in path.parts:
        raise RuntimeRefused(f'Expected an absolute runtime path without parent traversal: {path}')
    for part in (*reversed(path.parents), path):
        try:
            info = part.lstat()
        except FileNotFoundError:
            if missing:
                return path
            raise
        reject_link(part, info)
    return path


def atomic_json(path, value):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False, mode='w', encoding='utf-8') as handle:
        temporary = Path(handle.name)
        try:
            json.dump(value, handle, sort_keys=True)
            handle.flush()
            os.fsync(handle.fileno())
        except BaseException:
            handle.close()
            temporary.unlink()
            raise
    try:
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def read_json(path):
    def unique_object(pairs):
        fields = {}
        for key, value in pairs:
            if key in fields:
                raise RuntimeRefused(f'Duplicate JSON key {key!r} in {path}')
            fields[key] = value
        return fields

    checked_path(path)
    if not stat.S_ISREG(path.lstat().st_mode):
        raise RuntimeRefused(f'Expected a regular file: {path}')
    return json.loads(path.read_text(encoding='utf-8'), object_pairs_hook=unique_object)


def inventory(root):
    """Verify a release using regular files only, including its helper dependencies."""
    files = {}
    pending = [checked_path(root)]
    while pending:
        directory = pending.pop()
        for path in directory.iterdir():
            info = path.lstat()
            reject_link(path, info)
            if stat.S_ISDIR(info.st_mode):
                pending.append(path)
            elif stat.S_ISREG(info.st_mode):
                with path.open('rb') as handle:
                    files[path.relative_to(root).as_posix()] = hashlib.file_digest(handle, 'sha256').hexdigest()
            else:
                raise RuntimeRefused(f'Unexpected runtime file: {path}')
    return files


def unpack(source, revision, staging):
    env = {key: value for key, value in os.environ.items() if not key.upper().startswith('GIT_')}
    env.update(GIT_NO_REPLACE_OBJECTS='1', GIT_NO_LAZY_FETCH='1', GIT_TERMINAL_PROMPT='0')
    git = ['git', '-C', str(source)]
    result = subprocess.run([*git, 'rev-parse', '--verify', '--end-of-options', f'{revision}^{{commit}}'],
                            env=env, capture_output=True, text=True, timeout=30)
    if result.returncode or result.stdout.strip() != revision:
        raise RuntimeRefused('Expected an exact Git commit ID available in the source checkout')
    listed = subprocess.check_output([*git, 'ls-tree', '-r', '-z', '--name-only', revision, '--', 'scripts'],
                                     env=env, timeout=30)
    modules = [os.fsdecode(path) for path in listed.split(b'\0') if RUNTIME_MODULE.fullmatch(os.fsdecode(path))]
    archive = staging / 'runtime.zip'
    subprocess.run([*git, 'archive', '--format=zip', f'--output={archive}', revision,
                    '--', *RUNTIME_PATHS, *modules], env=env, check=True, timeout=120)
    target = staging / 'files'
    target.mkdir()
    with zipfile.ZipFile(archive) as bundle:
        for entry in bundle.infolist():
            path = PurePosixPath(entry.filename)
            mode = stat.S_IFMT(entry.external_attr >> 16)
            allowed = path.parts and (path.parts[0] == 'skills'
                                      or path.as_posix() == 'scripts' or path.as_posix() in modules)
            if (path.is_absolute() or not allowed
                    or any(part == '..' or ':' in part or '\\' in part
                           or part.endswith(('.', ' ')) or PureWindowsPath(part).is_reserved()
                           for part in path.parts)
                    or mode not in (0, stat.S_IFREG, stat.S_IFDIR)):
                raise RuntimeRefused(f'Unsupported archive entry: {entry.filename}')
            destination = target.joinpath(*path.parts)
            if entry.is_dir():
                destination.mkdir(parents=True, exist_ok=True)
            else:
                destination.parent.mkdir(parents=True, exist_ok=True)
                with bundle.open(entry) as data, destination.open('xb') as handle:
                    while block := data.read(64 * 1024):
                        handle.write(block)
    return target


def probe(root):
    scripts = [*HELPERS.values(), *(path for path in OPTIONAL_HELPERS.values() if (root / path).is_file())]
    for script in scripts:
        subprocess.run([sys.executable, '-EsB', str(root / script), '--help'], cwd=root,
                       env=dict(os.environ, ORBYN_HARNESS_PRIMARY='1', PYTHONDONTWRITEBYTECODE='1'),
                       check=True, capture_output=True, timeout=30)


def add_preference_arguments(parser):
    parser.add_argument('--host-dir', type=Path, help='Local host preferences directory')
    parser.add_argument('--shared', type=Path, help='Optional shared owner preferences JSON')
    parser.add_argument('--repository', type=Path, help='Optional repository restrictions JSON')


def absolute_preference_arguments(values):
    return tuple(part for flag, path in (('--host-dir', values.host_dir), ('--shared', values.shared),
                                         ('--repository', values.repository))
                 if path is not None for part in (flag, str(path.absolute())))


def normalize_preference_arguments(arguments):
    """Resolve scheduler configuration while still in the caller's directory."""
    if not arguments:
        return ()
    parser = argparse.ArgumentParser(add_help=False, exit_on_error=False)
    add_preference_arguments(parser)
    try:
        values, rest = parser.parse_known_args(arguments)
    except argparse.ArgumentError as error:
        raise RuntimeRefused('Invalid runtime preference arguments') from error
    if rest or values.host_dir is None:
        raise RuntimeRefused('Runtime preference arguments require --host-dir and recognized path options')
    return absolute_preference_arguments(values)


def preview_runtime_preferences(root, arguments):
    """Read the selected release's effective runtime opt-in and settings digest."""
    script = root / OPTIONAL_HELPERS['preferences']
    if not script.is_file():
        return None
    try:
        result = subprocess.run(
            [sys.executable, '-EsB', str(script), *arguments, 'preview'],
            cwd=root, timeout=30, capture_output=True, encoding='utf-8',
        )
        if result.returncode:
            return None
        report = json.loads(result.stdout)
        enabled = report['before']['pinned-runtime']
        digest = report['settings_digest']
    except (KeyError, TypeError, ValueError):
        return None
    if type(enabled) is bool and isinstance(digest, str) and re.fullmatch(r'[0-9a-f]{64}', digest):
        return enabled, digest
    return None


def worktree_helper():
    spec = importlib.util.spec_from_file_location(
        '_runtime_lock', LIBRARY / HELPERS['retirement'])
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@contextmanager
def store_lock(root):
    # Reuse the library's cross-platform file lock with a store-private lock path.
    module = worktree_helper()
    try:
        with module.locked(root):
            try:
                yield
            except OSError as error:
                raise RuntimeRefused(f'Runtime state I/O failed: {error}') from error
    except module.Refused as error:
        raise RuntimeRefused(f'Runtime store lock: {error}') from error


class RuntimeStore:
    def __init__(self, root):
        self.root = Path(os.path.abspath(root))
        self.state_path = self.root / 'state.json'
        self.releases = self.root / 'releases'

    def state(self):
        try:
            state = read_json(self.state_path)
        except FileNotFoundError:
            return {'schema': 1, 'active': None, 'fallback': None, 'tasks': {}}
        if (not isinstance(state, dict) or set(state) != {'schema', 'active', 'fallback', 'tasks'}
                or type(state['schema']) is not int or state['schema'] != 1
                or not isinstance(state.get('tasks'), dict)
                or any(not isinstance(key, str) or not TASK.fullmatch(key) or not self.valid_revision(value)
                       for key, value in state['tasks'].items())
                or any(state.get(key) is not None and not self.valid_revision(state[key])
                       for key in ('active', 'fallback'))):
            raise RuntimeRefused('Invalid runtime state')
        return state

    @staticmethod
    def valid_revision(revision):
        return isinstance(revision, str) and COMMIT.fullmatch(revision) is not None

    def verify(self, revision):
        if not self.valid_revision(revision):
            raise RuntimeRefused('Expected a full Git commit ID')
        try:
            release = checked_path(self.releases / revision)
            root = checked_path(release / 'files')
            expected = read_json(release / 'manifest.json')
            files = inventory(root)
        except (OSError, UnicodeError, json.JSONDecodeError) as error:
            raise RuntimeRefused(f'Runtime integrity check failed: {revision}: {error}') from error
        if (expected != {'revision': revision, 'files': files}
                or not all(script in files for script in HELPERS.values())):
            raise RuntimeRefused(f'Runtime integrity check failed: {revision}')
        return root

    def verified_root(self, revision):
        if revision is None:
            return None
        try:
            return self.verify(revision)
        except RuntimeRefused:
            return None

    def install(self, source, revision):
        """Export, verify and atomically publish a release without activating it."""
        if not self.valid_revision(revision):
            raise RuntimeRefused('Expected a full Git commit ID')
        source = Path(source).resolve(strict=True)
        if source.is_relative_to(self.root):
            raise RuntimeRefused('Select a source checkout outside the runtime store')
        checked_path(self.releases, missing=True)
        self.releases.mkdir(parents=True, exist_ok=True)
        destination = self.releases / revision
        if os.path.lexists(destination):
            self.verify(revision)
            return
        with tempfile.TemporaryDirectory(prefix='.stage-', dir=self.root) as temporary:
            staging = Path(temporary)
            root = unpack(source, revision, staging)
            files = inventory(root)
            if not all(script in files for script in HELPERS.values()):
                raise RuntimeRefused('Revision is missing required workspace helpers')
            probe(root)
            if inventory(root) != files:
                raise RuntimeRefused('Staged runtime files changed during the helper probe')
            (staging / 'runtime.zip').unlink()
            atomic_json(staging / 'manifest.json', {'revision': revision, 'files': files})
            with store_lock(self.root):
                if os.path.lexists(destination):
                    self.verify(revision)
                else:
                    staging.rename(destination)

    def activate(self, revision, *, expected_active=UNSPECIFIED, expected_fallback=UNSPECIFIED):
        """Switch only new task pins. Failed probes leave the prior state intact."""
        probe(self.verify(revision))
        with store_lock(checked_path(self.root)):
            state = self.state()
            self.verify(revision)
            if revision != state['active']:
                if expected_active is not UNSPECIFIED and expected_active != state['active']:
                    raise RuntimeRefused('Active runtime changed during rollout')
                if expected_fallback is not UNSPECIFIED and expected_fallback != state['fallback']:
                    raise RuntimeRefused('Fallback runtime changed during rollout')
                previous = next((candidate for candidate in (state['active'], state['fallback'])
                                 if candidate != revision and self.verified_root(candidate)), None)
                state['fallback'], state['active'] = previous, revision
                atomic_json(self.state_path, state)

    def rollback(self):
        with store_lock(checked_path(self.root)):
            state = self.state()
            previous = state['fallback']
            if previous is None:
                raise RuntimeRefused('No fallback revision is configured')
            probe(self.verify(previous))
            self.verify(previous)
            state['active'], state['fallback'] = previous, None
            atomic_json(self.state_path, state)

    def restore_active(self, previous, *, candidate, legacy, previous_fallback=UNSPECIFIED):
        """Restore the verified pre-rollout runtime, including legacy-only first installs."""
        probe(self.verify(previous) if previous else Path(legacy))
        with store_lock(checked_path(self.root)):
            state = self.state()
            if previous is not None:
                self.verify(previous)
            if state['active'] == previous:
                return
            if state['active'] != candidate:
                raise RuntimeRefused('Active runtime changed during rollback')
            if previous_fallback is UNSPECIFIED:
                # Old receipts cannot recover an earlier default overwritten by activation.
                remaining = state['fallback']
                previous_fallback = remaining if remaining not in (previous, candidate) else None
            if previous_fallback == previous or not self.verified_root(previous_fallback):
                previous_fallback = None
            state['active'], state['fallback'] = previous, previous_fallback
            atomic_json(self.state_path, state)

    def pin(self, task, *, expected=None, preferences_args=None):
        if not TASK.fullmatch(task):
            raise RuntimeRefused('Invalid runtime task ID')
        with store_lock(checked_path(self.root)):
            state = self.state()
            if expected is not None and state['tasks'].get(task) != expected:
                raise RuntimeRefused('The inherited task pin was released or changed')
            if task in state['tasks']:
                return self.verify(state['tasks'][task])
            for revision in (state['active'], state['fallback']):
                root = self.verified_root(revision)
                if root is None:
                    continue
                if preferences_args is not None:
                    preview = preview_runtime_preferences(root, preferences_args)
                    if preview is None:
                        raise RuntimeRefused('Incompatible runtime preferences for the selected revision')
                    enabled, _ = preview
                    if not enabled:
                        raise RuntimeRefused('Pinned runtime is disabled in owner preferences')
                state['tasks'][task] = revision
                atomic_json(self.state_path, state)
                return root
            raise RuntimeRefused('No valid active or fallback runtime')

    def release(self, task):
        with store_lock(checked_path(self.root)):
            state = self.state()
            if task in state['tasks']:
                del state['tasks'][task]
                atomic_json(self.state_path, state)

    def run(self, task, helper, args, *, expected=None, preferences_args=None):
        relative = (HELPERS | OPTIONAL_HELPERS).get(helper)
        if relative is None:
            raise RuntimeRefused(f'Unknown workspace helper: {helper}')
        parent_task = os.environ.get(TASK_ENV)
        parent_revision = os.environ.get(REVISION_ENV)
        if parent_task is not None or parent_revision is not None:
            parent_store = Path(os.environ.get(STORE_ENV, ''))
            if (task != parent_task or self.root != parent_store or not self.valid_revision(parent_revision)
                    or expected not in (None, parent_revision)):
                raise RuntimeRefused('A child must inherit the parent runtime store, task and revision')
            expected = parent_revision
        root = self.pin(task, expected=expected, preferences_args=preferences_args)
        # Descendants that invoke the launcher inherit the original store and task.
        env = dict(os.environ, ORBYN_HARNESS_PRIMARY='1', PYTHONDONTWRITEBYTECODE='1',
                   **{STORE_ENV: str(self.root), TASK_ENV: task, REVISION_ENV: root.parent.name})
        script = root / relative
        if not script.is_file():
            raise RuntimeRefused(f'Pinned revision does not provide {helper}')
        return subprocess.run([sys.executable, '-EsB', str(script), *args],
                              env=env).returncode


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--store', default=os.environ.get(STORE_ENV))
    sub = parser.add_subparsers(dest='command', required=True)
    install = sub.add_parser('install')
    install.add_argument('source', type=Path)
    install.add_argument('revision')
    sub.add_parser('activate').add_argument('revision')
    sub.add_parser('rollback')
    sub.add_parser('status')
    sub.add_parser('release').add_argument('task')
    run = sub.add_parser('run')
    run.add_argument('--task', default=os.environ.get(TASK_ENV))
    add_preference_arguments(run)
    run.add_argument('helper', choices=HELPERS | OPTIONAL_HELPERS)
    run.add_argument('args', nargs=argparse.REMAINDER)
    args = parser.parse_args(argv)
    if not args.store:
        parser.error('select a runtime store with --store')
    store = RuntimeStore(args.store)
    try:
        match args.command:
            case 'install':
                store.install(args.source, args.revision)
            case 'activate':
                store.activate(args.revision)
            case 'rollback':
                store.rollback()
            case 'status':
                print(json.dumps(store.state(), sort_keys=True))
            case 'release':
                store.release(args.task)
            case 'run':
                if not args.task:
                    parser.error('select a task ID with --task')
                if args.host_dir is None and (args.shared is not None or args.repository is not None):
                    parser.error('--shared and --repository require --host-dir')
                preferences_args = absolute_preference_arguments(args) if args.host_dir is not None else None
                return store.run(args.task, args.helper, args.args, preferences_args=preferences_args)
    except (OSError, ValueError, subprocess.SubprocessError, zipfile.BadZipFile) as error:
        print(f'Runtime: {error}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
