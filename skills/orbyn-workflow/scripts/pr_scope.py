#!/usr/bin/env python3
"""Measure a proposed PR against its actual parent using local Git history.

Exit 0 for ok, 1 for split or oversize, 2 for an incomplete comparison.
"""
import argparse
import json
import os
from pathlib import Path
import subprocess

LIMITS = {'lines': (500, 2000), 'files': (25, 100), 'commits': (10, 25)}


def assess(additions, deletions, files, commits):
    """Apply inclusive review limits to Git or provider totals."""
    totals = dict(additions=additions, deletions=deletions, files=files, commits=commits)
    for name, count in totals.items():
        if type(count) is not int or count < 0:
            raise ValueError(f'{name} must be a nonnegative integer')
    totals['lines'] = additions + deletions
    reasons = []
    decision = 'ok'
    for name, (split, oversize) in LIMITS.items():
        count = totals[name]
        if count >= split:
            limit = oversize if count >= oversize else split
            reasons.append(f'{count} {name} >= {limit}')
            if count >= oversize:
                decision = 'oversize'
            elif decision == 'ok':
                decision = 'split'
    return dict(decision=decision, reasons=reasons, totals=totals)


def git(target, *args):
    env = dict(os.environ, GIT_NO_LAZY_FETCH='1', GIT_ALLOW_PROTOCOL='',
               GIT_OPTIONAL_LOCKS='0', GIT_NO_REPLACE_OBJECTS='1')
    for name in ('GIT_DIR', 'GIT_WORK_TREE', 'GIT_INDEX_FILE', 'GIT_COMMON_DIR', 'GIT_OBJECT_DIRECTORY',
                 'GIT_ALTERNATE_OBJECT_DIRECTORIES', 'GIT_SHALLOW_FILE'):
        env.pop(name, None)
    result = subprocess.run(
        ['git', '-C', target, '-c', 'core.fsmonitor=false', *args],
        env=env, capture_output=True, timeout=60,
    )
    if result.returncode:
        detail = result.stderr.decode(errors='replace').strip()
        raise ValueError(f'git {args[0]} failed: {detail or "no common ancestor"}')
    return result.stdout


def commit(target, ref):
    if not ref.strip() or ref.startswith('-'):
        raise ValueError('Provide a nonempty commit reference without a leading dash.')
    return git(target, 'rev-parse', '--verify', '--end-of-options', ref + '^{commit}').decode().strip()


def numstat(data):
    additions = deletions = files = 0
    records = iter(data.split(b'\0'))
    for record in records:
        if not record:
            continue
        added, deleted, path = record.split(b'\t', 2)
        if not path:  # -z gives a rename two separate NUL-terminated paths.
            if not next(records, None) or not next(records, None):
                raise ValueError('Incomplete Git rename record.')
        files += 1
        if (added, deleted) != (b'-', b'-'):
            additions += int(added)
            deletions += int(deleted)
    return additions, deletions, files


def measure(target, base, head):
    parent = commit(target, base)
    tip = commit(target, 'HEAD' if head is None else head)
    if git(target, 'rev-parse', '--is-shallow-repository').strip() != b'false':
        raise ValueError('Use a checkout with complete history.')
    ancestors = git(target, 'merge-base', '--all', parent, tip).decode().splitlines()
    if len(ancestors) != 1:
        raise ValueError('Expected a single merge base.')
    commits = int(git(target, 'rev-list', '--count', parent + '..' + tip, '--'))
    revisions = [ancestors[0]]
    untracked = 0
    if head is None:
        if git(target, 'ls-files', '--unmerged', '-z', '--', ':/'):
            raise ValueError('Resolve merge conflicts before measuring.')
        untracked = git(target, 'ls-files', '--others', '--exclude-standard', '-z',
                        '--', ':/').count(b'\0')
    else:
        revisions.append(tip)
    data = git(target, 'diff', '--numstat', '-z', '-M', '--no-ext-diff', '--no-textconv',
               '--no-relative', '--ignore-submodules=none', *revisions, '--')
    result = assess(*numstat(data), commits)
    result.update(base=parent, head=tip, merge_base=ancestors[0], untracked=untracked,
                  snapshot='worktree' if head is None else 'committed')
    if untracked:
        result['tracked_decision'] = result['decision']
        result['decision'] = 'incomplete'
        result['reasons'].append(
            f'{untracked} untracked files excluded. Stage intended files or check a committed --head.'
        )
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--target', required=True, type=Path)
    parser.add_argument('--base', required=True, help='actual PR parent ref')
    parser.add_argument('--head', help='committed ref (default includes tracked working changes)')
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args()
    try:
        result = measure(args.target, args.base, args.head)
    except (ValueError, OSError, subprocess.TimeoutExpired) as exc:
        result = dict(decision='incomplete', reasons=[str(exc)])
    decision = result['decision']
    if args.json:
        print(json.dumps(result))
    else:
        print(decision)
        if 'totals' in result:
            print('{lines} lines (+{additions} -{deletions}), {files} files, {commits} commits'
                  .format(**result['totals']))
            print('Split / oversize at ' + ', '.join(
                f'{low}/{high} {name}' for name, (low, high) in LIMITS.items()))
        for reason in result['reasons']:
            print(reason)
        if decision in ('split', 'oversize'):
            print('Split into independently reviewable PRs and check each against its parent.')
    return {'ok': 0, 'split': 1, 'oversize': 1, 'incomplete': 2}[decision]


if __name__ == '__main__':
    raise SystemExit(main())
