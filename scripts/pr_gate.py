#!/usr/bin/env python3
"""Decide whether a pull request is complete enough to ask the maintainer for review.

`check` reads a PR description and reports what is missing; it needs no network.
`apply` is what the workflow runs: it labels the PR and requests review only when the
disclosure and scope checks pass and CI is green. It reads the PR through the GitHub CLI and never
runs code from the PR. `config-check` lists changes to existing lint, format, type and test
configuration as a warning; `size-check` warns on oversized or multi-area PRs;
neither blocks. Standard library only.
"""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import re
import runpy
import subprocess
import sys

READY, NEEDS = 'ready-for-review', 'needs-disclosure'
# A change an agent or bot asked for needs a human's review and a human's merge.
AGENT, REVIEWED = 'agent-requested', 'human-reviewed'
REQUESTER = re.compile(r'^(human\b|agent:)', re.I)
RELAYED = re.compile(r'\b(agent|session|subagent|bot|relayed|on behalf)\b', re.I)
REQUIRED_CHECKS = ('Validate (Python 3.11)',)  # 3.13 runs on main and nightly, not on PRs
DISCLOSURE_FIELDS = ('Tools', 'Models', 'Effort', 'Human role', 'Requested by')
EVIDENCE_FIELDS = ('Static/helper checks', 'Recorded host trials')
EMPTY = {'', 'none', 'n/a', 'na', 'tbd', 'todo', 'unknown', '-', '?'}
COMMENT = re.compile(r'<!--.*?-->', re.S)
# We may copy what we can modify and redistribute with credit alone; these ask for more.
ALLOWED_LICENCE = re.compile(r'\b(MIT|Apache|BSD|ISC|Zlib|CC[- ]?BY|CC0|Unlicense)\b', re.I)
OTHER_LICENCE = re.compile(r'\b(A?GPL|LGPL|MPL|EUPL|SSPL|BSL|Elastic|CC[- ]?BY[- ](?:NC|ND|SA)\S*|proprietary|no licen[cs]e|source[- ]available)\b', re.I)
FULL_COMMIT = re.compile(r'\b[0-9a-f]{40}\b')
GITHUB_COMMIT_LINK = re.compile(r'https://\S+/(?:tree|blob|commit)/[0-9a-f]{7,40}\b')
OBSERVED = re.compile(r'\bobserved \d{4}-\d{2}-\d{2}\b', re.I)  # a web page has no commit; its date stands in
# A family name alone says too little to reproduce the work: sonnet, or gpt.
SPECIFIC_MODEL = re.compile(r'\d')
# Existing lint, format, type and test configuration. Weakening one makes a check pass without
# fixing the code, so a PR that edits or deletes one is flagged for a human to read.
CONFIG_FILE = re.compile(
    r'(^|/)(\.?eslintrc(\.\w+)?|eslint\.config\.\w+|\.?prettierrc(\.\w+)?|prettier\.config\.\w+'
    r'|biome\.jsonc?|\.?ruff\.toml|\.shellcheckrc|\.stylelintrc(\.\w+)?|\.markdownlint(rc|\.\w+)?'
    r'|tsconfig(\.[\w-]+)?\.json|mypy\.ini|\.flake8|pytest\.ini|\.?rustfmt\.toml|clippy\.toml'
    r'|\.golangci\.ya?ml|\.editorconfig|(vitest|jest)\.config\.\w+|lint-ratchet-baseline\.json)$')


def section(body, title):
    """The text under a level-two heading, or None when the heading is absent."""
    match = re.search(rf'^##\s+{re.escape(title)}\s*$(.*?)(?=^##\s|\Z)', body, re.M | re.S)
    return match.group(1).strip() if match else None


def field(text, name):
    match = re.search(rf'^\s*[-*]\s*{re.escape(name)}\s*:[ \t]*(.*)$', text, re.M)
    return match.group(1).strip() if match else None


def blank(value):
    return value is None or value.strip().strip('`*_').lower() in EMPTY


def source_problems(text):
    """Each listed source needs a link, a pinned commit and its licence; "none" is an answer."""
    if text is None or not text.strip():
        return ['Fill in "External sources" under Agent disclosure; write "none" if there are none.']
    if text.strip().strip('`*_').lower() == 'none':
        return []
    problems = []
    if 'https://' not in text:
        problems.append('Link every external source under "External sources".')
    reviewed_page = (OBSERVED.search(text) and re.search(r'\breviewed\b', text, re.I)
                     and not re.search(r'\b(copied|adapted|bundled)\b', text, re.I))
    if not FULL_COMMIT.search(text) and not GITHUB_COMMIT_LINK.search(text) and not reviewed_page:
        problems.append('Pin every external source to an exact commit, or for a web page reviewed for ideas only, '
                        'give the date you read it as "observed YYYY-MM-DD".')
    if not ALLOWED_LICENCE.search(text) and not OTHER_LICENCE.search(text):
        problems.append('State the licence of every external source.')
    match = OTHER_LICENCE.search(text)
    if match and re.search(r'\b(copied|adapted|bundled)\b', text, re.I):
        problems.append(f'Copy or adapt only what we may modify and redistribute with credit alone; found {match.group(1)}.')
    return problems


def check(body):
    """Every reason this description is not ready; an empty list means it is."""
    body = COMMENT.sub('', (body or '').replace('\r\n', '\n'))
    problems = []
    problem = section(body, 'Problem and resulting behavior')
    if problem is None or not problem:
        problems.append('Describe the problem and the resulting behaviour.')
    disclosure = section(body, 'Agent disclosure')
    if disclosure is None:
        problems.append('Add the Agent disclosure section from the template.')
    else:
        for name in DISCLOSURE_FIELDS:
            if blank(field(disclosure, name)):
                problems.append(f'Fill in "{name}" under Agent disclosure.')
        requested = field(disclosure, 'Requested by')
        if not blank(requested) and not REQUESTER.match(requested.strip('`*_ ')):
            problems.append('Start "Requested by" with "human" (a person asked in chat) or "agent:" '
                            '(another session, subagent, bot or automated comment asked).')
        problems += source_problems(field(disclosure, 'External sources'))
        models = field(disclosure, 'Models')
        if not blank(models) and not SPECIFIC_MODEL.search(models):
            problems.append('Name exact models with their version under Agent disclosure, not a family.')
    evidence = section(body, 'Evidence')
    if evidence is None:
        problems.append('Add the Evidence section from the template.')
    else:
        for name in EVIDENCE_FIELDS:
            if blank(field(evidence, name)):
                problems.append(f'Fill in "{name}" under Evidence; write "not run" if you did not run it.')
    boundary = section(body, 'Attribution and publication boundary')
    if boundary is None:
        problems.append('Add the Attribution and publication boundary section from the template.')
    elif re.search(r'^\s*[-*]\s*\[ \]', boundary, re.M):
        problems.append('Confirm every item under Attribution and publication boundary.')
    return problems


def weakened_configs(name_status):
    """Existing config files a diff modified or deleted; adding a new config is not flagged.

    `name_status` is the output of `git diff --name-status --no-renames`.
    """
    found = []
    for line in name_status.splitlines():
        status, _, path = line.partition('\t')
        if status[:1] in {'M', 'D', 'T'} and CONFIG_FILE.search(path):
            found.append((status[:1], path))
    return found


def config_warnings(changes):
    return [f'{path} was {"deleted" if status == "D" else "changed"}. Confirm the change fixes the code '
            'or the rule on its merits and does not loosen the check to get a pass.'
            for status, path in changes]


def _pr_labels():
    """Load scripts/pr_labels.py cleanly regardless of sys.path or working directory."""
    loaded = sys.modules.get('pr_labels')
    if loaded is not None:
        return loaded
    path = Path(__file__).resolve().with_name('pr_labels.py')
    spec = importlib.util.spec_from_file_location('pr_labels', path)
    loaded = importlib.util.module_from_spec(spec)
    sys.modules['pr_labels'] = loaded
    spec.loader.exec_module(loaded)
    return loaded


def parse_numstat(numstat):
    """Parse `git diff --numstat --no-renames` lines into (path, added, deleted) tuples."""
    rows = []
    for line in numstat.splitlines():
        if not line:
            continue
        parts = line.split('\t', 2)
        if len(parts) != 3:
            continue
        added_raw, deleted_raw, path = parts
        added = int(added_raw) if added_raw.isdigit() else 0
        deleted = int(deleted_raw) if deleted_raw.isdigit() else 0
        rows.append((path, added, deleted))
    return rows


def size_analysis(numstat, labels_module=None):
    """Summarize effective non-generated changed lines, area groups, and advisory warnings."""
    labels = labels_module or _pr_labels()
    rows = parse_numstat(numstat)
    paths = [path for path, _, _ in rows]
    lines = labels.effective_line_count((path, added + deleted) for path, added, deleted in rows)
    size = next((label for limit, label in labels.SIZES if lines < limit), labels.SIZE_XL)
    areas = labels.area_labels(paths)
    warnings = []
    if lines >= 500:
        warnings.append(
            f'PR changes {lines} non-generated lines ({size}). Aim for under 500 lines: '
            'split independent slices or stack dependent layers. Advisory labels exclude generated files '
            'and tests in mixed PRs. Run pr_scope.py for the full review limits.'
        )
    if len(areas) >= 3:
        warnings.append(
            f'PR touches {len(areas)} distinct areas ({", ".join(areas)}). '
            'Aim for one concern per PR and split unrelated areas.'
        )
    return {'lines': lines, 'size': size, 'areas': areas, 'warnings': warnings}


def agent_requested(pr, bot, labels):
    """A bot author, an agent-requested label already set, or a disclosure naming an agent.

    Once set, the label wins over the body, so editing the line to "human" later changes nothing.
    A "human" line that mentions an agent, session, bot or relaying still counts as an agent request."""
    disclosure = section(COMMENT.sub('', (pr.get('body') or '').replace('\r\n', '\n')), 'Agent disclosure') or ''
    requested = (field(disclosure, 'Requested by') or '').strip('`*_ ')
    return (bot or AGENT in labels or requested.lower().startswith('agent')
            or (requested.lower().startswith('human') and bool(RELAYED.search(requested))))


def scope_problems(pr):
    """Read gross GitHub totals. The advisory label count excludes some files."""
    commits = pr.get('commits')
    if not isinstance(commits, list) or not all(isinstance(item, dict) for item in commits):
        return ['Cannot verify the PR commit list. Refresh the PR metadata.']
    # The gate checks out the default branch. Never load a policy from the PR head.
    policy = Path(__file__).resolve().parents[1] / 'skills/orbyn-workflow/scripts/pr_scope.py'
    assess = runpy.run_path(str(policy))['assess']
    try:
        report = assess(pr.get('additions'), pr.get('deletions'), pr.get('changedFiles'), len(commits))
    except ValueError as error:
        return [f'Cannot verify PR size: {error}. Refresh the PR metadata.']
    if not commits and any(report['totals'].values()):
        return ['Cannot verify a changed PR with no commits. Refresh the PR metadata.']
    if report['decision'] == 'ok':
        return []
    reasons = ', '.join(report['reasons'])
    if report['decision'] == 'oversize':
        return [f'Split this PR before review ({reasons}). No exception applies.']
    body = COMMENT.sub('', pr.get('body') or '').partition('<!--')[0]
    answers = []
    for name in ('Atomic reason', 'Review plan'):
        words = re.findall(r'\w+', (field(body, name) or '').casefold())
        if len(words) < 3 or len(set(words) - EMPTY) < 2 or words in answers:
            return [f'Split this PR ({reasons}). If inseparable, explain why and how to review it '
                    'in "- Atomic reason:" and "- Review plan:" (distinct answers, at least three words each).']
        answers.append(words)
    return []


def decide(pr):
    """Pure decision for one PR record: labels to set, and whether to request review."""
    author = pr.get('author', {}).get('login', '')
    bot = author.endswith('[bot]') or pr.get('author', {}).get('is_bot', False)
    if pr.get('isDraft'):
        return {'state': 'draft', 'problems': [], 'add': [], 'remove': [READY], 'request': False}
    labels = {label.get('name') for label in pr.get('labels', [])}
    agent = agent_requested(pr, bot, labels)
    marks = [AGENT] if agent else []
    problems = [] if bot else check(pr.get('body'))
    problems += scope_problems(pr)
    if problems:
        return {'state': 'incomplete', 'problems': problems, 'add': [NEEDS] + marks,
                'remove': [READY], 'request': False}
    held = agent and REVIEWED not in labels  # the gate stays red, whatever CI says
    results = {c.get('name'): c.get('conclusion') for c in pr.get('statusCheckRollup', [])}
    failed = [name for name in REQUIRED_CHECKS if results.get(name) in {'FAILURE', 'CANCELLED', 'TIMED_OUT'}]
    if failed:
        return {'state': 'failing', 'problems': [f'{name} did not pass.' for name in failed],
                'add': marks, 'remove': [NEEDS, READY], 'request': False, 'held': held}
    if not all(results.get(name) == 'SUCCESS' for name in REQUIRED_CHECKS):
        return {'state': 'waiting', 'problems': [], 'add': marks, 'remove': [NEEDS, READY], 'request': False,
                'held': held}
    if held:
        return {'state': 'needs-human', 'add': marks, 'remove': [READY], 'request': True, 'held': True,
                'problems': [f'An agent or bot requested this change. A human must review it and add the '
                             f'"{REVIEWED}" label; agents never add that label or merge this PR.']}
    return {'state': 'ready', 'problems': [], 'add': [READY] + marks, 'remove': [NEEDS], 'request': True}


def gh(*args):
    return subprocess.run(['gh', *args], check=True, capture_output=True, text=True, timeout=60).stdout


def find_number(sha):
    """A workflow_run from a fork names no PR, so look it up by the commit."""
    found = json.loads(gh('pr', 'list', '--repo', os.environ['GH_REPO'], '--state', 'open',
                          '--search', sha, '--json', 'number'))
    return str(found[0]['number']) if found else None


def apply(number, maintainer, action=''):
    repo = os.environ['GH_REPO']
    pr = json.loads(gh('pr', 'view', number, '--repo', repo, '--json',
                       'author,body,isDraft,statusCheckRollup,reviewRequests,reviews,labels,'
                       'additions,deletions,changedFiles,commits'))
    labels = {label['name'] for label in pr.get('labels', [])}
    if action == 'synchronize' and REVIEWED in labels:
        # New commits after a human review need a new human review.
        gh('pr', 'edit', number, '--repo', repo, '--remove-label', REVIEWED)
        labels.discard(REVIEWED)
        pr['labels'] = [label for label in pr.get('labels', []) if label['name'] != REVIEWED]
    result = decide(pr)
    for name, colour in ((READY, '0e8a16'), (NEEDS, 'd93f0b'), (AGENT, 'b60205'), (REVIEWED, '5319e7')):
        gh('label', 'create', name, '--repo', repo, '--color', colour, '--force')
    for name in result['add']:
        gh('pr', 'edit', number, '--repo', repo, '--add-label', name)
    for name in result['remove']:
        if name in labels:
            gh('pr', 'edit', number, '--repo', repo, '--remove-label', name)
    requested = {r.get('login') for r in pr.get('reviewRequests', [])}
    reviewed = {r.get('author', {}).get('login') for r in pr.get('reviews', [])}
    if result['request'] and pr['author']['login'] != maintainer and maintainer not in requested | reviewed:
        gh('pr', 'edit', number, '--repo', repo, '--add-reviewer', maintainer)
    print(json.dumps(result, indent=2))
    return 1 if result['state'] == 'incomplete' or result.get('held') else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest='command', required=True)
    checking = commands.add_parser('check', help='Report what a PR description is missing')
    checking.add_argument('body_file')
    configuring = commands.add_parser('config-check', help='Warn about changed lint, format, type or test config')
    configuring.add_argument('--base', required=True)
    sizing = commands.add_parser('size-check', help='Advisory label size and area warnings only')
    sizing.add_argument('--base', required=True)
    applying = commands.add_parser('apply', help='Label one PR and request review when it is ready')
    applying.add_argument('--pr', default='')
    applying.add_argument('--sha', default='')
    applying.add_argument('--maintainer', required=True)
    applying.add_argument('--action', default='', help='The pull_request event action, such as synchronize')
    options = parser.parse_args()
    try:
        if options.command == 'check':
            with open(options.body_file, encoding='utf-8') as file:
                problems = check(file.read())
            print(json.dumps({'status': 'fail' if problems else 'pass', 'problems': problems}, indent=2))
            return 1 if problems else 0
        if options.command == 'config-check':
            diff = subprocess.run(['git', 'diff', '--name-status', '--no-renames', f'{options.base}...HEAD'],
                                  check=True, capture_output=True, text=True, timeout=60).stdout
            changes = weakened_configs(diff)
            annotate = os.environ.get('GITHUB_ACTIONS') == 'true'
            for (_, path), message in zip(changes, config_warnings(changes)):
                print(f'::warning file={path}::{message}' if annotate else f'warning: {message}')
            if not changes:
                print('No existing lint, format, type or test configuration changed.')
            return 0
        if options.command == 'size-check':
            diff = subprocess.run(['git', 'diff', '--numstat', '--no-renames', f'{options.base}...HEAD'],
                                  check=True, capture_output=True, text=True, timeout=60).stdout
            report = size_analysis(diff)
            annotate = os.environ.get('GITHUB_ACTIONS') == 'true'
            for message in report['warnings']:
                print(f'::warning::{message}' if annotate else f'warning: {message}')
            if not report['warnings']:
                area_note = ', '.join(report['areas']) if report['areas'] else 'none'
                print(f"Advisory label size: {report['lines']} non-generated lines ({report['size']}), areas: {area_note}.")
            return 0
        number = options.pr or find_number(options.sha)
        if not number:
            print('No open pull request for this commit.')
            return 0
        return apply(number, options.maintainer, options.action)
    except (OSError, KeyError, ValueError, subprocess.SubprocessError) as error:
        print(f'pr_gate: {error}', file=sys.stderr)
        return 2


if __name__ == '__main__':
    sys.exit(main())
