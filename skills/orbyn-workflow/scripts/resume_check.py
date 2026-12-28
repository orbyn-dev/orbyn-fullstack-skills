#!/usr/bin/env python3
"""Compare a handoff and fresh observations without fetching or changing the checkout."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import sys

from check_handoff import fields, text, validate


def git(root, *args):
    env = {key: value for key, value in os.environ.items() if not key.startswith('GIT_')}
    env.update(GIT_NO_LAZY_FETCH='1', GIT_TERMINAL_PROMPT='0')
    return subprocess.run(['git', '--no-optional-locks', '-c', 'core.fsmonitor=false',
                           '-C', str(root), *args], env=env, check=True,
                          stdout=subprocess.PIPE, stderr=subprocess.PIPE).stdout


def dirty_digest(root):
    raw = git(root, 'status', '--porcelain=v2', '-z', '--no-renames',
              '--untracked-files=all', '--ignore-submodules=none')
    if not raw:
        return None
    digest = hashlib.sha256()
    for row in sorted(raw.rstrip(b'\0').split(b'\0')):
        if row.startswith(b'? '):
            name = row[2:]
        elif row.startswith(b'1 '):
            # Includes both index and worktree modes and the staged object ID.
            _, _, sub, _, _, mode, _, _, name = row.split(b' ', 8)
            if sub != b'N...':
                raise ValueError('Reconcile changed submodules separately')
            if mode == b'000000':
                digest.update(row + b'\0')
                continue
        else:
            raise ValueError('Reconcile unmerged or unsupported Git changes')
        path = root / os.fsdecode(name)
        info = path.lstat()
        digest.update(row + b'\0' + str(info.st_mode).encode() + b'\0')
        if stat.S_ISLNK(info.st_mode):
            digest.update(hashlib.sha256(os.fsencode(os.readlink(path))).digest())
        elif stat.S_ISREG(info.st_mode):
            with path.open('rb') as source:
                digest.update(hashlib.file_digest(source, 'sha256').digest())
        else:
            raise ValueError('Unsupported changed file type')
    return digest.hexdigest()


def capture(repo):
    root = repo.resolve(strict=True)
    if root != Path(os.fsdecode(git(root, 'rev-parse', '--show-toplevel').rstrip(b'\n'))).resolve():
        raise ValueError('Select the exact worktree root')
    revision = git(root, 'rev-parse', '--verify', 'HEAD').decode().strip()
    branch = git(root, 'rev-parse', '--abbrev-ref', 'HEAD').decode().strip()
    return dict(checkout=dict(path=str(root), revision=revision, diff_sha256=dirty_digest(root)),
                branch=branch)


def load(path):
    with path.open('rb') as handle:
        raw = handle.read(65537)
    if len(raw) > 65536:
        raise ValueError('Keep each record within 64 KiB')
    return json.loads(raw)


def reconcile(args):
    record = load(args.handoff)
    validate(record)
    live = capture(args.repo)
    if record['checkout'] != live['checkout']:
        raise ValueError('Worktree, revision or dirty snapshot changed')
    saved, current = load(args.saved), load(args.current)
    if args.saved.samefile(args.current):
        raise ValueError('Supply fresh observations separately')
    expected = ['task_id', 'branch', 'owner', 'steering_generation', 'plan_revision',
                'issue', 'blockers', 'pr', 'pr_head', 'pr_state']
    for observation in (saved, current):
        fields(observation, expected, 'observations')
        for key in expected:
            if key == 'steering_generation':
                if type(observation[key]) is not int or observation[key] < 1:
                    raise ValueError('Missing steering generation')
            elif key == 'blockers':
                if observation[key] != []:
                    raise ValueError('Resolve open or unknown blockers')
            else:
                text(observation[key], key)
                value = observation[key].strip().lower()
                if (value in {'unknown', 'unavailable', 'missing'} or
                        (value == 'n/a' and key in {'task_id', 'branch', 'owner'})):
                    raise ValueError(f'Unknown {key}')
        if observation['pr'] == 'n/a':
            if observation['pr_head'] != 'n/a' or observation['pr_state'] != 'n/a':
                raise ValueError('Inconsistent PR observations')
        elif observation['pr_state'] not in ('open', 'draft') or observation['pr_head'] != live['checkout']['revision']:
            raise ValueError('Reconcile PR state and head')
    changes = [key for key in expected if saved[key] != current[key]]
    if changes:
        raise ValueError('Changed observations: ' + ', '.join(changes))
    if current['branch'] != live['branch'] or current['owner'] != record['owner']:
        raise ValueError('Branch or handoff owner mismatch')
    contract = record.get('contract')
    if contract and (contract['task_id'] != current['task_id']
                     or contract['generation'] != current['steering_generation']):
        raise ValueError('Task or steering generation mismatch')
    return dict(status=record['status'], comparison='matched', authority='unchecked')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='command', required=True)
    commands.add_parser('capture').add_argument('--repo', required=True, type=Path)
    check = commands.add_parser('check')
    for key in ('repo', 'handoff', 'saved', 'current'):
        check.add_argument('--' + key, required=True, type=Path)
    args = parser.parse_args()
    try:
        print(json.dumps(capture(args.repo) if args.command == 'capture' else reconcile(args)))
    except (OSError, ValueError, TypeError, subprocess.SubprocessError, RecursionError) as exc:
        reason = str(exc) if type(exc) is ValueError else 'Inspect checkout and input availability'
        parser.exit(1, f'Resume held. {reason}\n')


if __name__ == '__main__':
    main()
