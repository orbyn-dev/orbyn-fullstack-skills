"""Prepare a separate local planning checkout. No fetch, commit or push."""
import argparse
from pathlib import Path
import re
import stat
import subprocess
import sys


def git(repo, *args):
    return subprocess.run(
        ['git', '-C', str(repo), *args], check=True, stdout=subprocess.PIPE,
        text=True, encoding='utf-8',
    ).stdout.rstrip('\n')


def scaffold(tree, key):
    directory = tree
    for part in ('docs', 'work', key):
        directory /= part
        directory.mkdir(exist_ok=True)
        info = directory.lstat()
        if not stat.S_ISDIR(info.st_mode) or getattr(info, 'st_file_attributes', 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
            raise ValueError(f'unsafe plan directory: {directory}')
    plan = directory / 'plan.md'
    with plan.open('x', encoding='utf-8') as file:
        file.write(f"""# {key}

Parent issue or local ID · {key}
Planning branch · `plan/{key}`

## Outcome and exclusions

Who benefits, current evidence, success measure and boundaries.

## Decisions and recovery

Chosen design, alternatives, risks, assumptions and rollback.

## Deliverables

| Issue | Outcome | Owner | Blocked by | Acceptance | Handoff | PR |
| --- | --- | --- | --- | --- | --- | --- |

## Integrated verification

Critical journey across slices, checked revision, evidence and remaining work.
""")
    return plan


def prepare(args):
    if not re.fullmatch(r'[a-z0-9]+(?:-[a-z0-9]+)+', args.key):
        raise ValueError('expected <issue-or-id>-<slug> in lowercase ASCII')
    repo = Path(git(args.repo, 'rev-parse', '--show-toplevel')).resolve()
    tree = args.tree.resolve()
    if tree.is_relative_to(repo) or args.tree.is_symlink() or tree.exists():
        raise ValueError('choose an unused worktree path outside the target checkout')
    branch = f'plan/{args.key}'
    local = f'refs/heads/{branch}'
    refs = git(repo, 'for-each-ref', '--format=%(refname)', 'refs/heads', 'refs/remotes').splitlines()
    cached = [ref for ref in refs if ref.startswith('refs/remotes/') and ref.endswith('/' + branch)]
    if args.base:
        if local in refs or cached:
            raise ValueError('plan already exists, inspect ownership and recover it')
        source = args.base
    elif args.remote:
        source = f'refs/remotes/{args.remote}/{branch}'
        if local in refs or source not in cached:
            raise ValueError('local branch exists or requested remote plan is not cached')
    else:
        if local not in refs:
            raise ValueError('no local plan branch to recover')
        source = local
    oid = git(repo, 'rev-parse', '--verify', '--end-of-options', source + '^{commit}')
    if source == local:
        git(repo, 'worktree', 'add', str(tree), branch)
    else:
        git(repo, 'worktree', 'add', '-b', branch, str(tree), oid)
    if git(tree, 'symbolic-ref', 'HEAD') != local or git(tree, 'rev-parse', 'HEAD') != oid:
        raise ValueError('unexpected checkout, inspect before continuing')
    print(f'{branch} at {oid} in {tree}')
    if args.base:
        print(scaffold(tree, args.key))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('key', help='issue or stable local ID plus slug, e.g. 42-inbox')
    parser.add_argument('--repo', required=True, type=Path)
    parser.add_argument('--tree', required=True, type=Path)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--base', help='initialize from a verified default-branch revision')
    source.add_argument('--local', action='store_true', help='recover an existing owned branch')
    source.add_argument('--remote', help='recover a fetched plan from this remote name')
    args = parser.parse_args()
    if args.base == '' or args.remote == '':
        parser.error('source cannot be empty')
    try:
        prepare(args)
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        sys.exit(f'Plan setup stopped: {exc}. Inspect any created branch and tree before retrying.')


if __name__ == '__main__':
    main()
