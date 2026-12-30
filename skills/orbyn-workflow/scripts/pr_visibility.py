"""Read-only GitHub.com PR verification for the current committed branch."""
import argparse
import json
import os
import re
import subprocess


def require(condition):
    if not condition:
        raise ValueError('Invalid or incomplete identity or provider data')


def receipt(pages, repo, source, branch, base, sha):
    """Use all states and bases so stale or closed work never looks absent."""
    require(isinstance(pages, list) and pages)
    opened, history = [], []
    for page in pages:
        require(isinstance(page, list))
        for pr in page:
            target, head = pr['base'], pr['head']
            require(target['repo']['full_name'].lower() == repo.lower())
            require(head['ref'] == branch and head['repo']['full_name'].lower() == source.lower())
            number, url = pr['number'], pr['html_url']
            require(type(number) is int and number > 0)
            require(url.lower() == f'https://github.com/{repo}/pull/{number}'.lower())
            require(pr['state'] in ('open', 'closed') and type(pr['draft']) is bool)
            require(isinstance(target['ref'], str) and target['ref'])
            require(re.fullmatch('[0-9a-f]{40}', head['sha']))
            row = dict(url=url, base=target['ref'], sha=head['sha'], draft=pr['draft'])
            if pr['state'] == 'closed':
                history.append(dict(row, state='merged' if pr['merged_at'] else 'closed'))
            else:
                opened.append(row)
    if not opened:
        return dict(status='history' if history else 'absent', previous=history)
    exact = len(opened) == 1 and opened[0]['base'] == base and opened[0]['sha'] == sha
    return dict(status='verified' if exact else 'mismatch', open=opened)


def comparison(pr, args, source, branch, sha):
    """Bind totals from one detail response to the intended review and commits."""
    from pr_scope import assess, measure

    number, base_sha = args.scope
    require(str(pr['number']) == number and pr['base']['sha'] == base_sha)
    require(re.fullmatch('[0-9a-f]{40}', base_sha))
    result = receipt([[pr]], args.repo, source, branch, args.base, sha)
    require(result['status'] == 'verified')
    remote = assess(pr['additions'], pr['deletions'], pr['changed_files'], pr['commits'])
    local = measure(args.target, base_sha, sha)
    require(local['base'] == base_sha and local['head'] == sha)
    order = ('ok', 'split', 'oversize')
    decision = max(remote['decision'], local['decision'], key=order.index)
    result.update(scope=dict(decision=decision, provider=remote, local=local))
    return result


def verify(args):
    source = args.head_repo or args.repo
    for repo in (source, args.repo):
        require(re.fullmatch(r'[A-Za-z0-9-]+/[A-Za-z0-9_.-]+', repo))
        require(repo.split('/')[1] not in ('.', '..'))
    env = dict(os.environ, GH_PROMPT_DISABLED='1')
    for name in ('GIT_DIR', 'GIT_WORK_TREE', 'GIT_COMMON_DIR'):
        env.pop(name, None)

    def read(*cmd):
        return subprocess.check_output(cmd, cwd=args.target, env=env, text=True,
                                       stderr=subprocess.PIPE, timeout=30).strip()

    def current():
        ref = read('git', 'symbolic-ref', 'HEAD')
        require(ref.startswith('refs/heads/'))
        return ref.removeprefix('refs/heads/'), read('git', 'rev-parse', '--verify', 'HEAD')

    branch, sha = current()
    require(branch and args.base and re.fullmatch('[0-9a-f]{40}', sha))
    owner = source.split('/')[0]
    pages = json.loads(read('gh', 'api', '--hostname', 'github.com', '--method', 'GET',
                            f'repos/{args.repo}/pulls', '--paginate', '--slurp',
                            '-f', 'state=all', '-f', 'per_page=100', '-f', f'head={owner}:{branch}'))
    result = receipt(pages, args.repo, source, branch, args.base, sha)
    if getattr(args, 'scope', None) and result['status'] == 'verified':
        number, _ = args.scope
        require(re.fullmatch('[1-9][0-9]*', number))
        require(result['open'][0]['url'].endswith('/' + number))
        detail = json.loads(read('gh', 'api', '--hostname', 'github.com', '--method', 'GET',
                                 f'repos/{args.repo}/pulls/{number}'))
        result = comparison(detail, args, source, branch, sha)
    require(current() == (branch, sha))
    return dict(repo=args.repo, source=source, branch=branch, base=args.base, sha=sha, **result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--target', required=True)
    parser.add_argument('--repo', required=True)
    parser.add_argument('--head-repo')
    parser.add_argument('--base', required=True)
    parser.add_argument('--scope', nargs=2, metavar=('PR', 'BASE_SHA'),
                        help='Check published size against the pinned parent and current HEAD')
    try:
        result = verify(parser.parse_args())
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError, AttributeError) as exc:
        print(json.dumps(dict(status='unknown', error=type(exc).__name__)))
        return 2
    print(json.dumps(result))
    if result['status'] != 'verified':
        return 1
    return 0 if result.get('scope', {}).get('decision', 'ok') == 'ok' else 1


if __name__ == '__main__':
    raise SystemExit(main())
