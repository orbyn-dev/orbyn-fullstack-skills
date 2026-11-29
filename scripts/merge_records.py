#!/usr/bin/env python3
"""Git merge driver that three-way merges the library's JSON record files.

`merge_records.py %O %A %B %P` merges base, ours and theirs into ours. Objects merge
key by key. Lists of objects merge as an ordered union keyed by identity: `id` for
evaluation cases, `source` plus `revision` for provenance entries, else the whole
object. On any conflict ours stays untouched, the conflicting JSON paths go to stderr
and the exit code is 1, so Git reports an ordinary conflict.

`--install` / `--uninstall` set or remove the driver in the current repository's local
Git config. Without it Git falls back to its normal text merge.
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

DRIVER = 'orbyn-records'
COMMAND = 'python3 scripts/merge_records.py %O %A %B %P'
MISSING = object()


def load(path):
    text = Path(path).read_text(encoding='utf-8')
    return json.loads(text) if text.strip() else MISSING


def dump(value):
    return json.dumps(value, indent=2, ensure_ascii=False) + '\n'


def identity(item, mode):
    if mode == 'id':
        return ('id', item['id'])
    if mode == 'source':
        return ('source', item['source'], item['revision'])
    return ('whole', json.dumps(item, sort_keys=True, ensure_ascii=False))


def keyed_modes(lists):
    """Identity modes to try, most specific first, for lists that are all objects."""
    items = [item for items in lists for item in items]
    modes = []
    if all('id' in item for item in items):
        modes.append('id')
    if all('source' in item and 'revision' in item for item in items):
        modes.append('source')
    return modes + ['whole']


def index(items, mode):
    keyed = {}
    for item in items:
        key = identity(item, mode)
        if key in keyed:
            return None
        keyed[key] = item
    return keyed


def merge_list(base, ours, theirs, path, conflicts):
    lists = [base if base is not MISSING else [], ours, theirs]
    if not all(isinstance(item, dict) for items in lists for item in items):
        return conflict(path, conflicts, ours)
    for mode in keyed_modes(lists):
        maps = [index(items, mode) for items in lists]
        if all(m is not None for m in maps):
            if mode == 'whole' and not (appends_only(*maps) and extends(lists[0], ours) and extends(lists[0], theirs)):
                return conflict(path, conflicts, ours)
            return merge_keyed(*maps, path, conflicts)
    return conflict(path, conflicts, ours)


def same(a, b):
    """JSON equality that keeps types apart at every depth, so `true` never equals `1`."""
    if type(a) is not type(b):
        return False
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(same(a[key], b[key]) for key in a)
    if isinstance(a, list):
        return len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
    return a == b


def extends(base, items):
    """True when `items` keeps `base` unchanged and in order at its start."""
    return len(items) >= len(base) and all(same(x, y) for x, y in zip(base, items))


def appends_only(base, ours, theirs):
    """Entries known only by their whole content merge safely only when neither side removed one.

    Otherwise an edit looks like a removal plus an addition, and two edits of one entry
    would both survive, so that case is left to a person as a conflict.
    """
    return all(key in ours and key in theirs for key in base)


def merge_keyed(base, ours, theirs, path, conflicts):
    """Ordered union: ours' elements in order, then theirs' new ones at the end."""
    merged = []
    for key, item in ours.items():
        where = f'{path}[{label(key)}]'
        result = merge_value(base.get(key, MISSING), item, theirs.get(key, MISSING), where, conflicts)
        if result is not MISSING:
            merged.append(result)
    for key, item in theirs.items():
        if key not in ours:
            where = f'{path}[{label(key)}]'
            result = merge_value(base.get(key, MISSING), MISSING, item, where, conflicts)
            if result is not MISSING:
                merged.append(result)
    return merged


def label(key):
    return key[1] if key[0] == 'id' else ' '.join(key[1:3]) if key[0] == 'source' else 'entry'


def conflict(path, conflicts, ours):
    conflicts.append(path or '$')
    return ours


def merge_dict(base, ours, theirs, path, conflicts):
    base = {} if base is MISSING else base
    merged = {}
    for key in list(ours) + [k for k in theirs if k not in ours]:
        where = f'{path}.{key}' if path else key
        result = merge_value(base.get(key, MISSING), ours.get(key, MISSING), theirs.get(key, MISSING),
                             where, conflicts)
        if result is not MISSING:
            merged[key] = result
    return merged


def merge_value(base, ours, theirs, path, conflicts):
    if ours is not MISSING and theirs is not MISSING and same(ours, theirs):
        return ours
    if ours is MISSING and theirs is MISSING:
        return MISSING
    if base is not MISSING and ours is not MISSING and same(ours, base):
        return theirs
    if base is not MISSING and theirs is not MISSING and same(theirs, base):
        return ours
    if base is MISSING and ours is MISSING:
        return theirs
    if base is MISSING and theirs is MISSING:
        return ours
    if isinstance(ours, dict) and isinstance(theirs, dict) and (base is MISSING or isinstance(base, dict)):
        return merge_dict(base, ours, theirs, path, conflicts)
    if isinstance(ours, list) and isinstance(theirs, list) and (base is MISSING or isinstance(base, list)):
        return merge_list(base, ours, theirs, path, conflicts)
    return conflict(path, conflicts, ours)


def merge_files(base, ours, theirs):
    conflicts = []
    merged = merge_value(load(base), load(ours), load(theirs), '', conflicts)
    return merged, conflicts


def git_config(*args):
    return subprocess.run(['git', 'config', '--local', *args], capture_output=True, text=True)


def install():
    for key, value in (('name', 'Orbyn JSON record merge'), ('driver', COMMAND)):
        done = git_config(f'merge.{DRIVER}.{key}', value)
        if done.returncode:
            print(done.stderr.strip() or 'git config failed', file=sys.stderr)
            return 1
    print(f'Installed merge driver {DRIVER} in this repository.')
    return 0


def uninstall():
    git_config('--remove-section', f'merge.{DRIVER}')
    print(f'Removed merge driver {DRIVER} from this repository.')
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    parser.add_argument('files', nargs='*', help='base ours theirs [path], as Git passes %%O %%A %%B %%P')
    parser.add_argument('--install', action='store_true', help='set the driver in this repository')
    parser.add_argument('--uninstall', action='store_true', help='remove the driver from this repository')
    args = parser.parse_args(argv)
    if args.install:
        return install()
    if args.uninstall:
        return uninstall()
    if len(args.files) not in (3, 4):
        parser.error('expected base ours theirs [path]')
    base, ours, theirs = args.files[:3]
    name = args.files[3] if len(args.files) == 4 else ours
    try:
        merged, conflicts = merge_files(base, ours, theirs)
    except (OSError, ValueError) as error:
        print(f'{name}: cannot merge records: {error}', file=sys.stderr)
        return 1
    if conflicts:
        for path in conflicts:
            print(f'{name}: conflict at {path}', file=sys.stderr)
        return 1
    if merged is MISSING:
        print(f'{name}: cannot merge records: the merged file would be empty', file=sys.stderr)
        return 1
    Path(ours).write_text(dump(merged), encoding='utf-8')
    return 0


if __name__ == '__main__':
    sys.exit(main())
