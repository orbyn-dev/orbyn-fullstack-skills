#!/usr/bin/env python3
"""Search the bundled Modern Web Guidance guides offline.

Stands in for the upstream `npx modern-web-guidance@latest search|list`, which fetches
an unpinned package over the network. Reads only the pinned snapshot beside this skill.
"""
import argparse
import json
import math
import re
import sys
from pathlib import Path

GUIDES = Path(__file__).resolve().parent.parent/'references'/'upstream'/'modern-web-guidance'/'guides'
WORD = re.compile(r'[a-z0-9]+')
STOP = {'a', 'an', 'and', 'the', 'to', 'of', 'for', 'in', 'on', 'with', 'how', 'use', 'using', 'my', 'our'}


def words(text):
    return [w for w in WORD.findall(text.lower()) if w not in STOP]


def stem(word):
    """Fold simple plurals and verb endings so 'dialogs' finds 'dialog'."""
    for suffix in ('ing', 'es', 's'):
        if len(word) > len(suffix) + 3 and word.endswith(suffix):
            return word[:-len(suffix)]
    return word


def summary(body):
    """The first prose line after the title, as the guide's description."""
    for line in body.splitlines()[1:]:
        line = line.strip()
        if line and not line.startswith(('#', '```', '|', '-', '*', '>')):
            return line if len(line) <= 200 else line[:197].rstrip() + '...'
    return ''


def load(root=GUIDES):
    guides = []
    for path in sorted(root.glob('*/*.md')):
        body = path.read_text(encoding='utf-8')
        first = body.splitlines()[0] if body else ''
        title = first.lstrip('#').strip() or path.stem
        guides.append({'id': path.stem, 'category': path.parent.name, 'title': title,
                       'description': summary(body), 'path': str(path), 'body': body})
    return guides


def score(guide, terms):
    """Guides matching more query terms rank first; title and file name hits weigh most.

    At least half the terms must appear, so one stray word does not hide a good guide.
    """
    head = {stem(w) for w in words(guide['title'] + ' ' + guide['id'].replace('-', ' '))}
    body = [stem(w) for w in words(guide['body'])]
    counts = {t: body.count(t) for t in terms}
    matched = sum(1 for t in terms if t in head or counts[t])
    if matched * 2 < len(terms):
        return 0.0
    return 20.0 * matched + sum(5.0 * (t in head) + math.log1p(counts[t]) for t in terms)


def search(query, guides, limit):
    terms = [stem(w) for w in words(query)]
    if not terms:
        return []
    ranked = sorted(((score(g, terms), g) for g in guides), key=lambda pair: (-pair[0], pair[1]['id']))
    return [g for s, g in ranked if s > 0][:limit]


def row(guide):
    return {k: guide[k] for k in ('id', 'category', 'title', 'description', 'path')}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest='command', required=True)
    find = sub.add_parser('search', help='rank guides for a 2-5 word query')
    find.add_argument('query')
    find.add_argument('--limit', type=int, default=8)
    listing = sub.add_parser('list', help='list guides, optionally one category')
    listing.add_argument('--category')
    for p in (find, listing):
        p.add_argument('--json', action='store_true')
        p.add_argument('--root', type=Path, default=GUIDES, help=argparse.SUPPRESS)
    args = parser.parse_args(argv)

    guides = load(args.root)
    if not guides:
        print(f'find_guide: no guides under {args.root}', file=sys.stderr)
        return 2
    if args.command == 'search':
        found = search(args.query, guides, args.limit)
    else:
        found = [g for g in guides if not args.category or g['category'] == args.category]
        if args.category and not found:
            known = ', '.join(sorted({g['category'] for g in guides}))
            print(f'find_guide: unknown category {args.category!r}; known: {known}', file=sys.stderr)
            return 2
    if args.json:
        print(json.dumps([row(g) for g in found], indent=2))
    elif not found:
        print('No guide matches. Rephrase with the HTML/CSS/UI noun (dialog, popover, table, form), or run list.')
    else:
        for g in found:
            print(f"{g['category']}/{g['id']}: {g['title']}\n    {g['description']}\n    {g['path']}")
    return 0


if __name__ == '__main__':
    sys.exit(main())
