#!/usr/bin/env python3
"""Tell each target under the workspace which changed library skills its own files mention.

Compares two library revisions, lists the skills whose folders changed, then searches each
target's instruction files for those names. Read-only: it changes no target and no library
file. Standard library plus Git.
"""
import argparse
import json
import os
import re
from pathlib import Path, PurePosixPath
import subprocess
import sys

LIBRARY = Path(__file__).resolve().parents[3]
INSTRUCTION_FILES = ('AGENTS.md', 'AGENT.md', 'CLAUDE.md', 'GEMINI.md', 'codex.md', '.cursorrules')
INSTRUCTION_DIRS = ('.claude', '.agents', '.orbyn')
TEXT_SUFFIXES = {'.md', '.json', '.yaml', '.yml', '.toml', '.txt', ''}
MAX_BYTES = 1_000_000
SKIP_DIRS = {'.git', 'node_modules', '.venv', 'venv', 'dist', 'build', 'target', '__pycache__'}


def git(root, *args):
    return subprocess.run(['git', '-C', str(root), *args], check=True, capture_output=True, text=True).stdout


def changed_skills(library, start, end):
    names = set()
    for line in git(library, 'diff', '--name-only', '--no-renames', f'{start}..{end}', '--', 'skills').splitlines():
        parts = PurePosixPath(line).parts
        if len(parts) > 2 and parts[0] == 'skills':
            names.add(parts[1])
    return sorted(names)


def targets(workspace):
    if not workspace.is_dir():
        return []
    return sorted(path for path in workspace.iterdir()
                  if path.is_dir() and not path.name.startswith('.') and not path.name.endswith('-wt')
                  and (path/'.git').exists())


def instruction_files(target):
    found = [target/name for name in INSTRUCTION_FILES if (target/name).is_file()]
    for folder in INSTRUCTION_DIRS:
        if (target/folder).is_dir() and not (target/folder).is_symlink():
            for root, dirs, files in os.walk(target/folder):
                dirs[:] = sorted(name for name in dirs if name not in SKIP_DIRS)
                for name in sorted(files):
                    path = Path(root)/name
                    if path.suffix.lower() in TEXT_SUFFIXES and not path.is_symlink() and path.stat().st_size <= MAX_BYTES:
                        found.append(path)
    nested = []
    for folder, dirs, files in os.walk(target):
        dirs[:] = [name for name in dirs if name not in SKIP_DIRS and not name.startswith('.')]
        if Path(folder) != target:
            nested += [Path(folder)/name for name in INSTRUCTION_FILES if name in files]
    return found + sorted(nested)


def pattern(name):
    """How a line names a skill.

    A hyphenated name such as `orbyn-workflow` counts as a whole word. A plain word such
    as `how` or `why` counts only in a skill-shaped form (backticked, `/how`,
    `skills/how` or "how skill"), so ordinary prose is not a mention.
    """
    word = re.escape(name)
    if '-' in name:
        return re.compile(rf'(?<![\w-]){word}(?![\w-])')
    return re.compile(rf'`/?{word}`|(?<![\w-])(?:skills/|/){word}(?![\w-])|(?<![\w-]){word} skill\b', re.I)


def mentions(target, skills):
    hits = {name: [] for name in skills}
    patterns = {name: pattern(name) for name in skills}
    for path in instruction_files(target):
        try:
            lines = path.read_text(encoding='utf-8').splitlines()
        except (UnicodeDecodeError, OSError):
            continue
        for number, line in enumerate(lines, 1):
            for name in skills:
                if patterns[name].search(line):
                    hits[name].append(f'{path.relative_to(target).as_posix()}:{number}')
    return hits


def report(library, workspace, start, end):
    skills = changed_skills(library, start, end)
    result = {'from': start, 'to': end, 'changed_skills': skills, 'targets': []}
    for target in targets(workspace):
        hits = mentions(target, skills)
        result['targets'].append({
            'target': target.name,
            'mentioned': {name: places for name, places in hits.items() if places},
            'not_mentioned': [name for name, places in hits.items() if not places],
        })
    return result


def show(result):
    lines = [f"Library {result['from']}..{result['to']}: {len(result['changed_skills'])} changed skill(s): "
             + (', '.join(result['changed_skills']) or 'none')]
    if not result['targets']:
        lines.append('No target repositories found in the workspace.')
    for target in result['targets']:
        lines.append(f"\n{target['target']}")
        for name, places in target['mentioned'].items():
            lines.append(f"  {name}: named in {', '.join(places)}")
        if target['not_mentioned']:
            lines.append('  may still apply through the library: ' + ', '.join(target['not_mentioned']))
    return '\n'.join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--from', dest='start', required=True, help='earlier library revision')
    parser.add_argument('--to', dest='end', default='HEAD', help='later library revision (default HEAD)')
    parser.add_argument('--library', type=Path, default=LIBRARY)
    parser.add_argument('--workspace', type=Path, help='folder of target clones (default <library>/repo)')
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args(argv)
    try:
        result = report(args.library, args.workspace or args.library/'repo', args.start, args.end)
    except subprocess.CalledProcessError as error:
        print(f'consumer_impact: git failed: {error.stderr.strip()}', file=sys.stderr)
        return 1
    print(json.dumps(result, indent=2) if args.json else show(result))
    return 0


if __name__ == '__main__':
    sys.exit(main())
