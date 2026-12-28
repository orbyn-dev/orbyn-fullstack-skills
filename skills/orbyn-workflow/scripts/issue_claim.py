#!/usr/bin/env python3
"""Inspect a GitHub.com issue, optionally adding only the authenticated human."""
import argparse
import json
import os
import re
import subprocess
import sys


def api(path, *, pages=False, add=None):
    command = ['gh', 'api', '--hostname', 'github.com', path]
    if pages:
        command.extend(['--paginate', '--slurp'])
    if add:
        command.extend(['--method', 'POST', '-f', f'assignees[]={add}'])
    result = subprocess.run(command, capture_output=True, check=True, timeout=45,
                            env=dict(os.environ, GH_PROMPT_DISABLED='1'))
    return json.loads(result.stdout)


def login(user):
    value = user['login']
    if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9-]+', value):
        raise ValueError('Expected a human login')
    return value.casefold()


def inspect_issue(path, actor, read):
    issue = read(path)
    if ('pull_request' in issue or issue['state'] != 'open'
            or issue['url'].casefold() != f'https://api.github.com/{path}'.casefold()):
        raise ValueError('Expected the exact open issue')
    owners = issue['assignees']
    if not isinstance(owners, list) or any(login(user) != actor for user in owners):
        raise ValueError('Unknown or competing owner')
    pages = read(f'{path}/dependencies/blocked_by?per_page=100', pages=True)
    if not isinstance(pages, list) or not pages:
        raise ValueError('Missing dependency response')
    for page in pages:
        if not isinstance(page, list) or any(item['state'] != 'closed' for item in page):
            raise ValueError('Open or unknown dependency')
    return bool(owners)


def check(repo, number, claim_as=None, *, read=api):
    if (not re.fullmatch(r'[A-Za-z0-9-]+/[A-Za-z0-9_.-]+', repo)
            or repo.split('/')[1] in ('.', '..') or number <= 0):
        raise ValueError('Expected OWNER/REPO and positive issue number')
    user = read('user')
    actor = login(user)
    if user['type'] != 'User' or (claim_as is not None and claim_as.casefold() != actor):
        raise ValueError('Check the authenticated human account')
    path = f'repos/{repo}/issues/{number}'
    owned = inspect_issue(path, actor, read)
    if claim_as and not owned:
        read(f'{path}/assignees', add=actor)
        if not inspect_issue(path, actor, read):
            raise ValueError('Assignment missing on readback')
        owned = True
    return dict(repo=repo, issue=number, actor=actor, status='assigned-to-you' if owned else 'unassigned')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('repo')
    parser.add_argument('issue', type=int)
    parser.add_argument('--claim-as', metavar='LOGIN', help='Add yourself only with assignment authority')
    args = parser.parse_args()
    try:
        print(json.dumps(check(args.repo, args.issue, args.claim_as)))
    except (OSError, subprocess.SubprocessError, KeyError, TypeError, AttributeError, ValueError) as exc:
        reason = str(exc) if type(exc) is ValueError else 'Provider failure or incomplete response'
        print(f'{reason}. Verify current ownership and blockers before retrying.', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
