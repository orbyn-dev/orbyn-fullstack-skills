#!/usr/bin/env python3
"""Record what each delegated child cost and suggest harness tier changes from the record.

The ledger is a local JSON Lines file, by default `output/cost-ledger.jsonl` in the library
checkout, which Git ignores. It suggests; the harness file and its owner decide.
Standard library only.
"""
import argparse
import datetime
from fractions import Fraction
import json
import math
from pathlib import Path
import statistics
import sys

ROOT = Path(__file__).resolve().parents[3]
DEFAULT_LEDGER = ROOT/'output'/'cost-ledger.jsonl'
OUTCOMES = ('pass', 'fixed', 'failed')
CHEAPER_MIN_RUNS = 5
STRONGER_MIN_RUNS = 3
STRONGER_RATE = 0.5
SCALE_RATE = 0.8
SHRINK_RATE = 0.6
MIN_SLICE_RUNS = 2


def add(ledger, entry):
    ledger.parent.mkdir(parents=True, exist_ok=True)
    with ledger.open('a', encoding='utf-8') as handle:
        handle.write(json.dumps(entry, sort_keys=True) + '\n')


def read(ledger):
    if not ledger.exists():
        return []
    entries = []
    for number, line in enumerate(ledger.read_text(encoding='utf-8').splitlines(), 1):
        if line.strip():
            try:
                entries.append(json.loads(line))
            except json.JSONDecodeError as error:
                raise ValueError(f'{ledger}:{number}: not JSON: {error}') from error
    return entries


def advice(runs, outcomes):
    rework = outcomes['fixed'] + outcomes['failed']
    if runs >= CHEAPER_MIN_RUNS and rework == 0:
        return 'try a cheaper tier'
    if runs >= STRONGER_MIN_RUNS and rework / runs >= STRONGER_RATE:
        return 'needs a stronger tier'
    return ''


def summarize(entries):
    groups = {}
    for entry in entries:
        groups.setdefault((entry['role'], entry['tier']), []).append(entry)
    rows = []
    for (role, tier), items in sorted(groups.items()):
        outcomes = {name: sum(item['outcome'] == name for item in items) for name in OUTCOMES}
        rows.append({
            'role': role, 'tier': tier, 'runs': len(items),
            'median_tokens': statistics.median(item['tokens'] for item in items),
            'median_seconds': statistics.median(item['seconds'] for item in items),
            **outcomes,
            'advice': advice(len(items), outcomes),
        })
    return rows


def show(rows):
    if not rows:
        return 'No ledger entries yet.'
    lines = ['role  tier  runs  median tokens  median seconds  pass/fixed/failed  advice']
    for row in rows:
        lines.append(f"{row['role']}  {row['tier']}  {row['runs']}  {row['median_tokens']:g}  "
                     f"{row['median_seconds']:g}  {row['pass']}/{row['fixed']}/{row['failed']}  {row['advice']}")
    return '\n'.join(lines)


def validate_entries(entries, require_date=False):
    for entry in entries:
        if not isinstance(entry, dict):
            raise ValueError('ledger entry must be a JSON object')
        outcome = entry['outcome']
        if outcome not in OUTCOMES:
            raise ValueError(f'invalid outcome: {outcome!r}')
        if not isinstance(entry['task'], str):
            raise ValueError('task must be a string')
        if 'slice' in entry:
            slice_name = entry['slice']
            if not isinstance(slice_name, str) or not slice_name.strip():
                raise ValueError('slice must be a non-empty string')
        if require_date:
            date_value = entry['date']
            if not isinstance(date_value, str):
                raise ValueError('date must be an ISO string')
            datetime.date.fromisoformat(date_value)


def _slice_counts(items):
    counts = {}
    for item in items:
        if 'slice' not in item:
            continue
        name = item['slice'].strip()
        runs, passed = counts.get(name, (0, 0))
        counts[name] = (runs + 1, passed + (1 if item['outcome'] == 'pass' else 0))
    return counts


def _regressed_slices(items, baseline):
    regressed = []
    for name, (cur_runs, cur_pass) in sorted(_slice_counts(items).items()):
        if cur_runs < MIN_SLICE_RUNS or name not in baseline:
            continue
        prev_runs, prev_pass = baseline[name]
        if cur_pass * prev_runs < prev_pass * cur_runs:
            regressed.append({
                'slice': name,
                'previous_rate': round(prev_pass / prev_runs, 4),
                'current_rate': round(cur_pass / cur_runs, 4),
                'previous_runs': prev_runs,
                'current_runs': cur_runs,
            })
    return regressed


def _trust_metrics(items, cost, min_runs, regressed):
    c = cost
    c_frac = Fraction(str(c))
    breakeven_frac = c_frac / (1 + c_frac)
    breakeven = round(c / (1.0 + c), 4)
    scale_threshold = round(max(SCALE_RATE, c / (1.0 + c)), 4)
    if not items:
        return {
            'runs': 0,
            'unique_tasks': 0,
            'pass': 0,
            'fixed': 0,
            'failed': 0,
            'attempt_pass_rate': None,
            'task_pass_rate': None,
            'cost': c,
            'breakeven': breakeven,
            'scale_threshold': scale_threshold,
            'shrink_threshold': SHRINK_RATE,
            'unit_useful_work': None,
            'regressed_slices': [],
            'status': 'insufficient-data',
            'advice': f'collect at least {min_runs} runs before changing parallelism',
        }
    n = len(items)
    outcomes = {name: sum(item['outcome'] == name for item in items) for name in OUTCOMES}
    passed = outcomes['pass']
    tasks = {}
    for item in items:
        tasks[item['task']] = tasks.get(item['task'], False) or (item['outcome'] == 'pass')
    unique_tasks = len(tasks)
    tasks_passed = sum(1 for ok in tasks.values() if ok)
    t_ratio = passed / n
    t_frac = Fraction(passed, n)
    if n < min_runs:
        status = 'insufficient-data'
        advice_text = f'collect at least {min_runs} runs before changing parallelism'
    elif passed * 5 < n * 3:
        status = 'shrink-and-fix-foundation'
        advice_text = 'halve active parallelism; fix codebase, lint and CI before editing prompts or raising model tier'
    elif passed * 5 >= n * 4 and t_frac > breakeven_frac and not regressed:
        status = 'scale-ready'
        advice_text = 'rolling pass rate clears scale bar; consider +1 parallel worker (manual harness change)'
    elif regressed:
        status = 'hold'
        advice_text = 'hold parallelism; fix regressed slice(s) before scaling: ' + ', '.join(r['slice'] for r in regressed)
    else:
        status = 'hold'
        advice_text = 'hold parallelism; raise pass rate above scale bar and break-even before adding workers'
    return {
        'runs': n,
        'unique_tasks': unique_tasks,
        'pass': passed,
        'fixed': outcomes['fixed'],
        'failed': outcomes['failed'],
        'attempt_pass_rate': round(t_ratio, 4),
        'task_pass_rate': round(tasks_passed / unique_tasks, 4),
        'cost': c,
        'breakeven': breakeven,
        'scale_threshold': scale_threshold,
        'shrink_threshold': SHRINK_RATE,
        'unit_useful_work': round(t_ratio - c * (1.0 - t_ratio), 4),
        'regressed_slices': regressed,
        'status': status,
        'advice': advice_text,
    }


def trust(entries, window=20, cost=3.0, period='all', min_runs=5):
    validate_entries(entries, require_date=(period == 'week'))
    if period == 'all':
        if not entries:
            return _trust_metrics([], cost, min_runs, [])
        items = entries[-window:]
        prev = entries[max(0, len(entries) - 2 * window):max(0, len(entries) - window)]
        baseline = {name: counts for name, counts in _slice_counts(prev).items() if counts[0] >= MIN_SLICE_RUNS}
        return _trust_metrics(items, cost, min_runs, _regressed_slices(items, baseline))
    if not entries:
        return []
    buckets = {}
    for entry in entries:
        iso = datetime.date.fromisoformat(entry['date']).isocalendar()
        week_key = f'{iso[0]}-W{iso[1]:02d}'
        buckets.setdefault(week_key, []).append(entry)
    baseline, rows = {}, []
    for week_key in sorted(buckets):
        items = buckets[week_key]
        metrics = _trust_metrics(items, cost, min_runs, _regressed_slices(items, baseline))
        rows.append({'week': week_key, **metrics})
        for name, counts in _slice_counts(items).items():
            if counts[0] >= MIN_SLICE_RUNS:
                baseline[name] = counts
    return rows[-window:]


def show_trust(report, period='all'):
    if period == 'week':
        if not report:
            return 'No ledger entries yet.'
        lines = ['week  runs  tasks  pass/fixed/failed  attempt_rate  task_rate  useful_work  status  advice']
        for row in report:
            lines.append(
                f"{row['week']}  {row['runs']}  {row['unique_tasks']}  "
                f"{row['pass']}/{row['fixed']}/{row['failed']}  "
                f"{row['attempt_pass_rate']:.1%}  {row['task_pass_rate']:.1%}  "
                f"{row['unit_useful_work']:+.4f}  {row['status']}  {row['advice']}"
            )
        return '\n'.join(lines)
    if report['runs'] == 0:
        return 'No ledger entries yet.'
    lines = [
        f"runs: {report['runs']} ({report['unique_tasks']} tasks)  "
        f"pass/fixed/failed: {report['pass']}/{report['fixed']}/{report['failed']}",
        f"attempt pass rate: {report['attempt_pass_rate']:.1%}  "
        f"task pass rate: {report['task_pass_rate']:.1%}  "
        f"unit useful work: {report['unit_useful_work']:+.4f} (cost c={report['cost']:g})",
        f"thresholds: shrink < {report['shrink_threshold']:.1%}, "
        f"break-even {report['breakeven']:.1%}, scale >= {report['scale_threshold']:.1%}",
    ]
    if report['regressed_slices']:
        parts = [f"{r['slice']} ({r['previous_rate']:.1%} -> {r['current_rate']:.1%})"
                 for r in report['regressed_slices']]
        lines.append('regressed slices: ' + ', '.join(parts))
    lines.append(f"status: {report['status']}")
    lines.append(f"advice: {report['advice']}")
    return '\n'.join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest='command', required=True)
    record = commands.add_parser('add', help='record one child run')
    record.add_argument('--role', required=True)
    record.add_argument('--tier', required=True)
    record.add_argument('--model', required=True)
    record.add_argument('--tokens', type=int, required=True)
    record.add_argument('--seconds', type=float, required=True)
    record.add_argument('--outcome', choices=OUTCOMES, required=True,
                        help='pass: accepted as returned; fixed: needed rework; failed: replaced or dropped')
    record.add_argument('--task', required=True)
    record.add_argument('--slice', help='optional station or domain name (e.g. ui, sync, perf)')
    record.add_argument('--ledger', type=Path, default=DEFAULT_LEDGER)
    report = commands.add_parser('summary', help='summarize the ledger by role and tier')
    report.add_argument('--ledger', type=Path, default=DEFAULT_LEDGER)
    report.add_argument('--json', action='store_true')
    trust_cmd = commands.add_parser('trust', help='report rolling gate pass rate and scaling guidance')
    trust_cmd.add_argument('--ledger', type=Path, default=DEFAULT_LEDGER)
    trust_cmd.add_argument('--window', type=int, default=20)
    trust_cmd.add_argument('--cost', type=float, default=3.0)
    trust_cmd.add_argument('--period', choices=('all', 'week'), default='all')
    trust_cmd.add_argument('--min-runs', type=int, default=5)
    trust_cmd.add_argument('--json', action='store_true')
    args = parser.parse_args(argv)
    if args.command == 'add':
        if args.tokens < 0 or not math.isfinite(args.seconds) or args.seconds < 0:
            parser.error('tokens and seconds must be finite and not negative')
        entry = {'date': datetime.date.today().isoformat(), 'role': args.role, 'tier': args.tier,
                 'model': args.model, 'tokens': args.tokens, 'seconds': args.seconds,
                 'outcome': args.outcome, 'task': args.task}
        if args.slice is not None:
            slice_name = args.slice.strip()
            if not slice_name:
                parser.error('--slice must not be empty')
            entry['slice'] = slice_name
        add(args.ledger, entry)
        print(f'Recorded in {args.ledger}')
        return 0
    if args.command == 'trust':
        if args.window < 1:
            parser.error('--window must be at least 1')
        if not math.isfinite(args.cost) or args.cost < 0:
            parser.error('--cost must be finite and not negative')
        if args.min_runs < 1:
            parser.error('--min-runs must be at least 1')
        try:
            result = trust(read(args.ledger), window=args.window, cost=args.cost,
                           period=args.period, min_runs=args.min_runs)
        except (ValueError, KeyError, TypeError) as error:
            print(f'cost_ledger: {error}', file=sys.stderr)
            return 1
        print(json.dumps(result, indent=2) if args.json else show_trust(result, period=args.period))
        return 0
    try:
        rows = summarize(read(args.ledger))
    except (ValueError, KeyError) as error:
        print(f'cost_ledger: {error}', file=sys.stderr)
        return 1
    print(json.dumps(rows, indent=2) if args.json else show(rows))
    return 0


if __name__ == '__main__':
    sys.exit(main())
