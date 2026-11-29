#!/usr/bin/env python3
"""Rank skills by weight: entry words, reference words, orphan Markdown references, broken links and eval coverage.

Read-only. A candidate for a cut has a long entry or references nothing links to; the eval count shows what a cut
must keep validating. Standard library only."""
import argparse
import json
from pathlib import Path
import re
from urllib.parse import unquote
import sys

ROOT = Path(__file__).resolve().parents[3]
LINK = re.compile(r'\]\((<[^>\n]+>|(?:[^()\s]|\([^()\s]*\))+?)(?:\s+(?:"[^"]*"|\'[^\']*\'|\([^)]*\)))?\)')
DEFINITION = re.compile(r'^ {0,3}\[([^\]]+)\]:\s*(<[^>\n]+>|\S+)', re.M)
REFERENCE = re.compile(r'\[([^\]]+)\]\[([^\]]*)\]')
SHORTCUT = re.compile(r'(?<![\]\\])\[([^\]]+)\](?![\[(])')
DEFINITION_LINE = re.compile(r'^ {0,3}\[[^\]]+\]:[ \t]*\S+(?:[ \t]*\n?[ \t]*(?:"[^"]*"|\'[^\']*\'|\([^)]*\)))?[^\n]*', re.M)
FENCE = re.compile(r'(```|~~~).*?\1|`[^`\n]*`', re.S)


def read(path):
    return path.read_text(encoding='utf-8', errors='replace')


def body(text):
    if text.startswith('---'):
        end = text.find('\n---', 3)
        if end != -1:
            return text[end + 4:]
    return text


def words(text):
    return len(text.split())


def links(path):
    """Resolved local link targets in a Markdown file; code fences are ignored."""
    found = []
    text = FENCE.sub('', read(path))
    body = DEFINITION_LINE.sub('', text)
    used = {(label or name).strip().lower() for name, label in REFERENCE.findall(body)}
    used |= {name.strip().lower() for name in SHORTCUT.findall(body)}
    defined = [target for label, target in DEFINITION.findall(text) if label.strip().lower() in used]
    for target in LINK.findall(text) + defined:
        target = unquote(target.strip('<>').split('#')[0].split('?')[0])
        if target and not re.match(r'[a-z][a-z0-9+.-]*:', target, re.I) and not target.startswith('/'):
            found.append((path.parent / target).resolve())
    return found


def eval_counts(cases_path):
    """Cases naming each skill: routing and outcome cases, then executable cases beside them."""
    counts = {}
    if cases_path.is_file():
        for case in json.loads(read(cases_path)).get('cases', []):
            for name in case.get('expected_skills', []):
                counts[name] = counts.get(name, 0) + 1
    for path in sorted((cases_path.parent / 'executable').glob('*/case.json')):
        name = json.loads(read(path)).get('expected_skill')
        if name:
            counts[name] = counts.get(name, 0) + 1
    return counts


def inspect(folder, evals):
    entry = folder / 'SKILL.md'
    refs = sorted(p for p in (folder / 'references').rglob('*') if p.is_file()) if (folder / 'references').is_dir() else []
    docs = [p for p in folder.rglob('*.md') if p.is_file()]
    linked, missing = set(), []
    for doc in docs:
        for target in links(doc):
            linked.add(target)
            if not target.exists():
                missing.append(f'{doc.relative_to(folder).as_posix()} -> {target.name}')
    orphans = [p.relative_to(folder).as_posix() for p in refs if p.suffix == '.md' and p.resolve() not in linked]
    return {
        'skill': folder.name,
        'entry_words': words(body(read(entry))) if entry.is_file() else 0,
        'references': len(refs),
        'reference_words': sum(words(read(p)) for p in refs if p.suffix == '.md'),
        'orphans': orphans,
        'missing_links': sorted(missing),
        'eval_cases': evals.get(folder.name, 0),
    }


def gather(root, only=None):
    skills = Path(root) / 'skills'
    evals = eval_counts(skills / 'orbyn-skill-creator/evals/cases.json')
    folders = sorted(p for p in skills.iterdir() if (p / 'SKILL.md').is_file())
    rows = [inspect(p, evals) for p in folders if only in (None, p.name)]
    if only and not rows:
        raise ValueError(f'unknown skill {only!r}')
    return rows


def rank(rows):
    return sorted(rows, key=lambda r: (-(r['entry_words'] + 200 * len(r['orphans'])), r['skill']))


def render(rows, limit):
    lines = [f'{"skill":32} {"entry":>6} {"refs":>5} {"ref words":>9} {"orphans":>7} {"missing":>7} {"evals":>5}']
    for r in rows[:limit]:
        lines.append(f'{r["skill"]:32} {r["entry_words"]:>6} {r["references"]:>5} {r["reference_words"]:>9} '
                     f'{len(r["orphans"]):>7} {len(r["missing_links"]):>7} {r["eval_cases"]:>5}')
    return '\n'.join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--root', type=Path, default=ROOT, help='library root (default: this library)')
    parser.add_argument('--skill', help='report one skill in full')
    parser.add_argument('--limit', type=int, default=15, help='rows in the table')
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args(argv)
    try:
        rows = rank(gather(args.root, args.skill))
    except (OSError, ValueError) as error:
        print(f'skill_diet: {error}', file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(rows, indent=2))
    elif args.skill:
        for key, value in rows[0].items():
            print(f'{key}: {value}')
    else:
        print(render(rows, args.limit))
    return 0


if __name__ == '__main__':
    sys.exit(main())
