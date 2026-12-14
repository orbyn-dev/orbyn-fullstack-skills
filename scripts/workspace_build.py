"""Checkpoint and resume isolated Rust and Node.js build outputs."""
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path, PurePosixPath, PureWindowsPath
import platform
import stat
import subprocess
import time
from typing import NamedTuple

from workspace_registry import Held, directory_identity
from workspace_runtime import atomic_json, checked_path, read_json, reject_link


NODE_LOCKS = ('package-lock.json', 'npm-shrinkwrap.json', 'pnpm-lock.yaml', 'yarn.lock', 'bun.lock', 'bun.lockb')
OUTPUT_VARIABLE = {'rust': 'CARGO_TARGET_DIR', 'node': 'ORBYN_BUILD_OUTPUT'}
CHECKPOINT = '.orbyn-build.json'
CHECKPOINT_SCHEMA = 2
BUILD_ENV_NAMES = {'PATH', 'HOME', 'USERPROFILE', 'CC', 'CXX', 'CFLAGS', 'CXXFLAGS', 'LDFLAGS',
                   'RUSTFLAGS', 'RUSTDOCFLAGS', 'RUSTC', 'RUSTDOC'}
BUILD_ENV_PREFIXES = ('CARGO_', 'RUSTUP_', 'RUSTC_', 'NODE_', 'NPM_', 'PNPM_', 'YARN_', 'BUN_', 'COREPACK_')


class OutputEntry(NamedTuple):
    identity: tuple[int, int]
    kind: int
    links: int
    modified_ns: int


def output_entry(info):
    return OutputEntry((info.st_dev, info.st_ino), stat.S_IFMT(info.st_mode),
                       info.st_nlink, info.st_mtime_ns)


def file_signature(path, *, expected=None):
    checked_path(path)
    info = path.lstat()
    reject_link(path, info)
    if not stat.S_ISREG(info.st_mode):
        raise Held(f'Expected a regular checkpoint input: {path}')
    if expected is not None and output_entry(info) != expected:
        raise Held(f'Build output changed since its link check: {path}')
    with path.open('rb') as handle:
        if expected is not None and output_entry(os.fstat(handle.fileno())) != expected:
            raise Held(f'Build output changed while opening it: {path}')
        digest = hashlib.file_digest(handle, 'sha256').hexdigest()
        if expected is not None and output_entry(os.fstat(handle.fileno())) != expected:
            raise Held(f'Build output changed while hashing it: {path}')
    return {'sha256': digest, 'execute_bits': info.st_mode & 0o111}


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=True).encode('utf-8')).hexdigest()


def git(source, *args):
    env = {key: value for key, value in os.environ.items() if not key.upper().startswith('GIT_')}
    env.update(GIT_OPTIONAL_LOCKS='0', GIT_NO_REPLACE_OBJECTS='1', GIT_NO_LAZY_FETCH='1')
    return subprocess.check_output(['git', '-C', str(source), *args], env=env, timeout=30)


def source_fingerprint(source):
    root = Path(os.fsdecode(git(source, 'rev-parse', '--show-toplevel').rstrip(b'\r\n'))).resolve()
    if not root.samefile(source):
        raise Held('Supply the feature worktree Git root')
    head = git(source, 'rev-parse', 'HEAD').strip().decode('ascii')
    files = set(git(source, 'ls-files', '--cached', '--others', '--exclude-standard', '-z').split(b'\0'))
    files.discard(b'')
    contents = {}
    for name in sorted(files):
        relative = os.fsdecode(name)
        try:
            contents[relative] = file_signature(source / relative)
        except FileNotFoundError:
            # A tracked deletion is a source edit and has its own fingerprint.
            contents[relative] = None
    return fingerprint({'head': head, 'contents': contents})


def compatibility(source, adapter, toolchain, command, environment):
    lockfiles = ('Cargo.lock',) if adapter == 'rust' else NODE_LOCKS
    present = [name for name in lockfiles if os.path.lexists(source / name)]
    if len(present) != 1:
        raise Held('Build reuse requires exactly one applicable lockfile')
    version_files = ('Cargo.toml', 'rust-toolchain', 'rust-toolchain.toml',
                     '.cargo/config', '.cargo/config.toml') if adapter == 'rust' else (
                         'package.json', '.node-version', '.nvmrc', '.npmrc', '.yarnrc.yml',
                         'pnpm-workspace.yaml', '.pnpmfile.cjs', 'bunfig.toml')
    if not os.path.lexists(source / version_files[0]):
        raise Held('Build reuse requires a project manifest')
    files = {name: file_signature(source / name) for name in (*present, *version_files)
             if os.path.lexists(source / name)}
    return fingerprint({'adapter': adapter, 'toolchain': toolchain, 'command': command,
                        'host': (platform.system(), platform.machine()), 'environment': environment,
                        'worktree': (str(source), directory_identity(source)), 'files': files})


def build_environment(adapter, options):
    variable = OUTPUT_VARIABLE[adapter]
    if any(not isinstance(name, str) or not name or '=' in name or '\0' in name
           or not isinstance(value, str) or '\0' in value for name, value in options.items()):
        raise ValueError('Build environment overrides must be valid strings')
    normalize = str.upper if os.name == 'nt' else str
    overrides = {normalize(name): value for name, value in options.items() if name.upper() != variable}
    environment = {normalize(name): value for name, value in os.environ.items() if name.upper() != variable}
    environment.update(overrides)
    inputs = {name: value for name, value in environment.items()
              if name in overrides or name.upper() in BUILD_ENV_NAMES or name.upper().startswith(BUILD_ENV_PREFIXES)}
    return environment, inputs


def build_command(toolchain, command):
    if not isinstance(toolchain, str) or not toolchain.strip() or isinstance(command, str):
        raise ValueError('Supply toolchain identity and the exact build argument vector')
    arguments = list(command)
    if (not arguments or not all(isinstance(arg, str) and '\0' not in arg for arg in arguments)
            or not arguments[0]):
        raise ValueError('Supply toolchain identity and the exact build argument vector')
    return arguments


def artifact_paths(names):
    if isinstance(names, str):
        raise ValueError('List expected output files individually')
    paths = {}
    seen = set()
    for name in names:
        if not isinstance(name, str):
            raise ValueError('Expected output-relative file names as strings')
        relative = PurePosixPath(name)
        portable = name.casefold()
        if (relative.is_absolute() or not relative.parts or '..' in relative.parts
                or relative.as_posix() != name or relative.parts[0].casefold() == CHECKPOINT
                or '\\' in name or ':' in name or '\0' in name
                or any(part.endswith(('.', ' ')) or PureWindowsPath(part).is_reserved() for part in relative.parts)
                or portable in seen):
            raise ValueError(f'Expected a distinct output-relative file: {name}')
        seen.add(portable)
        paths[name] = relative
    if not paths:
        raise ValueError('List at least one expected output file')
    return paths


def artifacts(output, paths, inventory):
    result = {}
    try:
        for name, relative in paths.items():
            path = output.joinpath(*relative.parts)
            expected = inventory.get(path)
            if expected is None:
                raise Held(f'Build output is missing: {path}')
            result[name] = file_signature(path, expected=expected)
    except FileNotFoundError as error:
        raise Held('Build output is missing') from error
    return result


def require_private_output(output):
    """Prove all links to every regular output, including intermediates, are internal."""
    volume = checked_path(output.parent).lstat().st_dev
    inventory = {}
    directories = set()
    links = {}
    pending = [output]
    while pending:
        directory = checked_path(pending.pop())
        info = directory.lstat()
        reject_link(directory, info)
        stamp = output_entry(info)
        if info.st_dev != volume or os.path.ismount(directory):
            raise Held(f'Build output contains a mounted directory: {directory}')
        if (not stat.S_ISDIR(info.st_mode) or info.st_ino <= 0 or stamp.identity in directories
                or inventory.setdefault(directory, stamp) != stamp):
            raise Held(f'Could not verify a unique build output directory: {directory}')
        directories.add(stamp.identity)
        with os.scandir(directory) as entries:
            for entry in entries:
                path = Path(entry.path)
                info = path.lstat()
                reject_link(path, info)
                if info.st_dev != volume:
                    raise Held(f'Build output crosses a filesystem boundary: {path}')
                if info.st_ino <= 0 or path in inventory:
                    raise Held(f'Could not verify a distinct build output entry: {path}')
                stamp = output_entry(info)
                inventory[path] = stamp
                if stat.S_ISDIR(info.st_mode):
                    pending.append(path)
                elif not stat.S_ISREG(info.st_mode) or info.st_nlink <= 0:
                    raise Held(f'Build output contains a shared or special file: {path}')
                else:
                    links.setdefault(stamp.identity, []).append(path)
    for paths in links.values():
        expected = inventory[paths[0]]
        if len(paths) != expected.links or any(inventory[path] != expected for path in paths):
            raise Held(f'Build output contains a shared file with unverified links: {paths[0]}')
    return inventory


def recheck_output(inventory):
    # Parents precede their children, so changed directories are held before inspecting nested entries.
    for path, expected in inventory.items():
        try:
            info = path.lstat()
        except OSError as error:
            raise Held(f'Could not recheck build output: {path}') from error
        reject_link(path, info)
        if output_entry(info) != expected:
            raise Held(f'Build output changed since its link check: {path}')


def contains(parent, child):
    if child.is_relative_to(parent):
        return True
    return os.name == 'posix' and any(parent.samefile(path) for path in (child, *child.parents))


class BuildWorkspace:
    def __init__(self, registry, generation, source, adapter, process, *, clock=time.time):
        if adapter not in OUTPUT_VARIABLE:
            raise ValueError('Choose the Rust or Node.js build adapter')
        self.registry, self.generation = registry, generation
        self.source = checked_path(checked_path(Path(source).absolute()).resolve(strict=True))
        self.adapter, self.process, self.clock = adapter, process, clock

    @contextmanager
    def leased_output(self, mode):
        token = self.registry.acquire(self.generation, mode, self.process, self.clock())
        try:
            with self.registry.connection() as database:
                row = self.registry.lookup(database, self.generation)
            self.registry.require_build_output(row)
            path = Path(row['path'])
            if contains(self.source, path) or contains(path, self.source):
                raise Held('Build output and source must be separate directories')
            yield path, row
            self.registry.require_build_output(row)
        finally:
            self.registry.release(token)

    def checkpoint(self, output):
        try:
            return read_json(output / CHECKPOINT)
        except (FileNotFoundError, json.JSONDecodeError):
            return None

    def plan(self, toolchain, command, inputs):
        return {'schema_version': CHECKPOINT_SCHEMA, 'generation': self.generation,
                'compatibility': compatibility(self.source, self.adapter, toolchain, command, inputs),
                'source': source_fingerprint(self.source)}

    @contextmanager
    def resume(self, toolchain, command, options, expected_files):
        """Yield verified outputs while holding a reader lease."""
        command = build_command(toolchain, command)
        paths = artifact_paths(expected_files)
        _, inputs = build_environment(self.adapter, options)
        with self.leased_output('read') as (output, row):
            wanted = self.plan(toolchain, command, inputs)
            inventory = require_private_output(output)
            wanted['artifacts'] = artifacts(output, paths, inventory)
            if self.checkpoint(output) != wanted:
                raise Held('Build checkpoint is missing or incompatible')
            self.registry.require_build_output(row)
            recheck_output(inventory)
            yield output

    def build(self, toolchain, command, options, expected_files, *, execute=None):
        """Run a writer, reusing incremental state only when compatibility is proven.

        Select a fresh generation when the current output cannot be reused safely.
        """
        command = build_command(toolchain, command)
        paths = artifact_paths(expected_files)
        environment, inputs = build_environment(self.adapter, options)
        if execute is None:
            def execute(args, **kwargs):
                return subprocess.run(args, check=True, **kwargs)
        with self.leased_output('write') as (output, row):
            wanted = self.plan(toolchain, command, inputs)
            inventory = require_private_output(output)
            warm = len(inventory) > 1
            if warm:
                self.require_warm_checkpoint(output, wanted, paths, inventory)
            self.registry.require_build_output(row)
            recheck_output(inventory)
            checked_path(output / CHECKPOINT, missing=True)
            atomic_json(output / CHECKPOINT, {'schema_version': CHECKPOINT_SCHEMA, 'state': 'building'})
            environment[OUTPUT_VARIABLE[self.adapter]] = str(output)
            result = execute(command.copy(), cwd=self.source, env=environment)
            if isinstance(result, subprocess.CompletedProcess):
                result.check_returncode()
            if self.plan(toolchain, command, inputs) != wanted:
                raise Held('Build source or compatibility inputs changed during execution')
            self.registry.require_build_output(row)
            inventory = require_private_output(output)
            wanted['artifacts'] = artifacts(output, paths, inventory)
            self.registry.require_build_output(row)
            recheck_output(inventory)
            atomic_json(output / CHECKPOINT, wanted)
            return 'warm' if warm else 'cold'

    def require_warm_checkpoint(self, output, wanted, paths, inventory):
        previous = self.checkpoint(output)
        if (not isinstance(previous, dict) or previous.keys() != wanted.keys() | {'artifacts'}
                or any(previous[key] != value for key, value in wanted.items() if key != 'source')
                or not isinstance(previous['source'], str) or not isinstance(previous['artifacts'], dict)
                or previous['artifacts'].keys() != paths.keys()):
            raise Held('A fresh output generation is required for this build')
        try:
            current = artifacts(output, paths, inventory)
        except (OSError, ValueError) as error:
            raise Held('A fresh output generation is required for this build') from error
        if current != previous['artifacts']:
            raise Held('A fresh output generation is required for this build')
