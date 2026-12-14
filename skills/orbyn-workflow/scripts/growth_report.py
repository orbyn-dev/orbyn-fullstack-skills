"""Offline estimates from a tracked candidate diff. Never load or run target tests."""
import os
import re
import subprocess


BROWSER = re.compile(r'(?:^|[./_-])(?:e2e|playwright|cypress|browser|cy)(?:[./_-]|$)')
TEST = re.compile(r'(?:^|/)(?:tests?|__tests__|specs?)/|(?:^|/)test_[^/]+\.py$|[._](?:tests?|spec)\.[^/]+$')
DECLARATIONS = {
    'python': re.compile(r'(?:async\s+)?def\s+test\w*\s*\('),
    'js': re.compile(r'(?:it|test)(?:\.(?:only|skip|each|todo|concurrent|fails|fixme))*\s*\('),
    'rust': re.compile(r'#\[\s*(?:\w+::)*test\s*(?:\(|\])'),
}


def git(root, *args):
    command = ['git', '-C', root, '-c', 'core.fsmonitor=false', *args]
    try:
        return subprocess.run(command, capture_output=True, check=True, timeout=30,
                              env={**os.environ, 'GIT_NO_LAZY_FETCH': '1', 'GIT_OPTIONAL_LOCKS': '0'}).stdout
    except (OSError, subprocess.SubprocessError) as error:
        raise ValueError(f'could not read local Git {args[0]} for test growth (check the repository and base)') from error


def report(root, base, verification):
    if not re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_./~^-]*', base) or '..' in base:
        raise ValueError('test growth needs a single local commit reference')
    commit = git(root, 'rev-parse', '--verify', '--end-of-options', base + '^{commit}').strip().decode('ascii')
    diff = git(root, 'diff', '--no-ext-diff', '--no-textconv', '--no-color', '--no-renames',
               '--ignore-submodules=all', '--numstat', '-z', '--patch', '-U0', commit, '--')
    stats, _, patch = diff.partition(b'\0\0')
    files = stats.split(b'\0') if stats else []
    # Git emits a deletion and an addition under the same header for a
    # regular-file/symlink conversion, but only one NUL-delimited numstat row.
    patches = []
    previous = None
    for section in re.split(rb'^diff --git ', patch, flags=re.MULTILINE)[1:]:
        header, _, changes = section.partition(b'\n')
        if header == previous:
            patches[-1] += b'\n' + changes
        else:
            patches.append(changes)
        previous = header
    if len(files) != len(patches):
        raise ValueError('could not match Git file statistics to patches')
    added = removed = journeys = test_lines = total = unknown = 0
    for stat, changes in zip(files, patches):
        count, _, raw_path = stat.split(b'\t', 2)
        path = raw_path.decode('utf-8', errors='replace').lower()
        if count == b'-':
            unknown += 1
            continue
        total += int(count)
        browser = bool(BROWSER.search(path))
        dedicated = TEST.search(path)
        if dedicated:
            test_lines += int(count)
        if path.endswith('.rs'):
            language = 'rust'
        elif path.endswith('.py'):
            language = 'python'
        elif re.search(r'\.[cm]?[jt]sx?$', path):
            language = 'js'
        else:
            unknown += 1
            continue
        in_hunk = False
        for line in changes.decode('utf-8', errors='replace').split('\n'):
            if line.startswith('@@ '):
                in_hunk = True
            if not in_hunk or line[:1] not in ('+', '-'):
                continue
            if DECLARATIONS[language].match(line[1:].lstrip()):
                if line.startswith('-'):
                    removed += 1
                else:
                    added += 1
                    journeys += int(browser)
                    if not dedicated:
                        test_lines += 1

    metrics = {'new_test_cases': added, 'new_browser_journeys': journeys,
               'test_line_ratio': test_lines / total if total else None}
    flags = [key for key, setting in verification['review_thresholds'].items()
             if metrics[key] is not None and metrics[key] >= setting['value']]
    return {**metrics, 'base_commit': commit, 'removed_test_cases': removed,
            'added_test_lines': test_lines, 'added_lines': total, 'unclassified_files': unknown,
            'review': flags, 'advisory': True,
            'limits': 'Tracked diff only. Untracked files and submodules excluded. Approximate declarations and '
                      'path-based browser journeys. Inline test bodies may be missed. Execution and coverage unknown.',
            'guidance': 'Explain the distinct failure each flagged addition catches. Keep required checks and '
                        'justify extra high-risk cases. Never delete tests to meet a number.' if flags else None}
