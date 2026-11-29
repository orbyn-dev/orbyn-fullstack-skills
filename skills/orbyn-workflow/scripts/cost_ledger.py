#!/usr/bin/env python3
"""Record what each delegated child cost and suggest harness tier changes from the record.

The ledger is a local JSON Lines file, by default `output/cost-ledger.jsonl` in the library
checkout, which Git ignores. It suggests; the harness file and its owner decide.
Standard library only.
"""
import argparse
import datetime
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
    record.add_argument('--ledger', type=Path, default=DEFAULT_LEDGER)
    report = commands.add_parser('summary', help='summarize the ledger by role and tier')
    report.add_argument('--ledger', type=Path, default=DEFAULT_LEDGER)
    report.add_argument('--json', action='store_true')
    args = parser.parse_args(argv)
    if args.command == 'add':
        if args.tokens < 0 or not math.isfinite(args.seconds) or args.seconds < 0:
            parser.error('tokens and seconds must be finite and not negative')
        add(args.ledger, {'date': datetime.date.today().isoformat(), 'role': args.role, 'tier': args.tier,
                          'model': args.model, 'tokens': args.tokens, 'seconds': args.seconds,
                          'outcome': args.outcome, 'task': args.task})
        print(f'Recorded in {args.ledger}')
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
