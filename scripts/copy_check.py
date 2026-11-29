#!/usr/bin/env python3
"""Compare our text with upstream text and report how much of it is copied or closely paraphrased.

A source is a file path or `git:<repo-dir>:<rev>:<path>`, read with `git show` and never checked out.
Both sides are reduced to lowercase words, so punctuation and Markdown markup do not hide a copy.
Exit 1 when the share of our word 8-grams found upstream reaches --threshold or any shared run
reaches --run words; exit 2 when a source cannot be read. Standard library only.
"""
import argparse
import json
from pathlib import Path
import re
import subprocess
import sys

GRAM = 8
WORD = re.compile(r'[a-z0-9]+')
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
    result = subprocess.run(['git', '-C', repo, 'show', f'{rev}:{path}'], capture_output=True, text=True)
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


def shared_runs(tokens, ours, upstream_grams, minimum):
    """Maximal runs of consecutive shared 8-grams as (words, first line, last line, text)."""
    runs, start = [], None
    for index, gram in enumerate([*ours, None]):
        if gram is not None and gram in upstream_grams:
            start = index if start is None else start
            continue
        if start is not None:
            length = index - start + GRAM - 1
            if length >= minimum:
                span = tokens[start:index + GRAM - 1]
                runs.append({'words': length, 'first_line': span[0][1], 'last_line': span[-1][1],
                             'text': ' '.join(word for word, _ in span)})
            start = None
    return runs


def compare(ours_text, upstream_text, minimum_run):
    tokens, theirs = words(ours_text), words(upstream_text)
    ours, upstream_grams = grams(tokens), set(grams(theirs))
    shared = sum(gram in upstream_grams for gram in ours)
    return {'grams': len(ours), 'shared_grams': shared, 'overlap': shared / len(ours) if ours else 0.0,
            'runs': shared_runs(tokens, ours, upstream_grams, minimum_run)}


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
