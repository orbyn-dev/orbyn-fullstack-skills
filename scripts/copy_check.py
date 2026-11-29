#!/usr/bin/env python3
"""Compare our text with upstream text and report how much of it is copied or closely paraphrased.

A source is a file path or `git:<repo-dir>:<rev>:<path>`, read with `git show` and never checked out.
Both sides are reduced to lowercase words, so punctuation and Markdown markup do not hide a copy.
Exit 1 when the share of our word 8-grams found upstream reaches --threshold or any shared run
reaches --run words; exit 2 when a source cannot be read. Standard library only.
"""
import argparse
import json
import os
from pathlib import Path
import re
import subprocess
import sys

GRAM = 8
WORD = re.compile(r'[^\W_]+')
GIT_LOCATION = ('GIT_DIR', 'GIT_WORK_TREE', 'GIT_COMMON_DIR', 'GIT_INDEX_FILE',
                'GIT_OBJECT_DIRECTORY', 'GIT_ALTERNATE_OBJECT_DIRECTORIES', 'GIT_NAMESPACE')
LINK_TARGET = re.compile(r'\]\([^)]*\)')


def read_source(spec):
    """Text of a file path or a `git:<repo-dir>:<rev>:<path>` source."""
    if not spec.startswith('git:'):
        return Path(spec).read_text(encoding='utf-8')
    parts = spec.split(':', 3)
    if len(parts) != 4 or not all(parts[1:]):
        raise ValueError(f'expected git:<repo-dir>:<rev>:<path>, got {spec}')
    _, repo, rev, path = parts
    if repo.startswith('-') or rev.startswith('-'):
        raise ValueError(f'a repository or revision may not start with "-": {spec}')
    env = {key: value for key, value in os.environ.items() if key not in GIT_LOCATION}
    result = subprocess.run(['git', '-C', repo, 'show', f'{rev}:{path}'], capture_output=True, text=True, encoding='utf-8', env=env)
    if result.returncode:
        raise ValueError(f'git show failed for {spec}: {result.stderr.strip()}')
    return result.stdout


def words(text):
    """(word, line number) pairs in order, lowercased, with link targets and punctuation dropped."""
    found = []
    for number, line in enumerate(text.splitlines(), 1):
        found.extend((word, number) for word in WORD.findall(LINK_TARGET.sub(']', line.lower())))
    return found


def grams(tokens):
    return [tuple(word for word, _ in tokens[i:i + GRAM]) for i in range(len(tokens) - GRAM + 1)]


def positions(upstream):
    found = {}
    for index, gram in enumerate(upstream):
        found.setdefault(gram, set()).add(index)
    return found


def shared_runs(tokens, ours, upstream, minimum):
    """Maximal runs where consecutive 8-grams of ours are also consecutive upstream.

    Each live run is tracked by the upstream position it would continue at, so two
    shorter copies from different places upstream never join into one long run.
    """
    where, runs, live = positions(upstream), [], {}
    for index, gram in enumerate([*ours, None]):
        spots = where.get(gram, set()) if gram is not None else set()
        grown = {spot: live.get(spot - 1, index) for spot in spots}
        for spot, start in live.items():
            if spot + 1 not in grown:
                length = index - start + GRAM - 1
                if length >= minimum and not any(r['start'] <= start and r['end'] >= index for r in runs):
                    runs.append({'start': start, 'end': index})
        live = grown
    runs = [r for r in runs if not any(o is not r and o['start'] <= r['start'] and o['end'] >= r['end']
                                       and (o['end'] - o['start']) > (r['end'] - r['start']) for o in runs)]
    out = []
    for run in sorted(runs, key=lambda r: r['start']):
        span = tokens[run['start']:run['end'] + GRAM - 1]
        out.append({'words': len(span), 'first_line': span[0][1], 'last_line': span[-1][1],
                    'text': ' '.join(word for word, _ in span)})
    return out


def compare(ours_text, upstream_text, minimum_run):
    tokens, theirs = words(ours_text), words(upstream_text)
    ours, upstream = grams(tokens), grams(theirs)
    upstream_set = set(upstream)
    shared = sum(gram in upstream_set for gram in ours)
    return {'grams': len(ours), 'shared_grams': shared, 'overlap': shared / len(ours) if ours else 0.0,
            'runs': shared_runs(tokens, ours, upstream, minimum_run)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest='command', required=True)
    cmp = sub.add_parser('compare', help='compare our file with one or more upstream sources')
    cmp.add_argument('ours')
    cmp.add_argument('upstream', nargs='+')
    cmp.add_argument('--threshold', type=float, default=0.10, help='fail at this share of shared 8-grams')
    cmp.add_argument('--run', type=int, default=12, help='fail at a shared run of this many words')
    cmp.add_argument('--json', action='store_true')
    args = parser.parse_args(argv)
    if args.run < GRAM:
        parser.error(f'--run must be at least {GRAM}, the length of a compared word sequence')
    try:
        ours = read_source(args.ours)
        results = [{'source': spec, **compare(ours, read_source(spec), args.run)} for spec in args.upstream]
    except (OSError, ValueError) as error:
        print(f'copy_check: {error}', file=sys.stderr)
        return 2
    failed = any(r['overlap'] >= args.threshold or r['runs'] for r in results)
    if args.json:
        print(json.dumps({'ours': args.ours, 'threshold': args.threshold, 'run': args.run,
                          'failed': failed, 'results': results}, indent=2))
        return int(failed)
    for r in results:
        print(f"{r['source']}: {r['shared_grams']}/{r['grams']} word 8-grams shared "
              f"({r['overlap']:.1%}, threshold {args.threshold:.0%}), {len(r['runs'])} run(s) of {args.run}+ words")
        for run in r['runs']:
            lines = str(run['first_line']) if run['first_line'] == run['last_line'] else f"{run['first_line']}-{run['last_line']}"
            print(f"  line {lines}, {run['words']} words: {run['text']}")
    if failed:
        print("record as adapted with the source's notice, or rewrite")
    else:
        print('below both limits')
    return int(failed)


if __name__ == '__main__':
    sys.exit(main())
