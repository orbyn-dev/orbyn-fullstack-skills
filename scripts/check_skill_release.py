#!/usr/bin/env python3
"""Check a staged skills/ tree against this checkout's trusted release inventory."""
import argparse
from collections import Counter, defaultdict, deque
import hashlib
from pathlib import Path
import posixpath
import stat
import sys
from urllib.parse import unquote

from library_manifest import manifest
from skill_contracts import local_link_targets

LIBRARY = Path(__file__).resolve().parents[1]


def resource_kind(name):
    parts = name.split('/')
    if len(parts) < 3:
        return 'catalog'
    if parts[2] == 'examples':
        return 'example'
    if parts[2] == 'evals':
        return 'evaluation'
    if parts[2:4] == ['references', 'upstream']:
        return 'snapshot'
    return 'resource'


def linked_resources(library, files):
    """Record one shortest path from a skill entrypoint, even across skill boundaries.

    Only parse trusted authored guidance. Example, evaluation and upstream trees
    remain mandatory release bytes but are not sources of runtime instructions.
    """
    parents = {p: None for p in sorted(files) if p.count('/') == 2 and p.endswith('/SKILL.md')}
    queue = deque(parents)
    while queue:
        name = queue.popleft()
        if not name.endswith('.md') or resource_kind(name) != 'resource':
            continue
        for link in local_link_targets((library / name).read_text(encoding='utf-8')):
            filename = unquote(link.partition('#')[0])
            if not filename:
                continue
            target = posixpath.normpath(posixpath.join(posixpath.dirname(name), filename))
            if target in files and target not in parents:
                parents[target] = name
                queue.append(target)
    return parents


def describe(name, parents):
    kind = resource_kind(name)
    if kind == 'resource' and name in parents:
        kind = 'runtime link'
    chain = [name]
    while parents.get(chain[-1]):
        chain.append(parents[chain[-1]])
    return f'{kind}: {" -> ".join(reversed(chain))}'


def inspect_tree(root, files, parents):
    """Inspect only skills/. Never open unexpected files or traverse symlinks."""
    if root.is_symlink() or not root.is_dir():
        raise ValueError('Expected a real staging directory')
    directories = {p.as_posix() for name in files for p in Path(name).parents}
    missing = set(files)
    pending = [root / 'skills']
    while pending:
        path = pending.pop()
        name = path.relative_to(root).as_posix()
        mode = path.lstat().st_mode
        if stat.S_ISLNK(mode):
            yield f'Symlink in release: {name!r}'
        elif stat.S_ISDIR(mode) and name in directories:
            pending.extend(sorted(path.iterdir(), reverse=True))
        elif name not in files:
            yield f'Unmanaged release entry: {name!r}'
        elif not stat.S_ISREG(mode):
            yield f'Expected a regular file: {name!r}'
        else:
            missing.remove(name)
            if path.stat().st_size > 1024 * 1024 or hashlib.sha256(path.read_bytes()).hexdigest() != files[name]:
                yield f'Changed {describe(name, parents)}'
    for name in sorted(missing):
        yield f'Missing {describe(name, parents)}'


def check(root, library=LIBRARY, max_aux_files=None):
    files = manifest(library)
    parents = linked_resources(library, files)
    counts = defaultdict(Counter)
    for name in files:
        parts = name.split('/')
        if len(parts) < 3:
            continue
        count = counts[parts[1]]
        if parts[2:] != ['SKILL.md']:
            kind = resource_kind(name)
            count['linked' if kind == 'resource' and name in parents else kind] += 1
    errors = []
    for skill, count in sorted(counts.items()):
        total = count.total()
        print(f'{skill}: {total} auxiliary files ({count["linked"]} runtime links, '
              f'{count["example"]} examples, {count["evaluation"]} evaluations, '
              f'{count["snapshot"]} snapshot files, {count["resource"]} other resources)')
        if max_aux_files is not None and total > max_aux_files:
            errors.append(f'{skill}: {total} auxiliary files exceed limit {max_aux_files}')
    errors.extend(inspect_tree(root, files, parents))
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, required=True, help='Staged directory containing skills/')
    parser.add_argument('--max-aux-files', type=int, help='Optional per-skill limit excluding SKILL.md')
    args = parser.parse_args()
    if args.max_aux_files is not None and args.max_aux_files < 0:
        parser.error('Expected a nonnegative auxiliary file limit')
    try:
        errors = check(args.root, max_aux_files=args.max_aux_files)
    except (ValueError, OSError) as exc:
        parser.exit(1, f'Cannot verify release: {exc}\n')
    if errors:
        for error in errors[:20]:
            print(error, file=sys.stderr)
        parser.exit(1, f'Release check failed: {len(errors)} problem(s).\n')
    print('Release matches the full skill inventory.')


if __name__ == '__main__':
    main()
