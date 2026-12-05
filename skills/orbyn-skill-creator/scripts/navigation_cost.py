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
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from eval_run import tool_calls  # noqa: E402

READ_TOOLS = {'Read', 'View', 'NotebookRead'}
SEARCH_TOOLS = {'Grep', 'Glob', 'LS'}
SHELL_READ = re.compile(r'(?:^|[;&|]\s*)(?:cat|head|tail|less|more|sed -n|nl|bat)\s+(?:-\S+\s+)*([^\s;&|<>]+)')
SHELL_SEARCH = re.compile(r'(?:^|[;&|]\s*)(?:grep|rg|find|ls|tree|fd|git grep)\b')


def trial_cost(events):
    calls = tool_calls(events)
    files, searches = set(), 0
    for call in calls:
        if call['name'] in READ_TOOLS and call['path']:
            files.add(call['path'])
        elif call['name'] in SEARCH_TOOLS:
            searches += 1
        elif call['name'] == 'Bash':
            command = call['command']
            files.update(SHELL_READ.findall(command))
            searches += len(SHELL_SEARCH.findall(command))
    return {'tool_calls': len(calls), 'files_read': len(files), 'searches': searches}


def load_events(path):
    events = []
    if path.is_file():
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
        cost = trial_cost(load_events(run_path.parent / result['event_stream']))
        cost.update(case=result.get('case_id'), passed=result.get('outcome') == 'pass',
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
