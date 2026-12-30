"""Check a final PR title and UTF-8 Markdown body locally. No writes or commands."""
import argparse
from pathlib import Path
import re


def visible_lines(body):
    """Ignore template hints and fenced examples in simple Markdown templates."""
    fence = None
    for line in re.sub(r'<!--.*?(?:-->|\Z)', '', body, flags=re.S).splitlines():
        if fence:
            if re.fullmatch(r' {0,3}' + fence[0] + '{' + str(len(fence)) + r',}\s*', line):
                fence = None
            continue
        marker = re.match(r' {0,3}(`{3,}|~{3,})', line)
        if marker:
            fence = marker[1]
        elif not line.startswith(('    ', '\t', '>')):
            yield line.strip()


def check(title, body, *, title_limit=None, sections=(), fields=(), placeholders=()):
    """Return structural issues only. Target validators own semantics and rendering."""
    def normalize(value):
        return ' '.join(value.split()).strip(' `*_').casefold()

    empty = {'', '-', '?', 'todo', 'tbd', '...'}
    empty.update(normalize(value) for value in placeholders)

    def filled(value):
        return normalize(value) not in empty

    issues = []
    if not filled(title) or len(title.splitlines()) != 1 or '\n' in title or '\r' in title:
        issues.append('Provide a single, complete title.')
    if title_limit is not None and len(title) > title_limit:
        issues.append(f'Title exceeds {title_limit} characters.')

    groups = {}
    current = []
    any_content = False
    for line in visible_lines(body):
        if line.startswith('## '):
            current = []
            groups.setdefault(line[3:].strip(), []).append(current)
        elif line.startswith('# '):
            current = []
        elif filled(line):
            any_content = True
            current.append(line)
    if not any_content:
        issues.append('Fill in the description.')

    for heading in dict.fromkeys([*sections, *(section for section, _ in fields)]):
        matches = groups.get(heading, [])
        if len(matches) != 1 or not matches[0]:
            issues.append(f'Provide one filled section named {heading}.')
            continue
        for section, label in fields:
            if section != heading:
                continue
            prefix = '- ' + label + ':'
            values = [line[len(prefix):] for line in matches[0] if line.startswith(prefix)]
            if len(values) != 1 or not filled(values[0]):
                issues.append(f'Fill {label} exactly once under {heading}.')
    return issues


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--title', required=True)
    parser.add_argument('--body', type=Path, required=True)
    parser.add_argument('--title-limit', type=int)
    parser.add_argument('--section', action='append', default=[], metavar='HEADING')
    parser.add_argument('--field', nargs=2, action='append', default=[], metavar=('HEADING', 'LABEL'))
    parser.add_argument('--placeholder', action='append', default=[], metavar='VALUE')
    args = parser.parse_args()
    try:
        body = args.body.read_text(encoding='utf-8')
    except (OSError, UnicodeError) as error:
        parser.error(f'Cannot read UTF-8 body ({type(error).__name__}).')
    issues = check(args.title, body, title_limit=args.title_limit, sections=args.section,
                   fields=args.field, placeholders=args.placeholder)
    for issue in issues:
        print(issue)
    return int(bool(issues))


if __name__ == '__main__':
    raise SystemExit(main())
