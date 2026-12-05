#!/usr/bin/env python3
"""Navigation cost of recorded eval trials: how much an agent had to look around before the task was done.

Reads run.json files written by eval_run.py and the event streams they point to. Per trial it counts tool calls,
distinct files read, turns and tokens; per case it reports medians and the pass rate. `compare` puts two cases or two
runs side by side, for example the same task before and after a refactor. It never calls a model; missing usage stays
unknown and is never estimated.
"""
import argparse
import json
import re
import shlex
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from eval_run import tool_calls  # noqa: E402

READ_TOOLS = {'Read', 'View', 'NotebookRead'}
SEARCH_TOOLS = {'Grep', 'Glob', 'LS'}
SHELL_READERS = {'cat', 'head', 'tail', 'less', 'more', 'nl', 'bat', 'sed'}
SHELL_SEARCH = re.compile(r'(?:^|[;&|]\s*)(?:grep|rg|find|ls|tree|fd|git grep|git ls-files)\b')
WORK_COPY = re.compile(r'^.*?/orbyn-eval-work-[^/]+/repo/')


def normal(path):
    """One name per file: the runner's absolute work-copy prefix and a leading ./ are dropped."""
    return WORK_COPY.sub('', path).removeprefix('./')


def segments(command):
    """Simple commands of a shell line, split on operators outside quotes (`sed -n '1p;5p' f` stays whole)."""
    out = []
    for line in command.splitlines() or ['']:
        lexer = shlex.shlex(line, posix=True, punctuation_chars=True)
        lexer.whitespace_split = True
        words = []
        try:
            for token in lexer:
                if token and set(token) <= set(';&|()'):
                    out.append(words)
                    words = []
                else:
                    words.append(token)
        except ValueError:  # an unclosed quote: the line continues a multi-line string
            continue
        out.append(words)
    return out


def shell_reads(command):
    """Files named by cat, head, sed -n and similar readers in a shell command; `< file` counts, `> file` does not."""
    files = set()
    for words in segments(command):
        if not words or words[0] not in SHELL_READERS:
            continue
        args, redirect = [], None
        for word in words[1:]:
            if word and set(word) <= set('<>'):
                redirect = word
                continue
            if redirect == '<':
                files.add(normal(word))
            elif redirect is None and not word.startswith('-') and not word.isdigit():
                args.append(word)
            redirect = None
        if words[0] == 'sed':
            args = args[1:]  # the first argument is the sed script
        files.update(normal(a) for a in args if '*' not in a)
    return files


def trial_cost(events):
    calls = tool_calls(events)
    files, searches = set(), 0
    for call in calls:
        if call['name'] in READ_TOOLS and call['path']:
            files.add(normal(call['path']))
        elif call['name'] in SEARCH_TOOLS:
            searches += 1
        elif call['name'] == 'Bash':
            command = call['command']
            files.update(shell_reads(command))
            searches += len(SHELL_SEARCH.findall(command))
    return {'tool_calls': len(calls), 'files_read': len(files), 'searches': searches}


def load_events(path):
    """Events of a stream, or None when the file is missing (unknown is not zero)."""
    if not path.is_file():
        return None
    events = []
    for line in path.read_text(encoding='utf-8').splitlines():
        try:
            events.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return events


def trials(run_path):
    """One record per completed trial in a run.json, keyed by case."""
    run_path = Path(run_path)
    run = json.loads(run_path.read_text(encoding='utf-8'))
    out = []
    for result in run.get('results', []):
        if result.get('status') != 'completed' or not result.get('event_stream'):
            continue
        events = load_events(run_path.parent / result['event_stream'])
        cost = trial_cost(events) if events is not None else dict.fromkeys(('tool_calls', 'files_read', 'searches'))
        cost.update(stream_missing=events is None, case=result.get('case_id'), passed=result.get('outcome') == 'pass',
                    turns=result.get('turns'), tokens=result.get('total_tokens'))
        out.append(cost)
    return out


def median(values):
    known = [v for v in values if isinstance(v, (int, float))]
    return statistics.median(known) if known else None


def summarize(records):
    by_case = {}
    for record in records:
        by_case.setdefault(record['case'], []).append(record)
    rows = {}
    for case, items in sorted(by_case.items()):
        rows[case] = {'trials': len(items), 'passed': sum(r['passed'] for r in items),
                      'tokens_known': sum(isinstance(r['tokens'], int) for r in items),
                      'streams_missing': sum(r['stream_missing'] for r in items),
                      **{k: median(r[k] for r in items) for k in ('tool_calls', 'files_read', 'searches', 'turns', 'tokens')}}
    return rows


def show(value):
    return '-' if value is None else (f'{value:g}' if isinstance(value, float) else str(value))


def table(rows):
    keys = ('trials', 'passed', 'tool_calls', 'files_read', 'searches', 'turns', 'tokens')
    lines = ['case | ' + ' | '.join(keys)]
    lines += [f'{case} | ' + ' | '.join(show(row[k]) for k in keys) for case, row in rows.items()]
    return '\n'.join(lines)


def compare(before, after):
    """Change from `before` to `after` (two summary rows). Warns when the evidence is too thin to call."""
    change = {k: (None if before[k] is None or after[k] is None else after[k] - before[k])
              for k in ('tool_calls', 'files_read', 'searches', 'turns', 'tokens')}
    warnings = []
    if min(before['trials'], after['trials']) < 3:
        warnings.append('fewer than 3 trials on a side: treat the change as a lead, not a result')
    for side, row in (('before', before), ('after', after)):
        if row.get('streams_missing'):
            warnings.append(f"{side}: {row['streams_missing']} trial event streams are missing; their navigation is unknown")
        if row.get('tokens_known', row['trials']) < row['trials']:
            warnings.append(f"{side}: tokens known for {row.get('tokens_known')} of {row['trials']} trials "
                            '(a run stopped early reports none)')
    if before['passed'] / before['trials'] != after['passed'] / after['trials']:
        warnings.append('pass rates differ: cheaper navigation that fails the task is not a gain')
    return {'before': before, 'after': after, 'change': change, 'warnings': warnings}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest='command', required=True)
    s = sub.add_parser('summarize', help='medians per case over one or more run.json files')
    s.add_argument('runs', nargs='+')
    s.add_argument('--json', action='store_true')
    c = sub.add_parser('compare', help='two cases (or one case in two runs) side by side')
    c.add_argument('--before', required=True, help='run.json of the first condition')
    c.add_argument('--before-case', required=True)
    c.add_argument('--after', required=True, help='run.json of the second condition (may be the same file)')
    c.add_argument('--after-case', required=True)
    c.add_argument('--json', action='store_true')
    args = parser.parse_args(argv)
    if args.command == 'summarize':
        rows = summarize([t for run in args.runs for t in trials(run)])
        print(json.dumps(rows, indent=2) if args.json else table(rows))
        return 0
    rows = {}
    for side, run, case in (('before', args.before, args.before_case), ('after', args.after, args.after_case)):
        found = summarize([t for t in trials(run) if t['case'] == case])
        if case not in found:
            print(f'no completed trials for {case} in {run}', file=sys.stderr)
            return 2
        rows[side] = found[case]
    report = compare(rows['before'], rows['after'])
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(table({f'before: {args.before_case}': rows['before'], f'after: {args.after_case}': rows['after']}))
        print('change: ' + ', '.join(f'{k} {show(v)}' for k, v in report['change'].items()))
        for warning in report['warnings']:
            print(f'warning: {warning}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
